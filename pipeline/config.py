"""Pipeline configuration: env loading, niche config, output directory utils."""
from __future__ import annotations

import logging
import os
from pathlib import Path
import datetime

from dotenv import load_dotenv
from pydantic import BaseModel
import yaml

# Load .env at module import — idempotent, safe to call multiple times.
# Resolve .env relative to project root (two levels up from this file).
_PROJECT_ROOT = Path(__file__).parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


class NicheConfig(BaseModel):
    style_prefix: str
    voice: str
    image_source: str  # "pexels" or "pollinations"


def _get_key(name: str) -> str | None:
    val = os.getenv(name)
    if not val:
        logger.warning(
            "Missing environment variable: %s — component will fail when invoked",
            name,
        )
    return val


class AppConfig:
    """Singleton-like config. All fields are class attributes loaded once at import."""

    pexels_api_key: str | None = _get_key("PEXELS_API_KEY")
    gemini_api_key: str | None = _get_key("GEMINI_API_KEY")
    cache_max_size_gb: float = float(os.getenv("CACHE_MAX_SIZE_GB", "10"))
    cache_dir: Path = (_PROJECT_ROOT / ".cache").resolve()
    outputs_dir: Path = (_PROJECT_ROOT / "outputs").resolve()
    assets_dir: Path = (_PROJECT_ROOT / "assets").resolve()
    pollinations_api_key: str | None = _get_key("POLLINATIONS_API_KEY")

    # Loaded from niches.yaml — user-editable niche routing config.
    niches: dict[str, NicheConfig] = {}

    @classmethod
    def _load_niches(cls) -> None:
        niches_file = _PROJECT_ROOT / "niches.yaml"
        if not niches_file.exists():
            logger.warning("niches.yaml not found at %s", niches_file)
            return
        with niches_file.open() as f:
            raw = yaml.safe_load(f)
        cls.niches = {
            name: NicheConfig(**cfg)
            for name, cfg in raw.get("niches", {}).items()
        }


# Load niches at module import time.
AppConfig._load_niches()


def require_key(name: str, value: str | None) -> str:
    """
    Raise at invocation time (not import time) if a required env var is missing.
    Call this inside component methods, not at module level.
    """
    if not value:
        raise RuntimeError(
            f"Required environment variable '{name}' is not set. "
            f"Add it to .env at the project root."
        )
    return value


def make_output_dir(base: Path, niche: str, job_id: str) -> Path:
    """
    Create and return outputs/YYYY-MM-DD/<niche>/<job-id>/ under base.
    Uses exist_ok=True — safe to call repeatedly with the same args.
    """
    date_str = datetime.date.today().strftime("%Y-%m-%d")
    output_dir = base / date_str / niche / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir
