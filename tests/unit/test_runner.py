"""Unit tests for pipeline/runner.py — PipelineRunner and RunnerResult.

Tests cover:
- Failed slides accumulate in RunnerResult.slide_errors
- Partial failure continues (job not aborted) when under 30% threshold
- on_progress events fired for each slide (fetching_assets or failed) plus compositing/complete
- PipelineError escalation: Compositor.compose not called; RunnerResult.pipeline_result.success=False
- slides_attempted is always len(job.slides), not compositor's view
- topic mode calls ScriptProvider.provide()
- script mode calls ScriptProvider.provide_from_file()
- on_progress=None is safe (no AttributeError)
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from pipeline.models import PipelineJob, PipelineResult, Slide, SlideAssets
from pipeline.runner import PipelineRunner, RunnerResult


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _make_slide(index: int) -> Slide:
    return Slide(index=index, text=f"Slide text {index}")


def _make_slide_assets(tmp_path: Path, slide_index: int) -> SlideAssets:
    img = tmp_path / f"slide_{slide_index:02d}.jpg"
    audio = tmp_path / f"slide_{slide_index:02d}.mp3"
    img.write_bytes(b"fake-image")
    audio.write_bytes(b"fake-audio")
    return SlideAssets(
        slide_index=slide_index,
        image_path=img,
        audio_path=audio,
        duration_seconds=0.0,
    )


def _make_pipeline_result(job_id: str, output_dir: Path, *, success: bool = True) -> PipelineResult:
    return PipelineResult(
        job_id=job_id,
        output_dir=output_dir,
        success=success,
        slides_attempted=1,
        slides_succeeded=1,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRunnerResult:
    """RunnerResult is a dataclass with the right fields."""

    def test_runner_result_has_expected_fields(self, tmp_path: Path) -> None:
        pr = PipelineResult(
            job_id="j1", output_dir=tmp_path, success=True,
            slides_attempted=2, slides_succeeded=2,
        )
        rr = RunnerResult(
            pipeline_result=pr,
            slide_errors={},
            elapsed_seconds=1.5,
            slides_attempted=2,
            slides_succeeded=2,
        )
        assert rr.pipeline_result is pr
        assert rr.slide_errors == {}
        assert rr.elapsed_seconds == 1.5
        assert rr.slides_attempted == 2
        assert rr.slides_succeeded == 2


class TestFailedSlidesInResult:
    """test_failed_slides_in_result: mock AssetFetcher returning 2 of 3 slides."""

    def test_failed_slides_in_result(self, tmp_path: Path) -> None:
        """RunnerResult.slide_errors has an entry for the missing slide index."""
        slides = [_make_slide(0), _make_slide(1), _make_slide(2)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        # fetch_all returns only assets for slides 0 and 2; slide 1 missing
        assets = [
            _make_slide_assets(tmp_path, 0),
            _make_slide_assets(tmp_path, 2),
        ]

        fake_result = _make_pipeline_result(job.job_id, tmp_path)

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            result = runner.run(job)

        assert 1 in result.slide_errors, "slide index 1 should be in slide_errors"
        assert result.slides_attempted == 3
        assert result.slides_succeeded == 2


class TestPartialFailureContinues:
    """test_partial_failure_continues: under-threshold failures don't abort the job."""

    def test_partial_failure_continues(self, tmp_path: Path) -> None:
        """RunnerResult.pipeline_result.success is True when only a subset fails."""
        slides = [_make_slide(0), _make_slide(1), _make_slide(2)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        # Only 2 of 3 returned — 1/3 = 33% but AssetFetcher didn't raise, so runner sees partial
        assets = [
            _make_slide_assets(tmp_path, 0),
            _make_slide_assets(tmp_path, 2),
        ]
        fake_result = _make_pipeline_result(job.job_id, tmp_path, success=True)

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            result = runner.run(job)

        assert result.pipeline_result.success is True


class TestOnProgressEvents:
    """test_on_progress_events: events fired per slide and at composition level."""

    def test_on_progress_events(self, tmp_path: Path) -> None:
        """Events include per-slide fetching_assets/failed plus compositing/complete."""
        slides = [_make_slide(0), _make_slide(1)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        # Only slide 0 succeeds; slide 1 missing
        assets = [_make_slide_assets(tmp_path, 0)]
        fake_result = _make_pipeline_result(job.job_id, tmp_path, success=True)

        events: list[tuple] = []

        def capture_progress(slide_index: int, total: int, status: str) -> None:
            events.append((slide_index, total, status))

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            runner.run(job, on_progress=capture_progress)

        assert (0, 2, "fetching_assets") in events, f"Expected (0, 2, 'fetching_assets') in {events}"
        assert (1, 2, "failed") in events, f"Expected (1, 2, 'failed') in {events}"
        assert (-1, 2, "compositing") in events, f"Expected (-1, 2, 'compositing') in {events}"
        assert (-1, 2, "complete") in events, f"Expected (-1, 2, 'complete') in {events}"


class TestPipelineErrorEscalation:
    """test_pipeline_error_escalation: PipelineError causes early return without Compositor."""

    def test_pipeline_error_escalation(self, tmp_path: Path) -> None:
        """When AssetFetcher raises PipelineError, Compositor.compose is not called."""
        from pipeline.assets import PipelineError

        slides = [_make_slide(0), _make_slide(1), _make_slide(2)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(side_effect=PipelineError("3/3 slides failed (>30%)"))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            result = runner.run(job)

        assert result.pipeline_result.success is False
        mock_compositor.compose.assert_not_called()


class TestSlidesAttemptedIsJobTotal:
    """test_slides_attempted_is_job_total: runner overrides compositor's count."""

    def test_slides_attempted_is_job_total(self, tmp_path: Path) -> None:
        """RunnerResult.slides_attempted == len(job.slides), not compositor's view."""
        slides = [_make_slide(i) for i in range(3)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        # fetch_all returns all 3 assets successfully
        assets = [_make_slide_assets(tmp_path, i) for i in range(3)]

        # Compositor reports slides_attempted=1 (wrong; runner must correct it)
        fake_result = PipelineResult(
            job_id=job.job_id,
            output_dir=tmp_path,
            success=True,
            slides_attempted=1,
            slides_succeeded=1,
        )

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            result = runner.run(job)

        # Runner must override: 3 slides in job, not compositor's 1
        assert result.slides_attempted == 3


class TestTopicModeCallsProvider:
    """test_topic_mode_calls_provider: ScriptProvider.provide() used for topic-mode."""

    def test_topic_mode_calls_provider(self, tmp_path: Path) -> None:
        """When job.topic is set and job.slides is empty, ScriptProvider.provide() is called."""
        # Empty slides list + topic set → should call provide(topic)
        job = PipelineJob(niche="selfhelp", topic="test topic")
        assert len(job.slides) == 0

        generated_slides = [_make_slide(i) for i in range(3)]
        fake_result = _make_pipeline_result(job.job_id, tmp_path, success=True)

        with (
            patch("pipeline.runner.ScriptProvider") as mock_provider_cls,
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_provider = MagicMock()
            mock_provider.provide.return_value = generated_slides
            mock_provider_cls.return_value = mock_provider

            mock_fetcher = MagicMock()
            assets = [_make_slide_assets(tmp_path, i) for i in range(3)]
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            runner.run(job)

        mock_provider.provide.assert_called_once_with("test topic")


class TestScriptModeCallsProvideFromFile:
    """test_script_mode_calls_provide_from_file: ScriptProvider.provide_from_file() used."""

    def test_script_mode_calls_provide_from_file(self, tmp_path: Path) -> None:
        """When job.script is set, ScriptProvider.provide_from_file() is called."""
        job = PipelineJob(niche="selfhelp", script="path/to/file.txt")
        assert len(job.slides) == 0

        generated_slides = [_make_slide(i) for i in range(3)]
        fake_result = _make_pipeline_result(job.job_id, tmp_path, success=True)

        with (
            patch("pipeline.runner.ScriptProvider") as mock_provider_cls,
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_provider = MagicMock()
            mock_provider.provide_from_file.return_value = generated_slides
            mock_provider_cls.return_value = mock_provider

            mock_fetcher = MagicMock()
            assets = [_make_slide_assets(tmp_path, i) for i in range(3)]
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            runner.run(job)

        mock_provider.provide_from_file.assert_called_once_with("path/to/file.txt")


class TestNoProgressCallbackIsSafe:
    """test_no_progress_callback_is_safe: on_progress=None raises no AttributeError."""

    def test_no_progress_callback_is_safe(self, tmp_path: Path) -> None:
        """run() with on_progress=None must not raise any AttributeError."""
        slides = [_make_slide(0), _make_slide(1)]
        job = PipelineJob(niche="selfhelp", topic="test", slides=slides)

        assets = [_make_slide_assets(tmp_path, 0)]  # slide 1 missing
        fake_result = _make_pipeline_result(job.job_id, tmp_path, success=True)

        with (
            patch("pipeline.runner._build_asset_fetcher") as mock_build,
            patch("pipeline.runner.Compositor") as mock_compositor_cls,
            patch("pipeline.runner.make_output_dir", return_value=tmp_path),
        ):
            mock_fetcher = MagicMock()
            mock_fetcher.fetch_all = AsyncMock(return_value=(assets, None))
            mock_build.return_value = mock_fetcher

            mock_compositor = MagicMock()
            mock_compositor.compose.return_value = fake_result
            mock_compositor_cls.return_value = mock_compositor

            runner = PipelineRunner()
            # Must not raise AttributeError or any other exception
            result = runner.run(job, on_progress=None)

        assert isinstance(result, RunnerResult)
