---
phase: 05-pipeline-orchestration-cli
plan: 01
subsystem: pipeline
tags: [asyncio, dataclasses, runner, orchestrator, tdd]

# Dependency graph
requires:
  - phase: 04-video-composition
    provides: Compositor.compose() and OutputOrganizer
  - phase: 03-script-layer
    provides: ScriptProvider.provide() and provide_from_file()
  - phase: 02-asset-layer
    provides: AssetFetcher.fetch_all() and PipelineError
provides:
  - PipelineRunner class with run() sync orchestrator in pipeline/runner.py
  - RunnerResult dataclass with pipeline_result, slide_errors, elapsed_seconds, slides_attempted, slides_succeeded
  - _build_asset_fetcher() module-level factory function (patchable in tests)
affects: [06-gradio-ui, 07-watched-folder, CLI entry points]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - asyncio.run() bridge: sync entry points call asyncio.run(fetcher.fetch_all(...)) — safe for CLI context
    - Single callback guard: _cb = on_progress or (lambda *_: None) at top of run(), no scattered if-checks
    - Module-level factory: _build_asset_fetcher() defined at module scope for test patching at pipeline.runner._build_asset_fetcher
    - AsyncMock for coroutines: MagicMock.return_value is not awaitable; tests use AsyncMock for async methods

key-files:
  created:
    - pipeline/runner.py
    - tests/unit/test_runner.py
  modified: []

key-decisions:
  - "AsyncMock required for patching fetch_all in tests — MagicMock.return_value produces a non-awaitable, asyncio.run() raises ValueError"
  - "asyncio.run() used for fetch bridge (not get_event_loop()) — correct for plain synchronous CLI context"
  - "slides_attempted overrides compositor's view — runner uses len(job.slides) after script resolution, not what compositor counted"
  - "_build_asset_fetcher() is module-level (not a method) so patch('pipeline.runner._build_asset_fetcher') works cleanly"

patterns-established:
  - "Pattern: Single _cb guard — assign callback or no-op lambda once at top of run(), never check if on_progress"
  - "Pattern: PipelineError early-return — fetch failure returns RunnerResult with success=False without calling Compositor"
  - "Pattern: slides_attempted override — runner always reports job-level truth, not compositor's partial view"

requirements-completed: [AUTO-02]

# Metrics
duration: 3min
completed: 2026-03-05
---

# Phase 5 Plan 01: PipelineRunner Summary

**Sync PipelineRunner orchestrator wiring ScriptProvider, AssetFetcher, Compositor with per-slide error accumulation and on_progress callback via asyncio.run() bridge**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-05T15:16:22Z
- **Completed:** 2026-03-05T15:19:08Z
- **Tasks:** 2 (RED + GREEN TDD)
- **Files modified:** 2

## Accomplishments
- PipelineRunner.run() sync orchestrator: ScriptProvider -> AssetFetcher -> Compositor in sequence
- RunnerResult dataclass capturing pipeline_result, per-slide slide_errors dict, elapsed_seconds, job-level slides_attempted/slides_succeeded
- Per-slide on_progress events (fetching_assets or failed for each slide index, -1/compositing and -1/complete for composition)
- PipelineError escalation: returns RunnerResult(success=False) immediately without calling Compositor
- slides_attempted always reflects len(job.slides) after script resolution, overriding compositor's count
- All 9 tests green; 102 total tests passing with zero regressions

## Task Commits

Each task was committed atomically:

1. **Task 1: Write failing tests (RED)** - `c1e4b5d` (test)
2. **Task 2: Implement PipelineRunner (GREEN)** - `de25bd8` (feat)

_Note: TDD plan — RED commit then GREEN commit_

## Files Created/Modified
- `pipeline/runner.py` - PipelineRunner class and RunnerResult dataclass; _build_asset_fetcher() factory
- `tests/unit/test_runner.py` - 9 unit tests covering all AUTO-02 behavioral contracts

## Decisions Made
- AsyncMock required for `fetch_all` in tests: `MagicMock().fetch_all(...)` returns a tuple (not a coroutine), and `asyncio.run()` raises `ValueError: a coroutine was expected`. Tests updated from `return_value` to `AsyncMock(return_value=...)` and `AsyncMock(side_effect=...)`.
- `asyncio.run()` used (not `asyncio.get_event_loop()`): correct pattern for plain synchronous context; get_event_loop is deprecated in Python 3.12.
- `slides_attempted` overrides compositor's view: compositor only sees succeeded slides, so runner stores `total = len(slides)` before any filtering and writes it onto the returned PipelineResult.
- `_build_asset_fetcher()` is module-level so `patch('pipeline.runner._build_asset_fetcher')` works in all tests without complex setup.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] AsyncMock required for async fetch_all method in tests**
- **Found during:** Task 2 (GREEN — running tests against implementation)
- **Issue:** Tests used `mock_fetcher.fetch_all.return_value = (assets, None)` but `asyncio.run()` in runner calls `await fetcher.fetch_all(...)`. `MagicMock` returns a tuple directly (not a coroutine), causing `ValueError: a coroutine was expected`.
- **Fix:** Replaced all `mock_fetcher.fetch_all.return_value = X` with `mock_fetcher.fetch_all = AsyncMock(return_value=X)` and `side_effect` variant for PipelineError test. Added `AsyncMock` to imports.
- **Files modified:** tests/unit/test_runner.py
- **Verification:** All 9 tests green after fix
- **Committed in:** de25bd8 (Task 2 commit, noted in commit message)

---

**Total deviations:** 1 auto-fixed (Rule 1 - test infrastructure bug)
**Impact on plan:** Necessary fix for tests to work with asyncio.run(). No scope creep; test stubs were conceptually correct, only the mock mechanism needed updating.

## Issues Encountered
None beyond the auto-fixed AsyncMock issue above.

## Next Phase Readiness
- PipelineRunner is the single integration seam for all entry points
- Phase 6 Gradio UI and Phase 7 watched-folder both call PipelineRunner.run() identically
- CLI entry point can call PipelineRunner.run() directly; no further orchestration needed
- No blockers for Phase 6

---
*Phase: 05-pipeline-orchestration-cli*
*Completed: 2026-03-05*
