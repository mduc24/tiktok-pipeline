# Phase 5: Pipeline Orchestration + CLI - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Wire all existing pipeline components (`ScriptProvider`, `ScriptParser`, `AssetFetcher`, `Compositor`, `OutputOrganizer`) into a single `PipelineRunner.run()` call that drives a job from spec to organized output. Expose that via `main.py` CLI with `--niche`, `--topic`, and `--script` flags. No Gradio UI — that is Phase 6. No watched-folder mode — that is Phase 7.

</domain>

<decisions>
## Implementation Decisions

### on_progress callback
- `PipelineRunner.run(job, on_progress=None)` — optional callable, defaults to no-op
- Signature: `on_progress(slide_index: int, total: int, stage: str)`
  - `stage` values: `'fetching_assets'`, `'compositing'`, `'complete'`, `'failed'`
  - `slide_index == -1` for composition-level events (not tied to a specific slide)
- Per-slide failure: emit `on_progress(slide_index, total, 'failed')`, accumulate error in `PipelineResult`, continue to next slide — consistent with RELI-01 (skip-on-error)
- Composition step fires two events: `on_progress(-1, total, 'compositing')` then `on_progress(-1, total, 'complete')`
- CLI passes `None` (or a printing lambda); Gradio (Phase 6) passes its `gr.Progress` wrapper

### CLI output during execution
- Print per-slide status lines to stdout as each slide completes:
  - Success: `[3/10] Slide 3: assets fetched`
  - Failure: `[3/10] Slide 3: FAILED (image timeout)`
- `--quiet` flag suppresses per-slide lines — only the final summary is printed. Useful for unattended/cron use
- Warnings and errors go to stderr; progress and summary go to stdout
- Exit codes:
  - `0` — job completed successfully (partial slides ok, as long as <30% failed)
  - `1` — pipeline failure (>30% slides failed, or compositor crashed — `PipelineResult.success == False`)
  - `2` — input error (bad arguments, missing file, invalid niche)

### Summary report format
- Plain text table printed to stdout immediately after `run()` returns (no user interaction)
- Required fields:
  - `Job: <job_id>`
  - `Niche: <niche>`
  - `Slides: <total> total, <ok> ok, <skipped> skipped`
  - `Errors: <slide_N>: <reason>` (one line per failed slide; omit section if none)
  - `Output: <output_dir>`
  - `MP4: <video_path>` (or `MP4: none` if composition failed)
  - `Time: <mm:ss>`
- Summary is stdout only — no file written to output directory

### CLI input validation
- `--niche` is required — no default. Checked at CLI level against valid NicheConfig keys; print `"Unknown niche. Valid: tien_hiep, ngon_tinh, selfhelp"` + exit 2 if invalid
- `--topic` and `--script` are mutually exclusive — if both provided, print error to stderr + exit 2
- `--script <path>` validates file exists before constructing PipelineJob — exit 2 with clear error if missing
- `--niche` + (`--topic` OR `--script`) — one of the two is required; if neither provided, print usage + exit 2

### Claude's Discretion
- Async event loop strategy inside `PipelineRunner.run()` for coordinating `AssetFetcher` (async) and `Compositor` (sync FFmpeg calls)
- Internal class structure of `PipelineRunner` (single class, dataclass, or module-level function)
- Whether `main.py` uses `argparse` or `click`
- Exact wording of error messages for invalid inputs

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `PipelineJob` (`pipeline/models.py`): already has `job_id`, `niche`, `topic`, `script`, `slides` fields; model-level `@model_validator` requires `topic` OR `script` — CLI validation is a superset of this
- `PipelineResult` (`pipeline/models.py`): already has `job_id`, `output_dir`, `video_path`, `slide_paths`, `success`, `error_message`, `slides_attempted`, `slides_succeeded` — summary report reads directly from this
- `ScriptParser` + `ScriptProvider` (`pipeline/script.py`): parser splits raw text; provider calls Gemini from a topic
- `AssetFetcher` (`pipeline/assets.py`): `fetch_all()` is async — runner needs an event loop strategy
- `Compositor` (`pipeline/compositor.py`): `compose()` is sync — receives `list[SlideAssets]` + music path, returns `PipelineResult`
- `OutputOrganizer` (`pipeline/compositor.py`): `move(src, dst)` for atomic output placement
- `make_output_dir` (`pipeline/config.py`): already resolves `outputs/YYYY-MM-DD/<niche>/<job_id>/`
- `pipeline/__init__.py`: exports all modules except `Compositor`, `ScriptParser`, `ScriptProvider` — runner will import these directly

### Established Patterns
- `.venv/bin/python3` for all Python commands
- All mutable job state scoped to `run()` call — no module-level mutable state
- `PipelineResult(success=False)` returned (not raised) on compositor failure
- `generate()` returns `None` on retry exhaustion — runner decides to skip slide
- `edge-tts` uses `async def` with dedicated thread event loop (not `asyncio.run()` inside sync context)

### Integration Points
- `pipeline/runner.py` (new) — `PipelineRunner` class lives here; imported by both `main.py` and `app.py` (Phase 6)
- `main.py` (new, project root) — CLI entry point; constructs `PipelineJob`, calls `PipelineRunner.run()`, prints progress + summary
- Phase 6 (`app.py`) will import `PipelineRunner` and pass `gr.Progress` as `on_progress`
- Phase 7 (watched-folder) will call `PipelineRunner.run()` without a UI callback

</code_context>

<specifics>
## Specific Ideas

- Summary report format modeled on the selected preview:
  ```
  Job:     abc-def-123
  Niche:   selfhelp
  Slides:  10 total, 9 ok, 1 skipped
  Errors:  slide_3: image timeout
  Output:  outputs/2026-03-05/selfhelp/abc-123/
  MP4:     outputs/2026-03-05/selfhelp/abc-123/video.mp4
  Time:    1:23
  ```
- `--quiet` flag is the intended interface for Phase 7 watched-folder invocation

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 05-pipeline-orchestration-cli*
*Context gathered: 2026-03-05*
