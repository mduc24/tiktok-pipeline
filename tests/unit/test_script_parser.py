"""Unit tests for ScriptParser — paragraph-boundary split with slide count validation."""
import pytest

from pipeline.script import ScriptParser, ScriptError
from pipeline.models import Slide


def _make_text(n: int) -> str:
    """Build a script string with n non-empty paragraphs separated by blank lines."""
    paragraphs = [f"Paragraph {i + 1}: This is slide content for slide number {i + 1}." for i in range(n)]
    return "\n\n".join(paragraphs)


class TestScriptParser:
    def setup_method(self):
        self.parser = ScriptParser()

    def test_parse_valid_text(self):
        """10 paragraphs separated by blank lines produce exactly 10 Slide objects."""
        text = _make_text(10)
        result = self.parser.parse(text)
        assert len(result) == 10
        assert all(isinstance(s, Slide) for s in result)

    def test_parse_too_few_slides(self):
        """7 paragraphs raise ValueError mentioning the count and 'minimum'."""
        text = _make_text(7)
        with pytest.raises(ValueError) as exc_info:
            self.parser.parse(text)
        message = str(exc_info.value)
        assert "7" in message
        assert "minimum" in message

    def test_parse_too_many_slides(self):
        """16 paragraphs raise ValueError mentioning the count and 'maximum'."""
        text = _make_text(16)
        with pytest.raises(ValueError) as exc_info:
            self.parser.parse(text)
        message = str(exc_info.value)
        assert "16" in message
        assert "maximum" in message

    def test_parse_ignores_blank_paragraphs(self):
        """Blank/whitespace-only paragraphs are silently dropped before the count is checked."""
        real_paragraphs = [f"Paragraph {i + 1}: Real content here for slide {i + 1}." for i in range(10)]
        # Intersperse blank and whitespace-only paragraphs
        parts = []
        for i, para in enumerate(real_paragraphs):
            parts.append(para)
            if i % 3 == 0:
                parts.append("")  # blank paragraph
            elif i % 3 == 1:
                parts.append("   ")  # whitespace-only paragraph
        text = "\n\n".join(parts)
        result = self.parser.parse(text)
        assert len(result) == 10

    def test_slide_index_sequential(self):
        """Slide.index values start at 0 and are sequential integers."""
        text = _make_text(8)
        result = self.parser.parse(text)
        assert [s.index for s in result] == list(range(8))
