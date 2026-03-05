"""FFmpeg subprocess wrapper for pipeline video operations."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


class FFmpegError(RuntimeError):
    """Raised when FFmpeg fails or produces invalid output."""


def _resolve_ffmpeg() -> str:
    """
    Resolve FFmpeg binary at module load time.
    Checks FFMPEG_BIN env var first, then PATH via shutil.which.
    Raises FFmpegError if binary cannot be found.
    """
    override = os.getenv("FFMPEG_BIN")
    if override:
        logger.debug("FFmpeg binary from FFMPEG_BIN env: %s", override)
        return override
    binary = shutil.which("ffmpeg")
    if not binary:
        raise FFmpegError(
            "FFmpeg not found on PATH and FFMPEG_BIN is not set. "
            "Install FFmpeg (e.g. 'sudo dnf install ffmpeg') or set "
            "FFMPEG_BIN=/path/to/ffmpeg in .env."
        )
    logger.debug("FFmpeg resolved via shutil.which: %s", binary)
    return binary


# Resolved once at module import. All callers use this constant.
FFMPEG_BIN: str = _resolve_ffmpeg()


def run_ffmpeg(args: list[str], output_file: Path) -> Path:
    """
    Execute FFmpeg with args (shell=False) and validate the output.

    Raises FFmpegError if:
    - FFmpeg exits with non-zero return code
    - output_file does not exist after FFmpeg exits
    - output_file is zero bytes

    Returns output_file path on success.
    """
    cmd = [FFMPEG_BIN] + args
    logger.debug("Running FFmpeg: %s", " ".join(str(a) for a in cmd))

    result = subprocess.run(  # noqa: S603 — shell=False, args are a list
        cmd,
        capture_output=True,
        text=True,
        shell=False,
    )

    if result.returncode != 0:
        raise FFmpegError(
            f"FFmpeg exited with code {result.returncode}.\n"
            f"Command: {' '.join(str(a) for a in cmd)}\n"
            f"Stderr: {result.stderr[-2000:]}"
        )

    if not output_file.exists():
        raise FFmpegError(
            f"FFmpeg exited 0 but output file was not created: {output_file}\n"
            f"Stderr: {result.stderr[-500:]}"
        )

    if output_file.stat().st_size == 0:
        raise FFmpegError(
            f"FFmpeg created output file but it is zero bytes: {output_file}"
        )

    return output_file


def scan_stale_temp_dirs() -> list[Path]:
    """
    Scan the system temp directory for leftover pipeline_job_* directories
    from crashed previous processes. Logs a warning if any are found.
    Does NOT delete them — deletion requires explicit operator action.

    Returns the list of stale directories found (may be empty).
    """
    import tempfile

    tmp_base = Path(tempfile.gettempdir())
    stale = list(tmp_base.glob("pipeline_job_*"))
    if stale:
        logger.warning(
            "%d stale pipeline temp director%s found in %s from a previous crash: %s. "
            "Remove manually or run 'python main.py --clean-tmp' (Phase 5).",
            len(stale),
            "y" if len(stale) == 1 else "ies",
            tmp_base,
            [str(d) for d in stale],
        )
    return stale
