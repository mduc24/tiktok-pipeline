---
phase: 04-video-composition
plan: 02
subsystem: video
tags: [ffmpeg, zipfile, png-export, pipeline-result, tdd]

# Dependency graph
requires:
  - phase: 04-01
    provides: Compositor.compose(), _probe_audio_duration(), run_ffmpeg(), PipelineResult, SlideAssets
provides:
  - Compositor.export_slide_pngs() logic integrated into compose() via FFmpeg -frames:v 1
  - OutputOrganizer class with move() that warns on collision
  - slides.zip bundle of all exported PNGs (zipfile.ZIP_DEFLATED)
  - PipelineResult.slide_paths populated with exported PNG Path objects
affects:
  - 06-ui (download button will reference slides.zip path from PipelineResult)
  - future carousel integration (Facebook/Instagram carousel needs individual PNGs)

# Tech tracking
tech-stack:
  added: [zipfile (stdlib, no new deps)]
  patterns:
    - FFmpeg -frames:v 1 for JPEG-to-PNG conversion (no Pillow dependency)
    - stdlib zipfile.ZipFile with ZIP_DEFLATED for PNG bundling
    - succeeded_assets derived from which .ts segments exist in tmp_dir
    - OutputOrganizer encapsulates atomic move with collision warning

key-files:
  created: []
  modified:
    - pipeline/compositor.py
    - tests/unit/test_compositor.py

key-decisions:
  - "PNG export uses FFmpeg -frames:v 1 exclusively — no Pillow (not installed)"
  - "succeeded_assets determined by checking .ts existence in tmp_dir, not a separate tracking list"
  - "OutputOrganizer.move() warns (not raises) on dst collision — overwrite is correct behavior with -y flag"
  - "Test helper uses 1-based slide indices (range(1, n+1)) to produce slide_01.png naming"

patterns-established:
  - "Stage ordering: segment encode → concat → final pass → MP4 move → PNG export → ZIP"
  - "PNG arcnames use Path.name (filename only) — no path prefix inside ZIP"

requirements-completed: [PIPE-07]

# Metrics
duration: 2min
completed: 2026-03-05
---

# Phase 4 Plan 02: PNG Export and OutputOrganizer Summary

**FFmpeg -frames:v 1 PNG slide export per slide with slides.zip bundle and OutputOrganizer collision-safe move, populating PipelineResult.slide_paths**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-05T11:19:32Z
- **Completed:** 2026-03-05T11:21:45Z
- **Tasks:** 2 (Task 0 RED + Task 1 GREEN)
- **Files modified:** 2

## Accomplishments

- Added `OutputOrganizer` class with `move()` that creates parent dirs and logs a warning (not raises) when the destination already exists
- `Compositor.compose()` now exports each successfully encoded slide as `slide_NN.png` via FFmpeg `-frames:v 1` (no Pillow)
- Creates `slides.zip` in `output_dir` containing all PNGs with their filenames as arcnames
- `PipelineResult.slide_paths` populated with the list of exported PNG `Path` objects
- 5 new TDD tests (PIPE-07) added; all 17 compositor tests pass; full suite 93 passed

## Task Commits

Each task was committed atomically:

1. **Task 0: Add failing test stubs (RED)** - `d03fc42` (test)
2. **Task 1: Implement PNG export, ZIP, OutputOrganizer (GREEN)** - `12377b0` (feat)

_Note: TDD tasks have two commits — RED test stubs followed by GREEN implementation_

## Files Created/Modified

- `pipeline/compositor.py` - Added `OutputOrganizer` class; PNG export loop and `slides.zip` creation inside `_compose_in_tmp()`; `PipelineResult.slide_paths` populated
- `tests/unit/test_compositor.py` - Added 5 PIPE-07 test functions in `TestPNGExportAndZip` class; updated import to include `OutputOrganizer`

## Decisions Made

- PNG export uses FFmpeg `-frames:v 1` exclusively — Pillow is not installed and must not be added
- `succeeded_assets` derived by checking whether the `.ts` segment file exists in `tmp_dir` (rather than maintaining a separate list), keeping the approach data-driven
- `OutputOrganizer.move()` warns then proceeds (overwrites) on collision — consistent with FFmpeg's `-y` overwrite flag philosophy
- Test helper `_run_compose` uses 1-based indices (`range(1, n+1)`) so PNG names start at `slide_01.png` matching real production slide numbering

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test helper slide index off-by-one**
- **Found during:** Task 1 (GREEN test run)
- **Issue:** `_run_compose` created slides with `range(num_slides)` = [0, 1] but assertions checked `slide_01.png` and `slide_02.png` (1-based); `slide_02.png` never created
- **Fix:** Changed to `range(1, num_slides + 1)` so indices are [1, 2] and PNGs are `slide_01.png`, `slide_02.png`
- **Files modified:** `tests/unit/test_compositor.py`
- **Verification:** All 17 tests pass after fix
- **Committed in:** `12377b0` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 — bug in test fixture)
**Impact on plan:** Necessary correction for correct test assertions. No scope creep.

## Issues Encountered

None — aside from the test index fix, plan executed cleanly.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- `Compositor.compose()` is now complete: returns `PipelineResult` with both `video_path` and `slide_paths`
- `slides.zip` available in `output_dir` for Phase 6 UI download button
- Individual PNGs at `slide_NN.png` available for carousel use cases
- Full 17-test TDD suite provides regression safety for Phase 4 Plan 03 and beyond

---
*Phase: 04-video-composition*
*Completed: 2026-03-05*
