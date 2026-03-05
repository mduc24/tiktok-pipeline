"""Unit tests for watcher.py — all 10 behaviors for AUTO-01."""
import threading
from collections import deque
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from watcher import (
    TxtFileHandler,
    poll_pending,
    _startup_scan,
    _init_dirs,
    _process_file,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_handler(tmp_path, niche="tien_hiep"):
    pending = {}
    lock = threading.Lock()
    return TxtFileHandler(niche=niche, pending=pending, lock=lock), pending, lock


def _make_event(src_path, is_directory=False):
    ev = MagicMock()
    ev.src_path = str(src_path)
    ev.is_directory = is_directory
    return ev


# ---------------------------------------------------------------------------
# Test 1: on_created adds .txt to pending
# ---------------------------------------------------------------------------

def test_on_created_adds_txt_to_pending(tmp_path):
    txt_file = tmp_path / "script.txt"
    txt_file.write_text("content")

    handler, pending, _ = _make_handler(tmp_path)
    ev = _make_event(txt_file)
    handler.on_created(ev)

    assert str(txt_file) in pending
    last_size, stable_count, niche = pending[str(txt_file)]
    assert stable_count == 0
    assert niche == "tien_hiep"
    assert last_size == txt_file.stat().st_size


# ---------------------------------------------------------------------------
# Test 2: on_created ignores non-.txt files
# ---------------------------------------------------------------------------

def test_on_created_ignores_non_txt(tmp_path):
    mp4_file = tmp_path / "video.mp4"
    mp4_file.write_bytes(b"\x00" * 100)

    handler, pending, _ = _make_handler(tmp_path)
    ev = _make_event(mp4_file)
    handler.on_created(ev)

    assert len(pending) == 0


# ---------------------------------------------------------------------------
# Test 3: poll_pending promotes after 2 consecutive same-size polls
# ---------------------------------------------------------------------------

def test_stability_promotes_after_two_polls(tmp_path):
    txt_file = tmp_path / "stable.txt"
    txt_file.write_text("hello world")

    pending = {str(txt_file): (txt_file.stat().st_size, 0, "tien_hiep")}
    lock = threading.Lock()
    ready_queue = deque()

    # First poll — stable_count goes from 0 to 1
    poll_pending(pending, lock, ready_queue)
    assert len(ready_queue) == 0  # Not promoted yet
    assert str(txt_file) in pending

    # Second poll — stable_count goes from 1 to 2 → promoted
    poll_pending(pending, lock, ready_queue)
    assert len(ready_queue) == 1
    assert str(txt_file) not in pending
    str_path, niche = ready_queue[0]
    assert str_path == str(txt_file)
    assert niche == "tien_hiep"


# ---------------------------------------------------------------------------
# Test 4: poll_pending keeps unstable file in pending
# ---------------------------------------------------------------------------

def test_unstable_file_stays_pending(tmp_path):
    txt_file = tmp_path / "growing.txt"
    txt_file.write_text("a")

    pending = {str(txt_file): (0, 0, "ngon_tinh")}  # last_size=0, file has "a" → unstable
    lock = threading.Lock()
    ready_queue = deque()

    poll_pending(pending, lock, ready_queue)

    assert len(ready_queue) == 0
    assert str(txt_file) in pending
    _last_size, stable_count, _niche = pending[str(txt_file)]
    assert stable_count == 0  # Reset to 0 on size change


# ---------------------------------------------------------------------------
# Test 5: success moves file to done/ with sidecar
# ---------------------------------------------------------------------------

def test_success_moves_to_done_with_sidecar(tmp_path):
    niche_dir = tmp_path / "tien_hiep"
    niche_dir.mkdir()
    txt_file = niche_dir / "script.txt"
    txt_file.write_text("content")

    mock_result = MagicMock()
    mock_result.pipeline_result.success = True
    mock_result.pipeline_result.job_id = "test-job-id"
    mock_result.pipeline_result.output_dir = tmp_path / "outputs" / "job"
    mock_result.pipeline_result.video_path = None
    mock_result.elapsed_seconds = 90.0
    mock_result.slides_attempted = 5
    mock_result.slides_succeeded = 5
    mock_result.slide_errors = {}

    with patch("watcher.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = mock_result
        _process_file(txt_file, "tien_hiep", tmp_path)

    done_txt = niche_dir / "done" / "script.txt"
    done_log = niche_dir / "done" / "script.log"
    assert done_txt.exists(), "script.txt should be in done/"
    assert done_log.exists(), "script.log sidecar should be in done/"
    assert not txt_file.exists(), "original file should no longer be in niche dir"


# ---------------------------------------------------------------------------
# Test 6: failure moves file to failed/ with sidecar
# ---------------------------------------------------------------------------

def test_failure_moves_to_failed_with_sidecar(tmp_path):
    niche_dir = tmp_path / "ngon_tinh"
    niche_dir.mkdir()
    txt_file = niche_dir / "script.txt"
    txt_file.write_text("content")

    mock_result = MagicMock()
    mock_result.pipeline_result.success = False
    mock_result.pipeline_result.job_id = "test-job-id"
    mock_result.pipeline_result.output_dir = tmp_path / "outputs" / "job"
    mock_result.pipeline_result.video_path = None
    mock_result.elapsed_seconds = 30.0
    mock_result.slides_attempted = 5
    mock_result.slides_succeeded = 2
    mock_result.slide_errors = {0: "render failed", 2: "tts error"}

    with patch("watcher.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.return_value = mock_result
        _process_file(txt_file, "ngon_tinh", tmp_path)

    failed_txt = niche_dir / "failed" / "script.txt"
    failed_log = niche_dir / "failed" / "script.log"
    assert failed_txt.exists(), "script.txt should be in failed/"
    assert failed_log.exists(), "script.log sidecar should be in failed/"
    assert not txt_file.exists(), "original file should no longer be in niche dir"


# ---------------------------------------------------------------------------
# Test 7: exception in PipelineRunner moves to failed/, does not re-raise
# ---------------------------------------------------------------------------

def test_exception_isolated_to_failed(tmp_path):
    niche_dir = tmp_path / "selfhelp"
    niche_dir.mkdir()
    txt_file = niche_dir / "script.txt"
    txt_file.write_text("content")

    with patch("watcher.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.side_effect = RuntimeError("boom")
        # Should NOT raise
        _process_file(txt_file, "selfhelp", tmp_path)

    failed_dir = niche_dir / "failed"
    assert (failed_dir / "script.txt").exists(), "file should move to failed/"
    assert (failed_dir / "script.log").exists(), "error sidecar should be written"
    assert not txt_file.exists(), "original file should be gone"


# ---------------------------------------------------------------------------
# Test 8: _startup_scan finds existing .txt files
# ---------------------------------------------------------------------------

def test_startup_scan_finds_existing_files(tmp_path):
    # Patch AppConfig.niches to only use 'tien_hiep' pointing at tmp_path
    niche_dir = tmp_path / "tien_hiep"
    niche_dir.mkdir()
    file_a = niche_dir / "a.txt"
    file_b = niche_dir / "b.txt"
    file_a.write_text("script a")
    file_b.write_text("script b")

    pending = {}
    lock = threading.Lock()

    with patch("watcher.AppConfig") as MockConfig:
        MockConfig.niches = {"tien_hiep": MagicMock()}
        _startup_scan(tmp_path, pending, lock)

    assert str(file_a) in pending
    assert str(file_b) in pending
    assert len(pending) == 2


# ---------------------------------------------------------------------------
# Test 9: _init_dirs creates done/ and failed/ subdirs
# ---------------------------------------------------------------------------

def test_init_dirs_creates_subdirs(tmp_path):
    with patch("watcher.AppConfig") as MockConfig:
        MockConfig.niches = {"tien_hiep": MagicMock(), "selfhelp": MagicMock()}
        _init_dirs(tmp_path)

    for niche in ("tien_hiep", "selfhelp"):
        assert (tmp_path / niche).is_dir()
        assert (tmp_path / niche / "done").is_dir()
        assert (tmp_path / niche / "failed").is_dir()


def test_init_dirs_existing_dirs_unchanged(tmp_path):
    """Existing done/ dir with a file should be left intact (exist_ok=True)."""
    niche_dir = tmp_path / "tien_hiep"
    done_dir = niche_dir / "done"
    done_dir.mkdir(parents=True)
    marker = done_dir / "keep_me.txt"
    marker.write_text("do not delete")

    with patch("watcher.AppConfig") as MockConfig:
        MockConfig.niches = {"tien_hiep": MagicMock()}
        _init_dirs(tmp_path)

    assert marker.exists(), "existing file in done/ should be preserved"


# ---------------------------------------------------------------------------
# Test 10: _process_file passes script=str(txt_path) — path, not content
# ---------------------------------------------------------------------------

def test_job_constructed_with_path_not_content(tmp_path):
    niche_dir = tmp_path / "tien_hiep"
    niche_dir.mkdir()
    txt_file = niche_dir / "script.txt"
    txt_file.write_text("some script content that should NOT be passed as script field")

    captured_jobs = []

    mock_result = MagicMock()
    mock_result.pipeline_result.success = True
    mock_result.pipeline_result.job_id = "test-id"
    mock_result.pipeline_result.output_dir = tmp_path / "out"
    mock_result.pipeline_result.video_path = None
    mock_result.elapsed_seconds = 10.0
    mock_result.slides_attempted = 1
    mock_result.slides_succeeded = 1
    mock_result.slide_errors = {}

    def capture_run(job, on_progress=None):
        captured_jobs.append(job)
        return mock_result

    with patch("watcher.PipelineRunner") as MockRunner:
        MockRunner.return_value.run.side_effect = capture_run
        _process_file(txt_file, "tien_hiep", tmp_path)

    assert len(captured_jobs) == 1
    job = captured_jobs[0]
    assert job.script == str(txt_file), (
        f"job.script should be the file PATH '{txt_file}', not file content. Got: {job.script!r}"
    )
