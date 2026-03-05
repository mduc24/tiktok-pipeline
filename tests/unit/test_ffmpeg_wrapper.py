"""Tests for pipeline.ffmpeg — FFmpeg wrapper and binary resolution."""
from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# FFmpegError class tests
# ---------------------------------------------------------------------------


def test_ffmpeg_error_is_runtime_error():
    from pipeline.ffmpeg import FFmpegError

    err = FFmpegError("boom")
    assert isinstance(err, RuntimeError)


# ---------------------------------------------------------------------------
# FFMPEG_BIN resolution tests
# ---------------------------------------------------------------------------


def test_resolve_ffmpeg_env_override(monkeypatch):
    """FFMPEG_BIN env var takes precedence over PATH discovery."""
    monkeypatch.setenv("FFMPEG_BIN", "/fake/ffmpeg/path")
    # _resolve_ffmpeg must be called directly since FFMPEG_BIN is already set at module level
    from pipeline import ffmpeg as ffmpeg_mod

    result = ffmpeg_mod._resolve_ffmpeg()
    assert result == "/fake/ffmpeg/path"


def test_resolve_ffmpeg_uses_path_when_no_env(monkeypatch):
    """When FFMPEG_BIN is unset, shutil.which is used and returns a non-empty string."""
    monkeypatch.delenv("FFMPEG_BIN", raising=False)
    import shutil

    from pipeline import ffmpeg as ffmpeg_mod

    # Only run this test if ffmpeg is actually on PATH
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not on PATH — cannot test PATH resolution")

    result = ffmpeg_mod._resolve_ffmpeg()
    assert result and len(result) > 0


# ---------------------------------------------------------------------------
# run_ffmpeg tests
# ---------------------------------------------------------------------------


def test_run_ffmpeg_non_zero_exit_raises(tmp_path):
    """run_ffmpeg raises FFmpegError when FFmpeg exits with non-zero code."""
    from pipeline.ffmpeg import FFmpegError, run_ffmpeg

    output_file = tmp_path / "out.mp4"
    fake_result = MagicMock()
    fake_result.returncode = 1
    fake_result.stderr = "Error: input file not found\nFatal error"

    with patch("pipeline.ffmpeg.subprocess.run", return_value=fake_result):
        with pytest.raises(FFmpegError) as exc_info:
            run_ffmpeg(["-i", "input.mp4", str(output_file)], output_file)

    assert "1" in str(exc_info.value)          # exit code in message
    assert "Fatal error" in str(exc_info.value)  # stderr tail in message


def test_run_ffmpeg_missing_output_raises(tmp_path):
    """run_ffmpeg raises FFmpegError when output file does not exist after rc=0."""
    from pipeline.ffmpeg import FFmpegError, run_ffmpeg

    output_file = tmp_path / "nonexistent.mp4"  # deliberately not created
    fake_result = MagicMock()
    fake_result.returncode = 0
    fake_result.stderr = ""

    with patch("pipeline.ffmpeg.subprocess.run", return_value=fake_result):
        with pytest.raises(FFmpegError) as exc_info:
            run_ffmpeg(["-i", "input.mp4", str(output_file)], output_file)

    assert str(output_file) in str(exc_info.value)


def test_run_ffmpeg_zero_byte_output_raises(tmp_path):
    """run_ffmpeg raises FFmpegError when output file is zero bytes after rc=0."""
    from pipeline.ffmpeg import FFmpegError, run_ffmpeg

    output_file = tmp_path / "empty.mp4"
    output_file.write_bytes(b"")  # exists but zero bytes

    fake_result = MagicMock()
    fake_result.returncode = 0
    fake_result.stderr = ""

    with patch("pipeline.ffmpeg.subprocess.run", return_value=fake_result):
        with pytest.raises(FFmpegError) as exc_info:
            run_ffmpeg(["-i", "input.mp4", str(output_file)], output_file)

    assert "zero bytes" in str(exc_info.value)


def test_run_ffmpeg_success_returns_path(tmp_path):
    """run_ffmpeg returns the output Path on success."""
    from pipeline.ffmpeg import run_ffmpeg

    output_file = tmp_path / "out.mp4"
    output_file.write_bytes(b"fake video data")  # non-empty

    fake_result = MagicMock()
    fake_result.returncode = 0
    fake_result.stderr = ""

    with patch("pipeline.ffmpeg.subprocess.run", return_value=fake_result):
        result = run_ffmpeg(["-i", "input.mp4", str(output_file)], output_file)

    assert result == output_file
