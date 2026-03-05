---
phase: 05-pipeline-orchestration-cli
plan: 02
subsystem: cli
tags: [argparse, cli, tdd, exit-codes, summary-report]

# Dependency graph
requires:
  - phase: 05-pipeline-orchestration-cli
    provides: PipelineRunner.run() and RunnerResult dataclass
  - phase: 03-script-layer
    provides: ScriptProvider for topic/script -> slides
  - phase: 04-video-composition
    provides: Compositor for slide assets -> video
provides:
  - main.py CLI entry point at project root
  - argparse CLI with --niche, --topic, --script (mutually exclusive), --quiet
  - on_progress callback wired to PipelineRunner.run()
  - _print_summary() reporting Job/Niche/Slides/Errors/Output/MP4/Time
  - tests/fixtures/sample_script.txt — 10-paragraph Vietnamese fixture
affects: [06-gradio-ui, 07-watched-folder]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "argparse mutual exclusion: add_mutually_exclusive_group() for --topic/--script"
    - "argv injection: main(argv=None) accepts explicit arg list for unit testing without patching sys.argv"
    - "autouse fixture: reset AppConfig.niches before each test to guard against state pollution from other test files"

key-files:
  created:
    - main.py
    - tests/unit/test_main_cli.py
    - tests/fixtures/sample_script.txt
  modified: []

key-decisions:
  - "main() accepts optional argv parameter — enables unit tests to pass args directly without patching sys.argv"
  - "autouse fixture in test_main_cli.py restores AppConfig.niches — test_image_fetcher.py sets AppConfig.niches = {single_niche} without teardown, causing tien_hiep to appear invalid when test_cli_script_mode runs after those tests"
  - "on_progress callback receives no reason string at call time — failed stage is generic 'asset fetch failed'; reason only available in RunnerResult.slide_errors for summary"
  - "_print_summary Errors: section omitted entirely when slide_errors is empty"

patterns-established:
  - "Pattern: argv injection — main(argv=None) for testability without sys.argv patching"
  - "Pattern: autouse fixture for shared state reset — guards against AppConfig class-attribute mutation across test files"

requirements-completed: [SCRP-04, AUTO-02]

# Metrics
duration: 3min
completed: 2026-03-05
---

# Phase 5 Plan 02: main.py CLI Entry Point Summary

**argparse CLI entry point wiring PipelineRunner with niche validation, --topic/--script mutual exclusion, on_progress callback, and 7-field summary report with correct 0/1/2 exit codes**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-05T15:21:21Z
- **Completed:** 2026-03-05T15:24:21Z
- **Tasks:** 2 (RED + GREEN TDD)
- **Files modified:** 3

## Accomplishments
- main.py at project root: argparse CLI with --niche (required), --topic/--script (mutually exclusive), --quiet
- Niche validation against AppConfig.niches; exits 2 with 'Unknown niche. Valid: ...' to stderr
- PipelineJob construction and PipelineRunner.run() invocation with on_progress callback
- _print_summary(): 7-field report (Job/Niche/Slides/Errors/Output/MP4/Time) to stdout; Errors section omitted when none
- Exit codes: 0 success, 1 pipeline failure, 2 input validation error
- All 11 tests green; 113 total tests passing (zero regressions)

## Task Commits

Each task was committed atomically:

1. **Task 1: Write failing tests (RED)** - `3613d59` (test)
2. **Task 2: Implement main.py (GREEN)** - `3b07a59` (feat)

_Note: TDD plan — RED commit then GREEN commit_

## Files Created/Modified
- `main.py` - CLI entry point: _build_parser(), main(argv=None), on_progress callback, _print_summary(), if __name__ == '__main__' guard
- `tests/unit/test_main_cli.py` - 11 unit tests covering all behavioral contracts for SCRP-04 and AUTO-02
- `tests/fixtures/sample_script.txt` - 10 paragraphs of Vietnamese placeholder text for --script integration testing

## Decisions Made
- `main(argv=None)` accepts an explicit argument list — enables unit tests to call main() directly without patching sys.argv. More ergonomic than capsys+monkeypatch for every test.
- `autouse fixture` in test_main_cli.py restores AppConfig.niches before each test — test_image_fetcher.py sets `AppConfig.niches = {"selfhelp": ...}` without teardown, corrupting state for tests that need tien_hiep to be valid.
- on_progress callback logs generic 'asset fetch failed' for failed stage — the runner does not pass reason through the callback; per-slide reasons are only available in RunnerResult.slide_errors (used in summary only).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] autouse fixture to guard against AppConfig.niches state pollution**
- **Found during:** Task 2 (GREEN — running full test suite)
- **Issue:** test_cli_script_mode used `--niche tien_hiep`, but test_image_fetcher.py sets `AppConfig.niches = {"selfhelp": niche_cfg}` (and similar assignments to single-niche dicts) without restoring the original dict. When test_cli_script_mode ran after these tests, AppConfig.niches contained only selfhelp, causing 'Unknown niche' error and SystemExit(2) instead of SystemExit(0).
- **Fix:** Added `reset_app_config_niches` autouse fixture to tests/unit/test_main_cli.py. Fixture merges defaults (all three niches) with original state before yield, and restores original after yield. This is a defensive pattern — the real fix would be in test_image_fetcher.py, but that is out of scope (pre-existing issue in an unrelated file).
- **Files modified:** tests/unit/test_main_cli.py
- **Verification:** All 113 tests pass in full-suite run (previously 1 failed)
- **Committed in:** 3b07a59 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 - test isolation bug caused by pre-existing state pollution)
**Impact on plan:** Necessary for correct test behavior in full-suite run. No scope creep; fixture is entirely within test_main_cli.py.

## Issues Encountered
- AppConfig.niches class attribute is mutable and shared across all tests — test_image_fetcher.py sets it to a single-niche dict without teardown, breaking any subsequent test that expects tien_hiep to exist. Fixed via autouse fixture in test_main_cli.py.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- CLI entry point complete; phase 5 now fully shipped
- Phase 6 Gradio UI calls PipelineRunner.run() identically — no changes needed in runner or main
- Phase 7 watched-folder integration similarly calls PipelineRunner.run() directly
- No blockers for Phase 6

---
*Phase: 05-pipeline-orchestration-cli*
*Completed: 2026-03-05*

## Self-Check: PASSED
- FOUND: main.py
- FOUND: tests/unit/test_main_cli.py
- FOUND: tests/fixtures/sample_script.txt
- FOUND: 05-02-SUMMARY.md
- FOUND commit: 3613d59 (RED — failing tests)
- FOUND commit: 3b07a59 (GREEN — main.py implementation)
