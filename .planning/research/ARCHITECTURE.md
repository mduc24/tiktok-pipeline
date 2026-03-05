# Architecture Research

**Domain:** Automated text-to-video pipeline (Python, FFmpeg, TikTok/Reels)
**Researched:** 2026-03-05
**Confidence:** HIGH (FFmpeg/asyncio patterns from verified tooling; pipeline structure from domain knowledge)

## Standard Architecture

### System Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Entry Layer                                   │
│                                                                     │
│  ┌──────────────────┐  ┌──────────────────┐  ┌───────────────────┐  │
│  │   Gradio Web UI  │  │   CLI (main.py)  │  │  Watched Folder   │  │
│  │  (app.py)        │  │  --niche --topic │  │  (watcher.py)     │  │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬──────────┘  │
│           │                     │                      │             │
└───────────┼─────────────────────┼──────────────────────┼─────────────┘
            │                     │                      │
            └──────────────┬──────┘                      │
                           │    PipelineRunner.run(job)  │
                           ▼                             │
┌─────────────────────────────────────────────────────────────────────┐
│                      Pipeline Core                                   │
│                                                                     │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │  PipelineRunner                                                │ │
│  │  - Accepts: PipelineJob (niche, topic/script, output_dir)     │ │
│  │  - Emits:   progress callbacks (slide N of M, phase name)     │ │
│  │  - Returns: PipelineResult (mp4_path, png_paths, errors)      │ │
│  │                                                                │ │
│  │  1. ScriptProvider  →  raw script text                        │ │
│  │  2. ScriptParser    →  List[Slide]                            │ │
│  │  3. AssetFetcher    →  List[SlideAssets] (parallel)           │ │
│  │  4. Compositor      →  final MP4 + PNG slides                 │ │
│  │  5. OutputOrganizer →  outputs/YYYY-MM-DD/<niche>/            │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────────┐  │
│  │ScriptProvider│  │ ScriptParser │  │     AssetFetcher         │  │
│  │              │  │              │  │  ┌─────────┬──────────┐   │  │
│  │- GeminiAPI   │  │- slide split │  │  │ImageFet │AudioGen  │   │  │
│  │- FileReader  │  │- 8-15 slides │  │  │cher     │(EdgeTTS) │   │  │
│  └──────────────┘  └──────────────┘  │  │Pexels/  │          │   │  │
│                                       │  │Pollina- │          │   │  │
│  ┌──────────────┐  ┌──────────────┐  │  │tions.ai │          │   │  │
│  │  Compositor  │  │OutputOrganiz │  └──┴─────────┴──────────┘  │  │
│  │  (FFmpeg)    │  │er            │                              │  │
│  │- slideshow   │  │- date/niche  │                              │  │
│  │- audio mix   │  │  folder tree │                              │  │
│  │- 1080x1920   │  │- atomic move │                              │  │
│  └──────────────┘  └──────────────┘                              │  │
└─────────────────────────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Storage Layer                                     │
│                                                                     │
│  ┌────────────────┐  ┌───────────────────┐  ┌──────────────────┐   │
│  │  cache/        │  │  outputs/          │  │  tmp/            │   │
│  │  images/       │  │  YYYY-MM-DD/       │  │  <job-id>/       │   │
│  │  audio/        │  │  <niche>/          │  │  (cleaned up)    │   │
│  │  (keyed hash)  │  │  video.mp4         │  │                  │   │
│  └────────────────┘  │  slide_*.png       │  └──────────────────┘   │
│                       │  slides.zip        │                         │
│                       └───────────────────┘                         │
└─────────────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

| Component | Responsibility | Communicates With |
|-----------|---------------|-------------------|
| `PipelineRunner` | Orchestrates all phases; emits progress; collects errors | All pipeline components |
| `ScriptProvider` | Produces raw Vietnamese script text (Gemini API or file read) | Gemini API, filesystem |
| `ScriptParser` | Splits raw text into 8-15 `Slide` objects with text/metadata | PipelineRunner |
| `AssetFetcher` | Fetches image + generates audio for each slide in parallel | ImageFetcher, AudioGen, Cache |
| `ImageFetcher` | Routes to Pexels (selfhelp) or Pollinations.ai (tien_hiep, ngon_tinh) | External APIs, Cache |
| `AudioGen` | Calls edge_tts to produce per-slide MP3/WAV voiceover | edge_tts, Cache |
| `Compositor` | Calls FFmpeg to assemble slideshow video + mix voiceover + music | FFmpeg subprocess, tmp/ |
| `OutputOrganizer` | Moves finished files to dated/niched output tree; exports ZIP | filesystem |
| `CacheManager` | Hash-keyed file cache for images and audio; avoids re-fetch | ImageFetcher, AudioGen |
| `WatchedFolder` | Polls directory for new .txt files; submits jobs to PipelineRunner | PipelineRunner |
| `Gradio UI` | Web frontend; calls PipelineRunner with progress streaming | PipelineRunner |
| `CLI` | Parses args; calls PipelineRunner; prints progress to stdout | PipelineRunner |

## Recommended Project Structure

```
tiktok-pipeline/
├── main.py                  # CLI entry point — parses args, calls PipelineRunner
├── app.py                   # Gradio entry point — launches web UI
├── pipeline/
│   ├── __init__.py
│   ├── runner.py            # PipelineRunner: orchestrates all phases
│   ├── models.py            # Dataclasses: PipelineJob, Slide, SlideAssets, PipelineResult
│   ├── script_provider.py   # GeminiScriptProvider + FileScriptProvider
│   ├── script_parser.py     # Text → List[Slide] splitting logic
│   ├── asset_fetcher.py     # Parallel per-slide image + audio fetching
│   ├── image_fetcher.py     # Pexels + Pollinations.ai image retrieval
│   ├── audio_gen.py         # edge_tts voiceover generation
│   ├── compositor.py        # FFmpeg slideshow + audio mix
│   └── output_organizer.py  # Date/niche folder tree, ZIP export
├── cache/
│   ├── manager.py           # Hash-keyed cache read/write
│   ├── images/              # Cached image files (keyed by URL hash)
│   └── audio/               # Cached audio files (keyed by text hash)
├── assets/
│   └── music/               # Per-niche background music files
│       ├── tien_hiep/
│       ├── ngon_tinh/
│       └── selfhelp/
├── watched/                 # Drop .txt scripts here for auto-processing
├── outputs/                 # Final outputs: YYYY-MM-DD/<niche>/
├── tmp/                     # Per-job working directories (auto-cleaned)
├── watcher.py               # Watched folder daemon
├── config.py                # Niche configs, API keys, paths
└── requirements.txt
```

### Structure Rationale

- **pipeline/:** All pipeline logic isolated here so CLI, Gradio, and watcher all call the same `PipelineRunner`. No UI code bleeds into pipeline logic.
- **models.py central:** `PipelineJob`, `Slide`, `SlideAssets`, `PipelineResult` defined once. Prevents dict-passing anti-pattern and makes error accumulation explicit.
- **cache/ separate from pipeline/:** Cache is a cross-cutting concern, not a pipeline stage. Keeping it separate avoids tight coupling between `image_fetcher.py` and `audio_gen.py`.
- **tmp/ per-job:** Each job writes intermediate files (per-slide MP4 segments, audio) to `tmp/<job-id>/`. Job cleanup is atomic — delete the whole directory on completion or failure.
- **assets/music/ bundled:** Background music is static data, not fetched. Bundled in repo as small MP3s, selected by niche at runtime.

## Architectural Patterns

### Pattern 1: Single Pipeline Core, Multiple Entry Points

**What:** `PipelineRunner.run(job, on_progress=None)` is the only public interface. CLI, Gradio UI, and watched folder all call this one function.
**When to use:** Any time you have multiple surfaces (UI, CLI, automation) that need identical behavior.
**Trade-offs:** Requires all UI concerns (progress display format) to stay in the entry point, not bleed into PipelineRunner. Worth the discipline.

**Example:**
```python
# runner.py — the single interface
@dataclass
class PipelineJob:
    niche: str           # "tien_hiep" | "ngon_tinh" | "selfhelp"
    topic: str | None    # for auto mode
    script_path: Path | None  # for manual mode
    output_base: Path

@dataclass
class PipelineResult:
    job_id: str
    mp4_path: Path | None
    png_paths: list[Path]
    errors: list[SlideError]  # per-slide errors, not job-level crash
    success: bool

class PipelineRunner:
    def run(self, job: PipelineJob, on_progress=None) -> PipelineResult:
        ...
```

### Pattern 2: Per-Slide Error Isolation with Accumulated Results

**What:** Each slide's asset fetch and composition attempt is wrapped in a try/except. Failures append to `PipelineResult.errors` and the slide is skipped. The job continues.
**When to use:** Required when partial output is acceptable and job failure rate must stay low (20+ videos/week throughput).
**Trade-offs:** Final video may have fewer slides than the script. Caller must check `result.errors` to know what was skipped. Acceptable for this use case.

**Example:**
```python
slide_assets = []
errors = []
for slide in slides:
    try:
        assets = await fetch_slide_assets(slide, niche, cache)
        slide_assets.append(assets)
    except SlideAssetError as e:
        errors.append(SlideError(slide_index=slide.index, reason=str(e)))
        # continue to next slide — do not raise
```

### Pattern 3: asyncio.gather for Parallel Asset Fetching

**What:** For each slide, image fetch and audio generation are independent — neither needs the other's result. Run them concurrently per slide using `asyncio.gather`. Also run slides concurrently up to a concurrency limit.
**When to use:** Any I/O-bound work (HTTP requests to Pexels, Pollinations.ai, edge_tts calls) where operations are independent.
**Trade-offs:** Pexels API rate limits apply. Use a semaphore to cap concurrent requests at 3-5. Pollinations.ai has no rate limit documented but throttle anyway to be safe.

**Example:**
```python
async def fetch_slide_assets(slide: Slide, niche: str, cache: CacheManager, sem: asyncio.Semaphore):
    async with sem:
        image_task = asyncio.create_task(fetch_image(slide, niche, cache))
        audio_task = asyncio.create_task(generate_audio(slide, niche, cache))
        image_path, audio_path = await asyncio.gather(image_task, audio_task)
    return SlideAssets(slide=slide, image_path=image_path, audio_path=audio_path)

async def fetch_all(slides, niche, cache):
    sem = asyncio.Semaphore(4)  # max 4 concurrent slide fetches
    return await asyncio.gather(*[fetch_slide_assets(s, niche, cache, sem) for s in slides])
```

### Pattern 4: Hash-Keyed File Cache

**What:** Before fetching an image or generating audio, compute a deterministic key (MD5/SHA1 of the request parameters — image query string, or TTS text + voice). If the file exists under that key, return it immediately.
**When to use:** Any repeated identical request. At 20+ videos/week with similar topic phrasing, cache hit rates will be meaningful for audio (same phrases reuse).
**Trade-offs:** Cache grows unbounded without eviction. For this scale, simple file-based cache with manual cleanup is sufficient. No Redis/SQLite needed.

**Example:**
```python
def cache_key(prefix: str, params: str) -> str:
    return hashlib.md5(params.encode()).hexdigest()

def get_cached(cache_dir: Path, key: str) -> Path | None:
    path = cache_dir / key
    return path if path.exists() else None

def set_cached(cache_dir: Path, key: str, data: bytes) -> Path:
    path = cache_dir / key
    path.write_bytes(data)
    return path
```

### Pattern 5: FFmpeg Subprocess via Per-Slide Segment Strategy

**What:** Do NOT attempt to drive FFmpeg incrementally with a long filter graph string. Instead: (1) compose each slide as a short MP4 segment, (2) concatenate segments with FFmpeg's concat demuxer, (3) mix voiceover + background music in a final pass.
**When to use:** Pipelines where slides have variable duration (driven by audio length). The concat approach keeps the filter graph simple and debuggable.
**Trade-offs:** Requires 2 FFmpeg invocations (per-slide + concat) but is far more maintainable than a 200-line filter_complex string. Intermediate segment files live in `tmp/<job-id>/`.

**Example FFmpeg concat approach:**
```
# Step 1 (per slide): image → video segment timed to audio duration
ffmpeg -loop 1 -i slide_01.jpg -i slide_01.mp3 -c:v h264_vaapi -c:a aac
       -shortest -t <audio_duration> tmp/seg_01.mp4

# Step 2: write concat list
file 'tmp/seg_01.mp4'
file 'tmp/seg_02.mp4'
...

# Step 3: concat + mix background music
ffmpeg -f concat -i concat_list.txt -i music.mp3
       -filter_complex "[1:a]volume=0.15[bg];[0:a][bg]amix=inputs=2[out]"
       -map 0:v -map "[out]" -c:v copy -c:a aac output.mp4
```

## Data Flow

### Job Submission Flow (CLI and Gradio share identical path after entry)

```
User Input (topic + niche)
    │
    ▼  [CLI: argparse]  [Gradio: gr.Button.click]
    │
    ▼
PipelineJob(niche, topic, output_base)
    │
    ▼  ScriptProvider
    │  - Auto mode:   Gemini API → Vietnamese script text
    │  - Manual mode: read .txt file → script text
    │
    ▼  ScriptParser
    │  - Split on blank lines / slide markers
    │  - Validate 8-15 slides
    │  - Return List[Slide(index, text, keyword)]
    │
    ▼  AssetFetcher (asyncio.gather, semaphore-gated)
    │  For each slide in parallel:
    │  ├── ImageFetcher → image file (from cache or API)
    │  │   ├── selfhelp: Pexels search by keyword → download JPEG
    │  │   └── tien_hiep/ngon_tinh: Pollinations.ai URL → download PNG
    │  └── AudioGen → MP3 file (from cache or edge_tts)
    │      └── edge_tts.Communicate(text, voice) → save MP3
    │  Returns: List[SlideAssets] (failed slides → errors list, omitted)
    │
    ▼  Compositor (FFmpeg subprocess)
    │  Per slide:
    │  ├── Measure audio duration (ffprobe)
    │  ├── Render image → timed video segment (ffmpeg -loop 1 -shortest)
    │  └── Export slide PNG (copy image → output as .png)
    │  Final:
    │  ├── Concat all segments via concat demuxer
    │  ├── Mix voiceover + background music (amix, bg volume 0.15)
    │  └── Output: output.mp4 (1080x1920, H.264, AAC, 30fps)
    │
    ▼  OutputOrganizer
    │  - mkdir outputs/YYYY-MM-DD/<niche>/
    │  - Move output.mp4 → outputs/YYYY-MM-DD/<niche>/video_<timestamp>.mp4
    │  - Copy slide PNGs → outputs/YYYY-MM-DD/<niche>/slides/
    │  - Create slides.zip
    │  - Clean tmp/<job-id>/
    │
    ▼
PipelineResult(mp4_path, png_paths, errors, success)
    │
    ├── CLI: print paths to stdout, print errors as warnings
    └── Gradio: update file download components, show slide preview gallery
```

### Watched Folder Flow

```
WatchedFolder daemon (polling loop, 5s interval)
    │
    ├── Scan watched/ for *.txt not in processed set
    │
    ├── For each new file:
    │   ├── Parse filename for niche: <niche>_<title>.txt convention
    │   ├── Build PipelineJob(niche, script_path=file)
    │   ├── Call PipelineRunner.run(job)  [blocking or thread pool]
    │   ├── On success: move file to watched/done/
    │   └── On failure: move file to watched/failed/ + write error log
    │
    └── Sleep 5s, repeat
```

### Progress Callback Contract

```
on_progress(phase: str, current: int, total: int, message: str)
    │
    ├── CLI:    print(f"[{phase}] {current}/{total} — {message}")
    └── Gradio: gr.Progress()(current/total, desc=f"{phase}: {message}")
```

Both entry points register their own `on_progress` callback. PipelineRunner calls it at defined checkpoints. This is the only coupling between the pipeline and UI layer.

## Build Order (Phase Dependencies)

This is the recommended implementation sequence based on component dependencies:

```
Phase 1: Foundation
  models.py          ← defines Slide, SlideAssets, PipelineJob, PipelineResult
  config.py          ← niche configs, paths, API keys
  cache/manager.py   ← needed by ImageFetcher and AudioGen

Phase 2: Asset Layer (can be developed in parallel after Phase 1)
  image_fetcher.py   ← depends on: models, cache, config
  audio_gen.py       ← depends on: models, cache, config
  asset_fetcher.py   ← depends on: image_fetcher, audio_gen

Phase 3: Script Layer (independent of Phase 2)
  script_provider.py ← depends on: config (Gemini API key)
  script_parser.py   ← depends on: models

Phase 4: Composition Layer (depends on Phase 2)
  compositor.py      ← depends on: models, SlideAssets, FFmpeg

Phase 5: Pipeline Orchestration (depends on Phases 2, 3, 4)
  runner.py          ← depends on: all above components

Phase 6: Entry Points (depends on Phase 5)
  output_organizer.py
  main.py (CLI)      ← depends on: runner
  app.py (Gradio UI) ← depends on: runner

Phase 7: Automation
  watcher.py         ← depends on: runner
```

## Where Parallelism Is Safe

| Parallelism | Safe? | Notes |
|-------------|-------|-------|
| Per-slide image + audio fetch (within a slide) | YES | Completely independent I/O tasks |
| Across-slide fetch (multiple slides at once) | YES with semaphore | Cap at 3-5 concurrent to respect API rate limits |
| Multiple jobs (multiple videos at once) | NO initially | FFmpeg is CPU-bound; run one job at a time |
| FFmpeg per-slide segment encoding | NO | Run sequentially; complexity not worth gains |
| Script generation (Gemini) + asset fetching | NO | Assets need the parsed slides first |
| Gradio + CLI using the same pipeline module | YES | Shared code, separate processes |

## Integration Points

### External Services

| Service | Integration Pattern | Rate Limit | Notes |
|---------|---------------------|-----------|-------|
| Gemini API | REST via `google-generativeai` SDK | Per-minute token quota | Cache the generated script text by topic hash to avoid repeat calls |
| Pexels API | REST, `requests` or `httpx` | 200 req/hour free tier | Use async httpx; cache images by query+index key |
| Pollinations.ai | URL-based image generation — no API key | Undocumented, be conservative | URL format: `https://image.pollinations.ai/prompt/<encoded_text>?width=1080&height=1920`; cache by prompt hash |
| edge_tts | Python library, local async call | None (local, no network rate limit) | `await edge_tts.Communicate(text, voice).save(path)` |
| FFmpeg 6.1 | subprocess, confirmed present on this system | N/A | Use `subprocess.run` with check=True; capture stderr for error diagnosis |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| PipelineRunner ↔ entry points | `PipelineJob` in, `PipelineResult` out, `on_progress` callback | Only boundary that CLI/Gradio/watcher touch |
| AssetFetcher ↔ ImageFetcher/AudioGen | `await fetch_image(slide)`, `await generate_audio(slide)` → `Path` | Both return local file paths, not raw bytes |
| All pipeline stages ↔ CacheManager | `cache.get(key)` → `Path | None`, `cache.put(key, data)` → `Path` | Cache is read-through; pipeline stages don't know if result came from cache or API |
| Compositor ↔ FFmpeg | `subprocess.run(["ffmpeg", ...])` | Never build filter_complex strings via f-string concatenation — use a list of args |
| OutputOrganizer ↔ tmp/ | `shutil.move(tmp_dir, output_dir)` | Always write to tmp/ first, then move; never write directly to outputs/ |

## Scalability Considerations

This pipeline runs locally at ~20 videos/week. These are the realistic bottlenecks:

| Concern | At 20 videos/week | At 100 videos/week | If cloud-deployed |
|---------|------------------|---------------------|------------------|
| Throughput | Single-threaded PipelineRunner is fine | Add a job queue (simple SQLite-backed queue, not Redis) | Consider Celery worker pool |
| API rate limits | Pexels 200 req/hr: fine with caching | Cache hit rate becomes critical | Pexels free tier may become a limit |
| FFmpeg CPU | One at a time is fine | Still one at a time on single machine | Horizontal scaling possible |
| Cache size | Grows slowly, manual cleanup fine | Add TTL-based eviction | Still file-based, just larger disk |
| Gradio concurrency | Gradio's default queue handles 1 job at a time fine | Increase `max_queue_size` | Cloud deployment changes this |

## Anti-Patterns

### Anti-Pattern 1: Passing Dicts Between Pipeline Stages

**What people do:** `{"niche": "tien_hiep", "slides": [...], "image_paths": [...]}` passed through as raw dicts
**Why it's wrong:** No type safety; silent key errors; impossible to refactor without searching all stages; breaks when a stage adds or removes a field
**Do this instead:** Define `Slide`, `SlideAssets`, `PipelineJob`, `PipelineResult` as Python dataclasses in `models.py`. All stages speak the same typed language.

### Anti-Pattern 2: Monolithic Pipeline Function

**What people do:** One 300-line `generate_video(niche, topic)` function that does everything inline
**Why it's wrong:** Untestable; impossible to add Gradio progress callbacks without rewriting; watcher integration requires copy-paste
**Do this instead:** `PipelineRunner` calls distinct, testable components. Each component can be unit-tested with mock data without running FFmpeg.

### Anti-Pattern 3: Writing Output Directly to Final Destination

**What people do:** Write intermediate files directly to `outputs/YYYY-MM-DD/<niche>/` during processing
**Why it's wrong:** A failed job leaves partial output in the final output directory. CTVs pick up incomplete videos. Cleanup is ambiguous.
**Do this instead:** All intermediate work happens in `tmp/<job-id>/`. `OutputOrganizer` moves (not copies) the final artifact atomically after the job completes. Failed jobs clean up their `tmp/<job-id>/` entirely.

### Anti-Pattern 4: Re-Fetching Assets on Every Run

**What people do:** Skip caching because "it's complex" — fetch image and generate audio every time
**Why it's wrong:** At 20+ videos/week, TTS for common phrases (intro/outro lines common across selfhelp scripts) will be regenerated hundreds of times. Pexels quota gets eaten on duplicate queries.
**Do this instead:** Hash-keyed file cache. Takes ~50 lines to implement. Cache the TTS MP3 by `hash(text + voice_id)` and images by `hash(query + index + niche)`.

### Anti-Pattern 5: Building FFmpeg filter_complex as a String

**What people do:** `cmd = f"ffmpeg -i {image} ... -vf 'scale={w}:{h}' ..."` built with f-strings
**Why it's wrong:** Paths with spaces break the command. Quoting rules differ between platforms. Shell injection risk if any user input touches the string.
**Do this instead:** Always pass FFmpeg arguments as a Python list: `["ffmpeg", "-i", str(image_path), "-vf", f"scale={w}:{h}", str(output)]`. Use `subprocess.run(cmd_list, check=True, capture_output=True)`.

## Sources

- FFmpeg concat demuxer documentation: https://ffmpeg.org/ffmpeg-formats.html#concat-1 (MEDIUM confidence — from training data; verified available in FFmpeg 6.1 on this system)
- edge_tts async API: https://github.com/rany2/edge-tts (MEDIUM confidence — library interface stable as of 2024)
- Pollinations.ai URL format: https://image.pollinations.ai/prompt/ (LOW confidence — undocumented, inferred from community usage; verify at build time)
- Pexels API: https://www.pexels.com/api/documentation/ (HIGH confidence — official docs, free tier rate limits documented)
- asyncio.gather + Semaphore pattern: Python 3.11+ stdlib (HIGH confidence — verified asyncio available in project Python environment)
- FFmpeg 6.1.2 confirmed present on this system via direct invocation

---
*Architecture research for: Automated Vietnamese short-form video pipeline*
*Researched: 2026-03-05*
