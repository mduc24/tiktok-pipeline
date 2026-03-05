---
phase: 02-asset-layer
plan: "02"
subsystem: audio
tags: [edge-tts, vietnamese-tts, async, cache, retry, backoff, pytest-asyncio]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: CacheManager (pipeline/cache.py), AppConfig with niche routing (pipeline/config.py), niches.yaml voice config

provides:
  - AudioGen class (pipeline/audio.py) with async generate() method
  - Voice routing by niche: tien_hiep->NamMinhNeural, ngon_tinh/selfhelp->HoaiMyNeural
  - SHA-256 cache keyed on (text, voice) pair via CacheManager
  - Exponential backoff retry (3x: 1s/2s/4s) returning None on exhaustion
  - 8 unit tests covering all behaviors (test_audio_gen.py)

affects:
  - 02-asset-layer (remaining plans using audio generation)
  - 03-script-generation (slides needing voiceover)
  - 04-video-assembly (audio files as input)
  - 05-pipeline-runner (AudioGen dependency injection)

# Tech tracking
tech-stack:
  added:
    - edge-tts>=6.1 (Vietnamese neural TTS, async API)
    - pytest-asyncio>=0.24 (async test support, asyncio_mode=auto)
  patterns:
    - BACKOFF_DELAYS module constant [1.0, 2.0, 4.0] — consistent retry pattern across phase
    - Voice-inclusive SHA-256 cache key: json.dumps({text, voice}, sort_keys=True)
    - async def generate() — no asyncio.run() inside, safe for Gradio event loop

key-files:
  created:
    - pipeline/audio.py
    - tests/unit/test_audio_gen.py
  modified:
    - pytest.ini (added asyncio_mode = auto)
    - requirements.txt (added edge-tts, pytest-asyncio)

key-decisions:
  - "Cache key includes voice name — SHA-256(json({text,voice})) — prevents cross-niche cache collisions"
  - "generate() returns None after retry exhaustion rather than raising — caller decides to skip the slide"
  - "BACKOFF_DELAYS = [1.0, 2.0, 4.0] module constant mirrors assets.py pattern for phase consistency"
  - "edge-tts and pytest-asyncio added to requirements.txt (Rule 3 — blocking deps)"

patterns-established:
  - "Cache key pattern: json.dumps({field1, field2}, sort_keys=True) -> SHA-256 for multi-field keys"
  - "TDD RED-GREEN: test file committed failing, impl committed passing"
  - "Async TTS wrapper: async def, no asyncio.run(), Gradio-compatible"

requirements-completed: [PIPE-04, RELI-03]

# Metrics
duration: 10min
completed: 2026-03-05
---

# Phase 02 Plan 02: AudioGen Summary

**Vietnamese TTS via edge-tts with niche-based voice routing, voice-inclusive SHA-256 cache, and 3x exponential backoff retry — fully async for Gradio compatibility**

## Performance

- **Duration:** ~10 min
- **Started:** 2026-03-05T09:56:01Z
- **Completed:** 2026-03-05T10:06:00Z
- **Tasks:** 2 (TDD RED + GREEN)
- **Files modified:** 4

## Accomplishments

- AudioGen class with async generate(text, niche, output_path) — resolves voice from niches.yaml, checks cache, calls edge-tts, retries with backoff
- Voice routing verified: tien_hiep uses vi-VN-NamMinhNeural (male); ngon_tinh and selfhelp use vi-VN-HoaiMyNeural (female)
- Cache key includes voice name — same text with different voices gets separate cache entries
- 8 unit tests covering voice routing (3), cache hit/miss (2), key uniqueness (1), retry failure (1), async API contract (1)

## Task Commits

Each task was committed atomically:

1. **Task 1: Write test scaffolding for AudioGen** - `39a02ff` (test — RED)
2. **Task 2: Implement AudioGen in pipeline/audio.py** - `7975f9a` (feat — GREEN)
3. **Chore: requirements.txt update** - `f617211` (chore)

**Plan metadata:** (docs commit follows)

_Note: TDD tasks have two commits — test (RED) then implementation (GREEN)_

## Files Created/Modified

- `pipeline/audio.py` - AudioGen class: async generate(), voice routing, cache integration, retry logic
- `tests/unit/test_audio_gen.py` - 8 unit tests for all AudioGen behaviors
- `pytest.ini` - Added asyncio_mode = auto for pytest-asyncio
- `requirements.txt` - Added edge-tts>=6.1 and pytest-asyncio>=0.24

## Decisions Made

- Cache key must include voice name — SHA-256(json({"text": text, "voice": voice})) prevents a tien_hiep and ngon_tinh slide with identical text from sharing one cache entry
- generate() returns None after all retries rather than raising — upstream caller (PipelineRunner) can decide to skip the slide rather than crash the whole job
- BACKOFF_DELAYS = [1.0, 2.0, 4.0] defined as module constant — matches assets.py pattern for consistency across the asset layer phase

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Added asyncio_mode = auto to pytest.ini**
- **Found during:** Task 1 (test scaffolding)
- **Issue:** pytest.ini lacked asyncio_mode = auto; async tests would not be collected or run
- **Fix:** Added `asyncio_mode = auto` to pytest.ini; verified existing 39 tests still pass
- **Files modified:** pytest.ini
- **Verification:** All 39 prior tests pass after change
- **Committed in:** 39a02ff (Task 1 commit)

**2. [Rule 3 - Blocking] Installed missing edge-tts and pytest-asyncio packages**
- **Found during:** Task 1 (pytest-asyncio) and Task 2 (edge-tts)
- **Issue:** Neither package was installed in the venv; imports failed at collection
- **Fix:** `uv pip install pytest-asyncio edge-tts`; added both to requirements.txt
- **Files modified:** requirements.txt
- **Verification:** All 8 tests pass after installation
- **Committed in:** f617211 (chore commit)

---

**Total deviations:** 2 auto-fixed (both Rule 3 — blocking deps/config)
**Impact on plan:** Both fixes required to run any tests. No scope creep.

## Issues Encountered

- Pre-existing test failure in tests/unit/test_image_fetcher.py::test_selfhelp_uses_pexels (TypeError in unittest.mock) — confirmed present before my changes, logged as out-of-scope, not modified

## User Setup Required

None - no external service configuration required. edge-tts connects to Microsoft servers at runtime with no API key.

## Next Phase Readiness

- AudioGen is dependency-injectable (takes CacheManager in __init__) — ready for PipelineRunner
- Voice routing is data-driven from niches.yaml — adding new niches requires no code change
- Remaining 02-asset-layer plans can import AudioGen from pipeline.audio

---
*Phase: 02-asset-layer*
*Completed: 2026-03-05*

## Self-Check: PASSED

- pipeline/audio.py: FOUND
- tests/unit/test_audio_gen.py: FOUND
- 02-02-SUMMARY.md: FOUND
- Commit 39a02ff (RED tests): FOUND
- Commit 7975f9a (AudioGen impl): FOUND
- Commit f617211 (requirements): FOUND
