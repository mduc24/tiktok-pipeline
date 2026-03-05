# Roadmap: TikTok/Reels Video Pipeline

## Overview

Seven phases build the pipeline from the ground up, following hard dependency order. Foundation and shared infrastructure come first (Phase 1), then the two independent asset-fetching systems and the script layer (Phases 2-3), then video composition (Phase 4), then the PipelineRunner that wires everything together with a CLI entry point (Phase 5), then the Gradio web UI (Phase 6), and finally the watched-folder automation daemon (Phase 7). Each phase delivers one coherent, independently testable capability. The pipeline core (PipelineRunner) is the single interface shared by all entry points — CLI, Gradio, and watched folder all call it identically.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [ ] **Phase 1: Foundation** - Data models, config, FFmpeg wrapper, cache, and temp file strategy
- [ ] **Phase 2: Asset Layer** - Per-slide image fetch (Pexels + Pollinations.ai) and Vietnamese TTS with caching, retry, and fallbacks
- [ ] **Phase 3: Script Layer** - Script parser (paragraph-boundary split) and script provider (Gemini auto mode + file read)
- [x] **Phase 4: Video Composition** - FFmpeg compositor producing 1080x1920 H.264 MP4, slide PNG export, and output organizer (completed 2026-03-05)
- [x] **Phase 5: Pipeline Orchestration + CLI** - PipelineRunner wiring all components, CLI entry point, and end-to-end test (completed 2026-03-05)
- [x] **Phase 6: Gradio UI** - Web UI with niche selector, script input, generator-style progress, slide gallery, and download buttons (completed 2026-03-05)
- [x] **Phase 7: Watched Folder** - Watchdog daemon for unattended CTV batch processing from dropped .txt files (completed 2026-03-05)

## Phase Details

### Phase 1: Foundation
**Goal**: Shared infrastructure exists that all pipeline components can safely build on
**Depends on**: Nothing (first phase)
**Requirements**: RELI-02, OUTP-01
**Success Criteria** (what must be TRUE):
  1. A typed `PipelineJob` and `PipelineResult` model can be instantiated and passed between modules without dict coercion
  2. `run_ffmpeg()` resolves the system FFmpeg binary at startup, uses `subprocess.run(args_list, shell=False)`, and raises a descriptive error if the output file is missing or zero bytes
  3. `CacheManager` stores and retrieves a file by content hash, and survives a process restart (cache persists on disk)
  4. A job's intermediate files are created inside `tempfile.TemporaryDirectory()` and are automatically removed when the context manager exits
  5. Output path `outputs/YYYY-MM-DD/<niche>/<job-id>/` is created correctly for any valid niche and date
**Plans**: 3 plans

Plans:
- [ ] 01-01: Data models and config (Slide, SlideAssets, PipelineJob, PipelineResult, NicheConfig, API key loading)
- [ ] 01-02: FFmpeg wrapper, temp file strategy, and stale-directory startup scan
- [ ] 01-03: CacheManager (diskcache, hash-keyed, thread-safe) and output directory scaffolding

### Phase 2: Asset Layer
**Goal**: Given a list of slides with text, the pipeline can fetch a niche-appropriate image and Vietnamese voiceover for each slide, in parallel, with retry and graceful fallback
**Depends on**: Phase 1
**Requirements**: PIPE-02, PIPE-03, PIPE-04, PIPE-05, IMAG-01, IMAG-02, IMAG-03, RELI-01, RELI-03, RELI-04
**Success Criteria** (what must be TRUE):
  1. For a selfhelp slide, `ImageFetcher` returns a Pexels image; for tien_hiep/ngon_tinh slides, it returns a Pollinations.ai image prefixed with the niche style string
  2. When an image API call fails after 3 retries, a niche-branded fallback image is served and the slide is not dropped
  3. `AudioGen` produces a `.mp3` voiceover for a Vietnamese slide using the correct voice (NamMinhNeural for tien_hiep, HoaiMyNeural for ngon_tinh/selfhelp)
  4. `AssetFetcher.fetch_all()` runs image and audio generation concurrently using `asyncio.gather` with a semaphore capping parallelism at 4 slides
  5. When more than 30% of slides fail asset fetching, the job escalates to error state rather than silently delivering partial output
  6. A previously fetched image or audio file is returned from cache on the second call without making a network request
**Plans**: 3 plans

Plans:
- [ ] 02-01-PLAN.md — ImageFetcher: Pexels client (selfhelp) and Pollinations.ai (gen.pollinations.ai, optional key) with niche style prefix, retry (3x backoff), fallback image, cache
- [ ] 02-02-PLAN.md — AudioGen: edge-tts async voiceover, voice routing by niche, voice-inclusive cache key, retry
- [ ] 02-03-PLAN.md — AssetFetcher: asyncio.gather + BoundedSemaphore(4), per-slide skip on error, 30% failure escalation, background music resolution

### Phase 3: Script Layer
**Goal**: Given a niche and either a topic or an existing script, the pipeline can produce a validated list of 8-15 slides ready for asset fetching
**Depends on**: Phase 1
**Requirements**: PIPE-01, SCRP-01
**Success Criteria** (what must be TRUE):
  1. `ScriptParser` splits a Vietnamese multi-paragraph text into 8-15 `Slide` objects using paragraph-boundary logic; inputs producing fewer than 8 or more than 15 slides are rejected with a clear error message
  2. `ScriptProvider` in auto mode calls the Gemini API with a niche-appropriate system prompt and returns a Vietnamese script; a `ResourceExhausted` or token-limit error triggers retry with exponential backoff
  3. `ScriptProvider` in manual mode reads a `.txt` file and passes its contents to the parser without any Gemini API call
**Plans**: 2 plans

Plans:
- [ ] 03-01-PLAN.md — ScriptParser: Vietnamese paragraph-boundary split, 8-15 slide count enforcement, word count soft warning per slide
- [ ] 03-02-PLAN.md — ScriptProvider: Gemini auto mode (google-genai SDK, niche system prompts, retry) and file-read manual mode

### Phase 4: Video Composition
**Goal**: Given a complete set of slide assets (images and audio), the pipeline can produce a final MP4 video and a ZIP of individual slide PNGs
**Depends on**: Phase 2
**Requirements**: PIPE-06, PIPE-07
**Success Criteria** (what must be TRUE):
  1. `Compositor` produces a valid H.264 MP4 file at 1080x1920, 30fps, with slide duration driven by TTS audio length and background music mixed at 0.15 volume
  2. Individual PNG files for each slide are exported to the output directory alongside the MP4
  3. The output MP4 is confirmed to exist and have non-zero size after every FFmpeg call; a zero-byte output raises an explicit error
  4. All intermediate segment files are cleaned up after successful concatenation; no leftover files accumulate in the temp directory
**Plans**: 2 plans

Plans:
- [ ] 04-01-PLAN.md — Compositor: per-slide segment encode, concat demuxer, music mix at 0.15 volume, 1080x1920 H.264 AAC 30fps, ffprobe audio duration probing
- [ ] 04-02-PLAN.md — PNG export (FFmpeg -frames:v 1), slides.zip, and OutputOrganizer atomic move with collision warning

### Phase 5: Pipeline Orchestration + CLI
**Goal**: A single `PipelineRunner.run()` call drives the full pipeline from job spec to organized output, and the CLI exposes it to the command line
**Depends on**: Phase 3, Phase 4
**Requirements**: SCRP-04, AUTO-02
**Success Criteria** (what must be TRUE):
  1. Running `python main.py --niche selfhelp --topic "subject"` produces a complete MP4 and slide PNGs in `outputs/YYYY-MM-DD/selfhelp/<job-id>/`
  2. Running `python main.py --niche tien_hiep --script path/to/script.txt` reads the file and processes it through the same pipeline without calling Gemini
  3. On completion, a per-job summary report is printed showing total slides, skipped slides, errors, and output path
  4. When individual slides fail, the job continues and the summary accurately reports skipped count and reasons
**Plans**: 2 plans

Plans:
- [ ] 05-01-PLAN.md — PipelineRunner: orchestrates ScriptProvider, AssetFetcher, Compositor, OutputOrganizer; emits on_progress callback; accumulates per-slide errors in RunnerResult
- [ ] 05-02-PLAN.md — CLI entry point (main.py) with --niche, --topic, --script, --quiet flags; job summary report; end-to-end pipeline integration test

### Phase 6: Gradio UI
**Goal**: A web UI allows a user to generate a video by selecting a niche, entering a topic or pasting/uploading a script, watching per-slide progress, previewing slides, and downloading the MP4 and PNG ZIP
**Depends on**: Phase 5
**Requirements**: SCRP-02, SCRP-03, UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07
**Success Criteria** (what must be TRUE):
  1. User can select a niche (tien_hiep, ngon_tinh, selfhelp) from a dropdown, enter a topic, click Generate, and see a real-time progress bar updating per slide
  2. User can paste a pre-written Vietnamese script into a text area or upload a .txt file and have it processed without auto-mode Gemini call
  3. After generation completes, a slide image gallery is visible showing all successfully generated slide images before downloading
  4. User can download the final MP4 with one click and download a ZIP of all slide PNGs with one click
  5. Two simultaneous Gradio submissions run without sharing state or corrupting each other's output
**Plans**: 3 plans

Plans:
- [ ] 06-01-PLAN.md — Test scaffold and gradio install: failing tests for all UI requirements, gradio>=6.8,<7 in requirements.txt
- [ ] 06-02-PLAN.md — app.py implementation: resolve_script(), build_zip(), async generate() callback with thread bridge, full Gradio Blocks layout
- [ ] 06-03-PLAN.md — Concurrency validation and UI checkpoint: test_concurrent_isolation green, manual browser verification of mode switching

### Phase 7: Watched Folder
**Goal**: CTVs can drop .txt script files into an input folder and have them automatically processed through the pipeline without any user interaction
**Depends on**: Phase 5
**Requirements**: AUTO-01
**Success Criteria** (what must be TRUE):
  1. A .txt file dropped into the watched input folder is automatically detected and processed through the full pipeline, producing output in `outputs/YYYY-MM-DD/<niche>/<job-id>/`
  2. A file that is still being written when first detected is not processed until the write is complete (no partial-file processing)
  3. After processing, the input file is moved to a `done/` or `failed/` subfolder; a successfully processed file is never re-processed
**Plans**: 1 plan

Plans:
- [ ] 07-01-PLAN.md — Watcher daemon: watchdog Observer (recursive=False per niche dir, FileCreatedEvent filter), stable-size polling (2 checks at 1s interval), move-to-done/failed with sidecar .log, SIGINT graceful shutdown, startup scan

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 → 6 → 7

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Foundation | 0/3 | Not started | - |
| 2. Asset Layer | 2/3 | In Progress|  |
| 3. Script Layer | 0/2 | Not started | - |
| 4. Video Composition | 2/2 | Complete   | 2026-03-05 |
| 5. Pipeline Orchestration + CLI | 2/2 | Complete   | 2026-03-05 |
| 6. Gradio UI | 3/3 | Complete   | 2026-03-05 |
| 7. Watched Folder | 1/1 | Complete   | 2026-03-05 |
