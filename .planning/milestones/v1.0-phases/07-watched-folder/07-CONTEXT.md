# Phase 7: Watched Folder - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

A daemon that watches an input directory, detects new .txt script files dropped by CTVs, runs each through `PipelineRunner.run()`, and moves the source file to `done/` or `failed/`. Fully unattended — no user interaction during processing. Niche detection, file stability, logging, and process lifecycle are all handled by the watcher itself.

</domain>

<decisions>
## Implementation Decisions

### Niche detection
- Input folder is split into per-niche subfolders: `input/tien_hiep/`, `input/ngon_tinh/`, `input/selfhelp/`
- The watcher determines niche from which subfolder the file was dropped into — no naming convention required from CTVs
- On startup, scan all three subfolders and process any .txt files already present (startup scan)
- After processing, the original .txt file moves to `input/<niche>/done/` (success) or `input/<niche>/failed/` (failure) — files stay within their niche subfolder

### File stability detection
- Use stable-size polling — no .ready sentinel required from CTVs
- Poll interval: 1 second
- Stability threshold: 2 consecutive checks with no size change = file is ready to process
- Effective minimum wait: ~2 seconds after write completes — fast enough for LAN/local copies

### Logging / visibility
- Per-file sidecar `.log` written next to the moved file: `input/<niche>/done/script.log` or `input/<niche>/failed/script.log`
- Sidecar content: same format as CLI summary report (Job, Niche, Slides, Errors, Output, MP4, Time) — reuses existing `_print_summary` logic
- Additionally: Python `logging` module to stdout at INFO level — operators can tail the process or redirect to a file
- No separate central log file — stdout + sidecar covers both operator and CTV visibility needs

### Process lifecycle
- Foreground daemon: `python watcher.py` — operator uses tmux/screen or terminal redirect
- Single-file sequential processing — one job at a time across all niche subfolders; no concurrent jobs
- Per-file exception handling: any unhandled error on a file moves it to `failed/`, writes sidecar with error, and the watcher continues running — one bad file never kills the daemon
- Graceful shutdown on SIGINT/Ctrl+C (stop accepting new files, let current job finish)

### Claude's Discretion
- Exact watchdog Observer configuration (recursive vs non-recursive, event filter)
- Order in which pending files are processed when multiple files are present at startup or arrive simultaneously
- Whether `watcher.py` lives at project root or in a `scripts/` subdirectory

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `PipelineRunner.run(job, on_progress=None)` (`pipeline/runner.py`): the integration seam — Phase 7 calls this with `on_progress=None` (no UI)
- `PipelineJob` (`pipeline/models.py`): accepts `niche` + `script` (file content string) — watcher reads the .txt file and passes content as `script`
- `RunnerResult` (`pipeline/runner.py`): contains `pipeline_result.success`, `slide_errors`, `elapsed_seconds`, `slides_attempted`, `slides_succeeded` — sidecar log reads from this
- `_print_summary()` (`main.py`): already formats the summary report in the agreed format — watcher can reuse or replicate this logic for sidecar writing
- `AppConfig` (`pipeline/config.py`): provides `AppConfig.niches` for valid niche validation
- `make_output_dir` (`pipeline/config.py`): resolves `outputs/YYYY-MM-DD/<niche>/<job_id>/` — used by runner automatically

### Established Patterns
- `.venv/bin/python3` for all Python commands
- All mutable state scoped inside `run()` — watcher spawns a fresh `PipelineRunner()` per file
- `asyncio.run()` is already inside `PipelineRunner.run()` — watcher is synchronous, no extra event loop needed
- Python `logging` module already used throughout `runner.py` — continue the same pattern

### Integration Points
- `watcher.py` (new, project root) — imports `PipelineRunner`, `PipelineJob`, `AppConfig`; uses `watchdog` library for filesystem events
- No changes to `runner.py`, `main.py`, or `app.py` — Phase 7 is purely additive
- Input folder root configurable (default: `input/`) — subfolders `tien_hiep/`, `ngon_tinh/`, `selfhelp/` created by watcher on startup if missing
- `done/` and `failed/` subdirs also created by watcher on startup if missing

</code_context>

<specifics>
## Specific Ideas

- `--quiet` flag in main.py was already noted in Phase 5 CONTEXT as "the intended interface for Phase 7 watched-folder invocation" — confirmed: Phase 7 calls `PipelineRunner.run()` directly (not via CLI), passing `on_progress=None`
- Sidecar log format mirrors CLI summary exactly so CTVs get the same information a CLI user would see

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 07-watched-folder*
*Context gathered: 2026-03-05*
