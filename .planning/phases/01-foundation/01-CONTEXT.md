# Phase 1: Foundation - Context

**Gathered:** 2026-03-05
**Status:** Ready for planning

<domain>
## Phase Boundary

Shared infrastructure that all pipeline components build on: typed data models (PipelineJob, PipelineResult, Slide, SlideAssets), config/API key loading, NicheConfig, FFmpeg wrapper, temp file strategy, CacheManager, and output directory scaffolding. Does not include any asset fetching, TTS, or video composition — those are Phases 2-4.

</domain>

<decisions>
## Implementation Decisions

### Config and API key loading
- Use `.env` file at project root + `python-dotenv` to load secrets
- Required keys: PEXELS_API_KEY, GEMINI_API_KEY (plus CACHE_MAX_SIZE_GB for cache tuning)
- Key validation is lazy — warn at startup if a key is missing, only raise an error when the component that needs it is actually invoked (e.g., ImageFetcher for Pexels key). This way a tien_hiep/ngon_tinh job won't fail on startup due to a missing Pexels key.
- NicheConfig (style prefixes, voice names, image source per niche) lives in a separate `niches.yaml` at project root — user-editable, not mixed with secrets

### Project structure
- Package hierarchy: `pipeline/` package at project root with submodules
  - `pipeline/__init__.py`
  - `pipeline/models.py` — Slide, SlideAssets, PipelineJob, PipelineResult
  - `pipeline/config.py` — loads .env, reads niches.yaml, exposes typed config
  - `pipeline/cache.py` — CacheManager
  - `pipeline/ffmpeg.py` — FFmpeg wrapper
  - Additional modules added per phase (assets.py, audio.py, compositor.py, etc.)
- `main.py` at project root — CLI entry point (Phase 5)
- `app.py` at project root — Gradio UI (Phase 6), imports from pipeline/
- `niches.yaml` at project root
- `.env` at project root (git-ignored)
- Dependency management: `requirements.txt` pinning all deps

### Cache policy
- Cache directory: `.cache/` at project root (portable, easy to inspect/delete)
- Backend: diskcache, hash-keyed, thread-safe
- Max size: configurable via `CACHE_MAX_SIZE_GB` in `.env` (default 10 GB)
- Eviction: LRU when size limit is hit — no TTL, entries persist indefinitely until evicted
- Rationale: image/audio content doesn't go stale; size-based LRU is sufficient at 20+ videos/week

### Claude's Discretion
- Data model style (Pydantic vs dataclasses) — use whatever fits typed validation best
- FFmpeg binary resolution approach (shutil.which vs. env var override)
- Stale temp directory scan behavior at startup
- Exact output directory creation logic

</decisions>

<specifics>
## Specific Ideas

No specific references or "I want it like X" moments — open to standard Python conventions.

</specifics>

<code_context>
## Existing Code Insights

### Reusable Assets
- None — completely greenfield project. Phase 1 creates all foundational assets.

### Established Patterns
- None yet — Phase 1 establishes the patterns for all subsequent phases.

### Integration Points
- All pipeline phases will import from `pipeline/` package
- `main.py` (Phase 5) and `app.py` (Phase 6) both call `PipelineRunner.run()` from pipeline/
- `niches.yaml` drives niche routing in Phases 2, 3, and 4

</code_context>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-foundation*
*Context gathered: 2026-03-05*
