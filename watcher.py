#!/usr/bin/env python3
"""Watched-folder daemon for unattended CTV batch processing.

Usage:
    python watcher.py [--input-root INPUT_DIR]

Drops .txt script files into input/<niche>/; they are auto-processed
through PipelineRunner and moved to done/ or failed/.
"""
import argparse
import logging
import shutil
import signal
import threading
import time
from collections import deque
from pathlib import Path

from watchdog.events import FileCreatedEvent, FileSystemEventHandler
from watchdog.observers import Observer

from pipeline.config import AppConfig
from pipeline.models import PipelineJob
from pipeline.runner import PipelineRunner, RunnerResult

logger = logging.getLogger(__name__)


class TxtFileHandler(FileSystemEventHandler):
    """Adds .txt files to the pending dict on creation."""

    def __init__(self, niche: str, pending: dict, lock: threading.Lock) -> None:
        super().__init__()
        self.niche = niche
        self.pending = pending
        self.lock = lock

    def on_created(self, event) -> None:
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() != ".txt":
            return
        try:
            size = path.stat().st_size
        except OSError:
            return
        with self.lock:
            self.pending[str(path)] = (size, 0, self.niche)


def poll_pending(pending: dict, lock: threading.Lock, ready_queue: deque) -> None:
    """Check stability for all pending files; promote stable ones to ready_queue."""
    with lock:
        to_remove = []
        for str_path, (last_size, stable_count, niche) in list(pending.items()):
            path = Path(str_path)
            if not path.exists():
                logger.warning("Pending file disappeared: %s", str_path)
                to_remove.append(str_path)
                continue
            current_size = path.stat().st_size
            if current_size == last_size:
                stable_count += 1
            else:
                stable_count = 0
            if stable_count >= 2:
                ready_queue.append((str_path, niche))
                to_remove.append(str_path)
            else:
                pending[str_path] = (current_size, stable_count, niche)
        for key in to_remove:
            del pending[key]


def _startup_scan(input_root: Path, pending: dict, lock: threading.Lock) -> None:
    """Add pre-existing .txt files in each niche dir to the pending dict."""
    for niche in AppConfig.niches:
        niche_dir = input_root / niche
        for txt_path in sorted(niche_dir.glob("*.txt")):
            with lock:
                pending[str(txt_path)] = (txt_path.stat().st_size, 0, niche)
    logger.info("Startup scan complete — %d file(s) queued", len(pending))


def _init_dirs(input_root: Path) -> None:
    """Create input/<niche>/, done/, and failed/ if missing."""
    for niche in AppConfig.niches:
        (input_root / niche).mkdir(parents=True, exist_ok=True)
        (input_root / niche / "done").mkdir(parents=True, exist_ok=True)
        (input_root / niche / "failed").mkdir(parents=True, exist_ok=True)


def _write_sidecar(log_path: Path, result: RunnerResult, niche: str) -> None:
    """Write a sidecar log file mirroring the _print_summary format from main.py."""
    pr = result.pipeline_result
    total_secs = int(result.elapsed_seconds)
    time_str = f"{total_secs // 60}:{total_secs % 60:02d}"
    attempted = result.slides_attempted
    succeeded = result.slides_succeeded
    skipped = attempted - succeeded
    video_str = str(pr.video_path) if pr.video_path else "none"

    lines = [
        f"Job:     {pr.job_id}",
        f"Niche:   {niche}",
        f"Slides:  {attempted} total, {succeeded} ok, {skipped} skipped",
    ]
    for idx, reason in sorted(result.slide_errors.items()):
        lines.append(f"Errors:  slide_{idx}: {reason}")
    lines += [
        f"Output:  {pr.output_dir}",
        f"MP4:     {video_str}",
        f"Time:    {time_str}",
    ]
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _move_and_log(txt_path: Path, niche: str, result: RunnerResult, dest: str) -> None:
    """Move txt_path to dest subdir and write sidecar log."""
    dest_dir = txt_path.parent / dest
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(txt_path), str(dest_dir / txt_path.name))
    _write_sidecar(dest_dir / (txt_path.stem + ".log"), result, niche)
    logger.info("Moved %s to %s/", txt_path.name, dest)


def _move_and_log_error(txt_path: Path, niche: str, error_msg: str) -> None:
    """Move txt_path to failed/ and write minimal error sidecar."""
    dest_dir = txt_path.parent / "failed"
    dest_dir.mkdir(parents=True, exist_ok=True)
    shutil.move(str(txt_path), str(dest_dir / txt_path.name))
    (dest_dir / (txt_path.stem + ".log")).write_text(
        f"Error: {error_msg}\n", encoding="utf-8"
    )
    logger.error("Moved %s to failed/ — unhandled error: %s", txt_path.name, error_msg)


def _process_file(txt_path: Path, niche: str, input_root: Path) -> None:
    """Process a single .txt file through PipelineRunner."""
    logger.info("Processing %s [niche=%s]", txt_path.name, niche)
    try:
        job = PipelineJob(niche=niche, script=str(txt_path))
        result = PipelineRunner().run(job, on_progress=None)
    except Exception as exc:
        logger.exception("Unhandled error for %s", txt_path.name)
        _move_and_log_error(txt_path, niche, str(exc))
        return
    if result.pipeline_result.success:
        _move_and_log(txt_path, niche, result, "done")
    else:
        _move_and_log(txt_path, niche, result, "failed")


def main() -> None:
    """Foreground daemon entry point."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )
    parser = argparse.ArgumentParser(description="Watched-folder daemon")
    parser.add_argument(
        "--input-root",
        default="input",
        help="Root input directory (default: input/)",
    )
    args = parser.parse_args()
    input_root = Path(args.input_root).resolve()

    _init_dirs(input_root)

    pending: dict[str, tuple[int, int, str]] = {}
    lock = threading.Lock()
    ready_queue: deque[tuple[str, str]] = deque()

    stop_event = threading.Event()

    def _handle_sigint(signum, frame) -> None:
        logger.info("SIGINT received — finishing current job then exiting")
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_sigint)

    observer = Observer()
    for niche in AppConfig.niches:
        niche_dir = input_root / niche
        handler = TxtFileHandler(niche=niche, pending=pending, lock=lock)
        observer.schedule(
            handler, str(niche_dir), recursive=False, event_filter=[FileCreatedEvent]
        )

    _startup_scan(input_root, pending, lock)
    logger.info("Watching %s — niches: %s", input_root, list(AppConfig.niches.keys()))

    observer.start()
    try:
        while not stop_event.is_set():
            time.sleep(1)
            poll_pending(pending, lock, ready_queue)
            if ready_queue:
                str_path, niche = ready_queue.popleft()
                _process_file(Path(str_path), niche, input_root)
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt — shutting down")
    finally:
        observer.stop()
        observer.join()
        logger.info("Watcher stopped")


if __name__ == "__main__":
    main()
