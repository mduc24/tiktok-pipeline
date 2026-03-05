---
phase: 01-foundation
plan: "02"
subsystem: foundation
tags: [ffmpeg, subprocess, tempfile, tdd, python, pytest]

# Dependency graph
requires:
  - "pipeline/models.py (plan 01-01)"
  - "pipeline/config.py (plan 01-01)"
  - "pytest infrastructure (plan 01-01)"
provides:
  - "pipeline/ffmpeg.py: run_ffmpeg(), FFmpegError, FFMPEG_BIN, scan_stale_temp_dirs()"
  - "tests/unit/test_ffmpeg_wrapper.py: 7 tests for FFmpeg error conditions and binary resolution"
  - "tests/unit/test_temp_files.py: 5 tests for TemporaryDirectory lifecycle and stale-dir scan"
affects: [04-video, 05-video-composition]

# Tech tracking
tech-stack:
  added:
    - "subprocess.run with shell=False (no new deps — stdlib only)"
    - "shutil.which for binary resolution at module load time"
    - "tempfile.TemporaryDirectory with prefix='pipeline_job_' pattern"
  patterns:
    - "Module-level constant resolved once at import (FFMPEG_BIN = _resolve_ffmpeg())"
    - "FFMPEG_BIN env override pattern: os.getenv('FFMPEG_BIN') takes precedence over PATH"
    - "Defensive output validation: check existence AND size after subprocess exits 0"
    - "scan_stale_temp_dirs logs but never auto-deletes (safe for concurrent processes)"
    - "monkeypatch + caplog pattern for testing log-emitting functions without real side effects"

key-files:
  created:
    - pipeline/ffmpeg.py
    - tests/unit/test_ffmpeg_wrapper.py
    - tests/unit/test_temp_files.py
  modified: []

key-decisions:
  - "scan_stale_temp_dirs() logs but never auto-deletes — concurrent processes may still hold those dirs"
  - "FFMPEG_BIN resolved at module import, not per-call — avoids repeated shutil.which overhead"
  - "subprocess.run receives list arg with shell=False — no shell injection via user-supplied paths"
  - "FFmpegError is a RuntimeError subclass — callers can catch either type"

requirements-completed: [RELI-02]

# Metrics
duration: 2min
completed: 2026-03-05
---

# Phase 1 Plan 02: FFmpeg Wrapper and Temp File Utilities Summary

**FFmpeg subprocess wrapper (run_ffmpeg) with three-mode error detection, module-level binary resolution via shutil.which, and stale-temp-dir scan — tested with 12 new pytest tests using monkeypatch and caplog**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-05T09:12:46Z
- **Completed:** 2026-03-05T09:14:36Z
- **Tasks:** 2 completed
- **Files modified:** 3 created

## Accomplishments

- Created `pipeline/ffmpeg.py` with `FFmpegError(RuntimeError)`, `run_ffmpeg()` raising on non-zero exit / missing output / zero-byte output, `FFMPEG_BIN` constant resolved at import via `shutil.which` with env override, and `scan_stale_temp_dirs()` that logs warning but never auto-deletes
- Created `tests/unit/test_ffmpeg_wrapper.py` with 7 tests covering all error conditions, success path, binary resolution, and FFmpegError subclassing
- Created `tests/unit/test_temp_files.py` with 5 tests for TemporaryDirectory lifecycle (normal exit and exception exit) plus stale-dir scan with monkeypatched gettempdir and caplog assertion
- Full test suite: 39 tests passing (up from 13 in plan 01-01)

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: Failing FFmpeg wrapper tests** - `c22d722` (test)
2. **Task 1 GREEN: FFmpeg wrapper implementation** - `b5ff567` (feat)
3. **Task 2: Temp file lifecycle and stale-dir scan tests** - `fd0a6d0` (test)

## Files Created/Modified

- `pipeline/ffmpeg.py` — FFmpegError, run_ffmpeg, FFMPEG_BIN, scan_stale_temp_dirs
- `tests/unit/test_ffmpeg_wrapper.py` — 7 tests for run_ffmpeg error conditions and binary resolution
- `tests/unit/test_temp_files.py` — 5 tests for TemporaryDirectory lifecycle and stale-dir scan

## Decisions Made

- `subprocess.run` uses `shell=False` and receives a list — prevents shell injection via user-supplied paths (e.g., paths with spaces or special characters)
- `FFMPEG_BIN` resolved once at module import rather than per-call — avoids repeated filesystem lookups; env override (`FFMPEG_BIN`) wins over PATH
- `scan_stale_temp_dirs()` only logs and returns; it does not delete — concurrent processes from the same job may still hold those directories open
- `FFmpegError` subclasses `RuntimeError` so callers can catch either specifically or the broader type

## Deviations from Plan

None — plan executed exactly as written.

Both TDD phases (RED/GREEN) followed the specified flow:
- Task 1 RED: Tests failed with `ModuleNotFoundError: No module named 'pipeline.ffmpeg'`
- Task 1 GREEN: All 7 tests pass after creating `pipeline/ffmpeg.py`
- Task 2: All 5 temp file tests pass immediately (tempfile is stdlib; pipeline.ffmpeg was complete)

## Verification Results

```
$ python3 -c "from pipeline.ffmpeg import run_ffmpeg, FFmpegError, FFMPEG_BIN, scan_stale_temp_dirs; print(FFMPEG_BIN)"
/usr/bin/ffmpeg

$ grep -n "shell=True" pipeline/ffmpeg.py
(no output — no shell=True in codebase)

$ python3 -m pytest tests/ -x -q
39 passed, 3 warnings in 0.18s
```

## Next Phase Readiness

- `run_ffmpeg()` is ready for Phase 4 video composition — all encode steps can call it directly
- `scan_stale_temp_dirs()` ready for Phase 5 CLI integration (`main.py --clean-tmp` hook)
- `FFMPEG_BIN` constant available to any module that needs the resolved binary path
- 39 passing tests provide regression baseline

## Self-Check: PASSED

- pipeline/ffmpeg.py: FOUND
- tests/unit/test_ffmpeg_wrapper.py: FOUND
- tests/unit/test_temp_files.py: FOUND
- Commit c22d722 (test RED): FOUND
- Commit b5ff567 (feat GREEN): FOUND
- Commit fd0a6d0 (test Task 2): FOUND

---
*Phase: 01-foundation*
*Completed: 2026-03-05*
