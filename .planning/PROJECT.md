# TikTok/Reels Video Pipeline

## What This Is

A fully automated Python pipeline that produces short-form vertical videos (1080x1920, MP4) and image carousels (PNG) from text scripts, targeting TikTok and Facebook Reels. It supports three Vietnamese content niches (tien_hiep, ngon_tinh, selfhelp) and exposes both a Gradio web UI and a CLI. Content writers (CTVs) supply scripts; the pipeline handles everything else — images, voiceover, music, and video assembly.

## Core Value

Given a topic or script, produce a publish-ready TikTok/Reels video in one click, with zero manual editing.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Auto mode: select niche + enter topic → Gemini API generates Vietnamese script
- [ ] Manual mode: paste or upload pre-written .txt script → pipeline processes it
- [ ] Script parser splits content into 8-15 slides
- [ ] Per slide: fetch/generate image matching niche visual style
- [ ] Per slide: generate Vietnamese voiceover via Edge TTS
- [ ] Background music selected and looped by niche mood
- [ ] FFmpeg composes final MP4 (1080x1920, 30fps, H.264)
- [ ] Individual slide PNG images exported for carousel
- [ ] Gradio web UI: niche selector, topic/script input, progress bar, slide preview, download MP4 + ZIP
- [ ] CLI support: `python main.py --niche <niche> --topic <topic>` and `--script <file>`
- [ ] Watched folder mode: drop script files in, pipeline auto-processes them
- [ ] Outputs organized by date/niche: `outputs/YYYY-MM-DD/<niche>/`
- [ ] Image/audio caching to avoid redundant downloads
- [ ] Failed slides skipped gracefully without crashing the job

### Out of Scope

- Paid image APIs — using Pexels (free) and Pollinations.ai (free, no key)
- Direct social media publishing — outputs are downloaded/shared manually
- Non-Vietnamese voice — only vi-VN-HoaiMyNeural and vi-VN-NamMinhNeural
- Cloud upload (Google Drive / S3) — local organized output is sufficient for now

## Context

- **Niches and style prefixes:**
  - tien_hiep: "anime xianxia style, ink wash painting, dramatic lighting" → Pollinations.ai → voice: vi-VN-NamMinhNeural (male)
  - ngon_tinh: "romantic anime style, soft colors, dreamy atmosphere" → Pollinations.ai → voice: vi-VN-HoaiMyNeural (female)
  - selfhelp: "cinematic photography, warm tones, motivational" → Pexels API → voice: vi-VN-HoaiMyNeural (female)
- **Team workflow:** CTVs provide scripts either via Gradio file upload (interactive) or by dropping .txt files into a watched folder (batch/unattended)
- **Volume:** 20+ videos/week, so caching and graceful error handling are critical to throughput
- **Target platforms:** TikTok and Facebook Reels (vertical 9:16 format)

## Constraints

- **Tech stack**: Python, Gradio, Gemini API, Edge TTS, Pexels API, Pollinations.ai, FFmpeg — all free tools, no paid APIs
- **Image sources**: Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh
- **Video format**: 1080x1920, 30fps, H.264 MP4
- **Language**: Vietnamese content only (scripts and voiceover)
- **Slide count**: 8-15 slides per video

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Gradio for web UI | Fastest path to a usable UI in Python, no frontend code needed | — Pending |
| Pollinations.ai for anime niches | Free, no API key, suitable for anime/fantasy aesthetics | — Pending |
| Pexels for selfhelp | Higher quality real photography vs. AI-generated for motivational content | — Pending |
| Edge TTS for voiceover | Free, offline-capable, good Vietnamese voice quality | — Pending |
| Skip-on-error per slide | Partial output is better than a crashed job at 20+ videos/week scale | — Pending |
| Output organized by date/niche | Easier to manage high-volume production; aligns with CTV workflow | — Pending |

---
*Last updated: 2026-03-05 after initialization*
