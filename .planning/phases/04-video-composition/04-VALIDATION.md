---
phase: 4
slug: video-composition
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 4 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest |
| **Config file** | `pytest.ini` |
| **Quick run command** | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` |
| **Full suite command** | `.venv/bin/python3 -m pytest tests/ -x -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q`
- **After every plan wave:** Run `.venv/bin/python3 -m pytest tests/ -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | PIPE-06 | unit (mock run_ffmpeg) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` | ❌ Wave 0 | ⬜ pending |
| 04-01-02 | 01 | 1 | PIPE-06 | unit (mock run_ffmpeg) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` | ❌ Wave 0 | ⬜ pending |
| 04-02-01 | 02 | 2 | PIPE-07 | unit (mock shutil/zipfile) | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` | ❌ Wave 0 | ⬜ pending |
| 04-02-02 | 02 | 2 | PIPE-07 | unit | `.venv/bin/python3 -m pytest tests/unit/test_compositor.py -x -q` | ❌ Wave 0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_compositor.py` — stubs for PIPE-06 and PIPE-07 (12 test functions listed in RESEARCH.md Validation Architecture)

Test functions to stub in Wave 0:
- `test_compose_produces_mp4` (PIPE-06)
- `test_segment_encode_args` (PIPE-06)
- `test_slide_duration_includes_padding` (PIPE-06)
- `test_music_volume_in_filter` (PIPE-06)
- `test_compose_without_music` (PIPE-06)
- `test_temp_dir_prefix` (PIPE-06)
- `test_cleanup_on_success` (PIPE-06)
- `test_cleanup_on_failure` (PIPE-06)
- `test_png_export_naming` (PIPE-07)
- `test_zip_contains_all_slides` (PIPE-07)
- `test_pipeline_result_slide_paths` (PIPE-07)

Note: `test_run_ffmpeg_zero_byte_output_raises` already exists in `tests/unit/test_ffmpeg_wrapper.py` — no stub needed.

---

## Manual-Only Verifications

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
