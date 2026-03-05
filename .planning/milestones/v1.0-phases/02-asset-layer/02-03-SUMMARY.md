---
phase: 02-asset-layer
plan: "03"
subsystem: api
tags: [asyncio, httpx, concurrency, semaphore, image-fetcher, audio-gen, tts]

# Dependency graph
requires:
  - phase: 02-asset-layer/02-01
    provides: ImageFetcher class with fetch_for_slide() and Pexels/Pollinations routing
  - phase: 02-asset-layer/02-02
    provides: AudioGen class with generate() via edge-tts
  - phase: 01-foundation
    provides: AppConfig, CacheManager, Slide, SlideAssets models
provides:
  - AssetFetcher.fetch_all(slides, niche, job_id, output_dir) -> tuple[list[SlideAssets], Path | None]
  - PipelineError exception class for >30% slide failure threshold
  - Complete asset layer: ImageFetcher + AudioGen + AssetFetcher wired together
  - pipeline/__init__.py exports for ImageFetcher, AssetFetcher, AudioGen
affects: [03-script-parser, 04-compositor, 06-gradio-ui]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - asyncio.gather with per-task try/except for exception isolation
    - asyncio.BoundedSemaphore(4) scoped to fetch_all() call lifetime
    - Shared httpx.AsyncClient per fetch_all() call (not per slide)
    - Pre-fetch Pexels pool once per job, shared across concurrent _fetch_one() calls
    - Slides sorted by index before gather; result order matches gather positional order
    - 30% failure threshold triggers PipelineError with slide counts in message

key-files:
  created:
    - tests/unit/test_asset_fetcher.py
  modified:
    - pipeline/assets.py
    - pipeline/__init__.py

key-decisions:
  - "PipelineError defined in assets.py (not models.py) — models.py had no error types"
  - "Test for isolation used 4 slides (1/4 = 25% < 30%) not 3 (1/3 = 33% would trigger threshold)"
  - "Pexels pool pre-fetched with separate AsyncClient before main gather loop (avoids nested client scoping)"

patterns-established:
  - "Deviation Rule 1 (Bug): Fixed test_one_slide_failure_does_not_cancel_others to use 4 slides — 3 slides would trigger 30% PipelineError making the test self-defeating"

requirements-completed: [PIPE-05, RELI-01, RELI-04]

# Metrics
duration: 4min
completed: 2026-03-05
---

# Phase 2 Plan 03: AssetFetcher Summary

**AssetFetcher coordinator wiring ImageFetcher + AudioGen with asyncio.gather, BoundedSemaphore(4), per-slide exception isolation, and 30% failure threshold via PipelineError**

## Performance

- **Duration:** 4 min
- **Started:** 2026-03-05T10:03:03Z
- **Completed:** 2026-03-05T10:07:00Z
- **Tasks:** 2 of 3 (Task 3 is human-verify checkpoint)
- **Files modified:** 3

## Accomplishments

- AssetFetcher class appended to pipeline/assets.py with full concurrent fetch_all() implementation
- PipelineError exception class defined in assets.py (models.py had none)
- 8-test unit suite covers music resolution, failure isolation, 30% threshold, order preservation, semaphore concurrency, and SlideAssets output type
- pipeline/__init__.py updated to re-export ImageFetcher, AssetFetcher, AudioGen
- Full test suite (64 tests) passes with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Write test scaffolding for AssetFetcher** - `cc6684b` (test)
2. **Task 2: Implement AssetFetcher and update __init__.py** - `ad3c1c5` (feat)
3. **Task 3: Verify complete asset layer** - pending human-verify checkpoint

_Note: TDD tasks have two commits (test RED then feat GREEN)_

## Files Created/Modified

- `tests/unit/test_asset_fetcher.py` - 8 unit tests for AssetFetcher behaviors (music path, failure isolation, threshold, ordering, semaphore, SlideAssets type)
- `pipeline/assets.py` - PipelineError class + AssetFetcher class (fetch_all, _fetch_one, _resolve_music)
- `pipeline/__init__.py` - Added ImageFetcher, AssetFetcher, AudioGen imports and __all__ entries

## Decisions Made

- **PipelineError in assets.py:** models.py contained no error types; defining PipelineError alongside AssetFetcher keeps it co-located with its consumer
- **Test isolation uses 4 slides:** Original plan specified 3 slides for isolation test, but 1/3 = 33.3% triggers the >30% PipelineError; 4 slides (1 fail = 25%) correctly tests isolation without triggering threshold
- **Pexels pool pre-fetched in separate client block:** Using a separate AsyncClient for pool fetch then closing before the main gather avoids complex nested scoping while still sharing one client per concurrent batch

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_one_slide_failure_does_not_cancel_others slide count**
- **Found during:** Task 2 (GREEN phase — test run)
- **Issue:** Plan specified 3 slides for isolation test; 1/3 failures = 33.3% which exceeds the 30% PipelineError threshold, causing the test to fail with PipelineError instead of testing isolation
- **Fix:** Changed test to use 4 slides (1 failure = 25% < 30%), updated docstring and assertions accordingly
- **Files modified:** tests/unit/test_asset_fetcher.py
- **Verification:** All 8 tests pass; test correctly verifies other 3 slides succeed when slide 0 raises
- **Committed in:** ad3c1c5 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - logic bug in test scenario)
**Impact on plan:** Fix necessary for test correctness; behavior under test is identical (exception isolation), only the slide count changed to avoid conflating two separate behaviors.

## Issues Encountered

None beyond the test scenario fix above.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Complete asset layer ready: ImageFetcher (Pexels + Pollinations), AudioGen (edge-tts), AssetFetcher (coordinator)
- AssetFetcher.fetch_all() returns tuple[list[SlideAssets], Path | None] ready for Phase 4 compositor
- Human verification checkpoint (Task 3) pending: run full pytest suite + optional Pexels smoke test
- Phase 3 (ScriptParser) feeds slides into AssetFetcher; Phase 4 (Compositor) consumes SlideAssets

---
*Phase: 02-asset-layer*
*Completed: 2026-03-05*
