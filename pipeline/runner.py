"""PipelineRunner — thin orchestrator wiring ScriptProvider, AssetFetcher, Compositor.

Every entry point (CLI, Gradio, watched-folder) calls PipelineRunner.run() identically.
The runner is the single integration seam — no business logic lives here.

Design constraints:
- run() is synchronous; asyncio.run() bridges the async fetch phase
- No module-level mutable state
- No sys.exit() anywhere in this file
- _cb guard at top of run() — a single lambda, no scattered if-checks
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from pipeline.assets import AssetFetcher, ImageFetcher, PipelineError
from pipeline.audio import AudioGen
from pipeline.cache import CacheManager
from pipeline.compositor import Compositor
from pipeline.config import AppConfig, make_output_dir
from pipeline.models import PipelineJob, PipelineResult, Slide
from pipeline.script import ScriptProvider

logger = logging.getLogger(__name__)


@dataclass
class RunnerResult:
    """Result returned by PipelineRunner.run().

    Wraps PipelineResult with runner-level bookkeeping not available
    inside the compositor (per-slide errors, elapsed time, job totals).
    """

    pipeline_result: PipelineResult
    slide_errors: dict[int, str]
    elapsed_seconds: float
    slides_attempted: int
    slides_succeeded: int


def _build_asset_fetcher() -> AssetFetcher:
    """Factory: construct CacheManager + ImageFetcher + AudioGen + AssetFetcher.

    Called once per run() invocation, keeping all construction inside the call.
    Defined at module level so unit tests can patch 'pipeline.runner._build_asset_fetcher'.
    """
    cache = CacheManager(AppConfig.cache_dir, AppConfig.cache_max_size_gb)
    image_fetcher = ImageFetcher(cache)
    audio_gen = AudioGen(cache)
    return AssetFetcher(image_fetcher, audio_gen)


class PipelineRunner:
    """Orchestrates a full pipeline run from job spec to video output.

    Wires ScriptProvider → AssetFetcher → Compositor in sequence.
    Accumulates per-slide errors when fetch_all returns a partial asset list.
    """

    def run(
        self,
        job: PipelineJob,
        on_progress: Optional[Callable[[int, int, str], None]] = None,
    ) -> RunnerResult:
        """Execute a full pipeline run synchronously.

        Parameters
        ----------
        job:
            PipelineJob spec with niche, topic or script, and optional pre-populated slides.
        on_progress:
            Optional callback: on_progress(slide_index, total, status).
            slide_index is the actual slide index for per-slide events,
            or -1 for composition-level events.
            status is one of: 'fetching_assets', 'failed', 'compositing', 'complete'.

        Returns
        -------
        RunnerResult with pipeline_result, slide_errors, elapsed_seconds,
        slides_attempted (always len(job.slides) after script resolution),
        slides_succeeded (count of slides with assets).
        """
        # Single guard — never scattered if-checks below.
        _cb = on_progress if on_progress is not None else lambda *_: None

        start = time.monotonic()
        output_dir = make_output_dir(AppConfig.outputs_dir, job.niche, job.job_id)

        # --- Script resolution ---
        slides = list(job.slides)
        if not slides:
            provider = ScriptProvider(job.niche)
            if job.script:
                slides = provider.provide_from_file(job.script)
            else:
                slides = provider.provide(job.topic)  # type: ignore[arg-type]

        total = len(slides)

        # --- Asset fetch phase (async, bridged via asyncio.run) ---
        fetcher = _build_asset_fetcher()
        try:
            assets, music_path = asyncio.run(
                fetcher.fetch_all(slides, job.niche, job.job_id, output_dir)
            )
        except PipelineError as exc:
            elapsed = time.monotonic() - start
            logger.error("PipelineError during asset fetch for job %s: %s", job.job_id, exc)
            return RunnerResult(
                pipeline_result=PipelineResult(
                    job_id=job.job_id,
                    output_dir=output_dir,
                    success=False,
                    error_message=str(exc),
                ),
                slide_errors={},
                elapsed_seconds=elapsed,
                slides_attempted=total,
                slides_succeeded=0,
            )

        # --- Determine which slides succeeded and which failed ---
        succeeded_indices: set[int] = {a.slide_index for a in assets}

        slide_errors: dict[int, str] = {}
        for slide in slides:
            if slide.index in succeeded_indices:
                _cb(slide.index, total, "fetching_assets")
            else:
                _cb(slide.index, total, "failed")
                slide_errors[slide.index] = "asset fetch failed"

        # --- Composition phase ---
        _cb(-1, total, "compositing")
        compositor = Compositor()
        pipeline_result = compositor.compose(
            assets=assets,
            music_path=music_path,
            job_id=job.job_id,
            output_dir=output_dir,
        )

        # Override slides_attempted and slides_succeeded with runner's view
        pipeline_result.slides_attempted = total
        pipeline_result.slides_succeeded = len(succeeded_indices)

        _cb(-1, total, "complete")

        elapsed = time.monotonic() - start
        return RunnerResult(
            pipeline_result=pipeline_result,
            slide_errors=slide_errors,
            elapsed_seconds=elapsed,
            slides_attempted=total,
            slides_succeeded=len(succeeded_indices),
        )
