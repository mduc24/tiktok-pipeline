---
phase: 03-script-layer
plan: 01
subsystem: api
tags: [python, pydantic, text-parsing, vietnamese, tdd]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: Slide model from pipeline/models.py
provides:
  - ScriptParser class (pipeline/script.py) with parse() method
  - ScriptError exception class
  - 5 unit tests in tests/unit/test_script_parser.py, all passing
affects:
  - 03-02 (ScriptProvider will call ScriptParser.parse())
  - 06-ui (pipeline runner uses ScriptParser to convert Gemini output to slides)

# Tech tracking
tech-stack:
  added: []
  patterns: [TDD red-green cycle, paragraph-boundary text splitting on "\n\n", soft warning via logging.warning for short slides]

key-files:
  created:
    - pipeline/script.py
    - tests/unit/test_script_parser.py
  modified: []

key-decisions:
  - "Blank paragraphs stripped before count check — whitespace-only splits produce no slides"
  - "ValueError messages include literal count and bound word so tests can assert 'minimum'/'maximum' substrings"
  - "Soft word-count guard uses logger.warning (not raise) — fragment detection without crashing"

patterns-established:
  - "Parse pattern: split on delimiter, strip, filter, validate count, map to model objects with enumerate()"
  - "TDD flow: NotImplementedError stub → RED commit → full implementation → GREEN commit"

requirements-completed: [PIPE-01]

# Metrics
duration: 4min
completed: 2026-03-05
---

# Phase 3 Plan 01: ScriptParser Summary

**ScriptParser class that splits Vietnamese script text on paragraph boundaries into a validated 8-15 Slide list, with soft word-count warnings via logging**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-05T12:15:23Z
- **Completed:** 2026-03-05T12:19:10Z
- **Tasks:** 2 (TDD: RED + GREEN)
- **Files modified:** 2

## Accomplishments

- Created `pipeline/script.py` with `ScriptParser` class, `ScriptError` exception, and `MIN_SLIDES`/`MAX_SLIDES` constants
- `parse()` splits on `\n\n`, strips blank paragraphs, enforces 8-15 slide count, returns indexed Slide objects
- Soft guard logs WARNING for slides with fewer than 5 words without raising
- 5 unit tests written, all passing; full suite still green at 69 tests

## Task Commits

Each task was committed atomically:

1. **Task 1: Write failing ScriptParser tests and create module stub** - `02e786e` (test)
2. **Task 2: Implement ScriptParser to turn tests green** - `3ac88e0` (feat)

_Note: TDD tasks have two commits (test stub RED → feat implementation GREEN)_

## Files Created/Modified

- `/var/home/grayf/FMI/tiktok-pipeline/pipeline/script.py` - ScriptParser class with parse(), ScriptError exception, MIN_SLIDES=8/MAX_SLIDES=15 constants, logging soft guard
- `/var/home/grayf/FMI/tiktok-pipeline/tests/unit/test_script_parser.py` - 5 unit tests covering valid input, too-few, too-many, blank paragraph filtering, and sequential index assertion

## Decisions Made

- Blank paragraphs stripped before count check — whitespace-only entries between real paragraphs should not count toward the slide total
- ValueError messages include the literal count and the bound word ("minimum"/"maximum") so test assertions are readable and the error is user-friendly
- Soft word-count guard uses `logger.warning` rather than raising — a short paragraph is a content quality hint, not a fatal error

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `ScriptParser` is complete and tested; Plan 03-02 (ScriptProvider) can call `ScriptParser.parse()` directly on Gemini-returned text
- No blockers. The interface (`from pipeline.script import ScriptParser, ScriptError`) is stable

---
*Phase: 03-script-layer*
*Completed: 2026-03-05*
