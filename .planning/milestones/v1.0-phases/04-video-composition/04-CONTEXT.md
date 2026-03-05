# Phase 4: Video Composition - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Given a complete set of slide assets (images + audio), compose a final H.264 MP4 video (1080x1920, 30fps) and export individual slide PNGs for carousel. This phase does not handle script parsing, image fetching, TTS generation, or the Gradio UI — those are Phases 2, 3, and 6 respectively.

</domain>

<decisions>
## Implementation Decisions

### Slide transitions
- Hard cuts between slides — instant cut from one slide to the next, no crossfade or dissolve
- Fade in from black at video start: 0.3 seconds
- Fade out to black at video end: 0.3 seconds
- No per-slide transitions — clean TikTok-native pacing

### Audio tail padding
- Each slide's video duration = TTS audio duration + 0.3s silence buffer
- Buffer creates natural pacing between slides (voice ends, brief pause, next slide cuts in)
- Implemented as `SLIDE_TAIL_PADDING = 0.3` hardcoded constant in `compositor.py` — visible and easy to tune
- One global setting (not per-niche) — keeps config simple

### Music looping
- FFmpeg `stream_loop -1` flag on the music input — loop the audio stream indefinitely during the mix, trim to video length
- Music always starts from the beginning of the track (deterministic, reproducible output)
- Music fades out over 0.3s at video end to match the video fade-to-black (no jarring audio cut)
- Mix volume: 0.15 (already specified in requirements — locked)

### Temp file strategy and cleanup
- Temp segment files live in system temp dir under `pipeline_job_{job_id}/` prefix — consistent with `scan_stale_temp_dirs()` already in `ffmpeg.py`
- Always clean up temp files using `try/finally` — whether job succeeds or fails. No disk accumulation at 20+ videos/week
- Atomic move: build everything in temp, then `shutil.move()` final MP4 and PNGs to `outputs/YYYY-MM-DD/<niche>/<job-id>/` in one step after successful composition. No partial outputs visible in the output dir if composition fails

### Claude's Discretion
- Exact FFmpeg filter graph structure for fade in/out and music fade
- Naming convention for PNG slide exports (e.g., `slide_01.png`)
- ZIP archive naming and structure for PNG carousel export
- How to handle naming conflicts within the date/niche output dir (unlikely but possible)

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `run_ffmpeg(args, output_file)` (`pipeline/ffmpeg.py`): already validates zero-byte output, raises `FFmpegError` — use for every FFmpeg call in the compositor
- `FFMPEG_BIN` (`pipeline/ffmpeg.py`): resolved at module load via env var or `shutil.which` — import and reuse, don't re-resolve
- `scan_stale_temp_dirs()` (`pipeline/ffmpeg.py`): logs warning for `pipeline_job_*` dirs — temp naming is already established
- `FFmpegError` (`pipeline/ffmpeg.py`): existing error type for FFmpeg failures — raise this, don't define a new one
- `PipelineResult` (`pipeline/models.py`): already has `video_path`, `slide_paths`, `output_dir` — compositor populates these
- `Slide` model (`pipeline/models.py`): has `duration_seconds`, `image_path`, `audio_path` — all inputs compositor needs
- `SlideAssets` (`pipeline/models.py`): has `duration_seconds` — populated by Phase 2 asset fetcher

### Established Patterns
- `uv venv`: all Python commands via `.venv/bin/python3`
- `BACKOFF_DELAYS = [1, 2, 4]` retry pattern: not applicable here (FFmpeg is local, no network)
- Output directory structure: `outputs/YYYY-MM-DD/<niche>/<job-id>/` (decided in Phase 1, locked)
- Module location: `pipeline/compositor.py` (new file) — follows existing pattern of one module per concern

### Integration Points
- `Compositor` will be instantiated and called by `PipelineRunner` (to be built in Phase 5)
- Inputs: list of `Slide` objects with `image_path`, `audio_path`, `duration_seconds` + `music_path: Path | None` from `AssetFetcher`
- Outputs: populates `PipelineResult.video_path` and `PipelineResult.slide_paths`
- Music path comes from `AssetFetcher.fetch_all()` (Phase 2) — can be `None` if music file missing; compositor handles gracefully (no music = no mix, job continues)

</code_context>

<specifics>
## Specific Ideas

No specific references or "I want it like X" moments — open to standard FFmpeg composition patterns.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 04-video-composition*
*Context gathered: 2026-03-05*
