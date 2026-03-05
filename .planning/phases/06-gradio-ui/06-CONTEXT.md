# Phase 6: Gradio UI - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Web UI (app.py) wrapping PipelineRunner.run() — niche selector, topic/script input, real-time per-slide progress, slide image gallery preview, and MP4 + ZIP downloads. CLI and watched-folder are separate phases and already complete. No new pipeline logic lives here.

</domain>

<decisions>
## Implementation Decisions

### Input mode switching
- Radio buttons ("Auto / Manual") above the input area — not tabs, not all-fields-visible
- Auto mode shows: topic text input only
- Manual mode shows: script textarea + file upload button (both visible simultaneously)
- File upload populates nothing automatically — textarea content takes priority over uploaded file if both are present
- Niche dropdown uses raw keys: tien_hiep, ngon_tinh, selfhelp (no friendly display name — CTVs know these terms)
- No client-side validation before Generate — backend error surfaces via Gradio's error mechanism

### Live progress display
- gr.Progress bar + a status text area (gr.Textbox or gr.Markdown) below it
- Status text updates per stage:
  - Per-slide: "Fetching slide N/M assets..."
  - Compositing step: "Compositing video..."
  - Full success: "Generation complete!"
  - Partial success: "Done with warnings: N slides failed"
- Status text and progress bar reset (cleared) when Generate is clicked — clean slate per run
- Gradio queue (demo.queue()) handles concurrency — no manual button disabling

### Post-generation output layout
- Gallery appears all at once when PipelineRunner.run() returns — not streaming slide-by-slide
- Layout order: gallery first, then download buttons below
  - [ slide gallery ]
  - [ Download MP4 ]  [ Download ZIP ]
- Output section (gallery + downloads) hidden on page load — visible only after a run completes
- Output cleared when user clicks Generate again — always shows latest run only

### Partial failure visibility
- Partial success (some slides failed, job succeeded): warning banner — "N slides failed — M slides included in output."
- Full pipeline failure (>30% slides failed, or compositor crashed): gr.Error() raised — Gradio red error modal, no gallery or downloads shown
- Status text distinguishes: "Generation complete!" (all ok) vs "Done with warnings: N slides failed" (partial)

### Claude's Discretion
- Concurrency bridge: how to call PipelineRunner.run() (which uses asyncio.run() internally) from inside a Gradio async callback — use ThreadPoolExecutor or run_in_executor to avoid event loop conflicts
- Exact gr.* component choices (gr.Radio, gr.Dropdown, gr.Textbox, gr.Gallery, gr.File, etc.)
- app.py internal structure (single demo block, or helper functions)
- Whether app.py uses gr.Blocks or gr.Interface

</decisions>

<specifics>
## Specific Ideas

- Layout mockup captured during discussion:
  ```
  Niche:   [tien_hiep v]
  Mode:    ( ) Auto  (.) Manual

  [Script textarea                    ]
  [                                   ]
  [ Upload .txt ]

  [ Generate ]

  [=========>    ] 45%
  Fetching slide 5/10 assets...

  [ slide gallery: all slides ]
  [ slide1.png ] [ slide2.png ] [ ... ]

  [ Download MP4 ]  [ Download ZIP ]
  ```
- Warning banner for partial failure:
  `Warning: 2 slides failed — 8 slides included in output.`
- Status text transitions:
  - During fetch: "Fetching slide 5/10 assets..."
  - During compose: "Compositing video..."
  - On completion: "Generation complete!" or "Done with warnings: 2 slides failed"

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- `PipelineRunner` (`pipeline/runner.py`): `run(job, on_progress)` is sync — on_progress(slide_index, total, stage) callback interface is locked. app.py wraps it and passes its own progress callback.
- `RunnerResult` (`pipeline/runner.py`): has `pipeline_result.video_path`, `pipeline_result.slide_paths`, `slide_errors`, `slides_attempted`, `slides_succeeded` — all needed for output display and warning banner.
- `PipelineJob` (`pipeline/models.py`): fields `niche`, `topic`, `script` — app.py constructs one per Generate click.
- `AppConfig.niches` (`pipeline/config.py`): dict of valid niche keys — used to populate the dropdown.

### Established Patterns
- `asyncio.run()` used inside `PipelineRunner.run()` for the async fetch bridge — conflicts with Gradio's own event loop. Must run pipeline in a thread (ThreadPoolExecutor / asyncio.run_in_executor) from Gradio callbacks.
- All mutable job state scoped to `run()` call — no module-level state, so concurrent users are safe as long as each Generate click constructs a fresh PipelineJob and calls run() in its own thread.
- STATE.md blocker: "Gradio 6.x demo.queue() and gr.Progress behavior is MEDIUM confidence — verify against Gradio 6.8.0 changelog before Phase 6 implementation."

### Integration Points
- `app.py` (new, project root) — Gradio app entry point; imports PipelineRunner, PipelineJob, AppConfig
- `demo.queue()` required for generator-style progress and concurrent submissions
- Phase 7 (watched-folder) also calls PipelineRunner.run() — same interface, no UI

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 06-gradio-ui*
*Context gathered: 2026-03-05*
