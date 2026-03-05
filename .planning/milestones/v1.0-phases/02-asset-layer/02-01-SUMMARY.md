---
phase: 02-asset-layer
plan: "01"
subsystem: api
tags: [httpx, pexels, pollinations, image-fetching, retry, cache, tdd, pytest-asyncio]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: AppConfig, CacheManager, Slide/SlideAssets models, NicheConfig, require_key()
provides:
  - ImageFetcher class routing slides to Pexels or Pollinations.ai
  - fetch_pexels_pool() for batch photo fetching before per-slide calls
  - fetch_for_slide() with SHA-256 cache integration and 3-attempt retry
  - get_fallback_path() returning assets/fallbacks/{niche}.png
  - AppConfig.assets_dir and AppConfig.pollinations_api_key config fields
affects: [03-audio-layer, 04-video-render, 05-pipeline-runner]

# Tech tracking
tech-stack:
  added: [httpx==0.28.1, pytest-asyncio==0.24.0, aiofiles==25.1.0]
  patterns:
    - Shared httpx.AsyncClient passed in from caller (not created per-slide)
    - SHA-256 cache key from json.dumps({"url": ..., "params": ...}, sort_keys=True)
    - Caller-owned used_ids set for Pexels pool deduplication
    - BACKOFF_DELAYS = [1.0, 2.0, 4.0] module-level constant for retry timing
    - Guard-clause early-return when optional API key absent (no retries, no network)

key-files:
  created:
    - pipeline/assets.py
    - tests/unit/test_image_fetcher.py
  modified:
    - pipeline/config.py
    - pytest.ini

key-decisions:
  - "gen.pollinations.ai is the live endpoint; image.pollinations.ai is dead (HTTP 530) — verified 2026-03-05"
  - "Pexels pool exhaustion cycles from index 0 (allow reuse) per RESEARCH.md open question resolution"
  - "Pollinations API key is optional — absent key returns None immediately with no retries"
  - "httpx.AsyncClient is passed in from caller to enable one shared client per fetch_all() job"
  - "Cache key uses URL + params (not image bytes) so lookups happen before any HTTP call"

patterns-established:
  - "Route by NicheConfig.image_source: 'pexels' -> Pexels API, 'pollinations' -> Pollinations.ai"
  - "All async methods accept httpx.AsyncClient as parameter — never instantiated inside class methods"
  - "Retry uses enumerate(BACKOFF_DELAYS) with asyncio.sleep between attempts, logs error after last failure"

requirements-completed: [PIPE-02, PIPE-03, IMAG-01, IMAG-02, IMAG-03, RELI-03]

# Metrics
duration: 3min
completed: 2026-03-05
---

# Phase 2 Plan 01: ImageFetcher Summary

**ImageFetcher routing selfhelp slides to Pexels large2x URLs and tien_hiep/ngon_tinh slides to gen.pollinations.ai with SHA-256 caching, 3-attempt exponential backoff, and static fallback paths**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-05T09:56:04Z
- **Completed:** 2026-03-05T09:59:03Z
- **Tasks:** 2 (TDD: RED + GREEN)
- **Files modified:** 4

## Accomplishments

- ImageFetcher class with Pexels and Pollinations routing based on NicheConfig.image_source
- 9 unit tests covering all plan behaviors — cache hits, retry exhaustion, API key guard, pool deduplication
- AppConfig extended with assets_dir and pollinations_api_key for downstream consumers
- pytest-asyncio, httpx, aiofiles installed and pytest.ini updated with asyncio_mode = auto

## Task Commits

Each task was committed atomically:

1. **Task 1: Write test scaffolding for ImageFetcher** - `cf74b8d` (test — TDD RED)
2. **Task 2: Implement ImageFetcher in pipeline/assets.py** - `72b3bb8` (feat — TDD GREEN)

**Plan metadata:** [pending final commit]

_Note: TDD tasks committed as test (RED) then feat (GREEN) per TDD protocol_

## Files Created/Modified

- `pipeline/assets.py` - ImageFetcher class with all public and internal methods
- `pipeline/config.py` - Added AppConfig.assets_dir and AppConfig.pollinations_api_key
- `tests/unit/test_image_fetcher.py` - 9 unit tests covering all IMAG/PIPE/RELI requirements
- `pytest.ini` - Added asyncio_mode = auto for async test support

## Decisions Made

- Used `gen.pollinations.ai` (not `image.pollinations.ai`) — the old domain returns HTTP 530
- Pexels pool exhaustion allows reuse from index 0 (cycles) rather than failing
- Pollinations API key is optional: guard-clause returns None immediately without retries
- httpx.AsyncClient passed in from caller so one client is shared per job (not per slide)
- Cache key derived from request URL + params before any HTTP call, enabling pre-flight cache hits

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Removed invalid patch.dict() on class __dict__ mappingproxy**
- **Found during:** Task 2 (GREEN phase — running tests)
- **Issue:** test_selfhelp_uses_pexels used `patch.dict("pipeline.config.AppConfig.__dict__", ...)` which fails because Python class `__dict__` is a mappingproxy and does not support item deletion
- **Fix:** Removed the `patch.dict` context manager; direct attribute assignment (`AppConfig.pexels_api_key = "..."`) already worked correctly for the test
- **Files modified:** tests/unit/test_image_fetcher.py
- **Verification:** All 9 tests pass after fix
- **Committed in:** 72b3bb8 (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug in test scaffolding)
**Impact on plan:** Minor — test scaffolding had an incorrect mock approach. Fix was a one-line removal with no behavior change.

## Issues Encountered

- `patch.dict` on a class `__dict__` raises `TypeError: 'mappingproxy' object does not support item deletion` in Python 3.12 — resolved by direct attribute assignment (which was already present in the same test)

## User Setup Required

None — no external service configuration required beyond existing `.env` API keys. Pollinations API key is optional; Pexels key required only for selfhelp niche.

## Next Phase Readiness

- ImageFetcher is ready for integration into the pipeline runner
- Phase 3 (audio layer) can proceed independently — no blocking dependencies on assets.py
- Static fallback images at `assets/fallbacks/{niche}.png` must be placed before production use
- Pollinations rate limit behavior remains LOW confidence — validate thresholds during integration testing

## Self-Check: PASSED

- pipeline/assets.py: FOUND
- pipeline/config.py: FOUND
- tests/unit/test_image_fetcher.py: FOUND
- 02-01-SUMMARY.md: FOUND
- Commit cf74b8d (TDD RED): FOUND
- Commit 72b3bb8 (TDD GREEN): FOUND

---
*Phase: 02-asset-layer*
*Completed: 2026-03-05*
