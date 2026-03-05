---
phase: 3
slug: script-layer
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-05
---

# Phase 3 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.4+ with pytest-asyncio 0.24 |
| **Config file** | `pytest.ini` (exists — `asyncio_mode = auto`) |
| **Quick run command** | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py tests/unit/test_script_provider.py -x -q` |
| **Full suite command** | `.venv/bin/python3 -m pytest tests/ -q` |
| **Estimated runtime** | ~2 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py tests/unit/test_script_provider.py -x -q`
- **After every plan wave:** Run `.venv/bin/python3 -m pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** ~2 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 3-01-01 | 01 | 0 | PIPE-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py -x -q` | ❌ W0 | ⬜ pending |
| 3-01-02 | 01 | 1 | PIPE-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_parser.py -x -q` | ✅ W0 | ⬜ pending |
| 3-02-01 | 02 | 0 | SCRP-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py -x -q` | ❌ W0 | ⬜ pending |
| 3-02-02 | 02 | 1 | SCRP-01 | unit | `.venv/bin/python3 -m pytest tests/unit/test_script_provider.py -x -q` | ✅ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_script_parser.py` — 5 stubs for PIPE-01
- [ ] `tests/unit/test_script_provider.py` — 7 stubs for SCRP-01
- [ ] `pipeline/script.py` — implementation module stub (empty or skeleton)
- [ ] `uv pip install google-genai` + add `google-genai>=1.66` to `requirements.txt`

*Existing pytest infrastructure (pytest.ini, asyncio_mode=auto) covers all config; no new framework setup needed.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Vietnamese script quality from Gemini | SCRP-01 | Prompt effectiveness is subjective | Run `ScriptProvider` with a real Gemini API key and topic; read output for coherence |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
