---
phase: 01-foundation
plan: "03"
subsystem: caching
tags: [diskcache, sha256, lru-eviction, pytest, tdd, python]

# Dependency graph
requires:
  - phase: 01-01
    provides: "pipeline/config.py with make_output_dir and AppConfig.cache_dir"
provides:
  - "pipeline/cache.py: CacheManager wrapping diskcache.Cache with SHA-256 hash keys and LRU eviction"
  - "tests/unit/test_cache_manager.py: 9 tests covering get/set, content_hash, restart persistence, LRU policy"
  - "tests/unit/test_output_dirs.py: 5 tests covering OUTP-01 make_output_dir path structure and writability"
affects: [02-content, 03-media, 04-audio]

# Tech tracking
tech-stack:
  added:
    - "diskcache 5.6.3 (already installed in 01-01, first use here)"
  patterns:
    - "CacheManager wraps diskcache.Cache — never call diskcache directly from pipeline modules"
    - "content_hash(data) as staticmethod — cache key generation is always via SHA-256, never ad-hoc strings"
    - "cache_dir.resolve() before passing to diskcache — absolute path prevents cwd-relative bugs in uvicorn/Gradio"
    - "eviction_policy='least-recently-used' always — diskcache default is 'none' (no eviction)"
    - "close() after use — releases SQLite file handle; critical in multiprocess scenarios"

key-files:
  created:
    - pipeline/cache.py
    - tests/unit/test_cache_manager.py
    - tests/unit/test_output_dirs.py
  modified: []

key-decisions:
  - "eviction_policy='least-recently-used' hardcoded in CacheManager constructor — diskcache default 'none' would cause unbounded disk growth"
  - "cache_dir.resolve() converts to absolute path — prevents cwd-relative path bug when process working directory changes"
  - "No TTL on cached data — image/audio content does not go stale; size-based LRU eviction is sufficient"
  - "content_hash as staticmethod — callers can compute the key before instantiating CacheManager"

patterns-established:
  - "TDD RED commit before GREEN commit — failing tests staged and committed before implementation"
  - "CacheManager.close() must be called — ensures SQLite flush and file handle release"

requirements-completed: [RELI-02, OUTP-01]

# Metrics
duration: 1min
completed: 2026-03-05
---

# Phase 1 Plan 03: CacheManager with diskcache LRU and output directory tests Summary

**diskcache-backed CacheManager with SHA-256 content addressing, LRU eviction, and process-restart persistence; plus formal OUTP-01 test coverage for make_output_dir**

## Performance

- **Duration:** 1 min
- **Started:** 2026-03-05T09:12:59Z
- **Completed:** 2026-03-05T09:14:27Z
- **Tasks:** 2 completed
- **Files modified:** 3 created

## Accomplishments

- Created `pipeline/cache.py` with CacheManager wrapping diskcache.Cache — LRU eviction, SHA-256 content_hash, process-restart persistence, and absolute path resolution
- Added 9 tests in `test_cache_manager.py` covering all CacheManager behaviors (TDD RED then GREEN)
- Added 5 tests in `test_output_dirs.py` formally covering OUTP-01 requirement (path structure, idempotency, writability, niche independence)
- Full Phase 1 suite: 39 tests pass

## Task Commits

Each task was committed atomically:

1. **Task 1 RED: CacheManager failing tests** - `4811104` (test)
2. **Task 1 GREEN: CacheManager implementation** - `162d0e4` (feat)
3. **Task 2: Output directory tests** - `831581c` (feat)

_Note: Task 1 followed TDD protocol — RED commit (failing tests) before GREEN commit (implementation)_

## Files Created/Modified

- `pipeline/cache.py` — CacheManager class: get, set, __contains__, content_hash (static), close
- `tests/unit/test_cache_manager.py` — 9 tests: set/get, None for missing, __contains__, hash stability, hash uniqueness, restart persistence, LRU policy assertion
- `tests/unit/test_output_dirs.py` — 5 tests: path existence, YYYY-MM-DD/niche/job-id structure, idempotency, niche independence, writability

## Decisions Made

- `eviction_policy='least-recently-used'` hardcoded in constructor — diskcache defaults to `'none'` (no eviction), which would cause unbounded disk growth
- `cache_dir.resolve()` called before passing to diskcache — converts to absolute path, prevents cwd-relative path bugs when running under Gradio/uvicorn
- No TTL configured — image/audio assets do not go stale, size-based LRU is sufficient
- `content_hash` as `@staticmethod` — callers can compute cache keys without instantiating CacheManager

## Deviations from Plan

None - plan executed exactly as written. Task 2 passed immediately on first run (as predicted by the plan — `make_output_dir` was already implemented in 01-01).

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. API key warnings during test runs are expected (lazy loading behavior from plan 01-01).

## Next Phase Readiness

- `CacheManager` is ready for Phase 2 asset fetching — initialize with `AppConfig.cache_dir` and `AppConfig.cache_max_size_gb`
- Use `CacheManager.content_hash(raw_bytes)` to generate cache keys before fetching
- Phase 1 foundation complete: 39 passing tests across models, config, ffmpeg wrapper, temp files, cache, and output dirs
- `.venv/bin/python3 -m pytest tests/` passes with no failures — clean regression baseline for Phase 2

---
*Phase: 01-foundation*
*Completed: 2026-03-05*
