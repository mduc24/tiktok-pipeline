---
phase: 03-script-layer
plan: 02
subsystem: api
tags: [python, google-genai, gemini, vietnamese, tdd, retry, exponential-backoff]

# Dependency graph
requires:
  - phase: 03-script-layer plan 01
    provides: ScriptParser.parse(), ScriptError from pipeline/script.py
  - phase: 01-foundation
    provides: AppConfig.gemini_api_key, require_key() from pipeline/config.py
provides:
  - ScriptProvider class (pipeline/script.py) with provide() and provide_from_file() methods
  - NICHE_SYSTEM_PROMPTS dict (tien_hiep, ngon_tinh, selfhelp)
  - GEMINI_MODEL = "gemini-2.0-flash" constant
  - _is_retriable() helper for Gemini ClientError classification
  - 7 unit tests in tests/unit/test_script_provider.py, all passing
  - google-genai>=1.66 in requirements.txt
affects:
  - 03-03 (PipelineRunner calls ScriptProvider.provide() or provide_from_file())
  - 06-ui (Gradio wires niche/topic/file inputs to ScriptProvider)

# Tech tracking
tech-stack:
  added: [google-genai>=1.66]
  patterns: [TDD red-green cycle, exponential backoff retry (BACKOFF_DELAYS=[1.0,2.0,4.0]), synchronous time.sleep in retry loop, require_key patched in tests to avoid env-var dependency]

key-files:
  created:
    - tests/unit/test_script_provider.py
  modified:
    - pipeline/script.py
    - requirements.txt

key-decisions:
  - "require_key patched in unit tests (not AppConfig) — cleanest isolation without monkeypatching class attributes"
  - "genai.Client instantiated inside provide() on each call — matches Gemini SDK pattern, no shared client state"
  - "Non-retriable errors (403, etc.) raise ScriptError immediately without sleeping — correct for auth/permission failures"

patterns-established:
  - "Retry pattern: enumerate(BACKOFF_DELAYS, start=1), check attempt==len(BACKOFF_DELAYS) for exhaustion, time.sleep(delay) between attempts"
  - "Mock pattern: patch pipeline.script.genai + pipeline.script.require_key + pipeline.script.time.sleep for full isolation"
  - "Niche validation in __init__ with ValueError — fail fast before any API call"

requirements-completed: [SCRP-01]

# Metrics
duration: 8min
completed: 2026-03-05
---

# Phase 3 Plan 02: ScriptProvider Summary

**ScriptProvider wrapping ScriptParser with Gemini auto mode (429/token-limit retry, BACKOFF_DELAYS=[1s,2s,4s]) and UTF-8 file manual mode, covering 3 Vietnamese niches via niche-specific system prompts**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-03-05T10:37:58Z
- **Completed:** 2026-03-05T10:45:59Z
- **Tasks:** 2 (TDD: RED + GREEN)
- **Files modified:** 3

## Accomplishments

- Added `ScriptProvider` class to `pipeline/script.py` with `provide()` (Gemini auto mode) and `provide_from_file()` (manual file mode)
- Auto mode retries on `ClientError` code 429 (ResourceExhausted) or code 400 with "token" in message, using synchronous `time.sleep` backoff `[1.0, 2.0, 4.0]`
- Non-retriable errors (403, etc.) raise `ScriptError` immediately without retrying
- `None` response.text raises `ScriptError` to surface safety filter blocks
- Manual mode reads UTF-8 .txt files with no Gemini client instantiation
- `NICHE_SYSTEM_PROMPTS` covers all 3 production niches: `tien_hiep`, `ngon_tinh`, `selfhelp`
- 7 unit tests written and passing; full suite green at 76 tests (no regressions)
- `google-genai>=1.66` added to `requirements.txt`

## Task Commits

Each task was committed atomically:

1. **Task 1: Write failing ScriptProvider tests and install google-genai** - `0c52cec` (test)
2. **Task 2: Implement ScriptProvider to turn tests green** - `c75ce95` (feat)

_Note: TDD tasks have two commits (test RED → feat implementation GREEN)_

## Files Created/Modified

- `/var/home/grayf/FMI/tiktok-pipeline/pipeline/script.py` - Added ScriptProvider class, NICHE_SYSTEM_PROMPTS, GEMINI_MODEL, BACKOFF_DELAYS, _is_retriable(); updated imports (time, google.genai, types, errors, AppConfig, require_key)
- `/var/home/grayf/FMI/tiktok-pipeline/tests/unit/test_script_provider.py` - 7 unit tests covering: auto mode Gemini call, 429 retry, exhaustion after 3 attempts, non-retriable 403, empty response, manual file read, and UTF-8 Vietnamese character preservation
- `/var/home/grayf/FMI/tiktok-pipeline/requirements.txt` - Added `google-genai>=1.66`

## Decisions Made

- `require_key` is patched in unit tests (not AppConfig) — this is the cleanest isolation approach; patching the function where it is used avoids touching class-level attributes
- `genai.Client` is instantiated inside `provide()` on each call — consistent with Gemini SDK docs, avoids shared state across test cases
- Non-retriable errors raise ScriptError immediately without sleeping — auth/permission failures should not trigger backoff delays
- Test assertion for `model` arg uses local variable to avoid Python operator-precedence pitfall with inline `or` and ternary

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] Added require_key mock to all auto mode tests**
- **Found during:** Task 2 (GREEN phase, first test run)
- **Issue:** `require_key("GEMINI_API_KEY", AppConfig.gemini_api_key)` raises `RuntimeError` before the mocked `genai.Client` is reached, because `GEMINI_API_KEY` is not set in the test environment. The plan's patch strategy (`patch("pipeline.script.genai")`) alone was insufficient.
- **Fix:** Added `patch("pipeline.script.require_key", return_value="dummy-api-key")` to all 5 auto mode tests. Also fixed a Python operator-precedence bug in the model assertion expression.
- **Files modified:** tests/unit/test_script_provider.py
- **Verification:** All 7 tests pass after fix; manual mode tests unaffected (no require_key call)
- **Committed in:** c75ce95 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 2 - missing test isolation)
**Impact on plan:** Fix necessary for test correctness in environments without GEMINI_API_KEY. No scope creep.

## Issues Encountered

None beyond the test isolation issue documented above.

## User Setup Required

None - no new external service configuration required. `GEMINI_API_KEY` was already listed as a required env var in `.env` from Phase 1.

## Next Phase Readiness

- `ScriptProvider` is complete and tested; Plan 03-03 (PipelineRunner) can call `ScriptProvider(niche).provide(topic)` or `ScriptProvider(niche).provide_from_file(path)` directly
- Interface is stable: `from pipeline.script import ScriptProvider, ScriptParser, ScriptError`
- All exports as specified in plan frontmatter: `ScriptParser`, `ScriptProvider`, `ScriptError`

---
*Phase: 03-script-layer*
*Completed: 2026-03-05*
