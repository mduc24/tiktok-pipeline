---
phase: 1
slug: foundation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | none — Wave 0 installs |
| **Quick run command** | `pytest tests/unit/ -x -q` |
| **Full suite command** | `pytest tests/ -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/unit/ -x -q`
- **After every plan wave:** Run `pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 1-01-01 | 01-01 | 0 | RELI-02 | unit | `pytest tests/unit/test_models.py -x -q` | ❌ W0 | ⬜ pending |
| 1-01-02 | 01-01 | 1 | RELI-02 | unit | `pytest tests/unit/test_models.py -x -q` | ❌ W0 | ⬜ pending |
| 1-02-01 | 01-02 | 0 | RELI-02 | unit | `pytest tests/unit/test_ffmpeg_wrapper.py -x -q` | ❌ W0 | ⬜ pending |
| 1-02-02 | 01-02 | 1 | RELI-02 | unit | `pytest tests/unit/test_ffmpeg_wrapper.py -x -q` | ❌ W0 | ⬜ pending |
| 1-02-03 | 01-02 | 1 | RELI-02 | unit | `pytest tests/unit/test_temp_files.py -x -q` | ❌ W0 | ⬜ pending |
| 1-03-01 | 01-03 | 0 | RELI-02 | unit | `pytest tests/unit/test_cache_manager.py -x -q` | ❌ W0 | ⬜ pending |
| 1-03-02 | 01-03 | 1 | RELI-02 | unit | `pytest tests/unit/test_cache_manager.py -x -q` | ❌ W0 | ⬜ pending |
| 1-03-03 | 01-03 | 1 | OUTP-01 | unit | `pytest tests/unit/test_output_dirs.py -x -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_models.py` — stubs for RELI-02 (PipelineJob, PipelineResult, Slide, SlideAssets, NicheConfig)
- [ ] `tests/unit/test_ffmpeg_wrapper.py` — stubs for RELI-02 (run_ffmpeg, FFmpeg resolution, error handling)
- [ ] `tests/unit/test_temp_files.py` — stubs for RELI-02 (TemporaryDirectory context manager, auto-cleanup)
- [ ] `tests/unit/test_cache_manager.py` — stubs for RELI-02 (CacheManager hash storage, persistence across restart)
- [ ] `tests/unit/test_output_dirs.py` — stubs for OUTP-01 (output path creation `outputs/YYYY-MM-DD/<niche>/<job-id>/`)
- [ ] `tests/conftest.py` — shared fixtures (tmp_path, test job IDs, sample niche configs)
- [ ] `pip install pytest pydantic diskcache python-dotenv` — no test framework detected in environment

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| diskcache persists across process restart | RELI-02 | Requires two separate Python processes | 1) Run script to populate cache 2) Kill Python 3) Run new script to read cache — assert value present |
| FFmpeg binary resolved at startup (not hardcoded) | RELI-02 | Depends on PATH/system state | Temporarily rename ffmpeg binary, run pipeline init, assert descriptive error raised |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
