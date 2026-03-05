"""Tests for temp file lifecycle and scan_stale_temp_dirs()."""
from __future__ import annotations

import logging
import tempfile
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# TemporaryDirectory lifecycle tests
# ---------------------------------------------------------------------------


def test_temp_dir_exists_inside_context():
    """TemporaryDirectory with pipeline_job_ prefix creates a real directory."""
    with tempfile.TemporaryDirectory(prefix="pipeline_job_") as tmpdir:
        tmp_path = Path(tmpdir)
        assert tmp_path.exists()
        assert tmp_path.is_dir()


def test_temp_dir_removed_after_context_exits():
    """TemporaryDirectory is automatically removed when context exits normally."""
    with tempfile.TemporaryDirectory(prefix="pipeline_job_") as tmpdir:
        tmp_path = Path(tmpdir)

    # After context exit, directory must be gone
    assert not tmp_path.exists()


def test_temp_dir_removed_on_exception():
    """TemporaryDirectory cleanup fires even when context exits via exception."""
    captured_path: Path | None = None

    with pytest.raises(ValueError, match="intentional"):
        with tempfile.TemporaryDirectory(prefix="pipeline_job_") as tmpdir:
            captured_path = Path(tmpdir)
            assert captured_path.exists()
            raise ValueError("intentional test exception")

    assert captured_path is not None
    assert not captured_path.exists(), (
        f"Expected temp dir to be removed on exception, but {captured_path} still exists"
    )


# ---------------------------------------------------------------------------
# scan_stale_temp_dirs() tests
# ---------------------------------------------------------------------------


def test_scan_stale_dirs_empty_when_none(monkeypatch, tmp_path):
    """scan_stale_temp_dirs returns empty list when no pipeline_job_* dirs exist."""
    # Redirect tempfile.gettempdir to a clean tmp_path with no pipeline_job_* dirs
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))
    import importlib

    import pipeline.ffmpeg as ffmpeg_mod

    # Force re-import of tempfile inside scan_stale_temp_dirs by reloading internal tempfile
    result = ffmpeg_mod.scan_stale_temp_dirs()
    assert result == []


def test_scan_stale_dirs_finds_stale_and_logs_warning(monkeypatch, tmp_path, caplog):
    """scan_stale_temp_dirs returns paths and logs a warning when pipeline_job_* dirs found."""
    # Create a fake stale directory
    stale_dir = tmp_path / "pipeline_job_test_stale_12345"
    stale_dir.mkdir()

    # Redirect gettempdir to tmp_path so scan sees our stale dir
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path))

    import pipeline.ffmpeg as ffmpeg_mod

    with caplog.at_level(logging.WARNING, logger="pipeline.ffmpeg"):
        result = ffmpeg_mod.scan_stale_temp_dirs()

    assert len(result) >= 1
    assert stale_dir in result

    # Must log a warning (not silently ignore)
    warning_msgs = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warning_msgs, "Expected at least one WARNING log from scan_stale_temp_dirs"
