# Project Retrospective

*A living document updated after each milestone. Lessons feed forward into future planning.*

## Milestone: v1.0 — MVP

**Shipped:** 2026-03-05
**Phases:** 7 | **Plans:** 16 | **Sessions:** ~1 day

### What Was Built

- Typed Pydantic v2 data models, YAML niche config, and shared pipeline infrastructure (Phase 1)
- Parallel image fetcher (Pexels + Pollinations.ai) and Vietnamese TTS (Edge TTS) with retry, cache, and 30% failure threshold (Phase 2)
- Vietnamese script parser with 8-15 slide enforcement and Gemini auto/file-input script provider (Phase 3)
- FFmpeg compositor producing 1080x1920 H.264 MP4 with per-slide audio-driven duration and niche music mix (Phase 4)
- PipelineRunner wiring all components with progress callbacks, per-slide error accumulation, and CLI (Phase 5)
- Gradio web UI with niche selector, topic/script input modes, generator-style progress bar, slide gallery, MP4/ZIP download (Phase 6)
- Watchdog daemon for unattended CTV batch processing with stable-size polling and done/failed routing (Phase 7)

### What Worked

- TDD RED→GREEN→SUMMARY discipline: writing failing tests first caught interface issues before implementation (all 16 plans used this pattern)
- Strict dependency ordering (1→2→3→4→5→6→7) meant each phase built on a stable, tested base — no backtracking
- Scoping all mutable job state to `PipelineRunner.run()` rather than module-level enabled clean Gradio concurrency from the start
- Phase summaries as structured YAML front-matter enabled clear dependency graph tracking across phases

### What Was Inefficient

- ROADMAP.md progress table fell out of sync with actual completion state (Phases 1-3 showed incomplete even though all had SUMMARY.md). Caused friction in milestone completion verification.
- STATE.md `percent` field reflected a snapshot (18%) rather than true progress — misleading until corrected at milestone end
- Phase 2 asset layer: Pollinations.ai endpoint discovery (image.pollinations.ai dead, gen.pollinations.ai live) required live verification that could have been caught in research phase

### Patterns Established

- `asyncio.Queue + call_soon_threadsafe` as the correct thread bridge for Gradio progress updates from ThreadPoolExecutor workers
- `recursive=False + event_filter=[FileCreatedEvent]` as the required watchdog Observer configuration to prevent done/failed subdirectories from triggering re-processing
- `uv pip install --python .venv/bin/python3` (not `uv add`) for projects without pyproject.toml
- Deferred imports inside test functions allow pytest collection before implementation files exist (RED state compatibility)

### Key Lessons

1. **Keep ROADMAP.md progress table synchronized**: Update status markers and progress table at each SUMMARY.md creation, not just at phase boundaries. Stale markers cause confusion at milestone time.
2. **Validate external API endpoints in research phase**: A quick HTTP check during Phase 2 research would have flagged the dead Pollinations.ai endpoint before implementation.
3. **Gradio thread/async boundaries are non-obvious**: Document the Queue bridge pattern upfront in Phase 5 (when PipelineRunner is built) so Phase 6 can inherit the solution rather than discover it during UI implementation.
4. **`observer.daemon=True` is default in watchdog InotifyObserver**: Don't pass `daemon=` kwarg — the constructor rejects it. Caught by tests, not by runtime.

### Cost Observations

- Model mix: Sonnet 4.6 throughout
- Sessions: ~1 day continuous
- Notable: 93 commits for a full end-to-end pipeline with 16 plans suggests well-sized atomic commits; TDD discipline kept each plan focused

---

## Cross-Milestone Trends

### Process Evolution

| Milestone | Sessions | Phases | Key Change |
|-----------|----------|--------|------------|
| v1.0 MVP | 1 day | 7 | Initial baseline — greenfield TDD pipeline |

### Cumulative Quality

| Milestone | Tests | Coverage | Zero-Dep Additions |
|-----------|-------|----------|-------------------|
| v1.0 | ~60+ unit tests | Core pipeline covered | 0 (uv-managed) |

### Top Lessons (Verified Across Milestones)

1. Keep roadmap status markers synchronized at plan completion — don't let them drift
2. Validate external API assumptions in research, not in implementation
