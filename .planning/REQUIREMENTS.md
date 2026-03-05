# Requirements: TikTok/Reels Video Pipeline

**Defined:** 2026-03-05
**Core Value:** Given a topic or script, produce a publish-ready TikTok/Reels video in one click, with zero manual editing.

## v1 Requirements

Requirements for initial release. Each maps to roadmap phases.

### Pipeline Core

- [x] **PIPE-01**: Script parser splits input text into 8-15 slides using Vietnamese paragraph-boundary logic
- [x] **PIPE-02**: Per-slide image fetched via niche routing (Pexels for selfhelp, Pollinations.ai for tien_hiep/ngon_tinh)
- [x] **PIPE-03**: Each image prompt prefixed with niche-specific style string (xianxia/romantic anime/cinematic)
- [x] **PIPE-04**: Per-slide Vietnamese voiceover generated via Edge TTS (vi-VN-NamMinhNeural for tien_hiep, vi-VN-HoaiMyNeural for ngon_tinh/selfhelp)
- [x] **PIPE-05**: Background music selected and looped by niche mood, mixed at 0.15 volume
- [x] **PIPE-06**: FFmpeg composes final MP4 (1080x1920, 30fps, H.264, slide duration driven by TTS audio length)
- [x] **PIPE-07**: Individual slide PNGs exported for Facebook/Instagram carousel

### Script Input

- [x] **SCRP-01**: User can select niche + enter topic → Gemini API generates Vietnamese script (auto mode)
- [x] **SCRP-02**: User can paste a pre-written script directly into the Gradio UI (manual mode)
- [x] **SCRP-03**: User can upload a .txt script file via Gradio UI (manual mode)
- [x] **SCRP-04**: CLI supports `--niche`, `--topic`, and `--script` flags sharing the same pipeline core as the UI

### Image Generation

- [x] **IMAG-01**: Pexels API (free tier, API key required) used for selfhelp niche
- [x] **IMAG-02**: Pollinations.ai (free, no API key) used for tien_hiep and ngon_tinh niches
- [x] **IMAG-03**: Static niche-branded fallback image served when any image API call fails after retries

### Web UI

- [x] **UI-01**: Niche selector dropdown (tien_hiep, ngon_tinh, selfhelp)
- [x] **UI-02**: Topic text input field for auto mode
- [x] **UI-03**: Script text area and .txt file upload for manual mode
- [x] **UI-04**: Generate button with real-time progress bar showing per-slide status
- [x] **UI-05**: Slide image gallery preview visible before downloading
- [x] **UI-06**: Download button for the final MP4 file
- [x] **UI-07**: Download button for ZIP archive of all slide PNGs

### Automation

- [x] **AUTO-01**: Watched folder mode: CTVs drop .txt script files into an input folder; pipeline auto-processes each file without user interaction
- [x] **AUTO-02**: Per-job summary report generated on completion: total slides, skipped slides, errors, output path

### Output Management

- [x] **OUTP-01**: All outputs organized as `outputs/YYYY-MM-DD/<niche>/<job-id>/` for high-volume management

### Reliability

- [x] **RELI-01**: Failed individual slides are skipped without crashing the entire job; output includes all successful slides
- [x] **RELI-02**: Images and audio cached by content hash; cached assets reused across jobs without re-downloading
- [x] **RELI-03**: API calls (image fetch, TTS, Gemini) retried with exponential backoff (3 retries: 1s/2s/4s delays)
- [x] **RELI-04**: Job escalates to error state if more than 30% of slides fail; partial output not silently delivered

## v2 Requirements

Deferred to future release. Tracked but not in current roadmap.

### Caption Overlay

- **CAPT-01**: Text captions overlaid on video frames in sync with voiceover timing
- **CAPT-02**: Vietnamese Unicode rendering via FFmpeg drawtext with bundled font

### Publishing

- **PUBL-01**: Direct upload to TikTok via TikTok Creator API
- **PUBL-02**: Direct upload to Facebook Reels via Graph API

### Advanced Job Management

- **JOB-01**: Per-slide regeneration: re-run individual failed slides without restarting entire job
- **JOB-02**: Cloud storage upload (Google Drive or S3) after generation for remote team access

### Notifications

- **NOTF-01**: Webhook or email notification when watched-folder job completes

## Out of Scope

| Feature | Reason |
|---------|--------|
| Paid image APIs (Midjourney, DALL-E, Adobe) | Project constraint: free tools only |
| Non-Vietnamese voice | Only vi-VN voices in scope; multi-language adds complexity without v1 value |
| Real-time social media publishing | API compliance burden (TikTok/Facebook ToS) deferred to v2 |
| Mobile app | Web-first; Gradio serves mobile browsers adequately |
| Per-user authentication on Gradio | Single-team tool, no multi-tenant requirements |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| PIPE-01 | Phase 3 | Complete |
| PIPE-02 | Phase 2 | Complete |
| PIPE-03 | Phase 2 | Complete |
| PIPE-04 | Phase 2 | Complete |
| PIPE-05 | Phase 2 | Complete |
| PIPE-06 | Phase 4 | Complete |
| PIPE-07 | Phase 4 | Complete |
| SCRP-01 | Phase 3 | Complete |
| SCRP-02 | Phase 6 | Complete |
| SCRP-03 | Phase 6 | Complete |
| SCRP-04 | Phase 5 | Complete |
| IMAG-01 | Phase 2 | Complete |
| IMAG-02 | Phase 2 | Complete |
| IMAG-03 | Phase 2 | Complete |
| UI-01 | Phase 6 | Complete |
| UI-02 | Phase 6 | Complete |
| UI-03 | Phase 6 | Complete |
| UI-04 | Phase 6 | Complete |
| UI-05 | Phase 6 | Complete |
| UI-06 | Phase 6 | Complete |
| UI-07 | Phase 6 | Complete |
| AUTO-01 | Phase 7 | Complete |
| AUTO-02 | Phase 5 | Complete |
| OUTP-01 | Phase 1 | Complete |
| RELI-01 | Phase 2 | Complete |
| RELI-02 | Phase 1 | Complete |
| RELI-03 | Phase 2 | Complete |
| RELI-04 | Phase 2 | Complete |

**Coverage:**
- v1 requirements: 28 total
- Mapped to phases: 28
- Unmapped: 0

---
*Requirements defined: 2026-03-05*
*Last updated: 2026-03-05 — traceability populated after roadmap creation*
