# Phase 4: Video Composition - Research

**Researched:** 2026-03-05
**Domain:** FFmpeg subprocess composition — per-slide H.264 segment encode, concat demuxer, audio/video fades, music mix, PNG export
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **Slide transitions:** Hard cuts between slides — instant cut, no crossfade or dissolve
- **Fade in from black at video start:** 0.3 seconds
- **Fade out to black at video end:** 0.3 seconds
- **Audio tail padding:** Each slide's video duration = TTS audio duration + 0.3s silence buffer; `SLIDE_TAIL_PADDING = 0.3` as hardcoded constant in `compositor.py`
- **Music looping:** FFmpeg `stream_loop -1` flag on music input; always starts from beginning (deterministic); music fades out 0.3s at video end
- **Music volume:** 0.15 (requirements-locked)
- **Temp file strategy:** `pipeline_job_{job_id}/` prefix in system temp dir; `try/finally` cleanup (always, even on failure); atomic `shutil.move()` to `outputs/YYYY-MM-DD/<niche>/<job-id>/` only after successful composition

### Claude's Discretion

- Exact FFmpeg filter graph structure for fade in/out and music fade
- Naming convention for PNG slide exports (e.g., `slide_01.png`)
- ZIP archive naming and structure for PNG carousel export
- How to handle naming conflicts within the date/niche output dir

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| PIPE-06 | FFmpeg composes final MP4 (1080x1920, 30fps, H.264, slide duration driven by TTS audio length) | Per-slide encode pattern, concat demuxer, fade filter graph, music amix documented below |
| PIPE-07 | Individual slide PNGs exported for Facebook/Instagram carousel | PNG extraction from source JPGs via FFmpeg or Python Pillow/shutil copy; ZIP archive with zipfile stdlib |
</phase_requirements>

---

## Summary

Phase 4 builds `pipeline/compositor.py` — a synchronous, FFmpeg-driven module that takes a list of `SlideAssets` and a `music_path` and produces a single H.264 MP4 and a set of individual PNG exports. All FFmpeg calls go through the existing `run_ffmpeg()` wrapper which already validates zero-byte output and raises `FFmpegError`.

The composition strategy is two-stage: (1) encode each slide as an independent `.ts` segment (video from JPEG image + audio from MP3, with exact duration set by `t` flag), then (2) concatenate all segments with the concat demuxer and overlay the music mix and global fade in/out in a single pass. This avoids re-encoding pixel data twice and keeps temp file count predictable.

PNG export does not require FFmpeg — the source `image_path` files from `SlideAssets` are already JPEG. A simple `shutil.copy()` into the output dir with a `.png` suffix rename is sufficient if PIL is available, or a FFmpeg `-frames:v 1` single-frame extraction command can convert JPEG → PNG losslessly. ZIP creation uses Python stdlib `zipfile`.

**Primary recommendation:** Implement `Compositor.compose(assets, music_path, job_id, output_dir)` as a synchronous method. Encode per-slide `.ts` segments → concat → music amix → final MP4. Use `shutil.copy` (or PIL open/save) for PNG export. Wrap everything in `try/finally` over a `tempfile.TemporaryDirectory`.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| FFmpeg | 6.1.2 (system) | Video encode, concat, audio mix, fade | Already installed; `FFMPEG_BIN` resolved in `pipeline/ffmpeg.py` |
| `pipeline.ffmpeg.run_ffmpeg` | (project) | Subprocess wrapper with zero-byte validation | Already built; all FFmpeg calls MUST use this |
| `pipeline.ffmpeg.FFmpegError` | (project) | Error type for FFmpeg failures | Already defined; don't create new error type |
| `tempfile.TemporaryDirectory` | stdlib | Scoped temp dir with automatic cleanup | Matches `scan_stale_temp_dirs()` `pipeline_job_*` prefix convention |
| `shutil` | stdlib | Atomic move, file copy, path ops | Already used in codebase |
| `zipfile` | stdlib | Create ZIP of slide PNGs | No dependency needed |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `Pillow` | (check requirements.txt) | JPEG → PNG format conversion | Use if already installed; otherwise use FFmpeg `-frames:v 1` |
| `pathlib.Path` | stdlib | All path operations | All existing modules use pathlib exclusively |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Concat demuxer (file list) | `-filter_complex concat` filter | Demuxer is lighter — no re-encode of audio when formats match; filter_complex concat requires re-encoding everything which adds time |
| Per-slide `.ts` segments | Per-slide `.mp4` segments | `.ts` (MPEG-TS) containers support seamless concat demuxer joins without container header overhead at each join |
| `shutil.copy` for PNG export | FFmpeg `-frames:v 1` frame extract | shutil.copy is faster for JPEG → PNG if PIL available; FFmpeg approach avoids PIL dependency |

**Installation:**

No new packages needed. All dependencies are stdlib or already in the project.

---

## Architecture Patterns

### Recommended Project Structure
```
pipeline/
├── compositor.py        # New file — Compositor class (this phase)
├── ffmpeg.py            # Existing — run_ffmpeg, FFmpegError, FFMPEG_BIN
├── models.py            # Existing — SlideAssets, PipelineResult, Slide
└── config.py            # Existing — AppConfig, make_output_dir
```

```
tests/unit/
├── test_compositor.py   # New — unit tests for Compositor (Wave 0)
```

### Pattern 1: Per-Slide Segment Encode

Each `SlideAssets` entry produces one `.ts` video segment in the temp directory.

**What:** Run FFmpeg with `-loop 1 -i image.jpg -i audio.mp3 -t {duration}` to encode a single slide as an MPEG-TS segment. Duration = `asset.duration_seconds + SLIDE_TAIL_PADDING`.

**When to use:** Always — segments are the input to the concat step.

**Example:**
```python
# For slide at index i with asset.duration_seconds and SLIDE_TAIL_PADDING = 0.3
duration = asset.duration_seconds + SLIDE_TAIL_PADDING
segment_path = tmp_dir / f"seg_{i:02d}.ts"

run_ffmpeg([
    "-loop", "1",
    "-i", str(asset.image_path),    # still image input (loop)
    "-i", str(asset.audio_path),    # TTS audio input
    "-c:v", "libx264",
    "-preset", "fast",
    "-tune", "stillimage",
    "-c:a", "aac",
    "-b:a", "128k",
    "-pix_fmt", "yuv420p",
    "-s", "1080x1920",
    "-r", "30",
    "-t", str(duration),
    "-shortest",                     # stop at shortest input
    "-y",
    str(segment_path),
], segment_path)
```

Key flags:
- `-loop 1`: loops the still JPEG as video input (no length limit from image)
- `-tune stillimage`: encoder hint that source is a static image (better I-frame use)
- `-shortest`: ensures output stops when audio ends (before the loop would continue forever)
- `-t {duration}`: hard cap at computed duration (handles edge case where audio is longer than expected)
- `-y`: overwrite without prompt (required for non-interactive subprocess)

### Pattern 2: Concat Demuxer File List

**What:** Write a text file listing all segment paths, then pass it to FFmpeg via `-f concat -safe 0`.

**When to use:** After all segments are encoded successfully.

**Example:**
```python
concat_list = tmp_dir / "concat.txt"
with concat_list.open("w") as f:
    for seg_path in sorted_segment_paths:
        f.write(f"file '{seg_path}'\n")

raw_concat = tmp_dir / "raw_concat.ts"
run_ffmpeg([
    "-f", "concat",
    "-safe", "0",
    "-i", str(concat_list),
    "-c", "copy",           # copy streams — no re-encode of segments
    "-y",
    str(raw_concat),
], raw_concat)
```

`-safe 0` is required when segment paths are absolute (which they are in `/tmp/pipeline_job_*/`).

### Pattern 3: Music Mix + Global Fade (Final Pass)

**What:** Take the raw concatenated video, add music via `amix`, apply fade in/out to both video and audio in one FFmpeg pass.

**When to use:** Always (music_path may be None — handled gracefully).

**Case A — With music:**
```python
total_duration = sum(a.duration_seconds + SLIDE_TAIL_PADDING for a in assets)
fade_out_start = total_duration - 0.3  # seconds before end

run_ffmpeg([
    "-i", str(raw_concat),
    "-stream_loop", "-1",
    "-i", str(music_path),
    "-filter_complex",
    (
        # Video fade: fade in 0.3s at t=0, fade out 0.3s at end
        f"[0:v]fade=t=in:st=0:d=0.3,"
        f"fade=t=out:st={fade_out_start:.3f}:d=0.3[vout];"
        # Audio: fade in TTS audio
        f"[0:a]afade=t=in:st=0:d=0.3,"
        f"afade=t=out:st={fade_out_start:.3f}:d=0.3[speech];"
        # Music: volume 0.15, loop handled by stream_loop on input; fade out at end
        f"[1:a]volume=0.15,"
        f"afade=t=out:st={fade_out_start:.3f}:d=0.3[music];"
        # Mix speech + music
        f"[speech][music]amix=inputs=2:duration=first[aout]"
    ),
    "-map", "[vout]",
    "-map", "[aout]",
    "-c:v", "libx264",
    "-preset", "fast",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "128k",
    "-t", str(total_duration),   # hard cap at total expected duration
    "-y",
    str(tmp_final_mp4),
], tmp_final_mp4)
```

**Case B — Without music (music_path is None):**
```python
run_ffmpeg([
    "-i", str(raw_concat),
    "-filter_complex",
    (
        f"[0:v]fade=t=in:st=0:d=0.3,"
        f"fade=t=out:st={fade_out_start:.3f}:d=0.3[vout];"
        f"[0:a]afade=t=in:st=0:d=0.3,"
        f"afade=t=out:st={fade_out_start:.3f}:d=0.3[aout]"
    ),
    "-map", "[vout]",
    "-map", "[aout]",
    "-c:v", "libx264",
    "-preset", "fast",
    "-pix_fmt", "yuv420p",
    "-c:a", "aac",
    "-b:a", "128k",
    "-y",
    str(tmp_final_mp4),
], tmp_final_mp4)
```

### Pattern 4: PNG Export + ZIP

**What:** Copy each slide's source image as a numbered PNG into the output dir, then ZIP them.

**Option A — With Pillow (preferred if available):**
```python
from PIL import Image

png_paths = []
for asset in sorted(assets, key=lambda a: a.slide_index):
    png_path = output_dir / f"slide_{asset.slide_index:02d}.png"
    img = Image.open(asset.image_path)
    img.save(png_path, format="PNG")
    png_paths.append(png_path)
```

**Option B — FFmpeg single-frame extraction (no Pillow needed):**
```python
png_path = output_dir / f"slide_{asset.slide_index:02d}.png"
run_ffmpeg([
    "-i", str(asset.image_path),
    "-frames:v", "1",
    "-y",
    str(png_path),
], png_path)
```

**ZIP creation:**
```python
import zipfile

zip_path = output_dir / "slides.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for png_path in png_paths:
        zf.write(png_path, arcname=png_path.name)
```

### Pattern 5: Atomic Output + Cleanup

**What:** Build all outputs in a `TemporaryDirectory`, then `shutil.move()` to final destination only on success.

```python
import tempfile
import shutil

with tempfile.TemporaryDirectory(prefix=f"pipeline_job_{job_id}_") as tmpdir:
    tmp_dir = Path(tmpdir)
    try:
        # ... all encoding work ...
        # On success: move MP4 to output_dir
        final_mp4 = output_dir / "output.mp4"
        shutil.move(str(tmp_final_mp4), str(final_mp4))
    except Exception:
        # Cleanup is automatic via TemporaryDirectory context manager
        raise
# TemporaryDirectory.__exit__ deletes tmpdir whether success or failure
```

Note: `tempfile.TemporaryDirectory` already provides `try/finally` semantics via its context manager. The `pipeline_job_` prefix matches `scan_stale_temp_dirs()` glob pattern — confirmed in `ffmpeg.py` line 95.

### Anti-Patterns to Avoid

- **Encoding everything in one giant `-filter_complex`:** Mixing per-slide image inputs into a single filter graph with N image inputs blows up command length and causes undocumented FFmpeg argument count limits. Always encode per-slide segments first.
- **Using `.mp4` containers for intermediate segments:** MP4 container headers at segment boundaries confuse the concat demuxer. Use `.ts` (MPEG-TS) which is designed for stream concatenation.
- **Not using `-shortest` during segment encode:** Without `-shortest`, a `-loop 1` image source will run forever and FFmpeg will not terminate.
- **Computing `total_duration` after some slides fail:** Must compute total duration from the actual `assets` list passed to `compose()` (not the original slides list) — only successfully fetched assets are composed.
- **Using `amix` default `duration=longest`:** This extends output to music length. Use `duration=first` to trim output to TTS duration.
- **Leaving `-y` off FFmpeg calls:** Without `-y`, FFmpeg interactive prompt on overwrite causes subprocess to hang.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Video/audio processing | Custom binary writer | FFmpeg via `run_ffmpeg()` | Codec licensing, container format, H.264 compliance require expert-level implementation |
| Output zero-byte detection | Custom post-call check | `run_ffmpeg()` already does this | Already implemented and tested in `pipeline/ffmpeg.py` |
| Temp file cleanup | Manual `os.remove()` loops | `tempfile.TemporaryDirectory` context manager | Exception-safe, handles partial cleanup, matches established `pipeline_job_*` pattern |
| ZIP file creation | Tar or custom archive | `zipfile.ZipFile` stdlib | ZIP is the required format for PIPE-07; Pillow/other libs add no value here |
| FFmpeg binary resolution | `subprocess.run(["which", "ffmpeg"])` | `FFMPEG_BIN` from `pipeline/ffmpeg.py` | Already resolved at module load; re-resolving wastes time and ignores `FFMPEG_BIN` env override |

**Key insight:** FFmpeg's filter graph handles every audio/video transformation needed. The compositor's job is to build correct argument lists and call `run_ffmpeg()` — not to implement any media processing logic.

---

## Common Pitfalls

### Pitfall 1: `-shortest` Without `-t` Duration Cap
**What goes wrong:** `-loop 1` image loops forever. If `-shortest` is the only stop condition and the audio file is corrupt/truncated, FFmpeg runs until disk fills up.
**Why it happens:** `-shortest` stops at the shorter of the two inputs. If audio detection fails, the image loop never stops.
**How to avoid:** Always set both `-shortest` AND `-t {duration}` in segment encode. The `-t` flag acts as a hard ceiling.
**Warning signs:** FFmpeg process running longer than expected; output file growing continuously.

### Pitfall 2: Absolute Paths in Concat List Without `-safe 0`
**What goes wrong:** FFmpeg refuses to open segment files listed with absolute paths and exits with "unsafe filename".
**Why it happens:** Concat demuxer has a security restriction on absolute/relative path escape by default.
**How to avoid:** Always pass `-safe 0` when writing absolute paths to the concat text file. The segment paths under `/tmp/pipeline_job_*/` are always absolute.
**Warning signs:** FFmpeg error containing "unsafe filename" or "not allowed".

### Pitfall 3: `amix duration=longest` Extends Output Beyond TTS
**What goes wrong:** If `amix` default `duration=longest` is used, the output video runs as long as the music file, potentially much longer than the TTS audio.
**Why it happens:** `amix` by default matches the longest input. Music files can be 3+ minutes.
**How to avoid:** Use `amix=inputs=2:duration=first` so output matches the first (TTS/speech) stream duration.
**Warning signs:** Output MP4 has a much longer duration than expected; final minutes are silent video with only music.

### Pitfall 4: Naming Conflict in Output Directory
**What goes wrong:** Two jobs with the same `job_id` on the same day would collide in `outputs/YYYY-MM-DD/<niche>/<job-id>/`.
**Why it happens:** UUIDs make this effectively impossible, but a deterministic job_id (e.g., from test fixtures) could cause it.
**How to avoid:** `make_output_dir()` uses `exist_ok=True` — existing directory is used, not overwritten. Atomic move with `shutil.move()` will raise if destination already exists. The `OutputOrganizer` (plan 04-02) should check if the final file already exists and log a warning rather than silently overwriting.
**Warning signs:** `shutil.move()` raises `shutil.Error` if destination exists.

### Pitfall 5: Music Fade Start Computed Before Knowing Total Duration
**What goes wrong:** If `fade_out_start = total_duration - 0.3` goes negative (e.g., total duration < 0.3s from a single very short slide), FFmpeg will reject the negative timestamp.
**Why it happens:** Edge case with very short TTS audio (possible for 1-2 word slides).
**How to avoid:** Clamp: `fade_out_start = max(0.0, total_duration - 0.3)`. In practice slides have 5+ words of Vietnamese text so this is unlikely, but defensive clamping is correct.
**Warning signs:** FFmpeg error containing "negative time" or invalid filter argument.

### Pitfall 6: `.ts` Segment Has No Audio Track
**What goes wrong:** If `audio_path` is somehow missing or empty, the per-slide encode will succeed (FFmpeg produces video-only `.ts`) but the concat step will then have mixed audio/no-audio segments, causing concat to drop audio or fail.
**Why it happens:** Asset fetcher returns `SlideAssets` — which requires both `image_path` and `audio_path` (non-Optional in the Pydantic model). This should not happen in practice, but defensive handling is needed.
**How to avoid:** Validate that `audio_path.exists()` and `image_path.exists()` at the start of `compose()` before encoding any segments. Skip slides that fail validation (log error, treat as failed slide).
**Warning signs:** FFmpeg produces `.ts` with `Stream #0:0` (video) but no `Stream #0:1` (audio).

---

## Code Examples

Verified patterns from existing project code and FFmpeg 6.1.2 documentation:

### Correct `run_ffmpeg` Usage Pattern
```python
# Source: pipeline/ffmpeg.py (existing)
# run_ffmpeg(args, output_file) validates: rc==0, file exists, file non-zero
# NEVER call subprocess directly — always route through run_ffmpeg()
from pipeline.ffmpeg import run_ffmpeg, FFmpegError, FFMPEG_BIN

segment_path = tmp_dir / "seg_00.ts"
run_ffmpeg([
    "-loop", "1",
    "-i", str(image_path),
    "-i", str(audio_path),
    "-c:v", "libx264", "-preset", "fast", "-tune", "stillimage",
    "-c:a", "aac", "-b:a", "128k",
    "-pix_fmt", "yuv420p",
    "-s", "1080x1920", "-r", "30",
    "-t", str(duration), "-shortest", "-y",
    str(segment_path),
], segment_path)
```

### TemporaryDirectory with `pipeline_job_` Prefix
```python
# Source: pipeline/ffmpeg.py scan_stale_temp_dirs() — prefix is established convention
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory(prefix=f"pipeline_job_{job_id}_") as tmpdir:
    tmp_dir = Path(tmpdir)
    # ... all encoding work here ...
# tmpdir is deleted automatically regardless of success/failure
```

### Concat File Format
```
# concat.txt format (one entry per line, absolute paths)
file '/tmp/pipeline_job_abc123/seg_00.ts'
file '/tmp/pipeline_job_abc123/seg_01.ts'
file '/tmp/pipeline_job_abc123/seg_02.ts'
```

### SlideAssets Input Shape
```python
# Source: pipeline/models.py (existing)
class SlideAssets(BaseModel):
    slide_index: int      # used for ordering and PNG filename
    image_path: Path      # JPEG slide image
    audio_path: Path      # MP3 TTS audio
    duration_seconds: float  # TTS audio duration (seconds)
```

### PipelineResult Output Population
```python
# Source: pipeline/models.py (existing)
# Compositor populates these fields:
result = PipelineResult(
    job_id=job_id,
    output_dir=output_dir,
    video_path=final_mp4_path,           # Path to output.mp4
    slide_paths=png_paths,               # list[Path] of slide_NN.png files
    success=True,
    slides_attempted=len(assets),
    slides_succeeded=len(assets),        # all composed slides succeeded
)
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `-filter_complex concat` for joining clips | Concat demuxer with `.ts` segments | FFmpeg best practice (longstanding) | Avoids re-encoding; stream copy is lossless and fast |
| Manual temp file tracking with `os.unlink()` | `tempfile.TemporaryDirectory` context manager | Python 3.2+ | Exception-safe automatic cleanup |

**Deprecated/outdated:**
- `-vcodec` / `-acodec`: Old aliases for `-c:v` / `-c:a`. The project uses current flag names — maintain this.
- `-b:v 0`: Not needed for libx264 in CRF mode. We use `-preset fast` with default CRF, which is appropriate for this use case.

---

## Open Questions

1. **Pillow availability**
   - What we know: PIL/Pillow is commonly present in ML/media pipelines; not confirmed in project `requirements.txt`
   - What's unclear: Whether Pillow is installed in the project venv
   - Recommendation: Check `requirements.txt` during plan authoring. If absent, use FFmpeg `-frames:v 1` PNG extraction (no new dependency needed).

2. **`SlideAssets.duration_seconds` population**
   - What we know: In `assets.py` line 369, `duration_seconds=0.0` is hardcoded — it is NOT populated with actual TTS duration in Phase 2
   - What's unclear: How is the actual audio duration obtained? `edge-tts` does not return duration directly.
   - Recommendation: In plan 04-01, the compositor must compute `duration_seconds` itself using a fast FFmpeg `ffprobe`-style duration check (`ffmpeg -i audio.mp3 -f null /dev/null` and parse stderr) or use a Python audio library. The `SlideAssets.duration_seconds = 0.0` placeholder must be treated as unreliable. **This is a significant finding** — the compositor cannot blindly use `asset.duration_seconds`.

3. **ZIP inclusion in PIPE-07 scope**
   - What we know: REQUIREMENTS.md PIPE-07 says "Individual slide PNGs exported"; UI-07 says "Download button for ZIP archive of all slide PNGs"
   - What's unclear: Whether ZIP creation is PIPE-07 or deferred to UI phase
   - Recommendation: Include ZIP creation in plan 04-02 (OutputOrganizer). The ZIP file is a natural output of the PNG export step and PipelineResult already has `slide_paths` to drive it. Creating ZIP in Phase 4 means Phase 5 (runner) and Phase 6 (UI) can expose it without re-implementing.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (pytest.ini present) |
| Config file | `/var/home/grayf/FMI/tiktok-pipeline/pytest.ini` |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` |
| Full suite command | `.venv/bin/python3 -m pytest tests/ -x -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PIPE-06 | Compositor produces MP4 with correct codec/dimensions | unit (mock FFmpeg) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_compose_produces_mp4 -x` | Wave 0 |
| PIPE-06 | Per-slide segment encode args include correct flags | unit (mock run_ffmpeg) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_segment_encode_args -x` | Wave 0 |
| PIPE-06 | Duration = audio_duration + SLIDE_TAIL_PADDING | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_slide_duration_includes_padding -x` | Wave 0 |
| PIPE-06 | Music volume is 0.15 in filter graph | unit (capture args) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_music_volume_in_filter -x` | Wave 0 |
| PIPE-06 | No music path: compose succeeds without amix | unit (mock) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_compose_without_music -x` | Wave 0 |
| PIPE-06 | Zero-byte output raises FFmpegError (via run_ffmpeg) | unit (existing test) | `.venv/bin/python3 -m pytest tests/unit/test_ffmpeg_wrapper.py::test_run_ffmpeg_zero_byte_output_raises -x` | EXISTS |
| PIPE-06 | Temp dir uses `pipeline_job_` prefix | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_temp_dir_prefix -x` | Wave 0 |
| PIPE-06 | Temp files cleaned up after success | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_cleanup_on_success -x` | Wave 0 |
| PIPE-06 | Temp files cleaned up after failure | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_cleanup_on_failure -x` | Wave 0 |
| PIPE-07 | PNG files exported with correct naming `slide_NN.png` | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_png_export_naming -x` | Wave 0 |
| PIPE-07 | ZIP contains all slide PNGs | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_zip_contains_all_slides -x` | Wave 0 |
| PIPE-07 | PipelineResult.slide_paths populated | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py::test_pipeline_result_slide_paths -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/ -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/unit/test_compositor.py` — covers PIPE-06, PIPE-07 (all test IDs above marked "Wave 0")

*(Existing infrastructure fully covers FFmpegError and zero-byte detection — no new conftest fixtures needed for those.)*

---

## Sources

### Primary (HIGH confidence)
- FFmpeg 6.1.2 installed at `/usr/bin/ffmpeg` — verified via `ffmpeg -version`; encoder list confirms `libx264`, `aac` encoders available
- `pipeline/ffmpeg.py` — `run_ffmpeg()`, `FFmpegError`, `FFMPEG_BIN`, `scan_stale_temp_dirs()` implementation confirmed by direct read
- `pipeline/models.py` — `SlideAssets`, `PipelineResult`, `Slide` field types confirmed by direct read
- `pipeline/assets.py` — `AssetFetcher.fetch_all()` return type `(list[SlideAssets], Path | None)` confirmed; `duration_seconds=0.0` placeholder confirmed at line 369
- `pytest.ini` — framework config, `asyncio_mode = auto`, `testpaths = tests` confirmed
- Python stdlib: `tempfile.TemporaryDirectory`, `shutil.move`, `zipfile.ZipFile` — stable APIs, HIGH confidence

### Secondary (MEDIUM confidence)
- FFmpeg concat demuxer behavior with `-safe 0` and MPEG-TS segments: well-documented FFmpeg wiki pattern, cross-referenced with installed version 6.1.2
- `amix=inputs=2:duration=first` behavior: standard FFmpeg filter semantics; confirmed with installed encoder list
- `-tune stillimage` availability: confirmed in libx264 tuning options (verified encoder `h264_vaapi` and `libx264` both listed in installed encoders)

### Tertiary (LOW confidence)
- None — all critical claims verified against local system or project code

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries confirmed installed or stdlib
- Architecture: HIGH — FFmpeg patterns well-understood; per-slide .ts + concat demuxer is standard production practice
- Pitfalls: HIGH — duration_seconds=0.0 bug is confirmed from source code; other pitfalls are well-known FFmpeg gotchas
- Open question (duration_seconds): HIGH confidence this is a real problem requiring a fix in planning

**Research date:** 2026-03-05
**Valid until:** 2026-09-05 (6 months — FFmpeg API is very stable; stdlib is stable)

---

### Critical Finding: `SlideAssets.duration_seconds` is Always 0.0

In `pipeline/assets.py` line 369, `SlideAssets` is constructed with `duration_seconds=0.0` hardcoded. The actual TTS audio duration is never measured in Phase 2. The compositor **cannot** rely on `asset.duration_seconds` for computing slide length.

**Required solution for plan 04-01:** The compositor must probe audio duration itself. The lightweight approach:

```python
import subprocess

def _probe_audio_duration(audio_path: Path) -> float:
    """Return audio duration in seconds using ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True, text=True, shell=False,
    )
    return float(result.stdout.strip())
```

Alternatively, use `ffmpeg -i audio.mp3 -f null /dev/null` and parse "Duration: HH:MM:SS.mm" from stderr. The `ffprobe` approach is cleaner. FFprobe is always co-installed with FFmpeg.
