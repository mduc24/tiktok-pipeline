---
phase: 2
slug: asset-layer
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x + pytest-asyncio |
| **Config file** | `pytest.ini` (needs `asyncio_mode = auto`) |
| **Quick run command** | `pytest tests/ -x -q --tb=short` |
| **Full suite command** | `pytest tests/ -v` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/ -x -q --tb=short`
- **After every plan wave:** Run `pytest tests/ -v`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 2-01-01 | 01 | 1 | IMAG-01 | unit | `pytest tests/test_image_fetcher.py -x -q` | ❌ W0 | ⬜ pending |
| 2-01-02 | 01 | 1 | IMAG-02 | unit | `pytest tests/test_image_fetcher.py::test_retry -x -q` | ❌ W0 | ⬜ pending |
| 2-01-03 | 01 | 1 | IMAG-03 | unit | `pytest tests/test_image_fetcher.py::test_fallback -x -q` | ❌ W0 | ⬜ pending |
| 2-02-01 | 02 | 1 | PIPE-02 | unit | `pytest tests/test_audio_gen.py -x -q` | ❌ W0 | ⬜ pending |
| 2-02-02 | 02 | 1 | PIPE-03 | unit | `pytest tests/test_audio_gen.py::test_voice_routing -x -q` | ❌ W0 | ⬜ pending |
| 2-03-01 | 03 | 2 | PIPE-04 | unit | `pytest tests/test_asset_fetcher.py::test_gather -x -q` | ❌ W0 | ⬜ pending |
| 2-03-02 | 03 | 2 | PIPE-05 | unit | `pytest tests/test_asset_fetcher.py::test_failure_threshold -x -q` | ❌ W0 | ⬜ pending |
| 2-03-03 | 03 | 2 | RELI-01 | unit | `pytest tests/test_asset_fetcher.py::test_cache_hit -x -q` | ❌ W0 | ⬜ pending |
| 2-03-04 | 03 | 2 | RELI-03 | unit | `pytest tests/test_image_fetcher.py::test_cache_hit -x -q` | ❌ W0 | ⬜ pending |
| 2-03-05 | 03 | 2 | RELI-04 | unit | `pytest tests/test_audio_gen.py::test_cache_hit -x -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_image_fetcher.py` — stubs for IMAG-01, IMAG-02, IMAG-03, RELI-03
- [ ] `tests/test_audio_gen.py` — stubs for PIPE-02, PIPE-03, RELI-04
- [ ] `tests/test_asset_fetcher.py` — stubs for PIPE-04, PIPE-05, RELI-01
- [ ] `pytest.ini` update — add `asyncio_mode = auto` if not present
- [ ] `pip install pytest-asyncio httpx aiofiles` — async test dependencies

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Pexels API returns real images for selfhelp niche | IMAG-01 | Requires live API key + network | Run `ImageFetcher("selfhelp").fetch(slide)` with real PEXELS_API_KEY set |
| edge-tts produces audible Vietnamese MP3 | PIPE-02 | Requires audio playback verification | Run AudioGen on a Vietnamese slide, play the resulting .mp3 |
| Pollinations fallback image is niche-branded | IMAG-03 | Requires visual inspection | Trigger 3-retry exhaustion, confirm fallback image file is correct |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
