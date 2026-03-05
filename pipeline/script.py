"""ScriptParser: splits Vietnamese multi-paragraph text into validated Slide objects."""
from __future__ import annotations

import logging
from typing import List

from pipeline.models import Slide

logger = logging.getLogger(__name__)

MIN_SLIDES = 8
MAX_SLIDES = 15


class ScriptError(Exception):
    """Raised when a script cannot be parsed into valid slides."""


class ScriptParser:
    """Splits a raw script string into a validated list of Slide objects.

    Paragraphs are delimited by blank lines (two consecutive newlines).
    The result must contain between MIN_SLIDES and MAX_SLIDES paragraphs,
    inclusive; otherwise a ValueError is raised.
    """

    def parse(self, text: str) -> List[Slide]:
        """Split text on blank lines, validate count, return Slide list.

        Args:
            text: Raw script text with paragraphs separated by "\\n\\n".

        Returns:
            List of Slide objects with sequential indexes starting at 0.

        Raises:
            ValueError: If the number of non-empty paragraphs is outside [MIN_SLIDES, MAX_SLIDES].
        """
        raw_paragraphs = text.split("\n\n")
        paragraphs = [p.strip() for p in raw_paragraphs if p.strip()]

        n = len(paragraphs)
        if n < MIN_SLIDES:
            raise ValueError(
                f"Script has {n} slides (minimum {MIN_SLIDES}). "
                "Separate paragraphs with blank lines."
            )
        if n > MAX_SLIDES:
            raise ValueError(
                f"Script has {n} slides (maximum {MAX_SLIDES}). "
                "Combine short paragraphs or reduce content."
            )

        slides = [Slide(index=i, text=p) for i, p in enumerate(paragraphs)]

        for slide in slides:
            word_count = len(slide.text.split())
            if word_count < 5:
                logger.warning(
                    "Slide %d has only %d words — may be a fragment",
                    slide.index,
                    word_count,
                )

        return slides
