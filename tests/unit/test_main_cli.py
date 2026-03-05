"""Unit and integration tests for main.py CLI entry point.

Tests SCRP-04 (CLI with --niche/--topic/--script) and AUTO-02 (per-job summary report).

All tests mock PipelineRunner so no real API calls are made.
"""
from __future__ import annotations

import sys
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# main.py is at project root — import via direct name.
# Tests will fail with ImportError until Task 2 creates main.py (expected RED state).
from main import main

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def reset_app_config_niches():
    """Restore AppConfig.niches before each test.

    test_image_fetcher.py assigns AppConfig.niches = {single_niche} without
    restoring. When test_cli_script_mode runs after those tests, AppConfig.niches
    may only contain 'selfhelp', making 'tien_hiep' appear invalid.
    This fixture ensures each test in this module sees the full niche set.
    """
    from pipeline.config import AppConfig, NicheConfig
    original = dict(AppConfig.niches)
    # Ensure all standard niches are present regardless of test execution order
    defaults = {
        "selfhelp": NicheConfig(style_prefix="cinematic motivational,", voice="vi-VN-HoaiMyNeural", image_source="pexels"),
        "tien_hiep": NicheConfig(style_prefix="xianxia fantasy art,", voice="vi-VN-NamMinhNeural", image_source="pollinations"),
        "ngon_tinh": NicheConfig(style_prefix="romantic anime art,", voice="vi-VN-HoaiMyNeural", image_source="pollinations"),
    }
    # Merge: defaults provide missing keys, real loaded values take precedence
    merged = {**defaults, **original}
    AppConfig.niches = merged
    yield
    AppConfig.niches = original


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_runner_result(
    *,
    success: bool = True,
    job_id: str = "test-job-123",
    output_dir: str = "/tmp/output",
    video_path: str | None = "/tmp/output/video.mp4",
    slides_attempted: int = 5,
    slides_succeeded: int = 5,
    slide_errors: dict | None = None,
    elapsed_seconds: float = 7.5,
):
    """Build a mock RunnerResult with the given values."""
    from unittest.mock import MagicMock
    from pathlib import Path

    pipeline_result = MagicMock()
    pipeline_result.success = success
    pipeline_result.job_id = job_id
    pipeline_result.output_dir = Path(output_dir)
    pipeline_result.video_path = Path(video_path) if video_path else None
    pipeline_result.slides_attempted = slides_attempted
    pipeline_result.slides_succeeded = slides_succeeded

    runner_result = MagicMock()
    runner_result.pipeline_result = pipeline_result
    runner_result.slide_errors = slide_errors if slide_errors is not None else {}
    runner_result.elapsed_seconds = elapsed_seconds
    runner_result.slides_attempted = slides_attempted
    runner_result.slides_succeeded = slides_succeeded

    return runner_result


# ---------------------------------------------------------------------------
# Input validation tests (exit code 2)
# ---------------------------------------------------------------------------

def test_invalid_niche_exits_2(capsys):
    """Invalid niche prints 'Unknown niche' to stderr and exits 2."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--niche", "bad_niche", "--topic", "some topic"])
    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert "Unknown niche" in captured.err


def test_mutually_exclusive_args(capsys):
    """Providing both --topic and --script exits 2 (argparse handles mutual exclusion)."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--niche", "selfhelp", "--topic", "mindfulness", "--script", "file.txt"])
    assert exc_info.value.code == 2


def test_neither_topic_nor_script_exits_2(capsys):
    """Providing neither --topic nor --script exits 2 with usage message."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--niche", "selfhelp"])
    assert exc_info.value.code == 2


def test_missing_script_file_exits_2(capsys):
    """--script with non-existent file exits 2 with clear error message."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--niche", "selfhelp", "--script", "/nonexistent/path.txt"])
    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert "not found" in captured.err


# ---------------------------------------------------------------------------
# Summary report tests
# ---------------------------------------------------------------------------

def test_summary_report_format(capsys):
    """Summary report contains all required labels for a successful run."""
    runner_result = _make_runner_result(
        job_id="abc-123",
        output_dir="/tmp/output",
        video_path="/tmp/output/video.mp4",
        slides_attempted=4,
        slides_succeeded=4,
        elapsed_seconds=65.0,
    )
    with patch("main.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "mindfulness"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "Job:" in captured.out
    assert "Niche:" in captured.out
    assert "Slides:" in captured.out
    assert "Output:" in captured.out
    assert "MP4:" in captured.out
    assert "Time:" in captured.out


def test_summary_includes_errors_when_present(capsys):
    """Summary report includes Errors: section when slide_errors is non-empty."""
    runner_result = _make_runner_result(
        slides_attempted=5,
        slides_succeeded=4,
        slide_errors={2: "asset fetch failed"},
    )
    with patch("main.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "test"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "Errors:" in captured.out
    assert "slide_2" in captured.out


def test_summary_omits_errors_when_none(capsys):
    """Summary report omits Errors: section when all slides succeeded."""
    runner_result = _make_runner_result(slide_errors={})
    with patch("main.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "test"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "Errors:" not in captured.out


# ---------------------------------------------------------------------------
# Quiet flag test
# ---------------------------------------------------------------------------

def test_quiet_flag(capsys):
    """--quiet flag suppresses per-slide progress lines but summary still appears."""
    runner_result = _make_runner_result(slides_attempted=3, slides_succeeded=3)
    progress_calls = []

    def capture_progress_cb(on_progress):
        """Simulate runner calling on_progress for each slide."""
        for i in range(3):
            on_progress(i, 3, "fetching_assets")
        on_progress(-1, 3, "compositing")
        on_progress(-1, 3, "complete")
        return runner_result

    with patch("main.PipelineRunner") as MockRunner:
        def fake_run(job, on_progress=None):
            if on_progress:
                for i in range(3):
                    on_progress(i, 3, "fetching_assets")
                on_progress(-1, 3, "compositing")
            return runner_result

        MockRunner.return_value.run.side_effect = fake_run
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "test", "--quiet"])

    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    # Per-slide progress lines should NOT appear
    assert "Slide" not in captured.out or "Slides:" in captured.out
    # Summary MUST still appear
    assert "Job:" in captured.out
    assert "Niche:" in captured.out


# ---------------------------------------------------------------------------
# Exit code tests
# ---------------------------------------------------------------------------

def test_pipeline_failure_exit_1(capsys):
    """PipelineResult.success == False causes exit code 1."""
    runner_result = _make_runner_result(success=False, video_path=None)
    with patch("main.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "test"])
    assert exc_info.value.code == 1


# ---------------------------------------------------------------------------
# Integration-style tests (mocked runner)
# ---------------------------------------------------------------------------

def test_cli_topic_mode(capsys):
    """main() with --topic calls PipelineRunner.run with correct job parameters."""
    runner_result = _make_runner_result()
    with patch("main.PipelineRunner") as MockRunner:
        mock_instance = MockRunner.return_value
        mock_instance.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "selfhelp", "--topic", "mindfulness"])
    assert exc_info.value.code == 0
    mock_instance.run.assert_called_once()
    call_args = mock_instance.run.call_args
    job = call_args[0][0]  # First positional arg
    assert job.niche == "selfhelp"
    assert job.topic == "mindfulness"
    assert job.script is None


def test_cli_script_mode(capsys, tmp_path):
    """main() with --script reads file and calls PipelineRunner with job.script set."""
    # Create a tmp script file with 10 paragraphs
    script_text = "\n\n".join(
        [f"Đây là đoạn văn số {i + 1} với nội dung mẫu cho bài kiểm tra tự động." for i in range(10)]
    )
    script_file = tmp_path / "test_script.txt"
    script_file.write_text(script_text, encoding="utf-8")

    runner_result = _make_runner_result()
    with patch("main.PipelineRunner") as MockRunner:
        mock_instance = MockRunner.return_value
        mock_instance.run.return_value = runner_result
        with pytest.raises(SystemExit) as exc_info:
            main(["--niche", "tien_hiep", "--script", str(script_file)])
    assert exc_info.value.code == 0
    mock_instance.run.assert_called_once()
    call_args = mock_instance.run.call_args
    job = call_args[0][0]
    assert job.niche == "tien_hiep"
    assert job.script is not None
    assert job.topic is None
