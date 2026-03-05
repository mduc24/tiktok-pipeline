# TikTok/Reels Video Pipeline

## What This Is

A fully automated Python pipeline that produces short-form vertical videos (1080x1920, MP4) and image carousels (PNG) from text scripts, targeting TikTok and Facebook Reels. It supports three Vietnamese content niches (tien_hiep, ngon_tinh, selfhelp) and exposes a Gradio web UI, a CLI, and a watched-folder daemon for unattended batch processing. Content writers (CTVs) supply scripts; the pipeline handles everything else — images, voiceover, music, and video assembly.

## Core Value

Given a topic or script, produce a publish-ready TikTok/Reels video in one click, with zero manual editing.

## Requirements

### Validated

- ✓ Script parser splits content into 8-15 slides using Vietnamese paragraph-boundary logic — v1.0
- ✓ Per slide: niche-routed image fetch (Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh) — v1.0
- ✓ Per slide: Vietnamese voiceover via Edge TTS (voice routed by niche) — v1.0
- ✓ Background music selected and looped by niche mood, mixed at 0.15 volume — v1.0
- ✓ FFmpeg composes final MP4 (1080x1920, 30fps, H.264) with slide duration driven by TTS audio length — v1.0
- ✓ Individual slide PNG images exported for carousel — v1.0
- ✓ Auto mode: select niche + enter topic → Gemini API generates Vietnamese script — v1.0
- ✓ Manual mode: paste or upload .txt script → pipeline processes without Gemini call — v1.0
- ✓ CLI: `python main.py --niche <niche> --topic <topic>` and `--script <file>` — v1.0
- ✓ Gradio web UI: niche selector, topic/script input, progress bar, slide gallery, MP4 + ZIP download — v1.0
- ✓ Watched folder: drop .txt files in, pipeline auto-processes them (CTVs, unattended batch) — v1.0
- ✓ Outputs organized: `outputs/YYYY-MM-DD/<niche>/<job-id>/` — v1.0
- ✓ Image/audio caching by content hash, reused across jobs — v1.0
- ✓ Failed slides skipped gracefully; job escalates to error if >30% fail — v1.0

### Active

(None — fresh for v1.1 planning)

### Out of Scope

- Paid image APIs (Midjourney, DALL-E, Adobe) — free tools only constraint
- Direct social media publishing (TikTok/Facebook API) — deferred to v2, API compliance burden
- Non-Vietnamese voice — only vi-VN voices in scope
- Cloud upload (Google Drive / S3) — local organized output sufficient for now
- Mobile app — web-first; Gradio serves mobile browsers adequately
- Per-user authentication on Gradio — single-team tool, no multi-tenant requirements

## Context

- **Niches and style routing:**
  - tien_hiep: "anime xianxia style, ink wash painting, dramatic lighting" → Pollinations.ai → vi-VN-NamMinhNeural (male)
  - ngon_tinh: "romantic anime style, soft colors, dreamy atmosphere" → Pollinations.ai → vi-VN-HoaiMyNeural (female)
  - selfhelp: "cinematic photography, warm tones, motivational" → Pexels API → vi-VN-HoaiMyNeural (female)
- **Team workflow:** CTVs provide scripts via Gradio file upload (interactive) or watched-folder drop (batch/unattended)
- **Volume:** 20+ videos/week — caching and graceful error handling critical to throughput
- **Target platforms:** TikTok and Facebook Reels (vertical 9:16 format)
- **Current state (v1.0):** 5,536 Python LOC | 109 files | 93 commits | all 28 v1 requirements shipped
- **Tech stack:** Python, Pydantic v2, Gradio 6.x, Gemini API (google-genai), Edge TTS, Pexels API, Pollinations.ai, FFmpeg, diskcache, watchdog, uv

## Constraints

- **Tech stack**: Python, Gradio, Gemini API, Edge TTS, Pexels API, Pollinations.ai, FFmpeg — all free tools, no paid APIs
- **Image sources**: Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh
- **Video format**: 1080x1920, 30fps, H.264 MP4
- **Language**: Vietnamese content only (scripts and voiceover)
- **Slide count**: 8-15 slides per video

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Gradio for web UI | Fastest path to a usable UI in Python, no frontend code needed | ✓ Good — delivered working UI with concurrency isolation |
| Pollinations.ai for anime niches | Free, no API key, suitable for anime/fantasy aesthetics | ✓ Good — gen.pollinations.ai is the live endpoint (image.pollinations.ai dead) |
| Pexels for selfhelp | Higher quality real photography vs. AI-generated for motivational content | ✓ Good — works as intended |
| Edge TTS for voiceover | Free, offline-capable, good Vietnamese voice quality | ✓ Good — requires async/thread bridge in Gradio context |
| Skip-on-error per slide | Partial output is better than a crashed job at 20+ videos/week scale | ✓ Good — 30% threshold prevents silent partial delivery |
| Output organized by date/niche | Easier to manage high-volume production; aligns with CTV workflow | ✓ Good — deployed as designed |
| google-genai SDK (not google-generativeai) | Deprecated SDK swap required per research | ✓ Good — correct current SDK |
| All mutable state scoped to PipelineRunner.run() | Prevents cross-job contamination in concurrent Gradio sessions | ✓ Good — isolation confirmed by concurrency tests |
| asyncio.Queue + call_soon_threadsafe for Gradio progress | Avoids LocalContext propagation uncertainty in ThreadPoolExecutor workers | ✓ Good — clean thread boundary |
| recursive=False + FileCreatedEvent filter on watchdog Observer | Prevents done/failed subdirs triggering re-processing loops | ✓ Good — required for correct daemon behavior |
| httpx.AsyncClient shared per job | One client per job reduces connection overhead vs. one per slide | ✓ Good — passed in from caller |
| SHA-256 voice-inclusive cache key for audio | Prevents cross-niche cache collisions | ✓ Good — correct isolation semantics |

---
*Last updated: 2026-03-06 after v1.0 milestone*
