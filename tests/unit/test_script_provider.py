"""Unit tests for ScriptProvider — Gemini auto mode and file manual mode.

All Gemini API calls are mocked via unittest.mock.patch to ensure tests
make no real network requests.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
from unittest.mock import MagicMock, patch, call

import pytest

from pipeline.models import Slide


class TestScriptProviderAutoMode:
    """Tests for ScriptProvider.provide() — Gemini auto mode."""

    def _make_response(self, text: str | None) -> MagicMock:
        """Create a mock Gemini response with .text attribute."""
        response = MagicMock()
        response.text = text
        return response

    def _make_valid_script_text(self, n: int = 10) -> str:
        """Build a valid script with n paragraphs (8 <= n <= 15)."""
        paragraphs = [
            f"Đây là đoạn văn thứ {i + 1} với nội dung phong phú và đầy đủ ý nghĩa cho bài học cuộc sống."
            for i in range(n)
        ]
        return "\n\n".join(paragraphs)

    def test_auto_mode_calls_gemini(self):
        """ScriptProvider.provide() calls genai.Client and returns a Slide list."""
        from pipeline.script import ScriptProvider

        script_text = self._make_valid_script_text(10)
        mock_response = self._make_response(script_text)

        with patch("pipeline.script.genai") as mock_genai, \
             patch("pipeline.script.require_key", return_value="dummy-api-key"), \
             patch("pipeline.script.time.sleep"):
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client
            mock_client.models.generate_content.return_value = mock_response

            provider = ScriptProvider(niche="selfhelp")
            result = provider.provide(topic="test topic")

        assert isinstance(result, list)
        assert len(result) == 10
        assert all(isinstance(s, Slide) for s in result)
        # Verify generate_content was called once with a model containing "gemini"
        mock_client.models.generate_content.assert_called_once()
        call_kwargs = mock_client.models.generate_content.call_args
        model_value = call_kwargs.kwargs.get("model") or (call_kwargs.args[0] if call_kwargs.args else "")
        assert "gemini" in model_value

    def test_auto_mode_retries_on_429(self):
        """ScriptProvider.provide() retries on 429 and returns slides on eventual success."""
        from pipeline.script import ScriptProvider
        from google.genai import errors

        script_text = self._make_valid_script_text(10)
        mock_response = self._make_response(script_text)
        err_429 = errors.ClientError(429, {"message": "quota exceeded"})

        with patch("pipeline.script.genai") as mock_genai, \
             patch("pipeline.script.require_key", return_value="dummy-api-key"), \
             patch("pipeline.script.time.sleep") as mock_sleep:
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client
            # Fail twice with 429, then succeed
            mock_client.models.generate_content.side_effect = [
                err_429,
                err_429,
                mock_response,
            ]

            provider = ScriptProvider(niche="selfhelp")
            result = provider.provide(topic="test topic")

        assert isinstance(result, list)
        assert len(result) == 10
        # time.sleep should be called twice (between attempt 1-2 and 2-3)
        assert mock_sleep.call_count == 2

    def test_auto_mode_raises_after_exhaustion(self):
        """ScriptProvider.provide() raises ScriptError after 3 failed 429 attempts."""
        from pipeline.script import ScriptProvider, ScriptError
        from google.genai import errors

        err_429 = errors.ClientError(429, {"message": "quota exceeded"})

        with patch("pipeline.script.genai") as mock_genai, \
             patch("pipeline.script.require_key", return_value="dummy-api-key"), \
             patch("pipeline.script.time.sleep") as mock_sleep:
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client
            mock_client.models.generate_content.side_effect = err_429

            provider = ScriptProvider(niche="selfhelp")
            with pytest.raises(ScriptError):
                provider.provide(topic="test topic")

        # 3 attempts: sleep called between 1-2 and 2-3 (not after final failure)
        assert mock_sleep.call_count == 2

    def test_auto_mode_non_retriable_raises_immediately(self):
        """ScriptProvider.provide() raises ScriptError immediately on 403 (non-retriable)."""
        from pipeline.script import ScriptProvider, ScriptError
        from google.genai import errors

        err_403 = errors.ClientError(403, {"message": "permission denied"})

        with patch("pipeline.script.genai") as mock_genai, \
             patch("pipeline.script.require_key", return_value="dummy-api-key"), \
             patch("pipeline.script.time.sleep") as mock_sleep:
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client
            mock_client.models.generate_content.side_effect = err_403

            provider = ScriptProvider(niche="selfhelp")
            with pytest.raises(ScriptError):
                provider.provide(topic="test topic")

        # No sleep — error is non-retriable, must raise immediately
        mock_sleep.assert_not_called()

    def test_auto_mode_empty_response_raises(self):
        """ScriptProvider.provide() raises ScriptError when response.text is None."""
        from pipeline.script import ScriptProvider, ScriptError

        mock_response = self._make_response(None)

        with patch("pipeline.script.genai") as mock_genai, \
             patch("pipeline.script.require_key", return_value="dummy-api-key"), \
             patch("pipeline.script.time.sleep"):
            mock_client = MagicMock()
            mock_genai.Client.return_value = mock_client
            mock_client.models.generate_content.return_value = mock_response

            provider = ScriptProvider(niche="selfhelp")
            with pytest.raises(ScriptError):
                provider.provide(topic="test topic")


class TestScriptProviderManualMode:
    """Tests for ScriptProvider.provide_from_file() — manual file mode."""

    def _make_valid_script_text(self, n: int = 10) -> str:
        """Build a valid script with n paragraphs (8 <= n <= 15)."""
        paragraphs = [
            f"Đây là đoạn văn thứ {i + 1} với nội dung phong phú và đầy đủ ý nghĩa cho bài học cuộc sống."
            for i in range(n)
        ]
        return "\n\n".join(paragraphs)

    def test_manual_mode_reads_file_no_api_call(self, tmp_path: Path):
        """provide_from_file() reads a .txt file and returns slides without calling genai.Client."""
        from pipeline.script import ScriptProvider

        script_text = self._make_valid_script_text(10)
        txt_file = tmp_path / "script.txt"
        txt_file.write_text(script_text, encoding="utf-8")

        with patch("pipeline.script.genai") as mock_genai:
            provider = ScriptProvider(niche="selfhelp")
            result = provider.provide_from_file(path=txt_file)

        # genai.Client must NOT be instantiated in manual mode
        mock_genai.Client.assert_not_called()
        assert isinstance(result, list)
        assert len(result) == 10
        assert all(isinstance(s, Slide) for s in result)

    def test_manual_mode_utf8_encoding(self, tmp_path: Path):
        """provide_from_file() preserves Vietnamese characters (UTF-8 encoding)."""
        from pipeline.script import ScriptProvider

        # Create 10 paragraphs with Vietnamese characters
        vietnamese_paragraphs = [
            f"Đây là đoạn văn số {i + 1}: Sống đẹp, sống có ích, và luôn yêu thương mọi người xung quanh ta."
            for i in range(10)
        ]
        script_text = "\n\n".join(vietnamese_paragraphs)
        txt_file = tmp_path / "vietnamese_script.txt"
        txt_file.write_text(script_text, encoding="utf-8")

        with patch("pipeline.script.genai"):
            provider = ScriptProvider(niche="selfhelp")
            result = provider.provide_from_file(path=txt_file)

        assert len(result) == 10
        # Verify Vietnamese characters are preserved in the slide text
        assert "Đây" in result[0].text
        assert "Sống" in result[0].text or "Sống" in result[1].text or any("Sống" in s.text for s in result)
        assert "yêu thương" in result[0].text or any("yêu thương" in s.text for s in result)
