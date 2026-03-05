"""
Test scaffold for app.py (Gradio UI).

All tests in RED state — app.py does not exist yet. Tests are structured to
import from app.py once it is implemented in Phase 6 Plan 02.

Requirements covered: UI-01, UI-02, SCRP-02, SCRP-03, UI-04, UI-05, UI-06, UI-07.
"""
from __future__ import annotations

import asyncio
import tempfile
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Helper: build a stub RunnerResult for tests that need a successful run.
# ---------------------------------------------------------------------------


def _make_runner_result(
    success: bool = True,
    slide_paths: list[Path] | None = None,
    video_path: Path | None = None,
    slides_attempted: int = 1,
    slides_succeeded: int = 1,
    slide_errors: dict | None = None,
    elapsed_seconds: float = 1.0,
):
    from pipeline.models import PipelineResult

    pipeline_result = MagicMock()
    pipeline_result.success = success
    pipeline_result.slide_paths = slide_paths or [Path("/tmp/s1.png")]
    pipeline_result.video_path = video_path or Path("/tmp/out.mp4")
    pipeline_result.error_message = None

    runner_result = MagicMock()
    runner_result.pipeline_result = pipeline_result
    runner_result.slide_errors = slide_errors or {}
    runner_result.elapsed_seconds = elapsed_seconds
    runner_result.slides_attempted = slides_attempted
    runner_result.slides_succeeded = slides_succeeded
    return runner_result


# ---------------------------------------------------------------------------
# UI-01: Niche choices populated from AppConfig
# ---------------------------------------------------------------------------


def test_niche_choices():
    """NICHE_CHOICES in app must equal the list of niche keys from AppConfig, non-empty."""
    from app import NICHE_CHOICES  # noqa: F401 — will ImportError in RED state

    assert len(NICHE_CHOICES) > 0, "NICHE_CHOICES must be non-empty"
    assert "selfhelp" in NICHE_CHOICES, "selfhelp niche must be present"


# ---------------------------------------------------------------------------
# SCRP-02 / SCRP-03: resolve_script helper
# ---------------------------------------------------------------------------


def test_script_from_textarea():
    """resolve_script('Manual', 'hello', None) must return 'hello'."""
    from app import resolve_script

    result = resolve_script("Manual", "hello", None)
    assert result == "hello"


def test_script_from_file(tmp_path: Path):
    """resolve_script('Manual', '', file_path) must read the file and return its content."""
    from app import resolve_script

    script_file = tmp_path / "script.txt"
    script_file.write_text("content from file")

    result = resolve_script("Manual", "", str(script_file))
    assert result == "content from file"


def test_textarea_priority_over_file(tmp_path: Path):
    """resolve_script('Manual', 'typed', file_path) must return 'typed' (textarea wins)."""
    from app import resolve_script

    script_file = tmp_path / "script.txt"
    script_file.write_text("content from file")

    result = resolve_script("Manual", "typed", str(script_file))
    assert result == "typed"


# ---------------------------------------------------------------------------
# UI-04: generate() resets output on each invocation
# ---------------------------------------------------------------------------


def test_generate_yields_reset_first():
    """
    First yield from generate() must reset the output column visibility to False
    and the status text to "".

    We patch PipelineRunner.run to block until after we've collected the first
    yield, so we can inspect the reset state without waiting for completion.
    """
    import gradio as gr
    from app import generate

    started = threading.Event()
    release = threading.Event()

    def blocking_run(job, on_progress=None):
        started.set()
        release.wait(timeout=5)
        return _make_runner_result()

    async def _collect_first():
        with patch("pipeline.runner.PipelineRunner.run", side_effect=blocking_run):
            gen = generate(
                niche="selfhelp",
                mode="Auto",
                topic="test topic",
                script_text="",
                script_file=None,
            )
            # Get the first yielded value (reset tuple)
            first = await gen.__anext__()
            # Allow run() to complete so no daemon threads hang
            release.set()
            # Drain remaining yields
            async for _ in gen:
                pass
        return first

    first_yield = asyncio.run(_collect_first())

    # The first yield should contain a gr.update that hides the output column
    # and resets the status text. We check by scanning the yielded tuple/dict.
    found_invisible = any(
        (isinstance(v, dict) and v.get("visible") is False)
        for v in (first_yield if isinstance(first_yield, (list, tuple)) else [first_yield])
    )
    assert found_invisible, (
        f"Expected gr.update(visible=False) in first yield, got: {first_yield!r}"
    )


# ---------------------------------------------------------------------------
# UI-05 / UI-06: gallery and MP4 path after successful run
# ---------------------------------------------------------------------------


def test_gallery_populated():
    """
    After a successful RunnerResult, the final yield from generate() must
    contain a list of slide path strings (one per slide).
    """
    from app import generate

    stub = _make_runner_result(
        success=True,
        slide_paths=[Path("/tmp/s1.png"), Path("/tmp/s2.png")],
        video_path=Path("/tmp/out.mp4"),
        slides_attempted=2,
        slides_succeeded=2,
    )

    async def _exhaust():
        yields = []
        with patch("pipeline.runner.PipelineRunner.run", return_value=stub):
            async for value in generate(
                niche="selfhelp",
                mode="Manual",
                topic="",
                script_text="slide 1\n\nslide 2",
                script_file=None,
            ):
                yields.append(value)
        return yields

    all_yields = asyncio.run(_exhaust())
    final = all_yields[-1]

    # The final yield must include slide paths as strings somewhere in the output
    flat = []
    if isinstance(final, (list, tuple)):
        flat = list(final)
    else:
        flat = [final]

    slide_paths_found = any(
        isinstance(v, list) and any("/tmp/s" in str(p) for p in v)
        for v in flat
    )
    assert slide_paths_found, (
        f"Expected slide paths in final yield, got: {final!r}"
    )


def test_mp4_download():
    """
    After a successful RunnerResult, generate()'s final yield must include the
    video_path string so the Download MP4 button is populated.
    """
    from app import generate

    video = Path("/tmp/out.mp4")
    stub = _make_runner_result(
        success=True,
        slide_paths=[Path("/tmp/s1.png")],
        video_path=video,
        slides_attempted=1,
        slides_succeeded=1,
    )

    async def _exhaust():
        yields = []
        with patch("pipeline.runner.PipelineRunner.run", return_value=stub):
            async for value in generate(
                niche="selfhelp",
                mode="Manual",
                topic="",
                script_text="slide 1 content here",
                script_file=None,
            ):
                yields.append(value)
        return yields

    all_yields = asyncio.run(_exhaust())
    final = all_yields[-1]

    flat = list(final) if isinstance(final, (list, tuple)) else [final]
    mp4_found = any(str(video) in str(v) for v in flat)
    assert mp4_found, f"Expected video path {video} in final yield, got: {final!r}"


# ---------------------------------------------------------------------------
# UI-07: build_zip utility
# ---------------------------------------------------------------------------


def test_zip_created(tmp_path: Path):
    """build_zip([path1, path2]) must return a Path that exists and ends with '.zip'."""
    from app import build_zip

    # Create two real temp files to zip
    f1 = tmp_path / "slide_001.png"
    f2 = tmp_path / "slide_002.png"
    f1.write_bytes(b"fake png 1")
    f2.write_bytes(b"fake png 2")

    result = build_zip([f1, f2])

    assert isinstance(result, Path), f"build_zip must return Path, got {type(result)}"
    assert result.exists(), f"Zip file must exist at {result}"
    assert result.suffix == ".zip", f"Expected .zip suffix, got {result.suffix}"


# ---------------------------------------------------------------------------
# Concurrency: resolve_script is stateless
# ---------------------------------------------------------------------------


def test_concurrent_isolation():
    """
    Two sequential calls to resolve_script with different args produce
    independent results — no shared mutable state.
    """
    from app import resolve_script

    r1 = resolve_script("Manual", "script one", None)
    r2 = resolve_script("Manual", "script two", None)

    assert r1 == "script one", f"First call returned {r1!r}"
    assert r2 == "script two", f"Second call returned {r2!r}"
    assert r1 != r2, "Results must be independent"
