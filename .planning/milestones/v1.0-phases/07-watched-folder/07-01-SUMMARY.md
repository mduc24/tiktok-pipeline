---
phase: 07-watched-folder
plan: 01
subsystem: infra
tags: [watchdog, daemon, filesystem-watching, inotify, threading, shutil]

# Dependency graph
requires:
  - phase: 05-pipeline-orchestration-cli
    provides: PipelineRunner.run() synchronous API consumed by watcher
  - phase: 01-foundation
    provides: AppConfig.niches dict, PipelineJob model, pipeline module imports

provides:
  - watcher.py foreground daemon with TxtFileHandler, poll_pending, _process_file
  - Stable-size polling (2-poll threshold) before promoting to ready_queue
  - done/ and failed/ subdirectory management with sidecar .log files
  - SIGINT graceful shutdown (current job finishes before exit)
  - Startup scan for pre-existing .txt files in niche dirs
  - 11 unit tests covering all AUTO-01 behaviors

affects: [README, deployment, operator docs]

# Tech tracking
tech-stack:
  added: [watchdog>=6.0,<7 (InotifyObserver on Linux)]
  patterns:
    - Observer thread fires on_created → pending dict (threading.Lock guarded)
    - Main loop polls stability every 1s, promotes to deque ready_queue after stable_count >= 2
    - Sequential single-file processing: one PipelineRunner.run() call at a time
    - Per-file exception isolation: any error moves file to failed/ and daemon continues
    - Sidecar log mirrors _print_summary format (Job/Niche/Slides/Errors/Output/MP4/Time)

key-files:
  created:
    - watcher.py (foreground daemon entry point, project root)
    - tests/unit/test_watcher.py (11 unit tests, all GREEN)
  modified:
    - requirements.txt (added watchdog>=6.0,<7)

key-decisions:
  - "job.script = str(txt_path) — pass file path, not content; PipelineRunner.run() calls provide_from_file() which expects a path"
  - "recursive=False + event_filter=[FileCreatedEvent] — prevents done/ and failed/ subdirs from triggering re-processing loops"
  - "Stable-size polling (2 consecutive 1s polls) as write-complete detection — locked decision, not on_closed/CLOSE_WRITE"
  - "Sequential single-file processing — one job at a time across all niches; no concurrent jobs"
  - "Observer().daemon=True by default — do not pass daemon= kwarg, InotifyObserver rejects it"

patterns-established:
  - "Watcher pattern: Observer thread → pending dict → poll_pending → ready_queue → _process_file"
  - "Exception isolation pattern: try/except in _process_file catches all errors, moves to failed/, does not re-raise"
  - "Sidecar log pattern: shutil.move first, then _write_sidecar to dest dir"

requirements-completed: [AUTO-01]

# Metrics
duration: 3min
completed: 2026-03-05
---

# Phase 7 Plan 01: Watched-Folder Daemon Summary

**watchdog-based foreground daemon using InotifyObserver + 2-poll stable-size detection, sequential PipelineRunner dispatch, and per-file done/failed sidecar logs with exception isolation**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-05T16:41:20Z
- **Completed:** 2026-03-05T16:44:24Z
- **Tasks:** 2 (TDD: RED + GREEN)
- **Files modified:** 3 (created 2, modified 1)

## Accomplishments

- Shipped `watcher.py` daemon: CTVs drop .txt files into `input/<niche>/`, files are auto-processed through `PipelineRunner.run()` and moved to `done/` or `failed/` with sidecar logs
- 11 unit tests cover all AUTO-01 behaviors including stability detection, exception isolation, startup scan, and path-not-content job construction
- Full test suite: 133 passed (11 new + 122 existing), zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Test scaffold, watchdog install, and watcher.py stub** - `4a4e657` (test — RED state)
2. **Task 2: Implement watcher.py — all tests GREEN** - `a9bf4c7` (feat — GREEN state)

**Plan metadata:** (docs commit — see below)

_Note: TDD tasks have two commits: test (RED) → feat (GREEN)_

## Files Created/Modified

- `watcher.py` — Foreground daemon: TxtFileHandler, poll_pending, _startup_scan, _init_dirs, _process_file, _write_sidecar, _move_and_log, _move_and_log_error, main()
- `tests/unit/test_watcher.py` — 11 unit tests covering all AUTO-01 behaviors (all GREEN)
- `requirements.txt` — Added `watchdog>=6.0,<7`

## Decisions Made

- **job.script = str(txt_path):** PipelineRunner calls provide_from_file(job.script) which treats value as a filesystem path. Passing content (as main.py does) would raise OSError. Watcher passes the path directly.
- **recursive=False + event_filter=[FileCreatedEvent]:** Non-recursive watch prevents done/ and failed/ subdirs from triggering events. Event filter reduces noise from modify events during writes.
- **Sequential processing locked:** One job at a time across all niches simplifies state management. Deque ready_queue provides FIFO ordering.
- **Added test_init_dirs_existing_dirs_unchanged:** Extra test beyond the 10 specified verifies that exist_ok=True is used and existing files in done/ are preserved.

## Deviations from Plan

None — plan executed exactly as written. The 11th test (`test_init_dirs_existing_dirs_unchanged`) is a minor addition that verifies an important correctness property of `_init_dirs()` (exist_ok=True preserves existing files). This was added in the same RED commit and is consistent with plan scope.

## Issues Encountered

None. watchdog was already installed in .venv (audited 1 package, no download needed). All patterns from RESEARCH.md worked exactly as specified.

## User Setup Required

None — no external service configuration required. Operator runs `python watcher.py` in a tmux session after dropping .txt files into `input/<niche>/`.

## Next Phase Readiness

- AUTO-01 is satisfied: CTVs can drop .txt files into `input/tien_hiep/`, `input/ngon_tinh/`, or `input/selfhelp/` and have them processed unattended
- Phase 7 is the final phase — v1.0 milestone is complete
- Watcher ready for manual end-to-end test: run `python watcher.py`, drop a real .txt file, confirm output in `outputs/YYYY-MM-DD/<niche>/<job-id>/`

---
*Phase: 07-watched-folder*
*Completed: 2026-03-05*
