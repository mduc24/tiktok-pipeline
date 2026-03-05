# Project Research Summary

**Project:** TikTok/Reels Automated Video Pipeline
**Domain:** Automated short-form video generation (Vietnamese content, Python pipeline)
**Researched:** 2026-03-05
**Confidence:** MEDIUM-HIGH (stack HIGH, architecture HIGH, features MEDIUM, pitfalls MEDIUM)

## Executive Summary

This project is a local-first automation pipeline that converts Vietnamese text scripts into TikTok/Reels-ready MP4 videos with per-slide voiceover, niche-appropriate images, and background music. The CTV team currently produces 20+ videos per week manually using tools like CapCut; this pipeline targets near-zero labor per video. Expert-built pipelines of this type follow a strict separation between the pipeline core (which runs identically regardless of trigger) and entry points (Gradio UI, CLI, watched folder), connected only through a typed job/result interface. The recommended approach is a Python 3.12 async pipeline using `edge-tts` for free Vietnamese TTS, `google-genai` (new unified SDK) for script generation, `httpx` for Pexels/Pollinations.ai image fetching, and raw `subprocess.run` calls to the system FFmpeg — avoiding all deprecated or unmaintained wrappers.

The most important architectural decision is to treat the pipeline core as a single reusable function (`PipelineRunner.run(job, on_progress)`) that CLI, Gradio, and watched-folder daemon all call identically. The Gradio UI must be structured as a generator-style function (using `yield`) from day one — retrofitting this later requires rewriting the entire pipeline function signature. Per-slide error isolation (catch, log, fallback, continue) is required at the 20+/week production volume and must be built into the asset-fetching layer, not bolted on later.

The three highest-risk technical pitfalls are: (1) `edge-tts`'s async event loop conflicting with Gradio's own asyncio loop, which will crash TTS silently in production but work fine in CLI tests; (2) FFmpeg subprocess failures caused by shell quoting or path issues producing zero-byte output files that look successful; and (3) temporary file accumulation that exhausts disk within weeks if not handled with context managers. All three must be addressed in the foundation phase before building any user-facing features. Pollinations.ai rate limits and Gemini token limits are real but manageable with retry logic.

## Key Findings

### Recommended Stack

The stack is anchored to what is already present on the target system: Python 3.12.7 and FFmpeg 6.1.2. The new `google-genai` SDK (1.66.0) replaces the explicitly deprecated `google-generativeai` — this is a required swap, not optional. `edge-tts` (7.2.7) provides free, keyless Vietnamese TTS at production quality; it is async-only and requires careful event loop management when running inside Gradio. Direct `subprocess.run` to the system FFmpeg is the correct approach — `moviepy`, `ffmpeg-python`, and other wrappers either lack needed control or are unmaintained.

**Core technologies:**
- Python 3.12 + asyncio: runtime — already installed, drives async asset fetching with `asyncio.gather` and semaphore-gated concurrency
- FFmpeg 6.1.2 (system): video composition — invoked via `subprocess.run(args_list)` never via shell string or wrapper
- `google-genai` 1.66.0: Gemini script generation — the unified replacement for deprecated `google-generativeai`
- `edge-tts` 7.2.7: Vietnamese TTS (vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural) — free, no API key, async-only
- `gradio` 6.8.0: web UI — requires `demo.queue()` before launch for progress tracking; must use generator-style callbacks
- `httpx` 0.28.1: async HTTP for Pexels and Pollinations.ai — `AsyncClient` with explicit timeouts on every call
- `watchdog` 6.0.0: watched-folder daemon — uses Linux inotify (zero CPU idle); fire on `.ready` sentinel not `on_created`
- `diskcache` 5.6.3: persistent file cache for images and audio — thread-safe, survives restarts
- `Pillow` 12.1.1: image resize to 1080x1920, text overlay before handing to FFmpeg

See `.planning/research/STACK.md` for full version table, alternative analysis, and code patterns.

### Expected Features

**Must have (table stakes — v1 launch):**
- Script parser splitting into 8-15 slides with Vietnamese paragraph-boundary logic
- Per-slide image fetch with niche routing: Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh
- Per-slide Vietnamese TTS voiceover via edge-tts
- FFmpeg video assembly: 1080x1920 H.264, slide duration from TTS audio, background music mixed at 0.15 volume
- Slide PNG export for Facebook carousel deliverable
- Per-slide skip on error with fallback images/silence — job must not crash on single API failure
- Output organized by `outputs/YYYY-MM-DD/<niche>/` — required at production volume
- Gradio UI: niche selector, script input, progress bar, slide image gallery, download buttons
- CLI: `--niche`, `--topic`, `--script` flags sharing pipeline core with UI
- Image/audio caching keyed by content hash — required to avoid API rate limit exhaustion

**Should have (differentiators — v1.x after validation):**
- Watched folder mode with watchdog — unattended batch processing from dropped `.txt` files
- Auto mode: Gemini topic → Vietnamese script generation
- Graceful retry with exponential backoff (3 retries, 1s/2s/4s) on image and TTS calls
- Job summary report per batch run
- Slide-level progress log with per-slide failure details

**Defer (v2+):**
- Caption/subtitle overlay (high complexity: FFmpeg drawtext, Vietnamese Unicode, timing)
- Direct social media publishing (TikTok/Facebook API compliance burden)
- Per-slide regeneration (requires job state serialization)
- Cloud storage upload (auth complexity without clear v1 benefit)

See `.planning/research/FEATURES.md` for full prioritization matrix and dependency graph.

### Architecture Approach

The correct architecture is a single `PipelineRunner` with typed inputs (`PipelineJob`) and outputs (`PipelineResult`) as the only interface between the pipeline core and all entry points. All mutable state (job ID, temp directory path, output path) is scoped to the function call — never stored in module-level variables. Asset fetching runs concurrently per-slide using `asyncio.gather` with a semaphore capped at 4 concurrent slides. FFmpeg composition uses the segment-then-concat approach: each slide is encoded as a short MP4 segment, then all segments are concatenated in a second FFmpeg pass with music mixing. All intermediate work lands in `tmp/<job-id>/` and is atomically moved to `outputs/` on success.

**Major components:**
1. `PipelineRunner` (runner.py) — orchestrates all phases, emits progress callbacks, accumulates per-slide errors
2. `ScriptProvider` (script_provider.py) — Gemini API call (auto mode) or file read (manual mode)
3. `ScriptParser` (script_parser.py) — splits text into `List[Slide]`, enforces 8-15 count
4. `AssetFetcher` (asset_fetcher.py) — parallel image fetch + audio generation per slide via asyncio.gather
5. `ImageFetcher` (image_fetcher.py) — routes to Pexels or Pollinations.ai by niche; cache-first
6. `AudioGen` (audio_gen.py) — edge_tts voiceover generation; cache-first
7. `Compositor` (compositor.py) — FFmpeg segment encode + concat + music mix
8. `OutputOrganizer` (output_organizer.py) — atomic move to date/niche tree, ZIP export, tmp cleanup
9. `CacheManager` (cache/manager.py) — hash-keyed file cache for images and audio

See `.planning/research/ARCHITECTURE.md` for full component diagram, data flow, and build order.

### Critical Pitfalls

1. **edge-tts event loop conflict with Gradio** — Never call `asyncio.run()` inside a Gradio callback. Use `async def` Gradio callbacks (Gradio supports this natively) or run TTS in a `ThreadPoolExecutor` with a dedicated `new_event_loop()` per thread. This will not appear in CLI testing — only surfaces in Gradio. Establish the correct pattern before any Gradio-TTS integration.

2. **FFmpeg subprocess path and shell quoting failures** — Always use `subprocess.run(args_list, shell=False)`. Resolve `ffmpeg` to an absolute path at startup with `shutil.which('ffmpeg')`. All intermediate files use UUID-based ASCII names; rename to human-readable only at final output. Always verify output file exists and `os.path.getsize() > 0` after every FFmpeg call.

3. **Temporary file accumulation and disk exhaustion** — Every job's intermediate files must live inside a `tempfile.TemporaryDirectory()` context manager. Add a startup scan for stale temp directories older than 2 hours. At 20+/week with 8-15 slides each, unmanaged temp files will exhaust disk within weeks.

4. **Pollinations.ai timeouts causing silent slide failures** — Always set explicit timeouts (`timeout=(5, 45)` connect/read). Implement 3-retry exponential backoff. Distinguish retryable errors (network) from non-retryable (4xx). If >30% of slides fail, escalate to ERROR. Use a niche-appropriate fallback image — never a blank frame.

5. **Gradio concurrent job collisions on shared state** — All mutable state (temp dir, output path, job ID) must be local to the callback invocation. Generate a `uuid4()` job ID at callback entry and pass it through the entire call stack. Test with two simultaneous Gradio submissions before CTV release.

See `.planning/research/PITFALLS.md` for 8 full pitfall descriptions, recovery strategies, and the "Looks Done But Isn't" checklist.

## Implications for Roadmap

Based on combined research, the architecture's build order and pitfall phase-mappings converge on a clear 7-phase structure.

### Phase 1: Foundation
**Rationale:** Data models, config, temp file strategy, FFmpeg wrapper, and locale setup must exist before any pipeline stage can be built. Three of the eight critical pitfalls (FFmpeg quoting, temp file accumulation, Vietnamese encoding) must be resolved here before any other work begins.
**Delivers:** `models.py` (Slide, SlideAssets, PipelineJob, PipelineResult), `config.py` (niche configs, API keys, paths), safe `run_ffmpeg()` wrapper, `CacheManager`, `tempfile.TemporaryDirectory()` strategy, UTF-8/locale verification, bundled Vietnamese-capable font
**Features addressed:** Output organization scaffolding, caching infrastructure
**Pitfalls blocked here:** FFmpeg path/quoting failures, temp file accumulation, Vietnamese encoding failures

### Phase 2: Asset Layer
**Rationale:** Image and audio generation are independent of each other and of script content (once slide text exists) — build and test them in isolation with mock slides before wiring to the parser. Cache integration must be complete here to avoid Pexels API quota exhaustion from the start.
**Delivers:** `image_fetcher.py` (Pexels + Pollinations.ai with niche routing, retry, timeout, fallback), `audio_gen.py` (edge-tts with correct async pattern, cache), `asset_fetcher.py` (asyncio.gather + semaphore)
**Features addressed:** Per-slide image fetch, Vietnamese TTS, caching, per-slide skip on error, retry with backoff
**Pitfalls blocked here:** Pollinations.ai timeouts, missing cache key voice name bug, sequential processing performance trap

### Phase 3: Script Layer
**Rationale:** Can be developed in parallel with Phase 2 since it has no asset dependencies. Script parser is the root dependency of the entire pipeline — make it robust before connecting downstream.
**Delivers:** `script_parser.py` (paragraph-boundary split, 8-15 enforcement, word count validation), `script_provider.py` (FileReader + GeminiProvider), Gemini token counting and retry
**Features addressed:** Script parser, auto mode (Gemini), niche routing
**Pitfalls blocked here:** Gemini token limit failures, truncated script producing too few slides

### Phase 4: Video Composition
**Rationale:** Depends on Phase 2 (SlideAssets with image and audio paths). The segment-then-concat FFmpeg strategy must be established as the baseline — never the monolithic filter_complex approach.
**Delivers:** `compositor.py` (per-slide segment encode, concat demuxer, music mix at 0.15, 1080x1920 H.264 AAC 30fps), slide PNG export, `output_organizer.py`
**Features addressed:** FFmpeg video assembly, slide PNG export, output organized by date/niche
**Pitfalls blocked here:** FFmpeg output verification (zero-byte check), atomic output move via tmp

### Phase 5: Pipeline Orchestration and CLI
**Rationale:** `PipelineRunner` can only be built once all components exist. CLI entry point is the minimal viable surface for end-to-end testing and is required before Gradio and watched-folder can be built.
**Delivers:** `runner.py` (PipelineRunner with on_progress callback, per-slide error accumulation), `main.py` (CLI with --niche/--topic/--script), full end-to-end pipeline test
**Features addressed:** CLI support, per-slide skip on error (accumulated in PipelineResult), job summary
**Pitfalls blocked here:** Monolithic pipeline anti-pattern, dict-passing anti-pattern

### Phase 6: Gradio UI
**Rationale:** Built on top of the complete pipeline core. The generator-style (yield) function pattern must be implemented from the start — it enables both gr.Progress and gr.Gallery simultaneously. Concurrency must be explicitly tested with two simultaneous submissions.
**Delivers:** `app.py` (Gradio 6.x with queue enabled, generator-style pipeline function, niche selector, script input, gr.Progress, gr.Gallery slide preview, gr.File download buttons)
**Features addressed:** Gradio progress feedback, slide image gallery, download buttons, niche selector
**Pitfalls blocked here:** edge-tts/Gradio event loop conflict, concurrent job state collisions, blocking UI thread during FFmpeg encode

### Phase 7: Automation (Watched Folder)
**Rationale:** Depends on the complete CLI pipeline path. Watched folder is a CTV convenience feature — it is not needed to validate pipeline quality and should be built after the core is confirmed working.
**Delivers:** `watcher.py` (watchdog Observer, on_created with stable-size polling or .ready sentinel, move-to-done/failed on completion, per-file status sidecar)
**Features addressed:** Watched folder mode, unattended batch processing
**Pitfalls blocked here:** Watched folder race condition (on_created before write complete), double-processing

### Phase Ordering Rationale

- Phases 1-4 follow the hard dependency chain defined in ARCHITECTURE.md's build order
- Phases 2 and 3 can proceed in parallel after Phase 1 is complete — assign to separate developers or sequential sprints depending on team size
- Phase 5 (runner + CLI) must complete before Phases 6 and 7 — all entry points depend on PipelineRunner existing
- Phase 7 (watched folder) is explicitly deferred from Phase 6 because it requires CLI to be proven working first, and because the race condition pitfall requires careful implementation that should not block Gradio release
- The pitfall-to-phase mapping from PITFALLS.md confirms this sequence: foundation pitfalls in Phase 1, asset pitfalls in Phase 2-3, composition pitfalls in Phase 4, Gradio pitfalls in Phase 6, watched folder pitfalls in Phase 7

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 2 (Asset Layer):** Pollinations.ai rate limit behavior has LOW confidence (no official documentation). Validate actual timeout thresholds and rate limit patterns in Phase 2 implementation sprint before building retry logic.
- **Phase 6 (Gradio UI):** Gradio 6.x queue requirement for `gr.Progress` is MEDIUM confidence. Validate `demo.queue()` behavior and generator-style callback pattern against Gradio 6.8.0 changelog before implementation.
- **Phase 3 (Script Layer):** Gemini API token budgets for Vietnamese niche prompts need empirical measurement — the estimate of 2,000-4,000 tokens needs validation with real niche prompt templates.

Phases with well-documented patterns (skip research-phase):
- **Phase 1 (Foundation):** `tempfile.TemporaryDirectory`, UTF-8 locale setup, `subprocess.run` patterns are stdlib — no research needed.
- **Phase 4 (Video Composition):** FFmpeg concat demuxer and H.264 encoding for 1080x1920 are well-documented. The segment-then-concat strategy is established practice.
- **Phase 5 (CLI):** argparse + PipelineRunner wiring is trivial once runner.py exists.
- **Phase 7 (Watched Folder):** watchdog Observer pattern is well-documented; the race condition solution (stable-size check or .ready sentinel) is a known pattern.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All package versions verified against PyPI JSON API on 2026-03-05. Python 3.12.7 and FFmpeg 6.1.2 confirmed installed on target system. `google-generativeai` deprecation confirmed from its own PyPI description. |
| Features | MEDIUM | Core pipeline features (parser, TTS, FFmpeg, Gradio) are HIGH confidence. Competitive analysis (vs. CapCut, Canva) is LOW confidence — based on training data, may be outdated. |
| Architecture | HIGH | FFmpeg concat demuxer, asyncio.gather + Semaphore pattern, and PipelineRunner interface design are well-established. edge-tts async interface is stable. |
| Pitfalls | MEDIUM | edge-tts/Gradio event loop conflict and FFmpeg quoting pitfalls are HIGH confidence. Pollinations.ai timeout behavior and watched-folder race condition are MEDIUM confidence — real but specifics may vary. |

**Overall confidence:** MEDIUM-HIGH

### Gaps to Address

- **Pollinations.ai rate limits:** No official documentation exists. Community-reported behavior (burst of 10+ causes 503) has LOW confidence. Plan: hit the endpoint during Phase 2 development and measure actual limits; build cache and retry around observed behavior.
- **Gradio 6.x queue + progress API:** MEDIUM confidence based on training data. Plan: verify `demo.queue()` and `gr.Progress` behavior against Gradio 6.8.0 actual changelog before Phase 6 implementation.
- **Gemini Vietnamese prompt token budget:** Actual token cost of niche prompt templates has not been measured. Plan: measure during Phase 3 development using `count_tokens()` before writing retry logic.
- **edge-tts network reliability:** No rate limits, but Microsoft's Azure backend can be slow or unavailable. Plan: build timeout + retry in Phase 2 and test with both voices (vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural).

## Sources

### Primary (HIGH confidence)
- PyPI JSON API — version verification for all packages (accessed 2026-03-05)
- System environment — Python 3.12.7 and FFmpeg 6.1.2 confirmed installed
- Python stdlib documentation — asyncio, tempfile, subprocess, hashlib patterns
- Pexels API documentation — free tier rate limits (200 req/hour), REST endpoint format

### Secondary (MEDIUM confidence)
- edge-tts GitHub (rany2/edge-tts) — async usage patterns and asyncio conflict behavior
- Gradio documentation (training data, 4.x patterns) — queue requirement, async callback support, gr.Progress, gr.Gallery
- FFmpeg documentation (training data) — concat demuxer, drawtext filter, H.264 encoding flags
- watchdog Python library (training data) — on_created race condition, Observer pattern
- Gemini API documentation (training data, Aug 2025) — count_tokens(), ResourceExhausted, max_output_tokens

### Tertiary (LOW confidence)
- Pollinations.ai community reports — rate limit behavior, 503 on burst requests (no official docs; validate during Phase 2)
- Competitive landscape (CapCut, Canva Video) — general knowledge as of mid-2025; may be outdated

---
*Research completed: 2026-03-05*
*Ready for roadmap: yes*
