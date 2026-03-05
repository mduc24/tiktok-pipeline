"""Unit tests for pipeline/compositor.py — Compositor class (PIPE-06, PIPE-07).

Tests cover:
- compose() produces valid PipelineResult with .mp4 video_path
- Per-slide segment encode FFmpeg args (loop, size, fps, codec, tune)
- Slide duration = probed duration + SLIDE_TAIL_PADDING (0.3s)
- Music volume=0.15 in filter_complex
- compose() without music succeeds, no amix
- TemporaryDirectory uses pipeline_job_ prefix
- Temp dir cleaned up on success
- Temp dir cleaned up on FFmpegError failure
- filter_complex contains fade=t=in/out with d=0.3
- _probe_audio_duration is called per asset (not asset.duration_seconds)
- Slide skipped when audio_path does not exist
- Slide skipped when image_path does not exist
- PNG files named slide_NN.png (zero-padded two-digit index) — PIPE-07
- slides.zip contains all exported PNGs — PIPE-07
- PipelineResult.slide_paths contains PNG Paths — PIPE-07
- run_ffmpeg for PNG export uses -frames:v 1 (no Pillow) — PIPE-07
- OutputOrganizer.move() warns (not raises) on destination collision — PIPE-07
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

from pipeline.compositor import SLIDE_TAIL_PADDING, Compositor, OutputOrganizer
from pipeline.ffmpeg import FFmpegError
from pipeline.models import PipelineResult, SlideAssets


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

PROBED_DURATION = 3.5  # seconds — returned by mocked _probe_audio_duration


def _make_slide_assets(tmp_path: Path, slide_index: int = 0) -> SlideAssets:
    """Create a SlideAssets with real (existing) temp files."""
    image = tmp_path / f"slide_{slide_index}.jpg"
    audio = tmp_path / f"slide_{slide_index}.mp3"
    image.write_bytes(b"fake-image")
    audio.write_bytes(b"fake-audio")
    return SlideAssets(
        slide_index=slide_index,
        image_path=image,
        audio_path=audio,
        duration_seconds=0.0,  # always 0.0 by design — compositor must NOT use this
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestCompose:
    """Tests for Compositor.compose()."""

    def test_compose_produces_mp4(self, tmp_path: Path) -> None:
        """compose() returns a PipelineResult with video_path ending in .mp4."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        fake_mp4 = tmp_path / "output.mp4"
        fake_mp4.write_bytes(b"fake-mp4-content")

        def run_ffmpeg_side_effect(args, output_file):
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-001",
                output_dir=output_dir,
            )

        assert isinstance(result, PipelineResult)
        assert result.video_path is not None
        assert str(result.video_path).endswith(".mp4")
        assert result.success is True

    def test_segment_encode_args(self, tmp_path: Path) -> None:
        """Per-slide run_ffmpeg call includes required codec/size/rate args."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-002",
                output_dir=output_dir,
            )

        # First call = per-slide segment encode
        assert len(captured_calls) >= 1
        segment_args = captured_calls[0]
        assert "-loop" in segment_args
        assert "1" in segment_args
        assert "-s" in segment_args
        assert "1080x1920" in segment_args
        assert "-r" in segment_args
        assert "30" in segment_args
        assert "-c:v" in segment_args
        assert "libx264" in segment_args
        assert "-tune" in segment_args
        assert "stillimage" in segment_args

    def test_slide_duration_includes_padding(self, tmp_path: Path) -> None:
        """Segment encode -t arg equals probed duration + SLIDE_TAIL_PADDING."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-003",
                output_dir=output_dir,
            )

        segment_args = captured_calls[0]
        expected_duration = str(PROBED_DURATION + SLIDE_TAIL_PADDING)
        t_idx = segment_args.index("-t")
        assert segment_args[t_idx + 1] == expected_duration

    def test_music_volume_in_filter(self, tmp_path: Path) -> None:
        """filter_complex in final pass contains volume=0.15 when music is provided."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()
        music_path = tmp_path / "music.mp3"
        music_path.write_bytes(b"fake-music")

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=music_path,
                job_id="test-job-004",
                output_dir=output_dir,
            )

        # Find the final pass call that has filter_complex
        filter_call = None
        for args in captured_calls:
            if "-filter_complex" in args:
                filter_call = args
                break

        assert filter_call is not None, "No run_ffmpeg call with -filter_complex found"
        fc_idx = filter_call.index("-filter_complex")
        filter_complex_str = filter_call[fc_idx + 1]
        assert "volume=0.15" in filter_complex_str

    def test_compose_without_music(self, tmp_path: Path) -> None:
        """compose() with music_path=None succeeds and has no amix in filter_complex."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-005",
                output_dir=output_dir,
            )

        assert result.success is True

        # Check no amix in any filter_complex
        for args in captured_calls:
            if "-filter_complex" in args:
                fc_idx = args.index("-filter_complex")
                fc_str = args[fc_idx + 1]
                assert "amix" not in fc_str, "amix must not appear when music_path is None"

    def test_temp_dir_prefix(self, tmp_path: Path) -> None:
        """TemporaryDirectory is created with pipeline_job_ prefix."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        import tempfile

        created_prefixes: list[str] = []
        real_tempdir = tempfile.TemporaryDirectory

        def patched_tempdir(**kwargs):
            prefix = kwargs.get("prefix", "")
            created_prefixes.append(prefix)
            return real_tempdir(**kwargs)

        def run_ffmpeg_side_effect(args, output_file):
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
            patch("pipeline.compositor.tempfile.TemporaryDirectory", side_effect=patched_tempdir),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-006",
                output_dir=output_dir,
            )

        assert len(created_prefixes) >= 1
        assert any("pipeline_job_" in p for p in created_prefixes)

    def test_cleanup_on_success(self, tmp_path: Path) -> None:
        """Temp directory is deleted after successful compose()."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        import tempfile

        created_dirs: list[Path] = []
        real_tempdir = tempfile.TemporaryDirectory

        class TrackingTempDir:
            def __init__(self, **kwargs):
                self._real = real_tempdir(**kwargs)
                self.name = self._real.name
                created_dirs.append(Path(self.name))

            def __enter__(self):
                return self._real.__enter__()

            def __exit__(self, *args):
                return self._real.__exit__(*args)

        def run_ffmpeg_side_effect(args, output_file):
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
            patch("pipeline.compositor.tempfile.TemporaryDirectory", TrackingTempDir),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-007",
                output_dir=output_dir,
            )

        assert len(created_dirs) >= 1
        for d in created_dirs:
            assert not d.exists(), f"Temp dir {d} should have been cleaned up"

    def test_cleanup_on_failure(self, tmp_path: Path) -> None:
        """Temp directory is deleted even when run_ffmpeg raises FFmpegError."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        import tempfile

        created_dirs: list[Path] = []
        real_tempdir = tempfile.TemporaryDirectory

        class TrackingTempDir:
            def __init__(self, **kwargs):
                self._real = real_tempdir(**kwargs)
                self.name = self._real.name
                created_dirs.append(Path(self.name))

            def __enter__(self):
                return self._real.__enter__()

            def __exit__(self, *args):
                return self._real.__exit__(*args)

        call_count = [0]

        def run_ffmpeg_side_effect(args, output_file):
            call_count[0] += 1
            if call_count[0] == 1:
                # First call (segment encode) raises error
                raise FFmpegError("Simulated FFmpeg failure")
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
            patch("pipeline.compositor.tempfile.TemporaryDirectory", TrackingTempDir),
        ):
            compositor = Compositor()
            # compose() should not raise — it returns a failure PipelineResult
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-008",
                output_dir=output_dir,
            )

        assert len(created_dirs) >= 1
        for d in created_dirs:
            assert not d.exists(), f"Temp dir {d} should have been cleaned up on failure"

    def test_fade_in_out_in_filter(self, tmp_path: Path) -> None:
        """filter_complex contains fade=t=in:st=0:d=0.3 and fade=t=out."""
        assets = [_make_slide_assets(tmp_path, 0)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-009",
                output_dir=output_dir,
            )

        filter_call = None
        for args in captured_calls:
            if "-filter_complex" in args:
                filter_call = args
                break

        assert filter_call is not None, "No run_ffmpeg call with -filter_complex found"
        fc_idx = filter_call.index("-filter_complex")
        fc_str = filter_call[fc_idx + 1]
        assert "fade=t=in:st=0:d=0.3" in fc_str
        assert "fade=t=out" in fc_str

    def test_audio_duration_probed_not_from_model(self, tmp_path: Path) -> None:
        """_probe_audio_duration is called for each asset — not asset.duration_seconds."""
        assets = [
            _make_slide_assets(tmp_path, 0),
            _make_slide_assets(tmp_path, 1),
        ]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        probe_calls: list[Path] = []

        def probe_side_effect(audio_path: Path) -> float:
            probe_calls.append(audio_path)
            return PROBED_DURATION

        def run_ffmpeg_side_effect(args, output_file):
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", side_effect=probe_side_effect),
        ):
            compositor = Compositor()
            compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-010",
                output_dir=output_dir,
            )

        # _probe_audio_duration must be called once per asset
        assert len(probe_calls) == len(assets)
        for asset, called_path in zip(sorted(assets, key=lambda a: a.slide_index), probe_calls):
            assert called_path == asset.audio_path

    def test_missing_audio_file_skips_slide(self, tmp_path: Path) -> None:
        """Slide is skipped (not crash) when audio_path does not exist."""
        assets = [_make_slide_assets(tmp_path, 0)]
        # Remove audio file after creation
        assets[0].audio_path.unlink()

        output_dir = tmp_path / "output"
        output_dir.mkdir()

        ffmpeg_calls: list = []

        def run_ffmpeg_side_effect(args, output_file):
            ffmpeg_calls.append(args)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-011",
                output_dir=output_dir,
            )

        # Should not crash; slide was skipped
        # No segment encode call for the skipped slide
        segment_calls = [
            args for args in ffmpeg_calls if "-loop" in args
        ]
        assert len(segment_calls) == 0, "Skipped slide should produce no segment encode call"

    def test_missing_image_file_skips_slide(self, tmp_path: Path) -> None:
        """Slide is skipped (not crash) when image_path does not exist."""
        assets = [_make_slide_assets(tmp_path, 0)]
        # Remove image file after creation
        assets[0].image_path.unlink()

        output_dir = tmp_path / "output"
        output_dir.mkdir()

        ffmpeg_calls: list = []

        def run_ffmpeg_side_effect(args, output_file):
            ffmpeg_calls.append(args)
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-012",
                output_dir=output_dir,
            )

        # Should not crash; slide was skipped
        segment_calls = [
            args for args in ffmpeg_calls if "-loop" in args
        ]
        assert len(segment_calls) == 0, "Skipped slide should produce no segment encode call"


# ---------------------------------------------------------------------------
# Tests for PIPE-07: PNG export, ZIP, slide_paths, OutputOrganizer
# ---------------------------------------------------------------------------


class TestPNGExportAndZip:
    """Tests for Compositor.compose() PNG export and ZIP creation (PIPE-07)."""

    def _run_compose(self, tmp_path: Path, num_slides: int = 2):
        """Helper: run compose() with mocked run_ffmpeg and probe, return result + calls."""
        # Use 1-based slide indices so PNG names are slide_01.png, slide_02.png, ...
        assets = [_make_slide_assets(tmp_path, i) for i in range(1, num_slides + 1)]
        output_dir = tmp_path / "output"
        output_dir.mkdir()

        captured_calls: list[list[str]] = []

        def run_ffmpeg_side_effect(args, output_file):
            captured_calls.append(list(args))
            output_file.parent.mkdir(parents=True, exist_ok=True)
            output_file.write_bytes(b"fake-content")
            return output_file

        with (
            patch("pipeline.compositor.run_ffmpeg", side_effect=run_ffmpeg_side_effect),
            patch("pipeline.compositor._probe_audio_duration", return_value=PROBED_DURATION),
        ):
            compositor = Compositor()
            result = compositor.compose(
                assets=assets,
                music_path=None,
                job_id="test-job-png",
                output_dir=output_dir,
            )

        return result, output_dir, captured_calls, assets

    def test_png_export_naming(self, tmp_path: Path) -> None:
        """Exported PNGs are named slide_01.png, slide_02.png (zero-padded two-digit)."""
        result, output_dir, _, _ = self._run_compose(tmp_path, num_slides=2)

        assert result.success is True
        assert (output_dir / "slide_01.png").exists(), "slide_01.png missing"
        assert (output_dir / "slide_02.png").exists(), "slide_02.png missing"

    def test_zip_contains_all_slides(self, tmp_path: Path) -> None:
        """slides.zip in output_dir contains arcnames slide_01.png, slide_02.png."""
        import zipfile

        result, output_dir, _, _ = self._run_compose(tmp_path, num_slides=2)

        assert result.success is True
        zip_path = output_dir / "slides.zip"
        assert zip_path.exists(), "slides.zip not found in output_dir"

        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()

        assert "slide_01.png" in names, f"slide_01.png not in ZIP namelist: {names}"
        assert "slide_02.png" in names, f"slide_02.png not in ZIP namelist: {names}"

    def test_pipeline_result_slide_paths(self, tmp_path: Path) -> None:
        """PipelineResult.slide_paths contains Paths ending in .png for each slide."""
        result, _, _, assets = self._run_compose(tmp_path, num_slides=2)

        assert result.success is True
        assert len(result.slide_paths) == len(assets), (
            f"Expected {len(assets)} slide_paths, got {len(result.slide_paths)}"
        )
        for p in result.slide_paths:
            assert str(p).endswith(".png"), f"slide_path {p} does not end in .png"

    def test_png_uses_ffmpeg_frames_flag(self, tmp_path: Path) -> None:
        """run_ffmpeg call for PNG extraction includes '-frames:v' and '1' in args."""
        _, _, captured_calls, _ = self._run_compose(tmp_path, num_slides=2)

        # Find calls that have -frames:v (PNG extraction calls)
        png_calls = [args for args in captured_calls if "-frames:v" in args]
        assert len(png_calls) >= 2, (
            f"Expected at least 2 PNG extraction calls (-frames:v), got {len(png_calls)}"
        )
        for call_args in png_calls:
            fv_idx = call_args.index("-frames:v")
            assert call_args[fv_idx + 1] == "1", (
                f"Expected '1' after -frames:v, got: {call_args[fv_idx + 1]}"
            )

    def test_output_organizer_warns_on_collision(self, tmp_path: Path) -> None:
        """OutputOrganizer.move() logs a warning (not raises) when destination already exists."""
        src = tmp_path / "source.mp4"
        src.write_bytes(b"source-content")
        dst = tmp_path / "dest.mp4"
        dst.write_bytes(b"existing-content")  # pre-create destination to cause collision

        with patch("pipeline.compositor.logger") as mock_logger:
            organizer = OutputOrganizer()
            # Should NOT raise despite dst existing
            organizer.move(src, dst)
            mock_logger.warning.assert_called_once()
