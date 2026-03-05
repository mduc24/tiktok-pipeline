---
phase: 04-video-composition
plan: 01
subsystem: video
tags: [ffmpeg, compositor, h264, aac, tts, music-mix, tempfile, tdd]

# Dependency graph
requires:
  - phase: 01-foundation
    provides: pipeline/ffmpeg.py (run_ffmpeg, FFmpegError, FFMPEG_BIN), pipeline/models.py (SlideAssets, PipelineResult)
  - phase: 02-asset-layer
    provides: SlideAssets with image_path and audio_path (actual MP3 files on disk)
  - phase: 03-script-layer
    provides: slide text that drives TTS generation → audio_path in SlideAssets
provides:
  - Compositor class in pipeline/compositor.py with compose() method
  - _probe_audio_duration() module-level ffprobe helper
  - SLIDE_TAIL_PADDING = 0.3 module-level constant
  - Two-stage FFmpeg video assembly: per-slide .ts segment + concat+amix final pass
  - 12-test TDD suite in tests/unit/test_compositor.py
affects:
  - 04-02 (slide thumbnail export — will call Compositor.compose())
  - 05-pipeline-runner (PipelineRunner feeds SlideAssets to Compositor)
  - 06-ui (UI triggers PipelineRunner which calls Compositor)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - TDD two-commit flow (RED failing stubs → GREEN implementation)
    - Two-stage FFmpeg strategy (per-slide .ts segment → concat demuxer → final pass)
    - ffprobe for audio duration (never SlideAssets.duration_seconds which is always 0.0)
    - TemporaryDirectory context manager with pipeline_job_ prefix matching scan_stale_temp_dirs()
    - All FFmpeg calls routed through run_ffmpeg() — no direct subprocess.run for FFmpeg
    - shutil.move() to extract final MP4 from tmp dir before cleanup

key-files:
  created:
    - pipeline/compositor.py
    - tests/unit/test_compositor.py
  modified: []

key-decisions:
  - "filter_complex input indexing: concat.ts is [0], music is [2:a] (because -stream_loop -1 -i music is input 1 but uses stream index 2 after concat video+audio)"
  - "Without music: filter_complex uses only video fade and afade — no amix — confirmed by test_compose_without_music"
  - "Failure path in compose() returns PipelineResult(success=False) rather than raising — caller gets structured error"
  - "SlideAssets.duration_seconds is always 0.0 by design — _probe_audio_duration() is mandatory for correct segment timing"

patterns-established:
  - "All FFmpeg subprocess calls routed through pipeline.ffmpeg.run_ffmpeg() — never subprocess directly for ffmpeg"
  - "Audio duration: always ffprobe, never model field — _probe_audio_duration() is the single source of truth"
  - "Temp dir cleanup: TemporaryDirectory context manager guarantees deletion on both success and exception"

requirements-completed: [PIPE-06]

# Metrics
duration: 2min
completed: 2026-03-05
---

# Phase 4 Plan 01: Video Compositor Summary

**Compositor class assembling H.264 MP4 at 1080x1920/30fps from slide assets using two-stage FFmpeg: per-slide .ts segment encode then concat+amix+fade final pass**

## Performance

- **Duration:** 2 min
- **Started:** 2026-03-05T11:15:02Z
- **Completed:** 2026-03-05T11:17:22Z
- **Tasks:** 2 (TDD: RED + GREEN)
- **Files modified:** 2

## Accomplishments

- Implemented `pipeline/compositor.py` with `Compositor.compose()` and `_probe_audio_duration()` module-level helper
- Two-stage FFmpeg strategy: per-slide .ts segment (libx264 stillimage, AAC 128k, 1080x1920, 30fps) then concat demuxer + optional amix + global fade pass
- Background music mixed at volume=0.15 with fade-out synchronized to video end; music_path=None path produces audio-only TTS output
- TemporaryDirectory with `pipeline_job_{job_id}_` prefix ensures scan_stale_temp_dirs() compatibility and guaranteed cleanup on success and failure
- Full 12-test TDD suite covering all specified behaviors; 88 total tests green

## Task Commits

Each task was committed atomically:

1. **Task 0: Write failing test stubs for Compositor (RED)** - `23ee3b1` (test)
2. **Task 1: Implement Compositor — segment encode, concat, music mix (GREEN)** - `bc74016` (feat)

**Plan metadata:** (docs commit — see below)

_Note: TDD tasks have two commits (test → feat)_

## Files Created/Modified

- `/var/home/grayf/FMI/tiktok-pipeline/pipeline/compositor.py` — Compositor class with compose(), _probe_audio_duration(), SLIDE_TAIL_PADDING
- `/var/home/grayf/FMI/tiktok-pipeline/tests/unit/test_compositor.py` — 12-test TDD suite for PIPE-06

## Decisions Made

- filter_complex uses stream index `[2:a]` for music when `-stream_loop -1 -i music` is input 1 (because concat.ts contributes both video stream [0:v] and audio stream [0:a])
- `compose()` returns `PipelineResult(success=False)` rather than raising on error — caller gets structured result for all paths
- `_probe_audio_duration()` is module-level (not a method) so tests can mock at `pipeline.compositor._probe_audio_duration`

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness

- `Compositor.compose()` is production-ready for plan 04-02 (slide thumbnail export / PipelineResult.slide_paths population)
- `pipeline/compositor.py` is importable; `SLIDE_TAIL_PADDING` and `Compositor` are exported
- Full test coverage means any regression from plan 04-02 changes will be caught immediately

---
*Phase: 04-video-composition*
*Completed: 2026-03-05*

## Self-Check: PASSED

- pipeline/compositor.py: FOUND
- tests/unit/test_compositor.py: FOUND
- 04-01-SUMMARY.md: FOUND
- Commit 23ee3b1 (RED): FOUND
- Commit bc74016 (GREEN): FOUND
