# Phase 7: Watched Folder - Research

**Researched:** 2026-03-05
**Domain:** Python filesystem watching, daemon lifecycle, file stability detection
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Niche detection**
- Input folder is split into per-niche subfolders: `input/tien_hiep/`, `input/ngon_tinh/`, `input/selfhelp/`
- The watcher determines niche from which subfolder the file was dropped into — no naming convention required from CTVs
- On startup, scan all three subfolders and process any .txt files already present (startup scan)
- After processing, the original .txt file moves to `input/<niche>/done/` (success) or `input/<niche>/failed/` (failure) — files stay within their niche subfolder

**File stability detection**
- Use stable-size polling — no .ready sentinel required from CTVs
- Poll interval: 1 second
- Stability threshold: 2 consecutive checks with no size change = file is ready to process
- Effective minimum wait: ~2 seconds after write completes

**Logging / visibility**
- Per-file sidecar `.log` written next to the moved file: `input/<niche>/done/script.log` or `input/<niche>/failed/script.log`
- Sidecar content: same format as CLI summary report (Job, Niche, Slides, Errors, Output, MP4, Time)
- Additionally: Python `logging` module to stdout at INFO level
- No separate central log file — stdout + sidecar covers both operator and CTV visibility needs

**Process lifecycle**
- Foreground daemon: `python watcher.py` — operator uses tmux/screen or terminal redirect
- Single-file sequential processing — one job at a time across all niche subfolders; no concurrent jobs
- Per-file exception handling: any unhandled error on a file moves it to `failed/`, writes sidecar with error, and the watcher continues running — one bad file never kills the daemon
- Graceful shutdown on SIGINT/Ctrl+C (stop accepting new files, let current job finish)

### Claude's Discretion
- Exact watchdog Observer configuration (recursive vs non-recursive, event filter)
- Order in which pending files are processed when multiple files are present at startup or arrive simultaneously
- Whether `watcher.py` lives at project root or in a `scripts/` subdirectory

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| AUTO-01 | Watched folder mode: CTVs drop .txt script files into an input folder; pipeline auto-processes each file without user interaction | watchdog Observer handles detection; PipelineRunner.run() provides processing; stable-size polling provides write-complete detection; shutil.move() provides atomic done/failed moves |
</phase_requirements>

---

## Summary

Phase 7 adds a foreground daemon (`watcher.py`) that uses the `watchdog` library to monitor three per-niche input subdirectories for dropped `.txt` files. The daemon follows a polling loop architecture: `watchdog`'s `Observer` thread fires `on_created` events which add files to a pending dict; the main loop polls size stability every second, promotes stable files to a ready queue, and processes them sequentially one at a time by calling `PipelineRunner.run()` with `on_progress=None`.

All decisions are locked: stable-size polling (2 checks at 1-second interval), sequential single-file processing, per-file sidecar logs in `done/` or `failed/` subdirs, SIGINT graceful shutdown, and foreground daemon mode. The `watchdog` library (6.0.0, current stable) is already the correct choice. On Linux (the project OS), the default `Observer` automatically uses inotify, which also supports a more reliable `on_closed` (CLOSE_WRITE) trigger — but stable-size is locked, so `on_created` is the entry point into the pending queue.

The key integration insight: `runner.py` calls `provider.provide_from_file(job.script)` where `provide_from_file()` expects a **file path string**, not file content. The watcher must set `job.script = str(txt_path)` (the path), not read and pass the text content. (main.py reads content first then passes it to job.script, but runner.py subsequently calls provide_from_file with that string treating it as a path — the watcher should skip the read and pass the path directly.)

**Primary recommendation:** Single `watcher.py` at project root; one `Observer` with three non-recursive `schedule()` calls (one per niche dir); a shared pending dict and FIFO ready queue; main loop does polling + processing; SIGINT caught by `signal.signal` sets a `threading.Event` stop flag.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| watchdog | 6.0.0 (current) | Filesystem event monitoring | De facto standard for Python file watching; cross-platform; uses inotify on Linux for low-latency events |
| threading | stdlib | Shared state between Observer thread and main loop | Observer is already a thread; threading.Event for stop signal |
| signal | stdlib | SIGINT (Ctrl+C) handling for graceful shutdown | Only main thread can install signal handlers |
| shutil | stdlib | Atomic file moves (done/failed) | shutil.move() uses os.rename() on same filesystem — atomic |
| pathlib | stdlib | Path manipulation for niche derivation, sidecar naming | Established pattern throughout the project |
| logging | stdlib | Stdout INFO logging | Established pattern in runner.py and throughout pipeline/ |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| queue (stdlib) | stdlib | Thread-safe FIFO for ready files | Transfers files from Observer thread to main processing loop safely |
| time | stdlib | sleep(1) in polling loop | Polling interval — no external dep needed |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| stable-size polling | on_closed (inotify CLOSE_WRITE) | on_closed is Linux-only, fires exactly when writer closes file handle — more reliable than polling on Linux. But stable-size is locked. |
| manual polling loop | watchdog PollingObserver | PollingObserver is cross-platform fallback for non-inotify systems — not needed on Linux |
| sequential processing | ThreadPoolExecutor | Concurrent jobs would complicate state management; sequential is locked |

**Installation:**
```bash
uv pip install watchdog --python .venv/bin/python3
```
(Add `watchdog>=6.0,<7` to `requirements.txt`)

---

## Architecture Patterns

### Recommended Project Structure
```
watcher.py              # Daemon entry point at project root (Claude's Discretion — recommend root)
input/
├── tien_hiep/
│   ├── done/           # Created by watcher on startup
│   └── failed/         # Created by watcher on startup
├── ngon_tinh/
│   ├── done/
│   └── failed/
└── selfhelp/
    ├── done/
    └── failed/
tests/unit/
└── test_watcher.py     # Unit tests with mocked Observer and PipelineRunner
```

### Pattern 1: Observer with Non-Recursive Per-Niche Scheduling

**What:** One `Observer` instance schedules three directory watches (one per niche), each with `recursive=False`. This means events only fire for files directly in the niche dir — files in `done/` and `failed/` subdirs never trigger events, preventing re-processing loops.

**When to use:** Always — this is the correct configuration for this use case.

**Example:**
```python
# Source: watchdog 6.0.0 verified API
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileCreatedEvent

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
        with self.lock:
            # pending[str(path)] = (last_size, stable_count, niche)
            self.pending[str(path)] = (path.stat().st_size, 0, self.niche)

observer = Observer()
for niche in AppConfig.niches:
    niche_dir = input_root / niche
    handler = TxtFileHandler(niche=niche, pending=pending, lock=lock)
    observer.schedule(handler, str(niche_dir), recursive=False)
observer.start()
```

### Pattern 2: Stable-Size Polling Loop

**What:** Main thread loops every 1 second, checks all pending files, promotes files whose size has been stable for 2 consecutive checks to the ready queue.

**When to use:** Always — locked decision.

```python
# Source: project decision, stdlib only
import time, threading
from pathlib import Path
from collections import deque

ready_queue: deque[tuple[str, str]] = deque()  # (str_path, niche) — FIFO

def poll_pending(pending: dict, lock: threading.Lock) -> None:
    """Check stability for all pending files; promote stable ones to ready_queue."""
    with lock:
        promoted = []
        for str_path, (last_size, stable_count, niche) in list(pending.items()):
            path = Path(str_path)
            if not path.exists():
                promoted.append(str_path)  # Removed externally
                continue
            current_size = path.stat().st_size
            if current_size == last_size:
                stable_count += 1
            else:
                stable_count = 0
            if stable_count >= 2:
                ready_queue.append((str_path, niche))
                promoted.append(str_path)
            else:
                pending[str_path] = (current_size, stable_count, niche)
        for k in promoted:
            del pending[k]
```

### Pattern 3: SIGINT Graceful Shutdown

**What:** `signal.signal(SIGINT, ...)` in main thread sets a `threading.Event`. Main loop checks it before each iteration. Current job completes before exit.

**When to use:** Always — locked decision.

```python
# Source: Python stdlib signal docs, project decision
import signal, threading

stop_event = threading.Event()

def _handle_sigint(signum, frame) -> None:
    logging.getLogger(__name__).info("SIGINT received — finishing current job then exiting")
    stop_event.set()

signal.signal(signal.SIGINT, _handle_sigint)

# Main loop
observer.start()
try:
    while not stop_event.is_set():
        time.sleep(1)
        poll_pending(pending, lock)
        if ready_queue:
            str_path, niche = ready_queue.popleft()
            _process_file(Path(str_path), niche)
finally:
    observer.stop()
    observer.join()
```

### Pattern 4: Per-File Processing with Exception Isolation

**What:** Each file is processed in a try/except block. Any exception (including PipelineError) moves the file to `failed/` and writes a sidecar. The daemon never crashes.

```python
# Source: project decision
def _process_file(txt_path: Path, niche: str) -> None:
    logger.info("Processing %s [%s]", txt_path.name, niche)
    try:
        job = PipelineJob(niche=niche, script=str(txt_path))
        runner = PipelineRunner()
        result = runner.run(job, on_progress=None)
        success = result.pipeline_result.success
    except Exception as exc:
        logger.exception("Unhandled error processing %s", txt_path)
        _move_and_log_error(txt_path, niche, str(exc))
        return

    if success:
        _move_and_log(txt_path, niche, result, dest="done")
    else:
        _move_and_log(txt_path, niche, result, dest="failed")
```

### Pattern 5: Sidecar Log Writing

**What:** After moving the file to `done/` or `failed/`, write a `.log` file with the same stem in the same directory, mirroring the `_print_summary()` format from `main.py`.

```python
# Source: main._print_summary format (locked in 05-CONTEXT.md)
def _write_sidecar(log_path: Path, result: RunnerResult, niche: str) -> None:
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
```

### Pattern 6: File Move with Sidecar

```python
# Source: stdlib shutil + pathlib
import shutil

def _move_and_log(txt_path: Path, niche: str, result: RunnerResult, dest: str) -> None:
    dest_dir = txt_path.parent / dest  # e.g. input/tien_hiep/done/
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_txt = dest_dir / txt_path.name
    dest_log = dest_dir / (txt_path.stem + ".log")
    shutil.move(str(txt_path), str(dest_txt))
    _write_sidecar(dest_log, result, niche)
    logger.info("Moved to %s/ — sidecar: %s", dest, dest_log.name)
```

### Startup Scan Pattern

```python
# Source: project decision (locked)
def _startup_scan(input_root: Path, pending: dict, lock: threading.Lock) -> None:
    """Add pre-existing .txt files in each niche dir to the pending dict."""
    for niche in AppConfig.niches:
        niche_dir = input_root / niche
        for txt_path in niche_dir.glob("*.txt"):
            with lock:
                pending[str(txt_path)] = (txt_path.stat().st_size, 0, niche)
    logger.info("Startup scan complete — %d file(s) queued", len(pending))
```

### Directory Initialization

```python
# Source: project decision (locked)
def _init_dirs(input_root: Path) -> None:
    """Create input/<niche>/, done/, and failed/ if missing."""
    for niche in AppConfig.niches:
        for subdir in ("", "done", "failed"):
            (input_root / niche / subdir if subdir else input_root / niche).mkdir(
                parents=True, exist_ok=True
            )
```

### Anti-Patterns to Avoid

- **Using `recursive=True` on niche dirs:** Events would fire for files placed in `done/` and `failed/` subdirs, causing re-processing loops. Always use `recursive=False`.
- **Passing file content as `job.script`:** `runner.py` calls `provider.provide_from_file(job.script)` which treats the value as a filesystem path. Pass `str(txt_path)` — the path — not the file contents.
- **Calling `asyncio.run()` in the watcher:** `PipelineRunner.run()` is synchronous and already calls `asyncio.run()` internally. The watcher calls `runner.run()` synchronously with no event loop of its own.
- **Processing in the Observer thread (in `on_created`):** Observer is a background thread; processing there blocks event dispatch and risks thread-safety issues. Always hand off to the main loop via the pending dict + ready queue.
- **Installing SIGINT handler in a non-main thread:** `signal.signal()` must be called from the main thread — Python enforces this.
- **`observer.daemon` manipulation:** Observer is already a daemon thread (confirmed: `Observer().daemon == True`). Do not attempt to pass `daemon=False` — `InotifyObserver.__init__()` does not accept that keyword argument.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Filesystem event detection | Manual polling loop with `os.listdir()` | `watchdog` Observer | watchdog uses inotify on Linux (kernel-level, ~1ms latency); polling is wasteful and misses rapid changes |
| Cross-platform file closing detection | Custom inotify FFI | `watchdog` FileClosedEvent | watchdog wraps inotify C API safely; CLOSE_WRITE detection is built in |
| Thread-safe queue | Custom list with manual locking | `collections.deque` + `threading.Lock` or `queue.Queue` | Thread-safety is subtle to get right; stdlib handles it |
| Atomic file moves | `os.rename()` with manual cross-fs copy fallback | `shutil.move()` | shutil.move() handles both same-filesystem (atomic os.rename) and cross-filesystem (copy+delete) cases |

**Key insight:** The filesystem watching problem has deep OS-level complexity (inotify watches, kernel event queuing, race conditions on file creation vs. write-complete). watchdog abstracts all of this. The only application-level complexity is the stability check, which the locked decision reduces to 8 lines of Python.

---

## Common Pitfalls

### Pitfall 1: on_created Fires Before File Is Fully Written
**What goes wrong:** The CTV's file manager fires the create event the instant the file descriptor is opened, before any bytes are written. Processing starts on a 0-byte or partial file.
**Why it happens:** OS creates the inode before writing data. `FileCreatedEvent` = inode created.
**How to avoid:** Use the locked stable-size polling approach — add to `pending` on `on_created`, only promote to `ready_queue` after 2 consecutive size-unchanged polls (1-second interval).
**Warning signs:** Empty or corrupt script parse errors; `ScriptParser` raises ValueError with "fewer than 8 slides".

### Pitfall 2: Double-Processing After Move
**What goes wrong:** Moving the .txt to `done/` triggers another `on_created` event, causing infinite reprocessing.
**Why it happens:** If `recursive=True` or if the observer watches the `done/` dir, the move is seen as a new file.
**How to avoid:** Use `recursive=False` per niche dir. `done/` and `failed/` are subdirectories, invisible to non-recursive watches.
**Warning signs:** Same job_id appears in multiple `done/` files; infinite loop log output.

### Pitfall 3: Sidecar Log Written Before Move Completes
**What goes wrong:** Sidecar goes to the original location, not `done/` or `failed/`.
**Why it happens:** Writing sidecar before calling `shutil.move()`.
**How to avoid:** Always `shutil.move()` the .txt first, then `_write_sidecar()` at the destination path (`dest_dir / stem + ".log"`).

### Pitfall 4: SIGINT During File Processing Causes Partial Output
**What goes wrong:** Ctrl+C interrupts mid-composition; output is incomplete but file is in `done/`.
**Why it happens:** Ctrl+C raises `KeyboardInterrupt` in whatever thread is running Python code at that moment — potentially inside `asyncio.run()` inside `PipelineRunner.run()`.
**How to avoid:** Catch `KeyboardInterrupt` as a top-level exception in the main loop. The `signal.signal(SIGINT, ...)` approach sets `stop_event` cleanly for *new* files; wrap `_process_file()` in a try/except to handle the interrupt if it arrives mid-job.

### Pitfall 5: Pending Dict Grows Without Bound
**What goes wrong:** Files that disappear (externally deleted after `on_created` but before stability check) remain in `pending` dict forever.
**Why it happens:** No cleanup path for externally-removed pending files.
**How to avoid:** In the polling loop, check `path.exists()` before `path.stat()`. Remove from `pending` if the file is gone (log a warning).

### Pitfall 6: `job.script` Passed as Content Instead of Path
**What goes wrong:** `PipelineRunner.run()` calls `provider.provide_from_file(job.script)`, which does `Path(job.script).read_text()`. If `job.script` is the file's text content rather than its path, this raises `FileNotFoundError` (or `OSError: File name too long` for large scripts).
**Why it happens:** main.py reads file content and sets `job.script = content` (a quirk of main.py). But the runner's intent is path-based. Watcher should not mimic main.py here.
**How to avoid:** In `watcher.py`, always: `job = PipelineJob(niche=niche, script=str(txt_path))` — the path string, not the content.
**Warning signs:** `OSError: [Errno 36] File name too long` or `FileNotFoundError` with a stack trace showing a long Vietnamese-text "path".

---

## Code Examples

Verified patterns from official sources:

### Observer Lifecycle (verified watchdog 6.0.0 API)
```python
# Source: watchdog 6.0.0 installed in project .venv — API verified
from watchdog.observers import Observer  # Resolves to InotifyObserver on Linux
from watchdog.events import FileSystemEventHandler

observer = Observer()
# Observer.schedule(handler, path, *, recursive=False, event_filter=None)
watch = observer.schedule(handler, str(niche_dir), recursive=False)
observer.start()
# ... main loop ...
observer.stop()
observer.join()
```

### Observer Is a Daemon Thread
```python
# Source: verified via inspection of watchdog 6.0.0
# Observer().daemon == True by default
# Dies automatically when main thread exits
# Do NOT pass daemon= kwarg — InotifyObserver.__init__ rejects it
observer = Observer()  # daemon=True, no kwarg needed
```

### Event Filter for Created Events Only
```python
# Source: watchdog 6.0.0 Observer.schedule() signature verified
from watchdog.events import FileCreatedEvent
observer.schedule(
    handler,
    str(niche_dir),
    recursive=False,
    event_filter=[FileCreatedEvent],  # Only fire on_created, ignore modify/delete/etc
)
```
This is the recommended Observer configuration (Claude's Discretion): `recursive=False` + `event_filter=[FileCreatedEvent]` eliminates noise from the modify events that fire during writes.

### Niche Derivation from Path
```python
# Source: stdlib pathlib, project convention
from pathlib import Path
path = Path(event.src_path)
niche = path.parent.name  # 'tien_hiep', 'ngon_tinh', or 'selfhelp'
```

### Correct PipelineJob Construction in Watcher
```python
# Source: pipeline/runner.py + pipeline/script.py API verification
# CRITICAL: pass path string, not file content
job = PipelineJob(niche=niche, script=str(txt_path))
result = PipelineRunner().run(job, on_progress=None)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| watchdog PollingObserver | watchdog InotifyObserver (auto on Linux) | Always on Linux | Kernel-level events, ~1ms latency vs 1s polling |
| `watchdog<4` (no event_filter) | `watchdog>=5` with `event_filter` param | watchdog 4.0 | Can filter to only FileCreatedEvent at schedule time |
| Manual inotify CLOSE_WRITE check | `FileClosedEvent` / `on_closed()` | watchdog 4.0 | On Linux, `on_closed()` fires precisely when write handle is closed — alternative to stable-size |

**Deprecated/outdated:**
- `watchdog.observers.polling.PollingObserver`: Fallback only; default `Observer` on Linux auto-uses inotify — don't import PollingObserver explicitly.
- `watchdog<4.0`: `event_filter` parameter was not available. Project uses 6.0.0; no concern.

---

## Open Questions

1. **Processing order for startup scan + simultaneous arrivals**
   - What we know: CONTEXT.md marks this as Claude's Discretion
   - What's unclear: No explicit FIFO vs. alphabetical vs. arrival-time ordering
   - Recommendation: Use a `collections.deque` (FIFO by polling-promotion order). Startup scan files are promoted in `glob()` order (OS-dependent but consistent within a run). This is simplest and "fair enough" for the use case.

2. **`watcher.py` location: project root vs `scripts/`**
   - What we know: Claude's Discretion; CONTEXT.md says "project root" in the integration notes (`watcher.py (new, project root)`)
   - What's unclear: CONTEXT.md explicitly says project root — this is effectively answered
   - Recommendation: Project root. Import `from pipeline.config import AppConfig` etc. works from project root without path manipulation.

3. **Whether to also handle `on_modified` for files copied in two phases**
   - What we know: Some file managers write a temp file then rename it (triggering `on_created` on the final name). Others write in-place (triggering `on_modified`).
   - What's unclear: CTV workflow details (local copy vs. network share drop)
   - Recommendation: Handle only `on_created` (locked). The stable-size polling approach handles the in-place write case because size will be changing during the write. A rename-based copy also triggers `on_created` on the destination.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 7.4+ (project standard) |
| Config file | `pytest.ini` (exists, `testpaths = tests`, `asyncio_mode = auto`) |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py -x` |
| Full suite command | `.venv/bin/python3 -m pytest tests/` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| AUTO-01 | .txt dropped in niche dir is detected and processed | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_on_created_adds_txt_to_pending -x` | Wave 0 |
| AUTO-01 | non-.txt files are ignored | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_on_created_ignores_non_txt -x` | Wave 0 |
| AUTO-01 | stable-size check promotes after 2 same-size polls | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_stability_promotes_after_two_polls -x` | Wave 0 |
| AUTO-01 | unstable file stays in pending | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_unstable_file_stays_pending -x` | Wave 0 |
| AUTO-01 | successful job moves file to done/ with sidecar | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_success_moves_to_done_with_sidecar -x` | Wave 0 |
| AUTO-01 | failed job moves file to failed/ with sidecar | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_failure_moves_to_failed_with_sidecar -x` | Wave 0 |
| AUTO-01 | exception in processing moves file to failed/ and watcher continues | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_exception_isolated_to_failed -x` | Wave 0 |
| AUTO-01 | startup scan adds existing .txt files to pending | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_startup_scan_finds_existing_files -x` | Wave 0 |
| AUTO-01 | done/ and failed/ dirs created on startup | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_init_dirs_creates_subdirs -x` | Wave 0 |
| AUTO-01 | job.script is set to file path (not content) | unit | `.venv/bin/python3 -m pytest tests/unit/test_watcher.py::test_job_constructed_with_path_not_content -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_watcher.py -x`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/unit/test_watcher.py` — covers all AUTO-01 unit tests listed above
- [ ] `watcher.py` — main implementation file (does not exist yet)
- [ ] `requirements.txt` — add `watchdog>=6.0,<7`

*(No new test framework or fixture infrastructure needed — existing pytest.ini + conftest.py covers this phase.)*

---

## Sources

### Primary (HIGH confidence)
- watchdog 6.0.0 installed in project `.venv` — Observer, InotifyObserver, FileSystemEventHandler, FileCreatedEvent, FileClosedEvent APIs verified by direct inspection
- `pipeline/runner.py` — PipelineRunner.run() signature and provide_from_file() call chain verified
- `pipeline/models.py` — PipelineJob.script field type (Optional[str]) verified
- `pipeline/script.py` line 178-192 — provide_from_file() takes path not content verified
- `pipeline/config.py` — AppConfig.niches, make_output_dir verified
- `main.py` — _print_summary() format verified
- Python stdlib `signal`, `threading`, `shutil`, `pathlib` — standard, no version concern

### Secondary (MEDIUM confidence)
- PyPI JSON API `pypi.org/pypi/watchdog/json` — latest version 6.0.0, released 2024-11-01, requires Python >=3.9 confirmed
- watchdog inotify source (`watchdog/observers/inotify.py`, `inotify_c.py`) — CLOSE_WRITE → FileClosedEvent mapping verified via source inspection

### Tertiary (LOW confidence)
- None — all key claims verified against installed library source or project code

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — watchdog installed and API verified directly; all stdlib
- Architecture: HIGH — all patterns derived from project existing code + verified watchdog API
- Pitfalls: HIGH — job.script/path confusion verified by reading script.py + runner.py; recursive trap verified by watchdog API; others derived from confirmed behavior

**Research date:** 2026-03-05
**Valid until:** 2026-09-05 (watchdog stable; stdlib patterns permanent)
