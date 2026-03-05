# Feature Research

**Domain:** Automated text-to-short-form-video pipeline (TikTok/Reels, Vietnamese content)
**Researched:** 2026-03-05
**Confidence:** MEDIUM — core pipeline and Gradio patterns are HIGH confidence from training data; competitive landscape is LOW confidence (web tools unavailable during research session)

## Feature Landscape

### Table Stakes (Team Workflow Breaks Without These)

Features the CTV team assumes exist. Missing these means jobs fail silently, output is lost, or the workflow cannot run unattended.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Script parser (8-15 slide split) | Pipeline cannot run without this; every downstream step depends on it | MEDIUM | Must handle Vietnamese text, detect natural scene breaks, respect slide count bounds. Naive line-split will produce poor splits — need paragraph/sentence boundary logic |
| Per-slide image fetch/generate | Each slide needs a visual; missing image = broken slide or crash | MEDIUM | Two separate image backends (Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh). Must handle API errors per slide without killing the job |
| Per-slide Vietnamese TTS voiceover | Audio is the primary engagement driver on TikTok; no audio = unusable output | MEDIUM | Edge TTS is async; must sequence generation and handle network timeouts gracefully |
| FFmpeg video assembly | Final MP4 is the deliverable; pipeline is worthless without it | HIGH | 1080x1920 H.264 at 30fps, slide duration derived from TTS audio length, music mixed at lower volume. FFmpeg command must be deterministic and tested |
| Slide PNG export for carousels | Facebook Reels carousels need individual images; this is a separate deliverable | LOW | Side-effect of image pipeline; PNGs should be output before video assembly begins |
| Progress feedback in Gradio UI | 20+ videos/week means CTVs start jobs and come back; they need to know if it's running | LOW | Gradio `gr.Progress` injected into the pipeline function. Update at each slide, not just start/end |
| Output organized by date/niche | At 20+ videos/week, flat output directory becomes unmanageable within days | LOW | `outputs/YYYY-MM-DD/<niche>/` structure; create dirs if not present; no manual cleanup required |
| Per-slide skip on error | At production volume, a single API failure must not lose an entire job | MEDIUM | Catch exceptions per slide, log the failure, substitute a fallback (blank image or retry), continue. Report which slides failed in summary |
| Image/audio caching | Redundant downloads/generations waste time and hit API rate limits | MEDIUM | File-based cache keyed on (query, niche, slide_index) or content hash. Cache eviction policy needed to prevent unbounded growth |
| Download buttons in Gradio UI | CTVs need to retrieve output files; no download = pipeline is a black box | LOW | `gr.File` component for MP4 download and ZIP of PNGs. Available only after job completes |
| CLI support | Batch processing and cron jobs require non-UI invocation | LOW | `argparse` with `--niche`, `--topic`, `--script` flags. Shares core pipeline logic with UI path |
| Niche selector with visual style routing | Niche determines image style, voice, and music — wrong niche = wrong output | LOW | Dropdown in UI; `--niche` flag in CLI. Routing logic maps niche → image prompt prefix, voice ID, music file |

### Differentiators (Competitive Advantage vs. Manual Editing)

Features that make this pipeline significantly better than CTVs assembling videos manually in CapCut or similar tools.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Watched folder (unattended batch mode) | CTVs drop files and walk away; zero operator attention required for batch runs | MEDIUM | `watchdog` library monitors a directory, triggers pipeline on `.txt` file creation. Must handle concurrent files gracefully — queue, don't race. Flag processed files (move to `processed/` or rename `.done`) |
| Auto mode: topic → Gemini script generation | CTVs can produce a video from a topic alone, not just a finished script | MEDIUM | Gemini API call with niche-specific prompt template. Script quality depends heavily on prompt engineering. Add retry and length validation |
| Per-slide image preview in Gradio UI | CTVs can visually QA slide images before downloading the final video | MEDIUM | `gr.Gallery` component populated with slide images as each is generated. Requires generator-style Gradio function (yield) not a blocking return |
| Slide-level progress log | Knowing "slide 7/12 failed: API timeout" is far more actionable than "job failed" | LOW | Text log component updated per slide; displayed alongside progress bar. Persist log to file for post-run review |
| Niche-specific background music | Music mood matching (epic for tien_hiep, romantic for ngon_tinh, warm for selfhelp) improves content quality | LOW | Pre-curated music library per niche. Random selection from pool per run to avoid repetition. Volume ducking under voiceover |
| Graceful retry with backoff per slide | Pollinations.ai and Pexels can be flaky; automatic retry recovers most transient failures | LOW | 3 retries with exponential backoff (1s, 2s, 4s) per image or TTS call. Only skip after all retries exhausted |
| Job summary report | After a batch run, a summary of successes/failures/skipped slides per video | LOW | JSON or plain text report written to `outputs/YYYY-MM-DD/<niche>/summary.txt`. Useful for CTV review without opening each file |

### Anti-Features (Deliberately Not Building in v1)

Features that seem natural to request but would add complexity or scope that isn't justified at this stage.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Direct social media publishing (TikTok/Facebook API) | "One click to publish" is appealing | TikTok and Facebook APIs require business verification, OAuth flows, content policy compliance, and rate limits. This alone is a multi-week integration that dwarfs the pipeline itself | CTVs download and upload manually; this is fast and gives human review before publish |
| Cloud storage upload (Google Drive / S3) | Remote access to output files | Adds auth complexity (OAuth or IAM), cloud costs, and a new failure mode for every job | Local organized output with date/niche folders. CTVs access via shared network drive or copy manually |
| Real-time video preview in browser | CTVs want to preview the final video before downloading | Streaming MP4 in Gradio requires either a video server or base64 encoding large files. Adds latency and complexity without clear benefit at this scale | Slide image preview via Gallery gives visual QA; download and preview locally takes seconds |
| Multi-language / non-Vietnamese voice | Seems like an easy generalization | Edge TTS voice selection and Gemini prompt templates are tightly coupled to Vietnamese. Adding languages requires new prompt templates, voice testing, and possibly different image style prefixes | Pin to vi-VN voices; document the constraint explicitly |
| Script editing in the UI (rich text editor) | CTVs might want to tweak scripts in-browser | Gradio Textbox is sufficient for paste/edit. A rich editor adds JS dependencies and state management | Use `gr.Textbox(lines=20)` for script input; full editing in any text editor before upload |
| Per-slide regeneration (cherry-pick re-runs) | "Slide 5 image is bad, regenerate just that one" | Partial re-run requires job state serialization, a slide-selector UI, and re-assembly logic. Complex to implement correctly | Skip-on-error + job re-run with a fresh cache key is simpler and fast enough at this volume |
| Automatic subtitle/caption overlay on video | Short-form video often uses captions | Requires font rendering in FFmpeg (complex filter_complex), Vietnamese Unicode handling, timing synchronization with TTS, and font licensing. High complexity, high brittleness | Keep out of v1; add as a dedicated phase once core pipeline is stable |
| Video duration targeting ("make it 60 seconds") | Platform-optimal duration is desirable | Slide durations are driven by TTS audio length, which is driven by script text length. Forcing a target duration requires either speech rate adjustment or script truncation — both degrade quality | Script guidance (8-15 slides, ~20-40 words per slide) naturally produces 45-90 second videos |

## Feature Dependencies

```
[Script Parser]
    └──requires──> [All per-slide steps]
                       └──requires──> [Image Fetch/Generate]
                       └──requires──> [TTS Voiceover]
                       └──requires──> [Image/Audio Cache]

[FFmpeg Video Assembly]
    └──requires──> [All per-slide steps complete]
    └──requires──> [Background Music library]

[Slide PNG Export]
    └──requires──> [Image Fetch/Generate]
    └──can run──> [in parallel with TTS, before FFmpeg]

[Gradio Progress Feedback]
    └──requires──> [Generator-style pipeline function (yield)]
    └──enhances──> [Per-slide progress log]

[Per-slide Image Preview (Gallery)]
    └──requires──> [Generator-style pipeline function (yield)]
    └──requires──> [Image Fetch/Generate]

[Download Buttons]
    └──requires──> [FFmpeg Video Assembly complete]
    └──requires──> [Slide PNG Export complete]

[Watched Folder Mode]
    └──requires──> [CLI pipeline path]
    └──requires──> [Output organization by date/niche]

[Auto Mode (Gemini script generation)]
    └──requires──> [Gemini API client]
    └──feeds──> [Script Parser]

[Job Summary Report]
    └──requires──> [Per-slide skip on error logging]
    └──enhances──> [Watched Folder Mode]

[Graceful Retry with Backoff]
    └──enhances──> [Image Fetch/Generate]
    └──enhances──> [TTS Voiceover]
    └──reduces need for──> [Per-slide skip on error]
```

### Dependency Notes

- **Script Parser is the root dependency:** Every per-slide step depends on the parser producing a clean slide list. Invest in making this robust before building downstream steps.
- **Generator-style Gradio function enables two features at once:** Both live Gallery preview and Progress updates require `yield` in the Gradio function. Design the pipeline function signature to support this from day one or retrofitting is painful.
- **Watched folder requires CLI path:** The CLI and watched-folder paths must share the same pipeline core. If the Gradio path diverges from CLI, watched folder becomes a separate implementation.
- **Retry reduces (but does not eliminate) skip-on-error:** Both should be implemented. Retry handles transient failures; skip-on-error handles persistent ones.
- **Image cache must be initialized before per-slide image fetch:** Cache key design (query + niche + API source) must be finalized before either feature is built.

## MVP Definition

### Launch With (v1)

Minimum to validate the pipeline produces publish-ready videos and the CTV team can use it.

- [ ] Script parser — without this, nothing else runs
- [ ] Per-slide image fetch (Pexels + Pollinations.ai with niche routing) — core content
- [ ] Per-slide Edge TTS voiceover generation — core content
- [ ] FFmpeg video assembly (1080x1920, H.264, music mixed) — the deliverable
- [ ] Slide PNG export — the carousel deliverable
- [ ] Per-slide skip on error — required at 20+/week scale; job cannot crash on single failures
- [ ] Output organized by date/niche — required at 20+/week scale; flat output is unusable
- [ ] Gradio UI: niche selector, script input, progress bar, slide image gallery, download buttons — CTV-facing interface
- [ ] CLI: `--niche`, `--topic`, `--script` flags — needed for watched folder and automation
- [ ] Image/audio caching — required to avoid hitting API rate limits at production volume

### Add After Validation (v1.x)

Add once core pipeline is proven to produce good output consistently.

- [ ] Watched folder mode — trigger: CTVs request unattended batch processing
- [ ] Auto mode (Gemini topic → script) — trigger: CTVs want to start from topic, not full script
- [ ] Graceful retry with backoff per slide — trigger: flaky API errors appear in production logs
- [ ] Job summary report — trigger: batch runs make per-video review impractical
- [ ] Slide-level progress log with failure details — trigger: CTVs report "I don't know what went wrong"

### Future Consideration (v2+)

Defer until v1 is stable and the team has validated the workflow.

- [ ] Caption/subtitle overlay on video — defer: high complexity, requires dedicated phase
- [ ] Per-slide regeneration (cherry-pick re-runs) — defer: requires job state serialization
- [ ] Direct social media publishing — defer: external API compliance burden, scope risk
- [ ] Cloud storage upload — defer: local output sufficient until team is distributed

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Script parser | HIGH | MEDIUM | P1 |
| Per-slide image fetch | HIGH | MEDIUM | P1 |
| Per-slide TTS voiceover | HIGH | MEDIUM | P1 |
| FFmpeg video assembly | HIGH | HIGH | P1 |
| Slide PNG export | HIGH | LOW | P1 |
| Per-slide skip on error | HIGH | MEDIUM | P1 |
| Output organized by date/niche | HIGH | LOW | P1 |
| Gradio UI (full) | HIGH | MEDIUM | P1 |
| CLI support | HIGH | LOW | P1 |
| Image/audio caching | HIGH | MEDIUM | P1 |
| Niche routing (image style, voice, music) | HIGH | LOW | P1 |
| Progress feedback in Gradio | MEDIUM | LOW | P1 |
| Slide image gallery (live preview) | MEDIUM | LOW | P1 |
| Watched folder mode | HIGH | MEDIUM | P2 |
| Auto mode (Gemini) | MEDIUM | MEDIUM | P2 |
| Graceful retry with backoff | MEDIUM | LOW | P2 |
| Job summary report | MEDIUM | LOW | P2 |
| Slide-level progress log | MEDIUM | LOW | P2 |
| Caption/subtitle overlay | MEDIUM | HIGH | P3 |
| Per-slide regeneration | LOW | HIGH | P3 |
| Direct publishing | LOW | HIGH | P3 |

**Priority key:**
- P1: Must have for launch
- P2: Should have, add when possible
- P3: Nice to have, future consideration

## Competitor Feature Analysis

| Feature | CapCut (manual) | Canva Video (manual) | Our Approach |
|---------|-----------------|----------------------|--------------|
| Script-to-video | Manual assembly | Manual assembly | Fully automated from text |
| Vietnamese TTS | Paid/limited | Paid | Edge TTS (free, offline-capable) |
| Niche-specific image style | Manual search | Manual search | Automated routing to Pexels/Pollinations.ai by niche |
| Batch processing | None (one at a time) | None | Watched folder, CLI, queue |
| Output organization | Manual | Manual | Automatic by date/niche |
| Error recovery | N/A (manual) | N/A (manual) | Per-slide skip, retry, logging |
| Production scale (20+/week) | High CTV labor | High CTV labor | Near-zero CTV labor per video |

Note: Competitor analysis is based on general knowledge of these tools as of mid-2025. Their current feature sets may have changed. Confidence: LOW.

## Implementation Notes by Feature Area

### Script Parser
Vietnamese text does not use Latin sentence boundaries reliably. The parser should split on double newlines (paragraph breaks) first, then fall back to sentence detection if slides are too short or too long. Word count per slide should target 20-40 words for TTS audio of 4-8 seconds per slide. Enforce the 8-15 slide constraint by truncating or merging, not silently dropping content.

### Gradio UI Architecture
The pipeline function must be a Python generator (using `yield`) to support both `gr.Progress` updates and live `gr.Gallery` updates. A blocking function that returns at the end cannot support either. Design this from the start — it affects how the pipeline core is structured (must emit intermediate results, not just a final return value).

### Watched Folder
Use `watchdog` (Python library) for cross-platform filesystem event monitoring. Monitor for `on_created` events on `.txt` files. Move processed files to `processed/` subdirectory after completion (success or failure) to prevent re-processing. Run the watcher as a daemon thread alongside an optional lightweight Gradio status UI or as a standalone CLI process.

### Cache Design
Key structure: `cache/<type>/<niche>/<hash>.ext` where `type` is `image` or `audio`, `niche` is the content niche, and `hash` is a deterministic hash of the query string. This allows cache inspection and selective clearing by niche. For audio, hash the TTS text + voice ID. For images, hash the prompt string + API source.

### Error Handling Pattern
Each slide step (image, audio) should be wrapped in a try/except that logs the error to a per-job error list, substitutes a fallback (blank 1080x1920 image for missing image, silence audio of correct duration for missing TTS), and continues. The job summary should report: total slides, succeeded, failed (with reasons), and whether the final video was produced.

## Sources

- PROJECT.md — project requirements, constraints, and key decisions (primary context)
- Gradio documentation (training data, Gradio 4.x, HIGH confidence for component patterns)
- Edge TTS Python library patterns (training data, MEDIUM confidence)
- FFmpeg H.264 encoding for vertical video (training data, HIGH confidence)
- `watchdog` Python library for filesystem monitoring (training data, HIGH confidence)
- General video pipeline architecture patterns (training data, MEDIUM confidence)
- Pexels and Pollinations.ai API behavior (training data, MEDIUM confidence — verify rate limits and response formats during implementation)

Note: WebSearch and WebFetch tools were unavailable during this research session due to an API model configuration issue. Competitive landscape analysis is based on training data (confidence: LOW). Core pipeline and tooling recommendations are HIGH-MEDIUM confidence based on well-established Python library patterns.

---
*Feature research for: Automated text-to-video pipeline (TikTok/Reels, Vietnamese)*
*Researched: 2026-03-05*
