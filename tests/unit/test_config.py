"""Unit tests for pipeline.config — AppConfig, NicheConfig, make_output_dir, require_key."""
import pytest
from pathlib import Path
import importlib
import sys


def test_appconfig_imports_without_env(monkeypatch):
    """AppConfig can be imported without a .env file present; no exception raised at import."""
    # Remove env vars that would be present from a real .env
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # Re-import should not raise
    from pipeline.config import AppConfig
    assert AppConfig is not None


def test_appconfig_pexels_key_is_none_when_absent(monkeypatch):
    """When PEXELS_API_KEY is absent from env, AppConfig.pexels_api_key is None (not an exception)."""
    monkeypatch.delenv("PEXELS_API_KEY", raising=False)
    # Force reload to pick up monkeypatched env
    import pipeline.config as cfg_mod
    # The class attribute was set at import time; test the _get_key function behavior
    import os
    assert os.getenv("PEXELS_API_KEY") is None
    from pipeline.config import _get_key
    result = _get_key("PEXELS_API_KEY")
    assert result is None


def test_require_key_raises_on_none():
    """require_key('PEXELS_API_KEY', None) raises RuntimeError with 'PEXELS_API_KEY' in the message."""
    from pipeline.config import require_key
    with pytest.raises(RuntimeError, match="PEXELS_API_KEY"):
        require_key("PEXELS_API_KEY", None)


def test_require_key_returns_value():
    """require_key('PEXELS_API_KEY', 'abc123') returns 'abc123'."""
    from pipeline.config import require_key
    result = require_key("PEXELS_API_KEY", "abc123")
    assert result == "abc123"


def test_make_output_dir_creates_directory(tmp_path):
    """make_output_dir creates a directory matching YYYY-MM-DD/selfhelp/job-123/ under tmp_path."""
    import datetime
    from pipeline.config import make_output_dir
    result = make_output_dir(tmp_path, "selfhelp", "job-123")
    assert result.exists()
    assert result.is_dir()
    # Check the path structure: should contain today's date, niche, and job_id
    date_str = datetime.date.today().strftime("%Y-%m-%d")
    expected = tmp_path / date_str / "selfhelp" / "job-123"
    assert result == expected


def test_make_output_dir_idempotent(tmp_path):
    """make_output_dir called twice with same args does not raise (exist_ok=True)."""
    from pipeline.config import make_output_dir
    make_output_dir(tmp_path, "selfhelp", "job-456")
    # Should not raise on second call
    make_output_dir(tmp_path, "selfhelp", "job-456")


def test_appconfig_loads_niche_configs():
    """AppConfig loads niche configs from niches.yaml; tien_hiep voice is vi-VN-NamMinhNeural."""
    from pipeline.config import AppConfig
    assert "tien_hiep" in AppConfig.niches
    assert AppConfig.niches["tien_hiep"].voice == "vi-VN-NamMinhNeural"
