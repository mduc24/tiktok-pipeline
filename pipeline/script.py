"""ScriptParser and ScriptProvider: parse and generate Vietnamese TikTok scripts."""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import List

import google.genai as genai
from google.genai import types, errors

from pipeline.config import AppConfig, require_key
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


# ---------------------------------------------------------------------------
# ScriptProvider constants
# ---------------------------------------------------------------------------

GEMINI_MODEL = "gemini-2.0-flash"

BACKOFF_DELAYS = [1.0, 2.0, 4.0]

NICHE_SYSTEM_PROMPTS: dict[str, str] = {
    "tien_hiep": (
        "Bạn là tác giả chuyên viết kịch bản tiên hiệp Việt Nam cho TikTok. "
        "Hãy viết 10-12 đoạn văn tiếng Việt, mỗi đoạn cách nhau bằng một dòng trống. "
        "Mỗi đoạn ngắn gọn, hấp dẫn, giàu hình ảnh. Chỉ trả về nội dung thuần tuý, không có tiêu đề."
    ),
    "ngon_tinh": (
        "Bạn là tác giả chuyên viết kịch bản ngôn tình Việt Nam cho TikTok. "
        "Hãy viết 10-12 đoạn văn tiếng Việt, mỗi đoạn cách nhau bằng một dòng trống. "
        "Mỗi đoạn lãng mạn, cảm xúc, dễ chạm đến trái tim. Chỉ trả về nội dung thuần tuý, không có tiêu đề."
    ),
    "selfhelp": (
        "Bạn là tác giả chuyên viết kịch bản phát triển bản thân cho TikTok Việt Nam. "
        "Hãy viết 10-12 đoạn văn tiếng Việt, mỗi đoạn cách nhau bằng một dòng trống. "
        "Mỗi đoạn truyền cảm hứng, thực tế, đáng suy ngẫm. Chỉ trả về nội dung thuần tuý, không có tiêu đề."
    ),
}


def _is_retriable(exc: errors.ClientError) -> bool:
    """Return True if the error warrants a retry (429 or token-limit 400)."""
    if exc.code == 429:
        return True
    if exc.code == 400 and exc.message and "token" in exc.message.lower():
        return True
    return False


class ScriptProvider:
    """Provides a Slide list via two modes: auto (Gemini API) or manual (file read).

    Auto mode calls the Gemini API with a niche-specific system prompt and retries
    on ResourceExhausted (429) or token-limit (400) errors using exponential backoff.
    Manual mode reads a UTF-8 .txt file and passes its content to ScriptParser.

    Both modes are synchronous — time.sleep (not asyncio.sleep) is used in retries.
    """

    def __init__(self, niche: str) -> None:
        if niche not in NICHE_SYSTEM_PROMPTS:
            raise ValueError(
                f"Unknown niche '{niche}'. Available niches: {list(NICHE_SYSTEM_PROMPTS.keys())}."
            )
        self._niche = niche

    def provide(self, topic: str) -> List[Slide]:
        """Auto mode: call Gemini to generate a script and return parsed slides.

        Args:
            topic: The topic or title for the video script.

        Returns:
            List of Slide objects parsed from Gemini's response.

        Raises:
            ScriptError: If Gemini returns an empty response, a non-retriable error
                occurs, or all retry attempts are exhausted.
            RuntimeError: If GEMINI_API_KEY is not set.
        """
        client = genai.Client(api_key=require_key("GEMINI_API_KEY", AppConfig.gemini_api_key))
        config = types.GenerateContentConfig(
            system_instruction=NICHE_SYSTEM_PROMPTS[self._niche],
            max_output_tokens=2048,
            temperature=0.9,
        )

        for attempt, delay in enumerate(BACKOFF_DELAYS, start=1):
            try:
                response = client.models.generate_content(
                    model=GEMINI_MODEL,
                    contents=topic,
                    config=config,
                )
                if response.text is None:
                    raise ScriptError(
                        "Gemini returned empty response — check safety filters"
                    )
                return ScriptParser().parse(response.text)
            except errors.ClientError as exc:
                if not _is_retriable(exc):
                    raise ScriptError(
                        f"Gemini API error (non-retriable): {exc}"
                    ) from exc
                if attempt == len(BACKOFF_DELAYS):
                    raise ScriptError(
                        f"Gemini API exhausted after {len(BACKOFF_DELAYS)} attempts: {exc}"
                    ) from exc
                logger.warning(
                    "attempt %d/%d: %s — retrying in %.1fs",
                    attempt, len(BACKOFF_DELAYS), exc, delay,
                )
                time.sleep(delay)

        # Should not reach here, but satisfy type checker.
        raise ScriptError("Unexpected: retry loop exited without result or error")

    def provide_from_file(self, path: str | Path) -> List[Slide]:
        """Manual mode: read a .txt file and return parsed slides.

        Args:
            path: Path to the .txt file containing the script.

        Returns:
            List of Slide objects parsed from the file's content.

        Raises:
            ValueError: If the parsed text produces an invalid slide count.
            FileNotFoundError: If the file does not exist.
        """
        text = Path(path).read_text(encoding="utf-8")
        return ScriptParser().parse(text)
