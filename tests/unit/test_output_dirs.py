"""Tests for make_output_dir (pipeline/config.py) — output directory scaffolding."""
from __future__ import annotations

import datetime
from pathlib import Path

import pytest
from pipeline.config import make_output_dir


def test_make_output_dir_returns_path_that_exists(tmp_path):
    """make_output_dir returns a Path that exists on disk after the call."""
    result = make_output_dir(tmp_path, "selfhelp", "job-abc")
    assert isinstance(result, Path)
    assert result.exists()
    assert result.is_dir()


def test_make_output_dir_path_structure(tmp_path):
    """Returned path ends with YYYY-MM-DD/niche/job-id segments."""
    today = datetime.date.today().strftime("%Y-%m-%d")
    result = make_output_dir(tmp_path, "selfhelp", "job-abc")
    # path should be: tmp_path/YYYY-MM-DD/selfhelp/job-abc
    assert result == tmp_path / today / "selfhelp" / "job-abc"
    # Verify each segment explicitly
    parts = result.parts
    assert parts[-1] == "job-abc"
    assert parts[-2] == "selfhelp"
    assert parts[-3] == today


def test_make_output_dir_idempotent(tmp_path):
    """Calling make_output_dir twice with the same args does not raise."""
    make_output_dir(tmp_path, "selfhelp", "job-abc")
    # Should not raise — exist_ok=True
    make_output_dir(tmp_path, "selfhelp", "job-abc")


def test_make_output_dir_niches_are_independent(tmp_path):
    """Different niches produce independent leaf directories."""
    path1 = make_output_dir(tmp_path, "selfhelp", "job-xyz")
    path2 = make_output_dir(tmp_path, "tien_hiep", "job-xyz")
    assert path1 != path2
    assert path1.exists()
    assert path2.exists()


def test_make_output_dir_is_writable(tmp_path):
    """The created directory is writable — files can be created inside it."""
    result = make_output_dir(tmp_path, "selfhelp", "job-abc")
    test_file = result / "test_output.txt"
    test_file.write_text("hello from test")
    assert test_file.exists()
    assert test_file.read_text() == "hello from test"
