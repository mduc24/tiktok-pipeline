"""CLI entry point for the TikTok/Reels video pipeline.

Usage:
    python main.py --niche selfhelp --topic "mindfulness"
    python main.py --niche tien_hiep --script path/to/script.txt
    python main.py --niche selfhelp --topic "test" --quiet

Exit codes:
    0 — success (pipeline_result.success == True)
    1 — pipeline failure (pipeline_result.success == False)
    2 — input validation error (pipeline never ran)
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from pipeline.config import AppConfig
from pipeline.models import PipelineJob
from pipeline.runner import PipelineRunner


def _build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser."""
    parser = argparse.ArgumentParser(
        description="Generate a TikTok/Reels video from a topic or script.",
        prog="python main.py",
    )
    parser.add_argument(
        "--niche",
        required=True,
        help="Content niche (e.g. selfhelp, tien_hiep, ngon_tinh).",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        default=False,
        help="Suppress per-slide progress lines; summary still appears.",
    )

    content_group = parser.add_mutually_exclusive_group()
    content_group.add_argument(
        "--topic",
        help="Topic for Gemini script generation.",
    )
    content_group.add_argument(
        "--script",
        help="Path to a pre-written script file (skips Gemini).",
    )

    return parser


def _print_summary(runner_result, niche: str) -> None:
    """Print the per-job summary report to stdout.

    Format (locked in 05-CONTEXT.md):
        Job:     <job_id>
        Niche:   <niche>
        Slides:  <total> total, <ok> ok, <skipped> skipped
        Errors:  slide_<N>: <reason>   (one line per failed slide; omit if none)
        Output:  <output_dir>
        MP4:     <video_path or 'none'>
        Time:    <m:ss>
    """
    pr = runner_result.pipeline_result

    # Format elapsed time as m:ss
    total_secs = int(runner_result.elapsed_seconds)
    minutes = total_secs // 60
    seconds = total_secs % 60
    time_str = f"{minutes}:{seconds:02d}"

    # Slides counts
    attempted = runner_result.slides_attempted
    succeeded = runner_result.slides_succeeded
    skipped = attempted - succeeded

    video_str = str(pr.video_path) if pr.video_path is not None else "none"

    print(f"Job:     {pr.job_id}")
    print(f"Niche:   {niche}")
    print(f"Slides:  {attempted} total, {succeeded} ok, {skipped} skipped")

    # Errors section — only printed when there are failures
    if runner_result.slide_errors:
        for slide_idx, reason in sorted(runner_result.slide_errors.items()):
            print(f"Errors:  slide_{slide_idx}: {reason}")

    print(f"Output:  {pr.output_dir}")
    print(f"MP4:     {video_str}")
    print(f"Time:    {time_str}")


def main(argv: list[str] | None = None) -> None:
    """CLI entry point.

    Parameters
    ----------
    argv:
        Argument list (defaults to sys.argv[1:] when None).
        Accepting an explicit list enables unit testing without patching sys.argv.
    """
    parser = _build_parser()
    args = parser.parse_args(argv)

    # --- Validate niche ---
    valid_niches = list(AppConfig.niches.keys())
    if args.niche not in AppConfig.niches:
        print(
            f"Unknown niche '{args.niche}'. Valid: {', '.join(valid_niches)}",
            file=sys.stderr,
        )
        sys.exit(2)

    # --- Require --topic or --script ---
    if not args.topic and not args.script:
        print(
            "error: one of --topic or --script is required",
            file=sys.stderr,
        )
        parser.print_usage(sys.stderr)
        sys.exit(2)

    # --- Validate script file exists if provided ---
    if args.script:
        script_path = Path(args.script)
        if not script_path.exists():
            print(
                f"Script file not found: {args.script}",
                file=sys.stderr,
            )
            sys.exit(2)
        script_content = script_path.read_text(encoding="utf-8")
    else:
        script_content = None

    # --- Construct job ---
    job = PipelineJob(
        niche=args.niche,
        topic=args.topic,
        script=script_content,
    )

    # --- Progress callback ---
    quiet = args.quiet

    def on_progress(slide_index: int, total: int, stage: str) -> None:
        if quiet:
            return
        # Skip composition-level events in per-slide output
        if slide_index == -1:
            return
        if stage == "fetching_assets":
            print(f"[{slide_index + 1}/{total}] Slide {slide_index + 1}: assets fetched")
        elif stage == "failed":
            print(f"[{slide_index + 1}/{total}] Slide {slide_index + 1}: FAILED (asset fetch failed)")

    # --- Run pipeline ---
    runner = PipelineRunner()
    runner_result = runner.run(job, on_progress=on_progress)

    # --- Print summary ---
    _print_summary(runner_result, args.niche)

    # --- Exit with correct code ---
    if runner_result.pipeline_result.success:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
