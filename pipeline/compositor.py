"""Video compositor for the TikTok/Reels pipeline (PIPE-06).

Two-stage FFmpeg strategy:
1. Per-slide .ts segment encode (loop image + audio → libx264/AAC transport stream)
2. Concat demuxer + optional music amix + global fade pass → final MP4

All FFmpeg subprocess calls are routed through pipeline.ffmpeg.run_ffmpeg().
All temporary files live under a TemporaryDirectory with pipeline_job_ prefix,
which is deleted on both success and failure via context manager.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from pipeline.ffmpeg import FFMPEG_BIN, FFmpegError, run_ffmpeg
from pipeline.models import PipelineResult, SlideAssets

logger = logging.getLogger(__name__)

# Seconds added to probed TTS audio duration for each slide segment.
# Provides a visual tail before the next slide cuts in.
SLIDE_TAIL_PADDING: float = 0.3

# Duration of global fade-in and fade-out transitions in seconds.
_FADE_DURATION: float = 0.3

# Background music relative volume (0.0–1.0).
_MUSIC_VOLUME: float = 0.15


class OutputOrganizer:
    """Handles atomic moves from the temp directory to the final output directory.

    move() always creates the destination parent directory before moving.
    If the destination file already exists, a warning is logged but the move
    proceeds (overwriting the destination).  It does NOT raise.
    """

    def move(self, src: Path, dst: Path) -> None:
        """Move *src* to *dst*, warning (not raising) on collision."""
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            logger.warning(
                "OutputOrganizer: destination already exists and will be overwritten: %s",
                dst,
            )
        shutil.move(str(src), str(dst))


def _probe_audio_duration(audio_path: Path) -> float:
    """Return the duration of an audio file in seconds using ffprobe.

    Raises FFmpegError if ffprobe fails or the output cannot be parsed as float.
    Never uses SlideAssets.duration_seconds — that field is always 0.0.
    """
    result = subprocess.run(  # noqa: S603 — shell=False, controlled args
        [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        shell=False,
    )
    if result.returncode != 0:
        raise FFmpegError(
            f"ffprobe failed for {audio_path} (exit {result.returncode}).\n"
            f"Stderr: {result.stderr[-1000:]}"
        )
    raw = result.stdout.strip()
    try:
        return float(raw)
    except ValueError as exc:
        raise FFmpegError(
            f"ffprobe returned non-numeric duration '{raw}' for {audio_path}"
        ) from exc


class Compositor:
    """Assembles slide assets into a single H.264 MP4 at 1080×1920, 30 fps."""

    def compose(
        self,
        assets: list[SlideAssets],
        music_path: Path | None,
        job_id: str,
        output_dir: Path,
    ) -> PipelineResult:
        """Compose a final MP4 from slide assets.

        Parameters
        ----------
        assets:
            List of SlideAssets (image + audio per slide). Order is determined
            by slide_index, not the list order passed in.
        music_path:
            Optional background music file. If None, only TTS audio is used.
        job_id:
            Unique job identifier; used for temp dir prefix.
        output_dir:
            Destination directory for the final output.mp4.

        Returns
        -------
        PipelineResult with video_path set on success, or success=False on error.
        """
        # Sort by slide_index for deterministic ordering.
        sorted_assets = sorted(assets, key=lambda a: a.slide_index)

        with tempfile.TemporaryDirectory(prefix=f"pipeline_job_{job_id}_") as tmp_str:
            tmp_dir = Path(tmp_str)
            try:
                return self._compose_in_tmp(
                    sorted_assets=sorted_assets,
                    music_path=music_path,
                    job_id=job_id,
                    output_dir=output_dir,
                    tmp_dir=tmp_dir,
                )
            except Exception as exc:
                logger.error("Compositor failed for job %s: %s", job_id, exc)
                return PipelineResult(
                    job_id=job_id,
                    output_dir=output_dir,
                    success=False,
                    error_message=str(exc),
                )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _compose_in_tmp(
        self,
        sorted_assets: list[SlideAssets],
        music_path: Path | None,
        job_id: str,
        output_dir: Path,
        tmp_dir: Path,
    ) -> PipelineResult:
        """Core composition logic, executed inside the temp directory."""
        segment_paths: list[Path] = []
        total_duration: float = 0.0

        # Stage 1: encode one .ts segment per slide.
        for asset in sorted_assets:
            if not asset.image_path.exists():
                logger.error(
                    "Skipping slide %d — image_path does not exist: %s",
                    asset.slide_index,
                    asset.image_path,
                )
                continue
            if not asset.audio_path.exists():
                logger.error(
                    "Skipping slide %d — audio_path does not exist: %s",
                    asset.slide_index,
                    asset.audio_path,
                )
                continue

            audio_duration = _probe_audio_duration(asset.audio_path)
            segment_duration = audio_duration + SLIDE_TAIL_PADDING
            total_duration += segment_duration

            seg_path = tmp_dir / f"slide_{asset.slide_index:04d}.ts"
            run_ffmpeg(
                [
                    "-loop", "1",
                    "-i", str(asset.image_path),
                    "-i", str(asset.audio_path),
                    "-c:v", "libx264",
                    "-preset", "fast",
                    "-tune", "stillimage",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-pix_fmt", "yuv420p",
                    "-s", "1080x1920",
                    "-r", "30",
                    "-t", str(segment_duration),
                    "-shortest",
                    "-y",
                    str(seg_path),
                ],
                seg_path,
            )
            segment_paths.append(seg_path)

        if not segment_paths:
            raise FFmpegError("No valid slides were encoded — cannot produce output video.")

        # Stage 2a: concat all segments into an intermediate file.
        concat_txt = tmp_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{p.resolve()}'" for p in segment_paths),
            encoding="utf-8",
        )
        concat_out = tmp_dir / "concat.ts"
        run_ffmpeg(
            [
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_txt),
                "-c", "copy",
                "-y",
                str(concat_out),
            ],
            concat_out,
        )

        # Stage 2b: final pass — fades + optional music mix → output MP4.
        final_tmp = tmp_dir / "output.mp4"
        fade_out_start = max(0.0, total_duration - _FADE_DURATION)

        if music_path is not None:
            # With music: video fade, speech afade, music volume+afade, amix.
            filter_complex = (
                f"[0:v]fade=t=in:st=0:d={_FADE_DURATION},"
                f"fade=t=out:st={fade_out_start}:d={_FADE_DURATION}[vout];"
                f"[0:a]afade=t=in:st=0:d={_FADE_DURATION},"
                f"afade=t=out:st={fade_out_start}:d={_FADE_DURATION}[speech];"
                f"[2:a]volume={_MUSIC_VOLUME},"
                f"afade=t=out:st={fade_out_start}:d={_FADE_DURATION}[music];"
                f"[speech][music]amix=inputs=2:duration=first[aout]"
            )
            run_ffmpeg(
                [
                    "-i", str(concat_out),
                    "-stream_loop", "-1",
                    "-i", str(music_path),
                    "-filter_complex", filter_complex,
                    "-map", "[vout]",
                    "-map", "[aout]",
                    "-c:v", "libx264",
                    "-preset", "fast",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-movflags", "+faststart",
                    "-y",
                    str(final_tmp),
                ],
                final_tmp,
            )
        else:
            # Without music: video fade and audio afade only.
            filter_complex = (
                f"[0:v]fade=t=in:st=0:d={_FADE_DURATION},"
                f"fade=t=out:st={fade_out_start}:d={_FADE_DURATION}[vout];"
                f"[0:a]afade=t=in:st=0:d={_FADE_DURATION},"
                f"afade=t=out:st={fade_out_start}:d={_FADE_DURATION}[aout]"
            )
            run_ffmpeg(
                [
                    "-i", str(concat_out),
                    "-filter_complex", filter_complex,
                    "-map", "[vout]",
                    "-map", "[aout]",
                    "-c:v", "libx264",
                    "-preset", "fast",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-movflags", "+faststart",
                    "-y",
                    str(final_tmp),
                ],
                final_tmp,
            )

        # Move final MP4 out of temp dir before it is deleted.
        dest = output_dir / "output.mp4"
        shutil.move(str(final_tmp), str(dest))

        # Stage 3: export one PNG per successfully encoded slide via FFmpeg.
        # Only slides that produced a .ts segment are exported.
        succeeded_assets = [
            asset for asset in sorted_assets
            if (tmp_dir / f"slide_{asset.slide_index:04d}.ts").exists()
        ]
        png_paths: list[Path] = []
        for asset in succeeded_assets:
            png_path = output_dir / f"slide_{asset.slide_index:02d}.png"
            run_ffmpeg(
                [
                    "-i", str(asset.image_path),
                    "-frames:v", "1",
                    "-y",
                    str(png_path),
                ],
                png_path,
            )
            png_paths.append(png_path)

        # Stage 4: bundle all exported PNGs into slides.zip.
        if png_paths:
            zip_path = output_dir / "slides.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for png_path in png_paths:
                    zf.write(png_path, arcname=png_path.name)

        return PipelineResult(
            job_id=job_id,
            output_dir=output_dir,
            video_path=dest,
            slide_paths=png_paths,
            success=True,
            slides_attempted=len(sorted_assets),
            slides_succeeded=len(segment_paths),
        )
