# Phase 5: Pipeline Orchestration + CLI - Research

**Researched:** 2026-03-05
**Domain:** Python async/sync bridging, argparse CLI, pipeline orchestration
**Confidence:** HIGH

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**on_progress callback**
- `PipelineRunner.run(job, on_progress=None)` — optional callable, defaults to no-op
- Signature: `on_progress(slide_index: int, total: int, stage: str)`
  - `stage` values: `'fetching_assets'`, `'compositing'`, `'complete'`, `'failed'`
  - `slide_index == -1` for composition-level events (not tied to a specific slide)
- Per-slide failure: emit `on_progress(slide_index, total, 'failed')`, accumulate error in `PipelineResult`, continue to next slide — consistent with RELI-01 (skip-on-error)
- Composition step fires two events: `on_progress(-1, total, 'compositing')` then `on_progress(-1, total, 'complete')`
- CLI passes `None` (or a printing lambda); Gradio (Phase 6) passes its `gr.Progress` wrapper

**CLI output during execution**
- Print per-slide status lines to stdout as each slide completes:
  - Success: `[3/10] Slide 3: assets fetched`
  - Failure: `[3/10] Slide 3: FAILED (image timeout)`
- `--quiet` flag suppresses per-slide lines — only final summary is printed
- Warnings and errors go to stderr; progress and summary go to stdout
- Exit codes:
  - `0` — job completed successfully (partial slides ok, as long as <30% failed)
  - `1` — pipeline failure (>30% slides failed, or compositor crashed — `PipelineResult.success == False`)
  - `2` — input error (bad arguments, missing file, invalid niche)

**Summary report format**
- Plain text table printed to stdout immediately after `run()` returns
- Required fields: `Job:`, `Niche:`, `Slides:`, `Errors:`, `Output:`, `MP4:`, `Time:`
- Summary is stdout only — no file written to output directory

**CLI input validation**
- `--niche` is required — no default; validated against valid NicheConfig keys
- `--topic` and `--script` are mutually exclusive
- `--script <path>` validates file exists before constructing PipelineJob — exit 2 if missing
- One of `--topic` or `--script` is required; if neither provided, print usage + exit 2

### Claude's Discretion
- Async event loop strategy inside `PipelineRunner.run()` for coordinating `AssetFetcher` (async) and `Compositor` (sync FFmpeg calls)
- Internal class structure of `PipelineRunner` (single class, dataclass, or module-level function)
- Whether `main.py` uses `argparse` or `click`
- Exact wording of error messages for invalid inputs

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SCRP-04 | CLI supports `--niche`, `--topic`, and `--script` flags sharing the same pipeline core as the UI | `argparse` stdlib (no install), `ScriptProvider.provide()` and `ScriptProvider.provide_from_file()` already exist, `PipelineJob` model-level validator already enforces `topic OR script` |
| AUTO-02 | Per-job summary report generated on completion: total slides, skipped slides, errors, output path | `PipelineResult` already carries `job_id`, `output_dir`, `video_path`, `slides_attempted`, `slides_succeeded`; `success` flag; `error_message` — all fields needed for the summary are already present |
</phase_requirements>

## Summary

Phase 5 wires five already-built components (`ScriptProvider`, `ScriptParser`, `AssetFetcher`, `Compositor`, `OutputOrganizer`) into a single `PipelineRunner.run()` that drives a job from spec to organized output. The dominant technical challenge is bridging the async `AssetFetcher.fetch_all()` with the synchronous `Compositor.compose()` inside a single, reentrant `run()` call that is itself callable from both a CLI (`main.py`) and a Gradio event loop (Phase 6).

All data models are complete — `PipelineJob`, `PipelineResult`, `Slide`, `SlideAssets` in `pipeline/models.py` carry every field the runner and summary report need. The valid niche keys live in `AppConfig.niches` (loaded from `niches.yaml`). The 30%-failure threshold logic is already enforced by `AssetFetcher`; `Compositor.compose()` also returns `PipelineResult(success=False)` rather than raising, so the runner only needs to inspect the return value.

`argparse` (stdlib, already available) is the correct choice for `main.py` — `click` is not installed and would require a new dependency. The event loop strategy inside `run()` should use `asyncio.run()` for the async fetch phase, which is safe here because `run()` is called from a plain synchronous context (CLI main); the STATE.md caution about `asyncio.run()` only applies inside Gradio callbacks (Phase 6 will wrap differently).

**Primary recommendation:** Implement `PipelineRunner` as a single class in `pipeline/runner.py` with one public method `run(job, on_progress=None)`. Use `asyncio.run()` inside `run()` to drive `AssetFetcher.fetch_all()`, then call `Compositor.compose()` synchronously. The CLI in `main.py` uses `argparse` with explicit argument groups and `sys.exit()` for error codes.

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| argparse | stdlib | CLI argument parsing | Already available, no install needed; `click` not installed |
| asyncio | stdlib | Drive async `AssetFetcher.fetch_all()` from sync context | Already used throughout the pipeline |
| time | stdlib | Measure job wall-clock time for `Time:` summary field | Simplest approach, no extra deps |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| logging | stdlib | Warnings/errors to stderr | All existing modules use `logging.getLogger(__name__)` |
| sys | stdlib | `sys.exit()` for exit codes; `sys.stderr` for error output | Standard pattern for CLI exit codes |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| argparse | click | click is richer but not installed; adding a new dep just for CLI is not justified |
| asyncio.run() | concurrent.futures.ThreadPoolExecutor | asyncio.run() is simpler and correct here; ThreadPoolExecutor needed only if run() must itself be async (it doesn't) |

**Installation:**

No new packages required. All dependencies are already in `requirements.txt`.

## Architecture Patterns

### Recommended Project Structure
```
pipeline/
├── runner.py        # PipelineRunner class (new)
main.py              # CLI entry point (new, project root)
tests/
└── unit/
    ├── test_runner.py     # Wave 0 gap — unit tests for PipelineRunner
    └── test_main_cli.py   # Wave 0 gap — CLI integration tests
```

### Pattern 1: PipelineRunner — sync wrapper around async fetch

**What:** `run()` is a sync method. It calls `asyncio.run(fetcher.fetch_all(...))` to drive the async phase, then calls `compositor.compose(...)` synchronously. The `on_progress` callback is called in-between (or as a no-op if `None`).

**When to use:** CLI invocation and watched-folder (Phase 7) — both are sync callers. Gradio (Phase 6) will wrap differently by running the event loop its own way.

**Example:**
```python
# Source: existing pattern from pipeline/assets.py + project STATE.md decisions

import asyncio
import time
from pipeline.models import PipelineJob, PipelineResult
from pipeline.config import AppConfig, make_output_dir
from pipeline.script import ScriptProvider, ScriptParser
from pipeline.assets import AssetFetcher
from pipeline.compositor import Compositor

class PipelineRunner:
    def run(
        self,
        job: PipelineJob,
        on_progress=None,
    ) -> PipelineResult:
        _cb = on_progress or (lambda *_: None)
        start = time.monotonic()

        # 1. Resolve slides (already set, or parse from topic/script)
        if not job.slides:
            provider = ScriptProvider(job.niche)
            if job.topic:
                job.slides = provider.provide(job.topic)
            else:
                job.slides = provider.provide_from_file(job.script)

        total = len(job.slides)
        output_dir = make_output_dir(AppConfig.outputs_dir, job.niche, job.job_id)

        # 2. Async asset fetch phase
        fetcher = _build_asset_fetcher()
        slide_errors: dict[int, str] = {}
        try:
            assets, music_path = asyncio.run(
                fetcher.fetch_all(job.slides, job.niche, job.job_id, output_dir)
            )
        except PipelineError as exc:
            # >30% slides failed — return failure result
            return PipelineResult(
                job_id=job.job_id,
                output_dir=output_dir,
                success=False,
                error_message=str(exc),
            )

        # 3. Emit per-slide progress (fetching_assets stage)
        #    Note: AssetFetcher returns only successful assets — failed ones were logged.
        succeeded_indices = {a.slide_index for a in assets}
        for slide in job.slides:
            if slide.index in succeeded_indices:
                _cb(slide.index, total, 'fetching_assets')
            else:
                slide_errors[slide.index] = "asset fetch failed"
                _cb(slide.index, total, 'failed')

        # 4. Sync composition
        _cb(-1, total, 'compositing')
        compositor = Compositor()
        result = compositor.compose(assets, music_path, job.job_id, output_dir)
        _cb(-1, total, 'complete')

        # 5. Populate slide error count on result for summary
        result.slides_attempted = total
        result.slides_succeeded = len(succeeded_indices)
        return result, slide_errors, time.monotonic() - start
```

**Note on return signature:** The runner may return a tuple `(PipelineResult, slide_errors, elapsed)` internally, or carry these fields on an extended result type. The planner should decide — this research exposes the tradeoff. A cleaner option is a `RunnerResult` dataclass wrapping `PipelineResult` + `slide_errors` + `elapsed`. This avoids mutating the Pydantic model.

### Pattern 2: on_progress callback — null-safe wrapper

**What:** Guard every `on_progress` call with `_cb = on_progress or (lambda *_: None)` at the top of `run()`. This means no `if on_progress:` checks scattered through the method body.

```python
_cb = on_progress or (lambda *_: None)
```

### Pattern 3: argparse with mutual-exclusion group

**What:** Use `parser.add_mutually_exclusive_group(required=False)` for `--topic` / `--script`. Manual check for "neither provided" to produce exit code 2 with usage message.

**Example:**
```python
# Source: Python stdlib argparse docs
import argparse
import sys

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Generate TikTok/Reels video from niche + topic or script",
    )
    parser.add_argument("--niche", required=True, help="Content niche (tien_hiep, ngon_tinh, selfhelp)")
    parser.add_argument("--quiet", action="store_true", help="Suppress per-slide status lines")

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--topic", help="Topic for auto script generation (Gemini)")
    mode.add_argument("--script", help="Path to pre-written script .txt file")

    return parser

def main():
    parser = _build_parser()
    args = parser.parse_args()

    # Validate niche
    from pipeline.config import AppConfig
    valid = list(AppConfig.niches.keys())
    if args.niche not in valid:
        print(f"Unknown niche. Valid: {', '.join(valid)}", file=sys.stderr)
        sys.exit(2)

    # Require one of --topic or --script
    if not args.topic and not args.script:
        parser.print_usage(sys.stderr)
        print("error: one of --topic or --script is required", file=sys.stderr)
        sys.exit(2)

    # Validate --script file
    if args.script:
        from pathlib import Path
        if not Path(args.script).exists():
            print(f"error: script file not found: {args.script}", file=sys.stderr)
            sys.exit(2)
```

### Pattern 4: Summary report — formatted to stdout

**What:** Print a left-aligned label/value table immediately after `run()` returns. All on stdout except errors to stderr.

**Example:**
```python
def _print_summary(result, niche, slide_errors, elapsed_seconds):
    def fmt_time(s):
        m, sec = divmod(int(s), 60)
        return f"{m}:{sec:02d}"

    skipped = result.slides_attempted - result.slides_succeeded
    print(f"Job:     {result.job_id}")
    print(f"Niche:   {niche}")
    print(f"Slides:  {result.slides_attempted} total, {result.slides_succeeded} ok, {skipped} skipped")
    if slide_errors:
        for idx, reason in sorted(slide_errors.items()):
            print(f"Errors:  slide_{idx}: {reason}")
    print(f"Output:  {result.output_dir}")
    print(f"MP4:     {result.video_path or 'none'}")
    print(f"Time:    {fmt_time(elapsed_seconds)}")
```

### Anti-Patterns to Avoid

- **Calling `asyncio.run()` inside a Gradio event handler:** The STATE.md explicitly records this as a known error. Phase 5 `run()` only uses `asyncio.run()` from a sync CLI context. Phase 6 will need a different bridging strategy.
- **Storing slide_errors or elapsed on PipelineResult model:** Pydantic models from previous phases are frozen in their field contract for downstream consumers (Phase 6, Phase 7). Avoid adding runner-specific fields to `PipelineResult` — use a separate `RunnerResult` wrapper or tuple return.
- **Module-level mutable state in runner.py:** STATE.md decision from init: "All mutable job state scoped to `PipelineRunner.run()` call — never module-level variables."
- **Constructing `AssetFetcher` dependencies at module import:** `CacheManager`, `ImageFetcher`, `AudioGen` should be constructed inside `run()` or in a factory, not at import time. This avoids issues when the module is imported by tests without real API keys.
- **Calling `sys.exit()` from inside `PipelineRunner.run()`:** The runner must remain usable by non-CLI callers (Gradio, Phase 7). Exit logic belongs exclusively in `main.py`.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Argument parsing | Custom `sys.argv` parser | `argparse` (stdlib) | Handles `--help`, type coercion, usage printing; mutual exclusion groups built-in |
| Mutual exclusion of --topic/--script | Manual if-else in arg handling | `parser.add_mutually_exclusive_group()` | argparse enforces this and produces correct error messages automatically |
| Async-to-sync bridge | Thread pool or custom event loop | `asyncio.run()` | `fetch_all()` is already an async coroutine; `asyncio.run()` is the stdlib-blessed approach for one-shot async invocation from sync code |
| Timing | `datetime.datetime.now()` subtraction | `time.monotonic()` | Monotonic clock is immune to system clock adjustments; correct for duration measurement |

**Key insight:** This phase is pure integration — every complex capability (async fetch, exponential backoff, FFmpeg composition, output organization) already exists and is tested. The runner is a thin coordinator, not a new engine.

## Common Pitfalls

### Pitfall 1: `asyncio.run()` nested inside an already-running event loop
**What goes wrong:** If something (a test framework, Gradio, Jupyter) has already started an event loop, calling `asyncio.run()` raises `RuntimeError: This event loop is already running`.
**Why it happens:** `asyncio.run()` creates and closes a new event loop; it cannot be called when one is already active.
**How to avoid:** For Phase 5 (CLI only), `asyncio.run()` is safe because `main.py` is invoked from a plain Python process with no running loop. For tests, use `pytest-asyncio` with `asyncio_mode = auto` (already configured in `pytest.ini`) — test functions marked `async def` get their own loop.
**Warning signs:** `RuntimeError: This event loop is already running` in test output.

### Pitfall 2: AssetFetcher failure modes not surfaced to on_progress
**What goes wrong:** `AssetFetcher.fetch_all()` returns only the *successful* `SlideAssets` — failed slides are simply absent from the list. If the runner only iterates over successful assets when emitting `on_progress`, failed slides never get `'failed'` events.
**Why it happens:** The runner must reconcile `job.slides` (all slides) against the returned `assets` (subset) to identify which slides failed.
**How to avoid:** Build a `succeeded_indices = {a.slide_index for a in assets}` set, then iterate `job.slides` to identify the complement and emit `'failed'` for missing indices.

### Pitfall 3: Mutating `PipelineResult` after `Compositor.compose()` returns
**What goes wrong:** `PipelineResult` is a Pydantic v2 `BaseModel`. Pydantic v2 models are mutable by default, but `slides_attempted` and `slides_succeeded` in `PipelineResult` are already populated by `Compositor.compose()`. The runner's `slides_attempted` (based on `len(job.slides)`) may differ from what the compositor computed (based on assets it received).
**Why it happens:** The compositor only knows about assets it received — it does not know about slides that failed at the asset-fetch stage. So `slides_attempted` in the compositor result reflects assets passed in, not total slides in the job.
**How to avoid:** The runner should override these fields on the returned `PipelineResult` with job-level totals before returning/reporting. Alternatively, use a `RunnerResult` wrapper that combines `PipelineResult` with runner-computed totals.

### Pitfall 4: Exit code 1 vs exit code 2 confusion
**What goes wrong:** Using exit code 1 for both input errors and pipeline failures makes it impossible for callers (Phase 7 cron) to distinguish "wrong arguments" from "pipeline actually ran but failed".
**Why it happens:** Developers default to `sys.exit(1)` for all failures.
**How to avoid:** Strictly enforce: exit 2 = input validation failure (never ran the pipeline); exit 1 = pipeline ran but `PipelineResult.success == False`.

### Pitfall 5: ScriptProvider raises on invalid niche before CLI validates it
**What goes wrong:** `ScriptProvider.__init__` raises `ValueError` if niche is not in `NICHE_SYSTEM_PROMPTS`. If CLI constructs `ScriptProvider` before validating the niche against `AppConfig.niches`, the error message is a `ValueError` traceback rather than the friendly "Unknown niche. Valid: ..." message.
**Why it happens:** `NICHE_SYSTEM_PROMPTS` keys in `script.py` and `AppConfig.niches` keys from `niches.yaml` should match, but if they diverge (e.g., a new niche added to yaml but not to the dict), the user sees confusing errors.
**How to avoid:** Validate `--niche` against `AppConfig.niches.keys()` in `main.py` *before* constructing any pipeline objects. This is the authoritative source.

### Pitfall 6: Slide index tracking with on_progress during asset fetch
**What goes wrong:** `AssetFetcher.fetch_all()` runs all slides concurrently. It does not call `on_progress` per slide — it returns only after all slides complete. The `on_progress(slide_index, total, 'fetching_assets')` events must be emitted *after* `fetch_all()` returns, by reconciling the returned assets list.
**Why it happens:** The async concurrent design of `AssetFetcher` does not support mid-flight callbacks.
**How to avoid:** Emit all `'fetching_assets'` and `'failed'` events in a post-fetch loop, not inside `fetch_all()`. This is consistent with the CONTEXT.md design: `on_progress` is a reporting callback, not a concurrency primitive.

## Code Examples

Verified patterns from existing codebase:

### Constructing AssetFetcher (dependencies)
```python
# Source: pipeline/assets.py, pipeline/audio.py, pipeline/cache.py
from pipeline.cache import CacheManager
from pipeline.config import AppConfig
from pipeline.assets import ImageFetcher, AssetFetcher
from pipeline.audio import AudioGen

def _build_asset_fetcher() -> AssetFetcher:
    cache = CacheManager(AppConfig.cache_dir, AppConfig.cache_max_size_gb)
    image_fetcher = ImageFetcher(cache)
    audio_gen = AudioGen(cache)
    return AssetFetcher(image_fetcher, audio_gen)
```

### Calling ScriptProvider (both modes)
```python
# Source: pipeline/script.py ScriptProvider
provider = ScriptProvider(niche)          # validates niche key
slides = provider.provide(topic)          # auto: Gemini API
slides = provider.provide_from_file(path) # manual: reads UTF-8 .txt
```

### Constructing PipelineJob from CLI args
```python
# Source: pipeline/models.py PipelineJob
from pipeline.models import PipelineJob
job = PipelineJob(
    niche=args.niche,
    topic=args.topic,    # None if --script was provided
    script=args.script,  # None if --topic was provided
)
# Note: PipelineJob.@model_validator enforces topic OR script — redundant with CLI
# validation but provides a safety net
```

### make_output_dir usage
```python
# Source: pipeline/config.py
from pipeline.config import make_output_dir, AppConfig
output_dir = make_output_dir(AppConfig.outputs_dir, job.niche, job.job_id)
# Produces: outputs/YYYY-MM-DD/<niche>/<job-id>/
```

### asyncio.run() pattern for sync-to-async bridge
```python
# Source: Python stdlib, consistent with how AssetFetcher.fetch_all() is designed
import asyncio

assets, music_path = asyncio.run(
    fetcher.fetch_all(job.slides, job.niche, job.job_id, output_dir)
)
```

### Time measurement
```python
import time
start = time.monotonic()
# ... run pipeline ...
elapsed = time.monotonic() - start
minutes, seconds = divmod(int(elapsed), 60)
time_str = f"{minutes}:{seconds:02d}"
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `asyncio.get_event_loop().run_until_complete()` | `asyncio.run()` | Python 3.7+ | `asyncio.run()` creates a fresh loop and closes it cleanly; preferred for top-level async invocation |
| `sys.argv` manual parsing | `argparse` | Python 2.7+ | argparse handles `--help`, usage, type coercion automatically |

**Deprecated/outdated:**
- `asyncio.get_event_loop()`: deprecated for this use case in Python 3.10+; use `asyncio.run()` instead

## Open Questions

1. **RunnerResult vs PipelineResult mutation**
   - What we know: `PipelineResult` from `Compositor.compose()` has `slides_attempted` and `slides_succeeded` reflecting compositor inputs, not full job slide count
   - What's unclear: Whether to mutate `PipelineResult` fields in runner, or wrap in a `RunnerResult` dataclass
   - Recommendation: Introduce a `RunnerResult` dataclass in `pipeline/runner.py` wrapping `PipelineResult`, `slide_errors: dict[int, str]`, and `elapsed_seconds: float`. Keeps `PipelineResult` contract stable for Phase 6/7 consumers.

2. **on_progress timing: fetching_assets per-slide accuracy**
   - What we know: `AssetFetcher.fetch_all()` is concurrent; it returns only after all slides finish. Per-slide completion order is non-deterministic internally.
   - What's unclear: Whether CLI should emit per-slide lines during fetch (live) or batch after fetch completes
   - Recommendation: Emit per-slide events after `fetch_all()` returns. CLI progress lines appear as a batch after the fetch phase. This is simpler and consistent with the CONTEXT.md design. For live feedback, Phase 6 Gradio can use a different strategy.

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.4.2 + pytest-asyncio 0.24+ |
| Config file | `pytest.ini` (root; `asyncio_mode = auto`, `testpaths = tests`) |
| Quick run command | `.venv/bin/python3 -m pytest tests/unit/test_runner.py tests/unit/test_main_cli.py -x -q` |
| Full suite command | `.venv/bin/python3 -m pytest tests/ -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SCRP-04 | `--niche tien_hiep --topic "X"` runs full pipeline and produces MP4 | integration | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_cli_topic_mode -x` | Wave 0 |
| SCRP-04 | `--niche selfhelp --script path/to/script.txt` reads file and skips Gemini | integration | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_cli_script_mode -x` | Wave 0 |
| SCRP-04 | `--niche` invalid → exit 2 with "Unknown niche" message | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_invalid_niche_exits_2 -x` | Wave 0 |
| SCRP-04 | `--topic` and `--script` together → exit 2 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_mutually_exclusive_args -x` | Wave 0 |
| SCRP-04 | `--script missing.txt` → exit 2 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_missing_script_file_exits_2 -x` | Wave 0 |
| AUTO-02 | Summary report prints all required fields to stdout | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_summary_report_format -x` | Wave 0 |
| AUTO-02 | `PipelineRunner.run()` returns result with slide_errors for failed slides | unit | `.venv/bin/python3 -m pytest tests/unit/test_runner.py::test_failed_slides_in_result -x` | Wave 0 |
| AUTO-02 | Job continues when individual slides fail; summary shows correct skipped count | unit | `.venv/bin/python3 -m pytest tests/unit/test_runner.py::test_partial_failure_continues -x` | Wave 0 |
| AUTO-02 | `PipelineResult.success == False` → exit code 1 | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_pipeline_failure_exit_1 -x` | Wave 0 |
| AUTO-02 | `--quiet` flag suppresses per-slide lines; summary still printed | unit | `.venv/bin/python3 -m pytest tests/unit/test_main_cli.py::test_quiet_flag -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `.venv/bin/python3 -m pytest tests/unit/test_runner.py tests/unit/test_main_cli.py -x -q`
- **Per wave merge:** `.venv/bin/python3 -m pytest tests/ -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/unit/test_runner.py` — covers AUTO-02 runner behavior (partial failure, on_progress, result fields)
- [ ] `tests/unit/test_main_cli.py` — covers SCRP-04 CLI validation and AUTO-02 summary format

*(No new fixture infrastructure needed — `tmp_path` from pytest and `unittest.mock.patch` cover all test patterns. Existing `conftest.py` `tmp_path_outputs` fixture reusable.)*

## Sources

### Primary (HIGH confidence)
- Direct code inspection of `pipeline/models.py`, `pipeline/assets.py`, `pipeline/compositor.py`, `pipeline/script.py`, `pipeline/audio.py`, `pipeline/config.py`, `pipeline/__init__.py` — all existing component interfaces
- `.planning/phases/05-pipeline-orchestration-cli/05-CONTEXT.md` — locked design decisions
- `.planning/STATE.md` — project-wide accumulated decisions (asyncio.run restriction, mutable state rule)
- `pytest.ini` — test framework configuration confirmed
- `requirements.txt` — dependency list confirming argparse (stdlib) is correct choice, click absent
- `.venv` inspection confirming: argparse available (stdlib), click NOT installed, httpx 0.28.1, pytest 8.4.2

### Secondary (MEDIUM confidence)
- Python stdlib `argparse` docs (mutual exclusion group pattern — well-established)
- Python `asyncio.run()` as the idiomatic sync-to-async bridge (Python 3.7+, confirmed stable)

### Tertiary (LOW confidence)
None — all claims in this research are verified against the actual codebase or Python stdlib.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — verified directly against venv and requirements.txt
- Architecture: HIGH — all component interfaces inspected from source; run() design follows direct constraints from CONTEXT.md
- Pitfalls: HIGH — derived from code inspection and project STATE.md accumulated decisions, not speculation

**Research date:** 2026-03-05
**Valid until:** 2026-06-05 (stable stdlib + project-internal; no fast-moving external APIs)
