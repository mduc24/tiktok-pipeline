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
        raise NotImplementedError
