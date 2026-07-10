#!/usr/bin/env python3
"""CLI script to remove video backgrounds (fixed version of the original script)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from processor import SUPPORTED_OUTPUT_FORMATS, process_video


def main() -> int:
    parser = argparse.ArgumentParser(description="Remove background from a video file.")
    parser.add_argument("input", help="Input video path (e.g. dental.mp4)")
    parser.add_argument(
        "-o",
        "--output",
        help="Output video path (default: <input>_no_bg.<ext>)",
    )
    parser.add_argument(
        "--format",
        choices=SUPPORTED_OUTPUT_FORMATS,
        default="webm",
        help="webm = transparent WebM (needs FFmpeg), mp4_greenscreen = green screen MP4, mp4_color = custom solid color MP4",
    )
    parser.add_argument(
        "--bg-color",
        default="00FF00",
        help="Background color for mp4_color format (hex without #, default: 00FF00)",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: input file not found: {input_path}", file=sys.stderr)
        return 1

    if args.output:
        output_path = Path(args.output)
    else:
        suffix = ".webm" if args.format == "webm" else ".mp4"
        output_path = input_path.with_name(f"{input_path.stem}_no_bg{suffix}")

    def on_progress(current: int, total: int) -> None:
        if total > 0:
            percent = int((current / total) * 100)
            print(f"Processed frame {current}/{total} ({percent}%)", end="\r", flush=True)
        else:
            print(f"Processed frame {current}", end="\r", flush=True)

    try:
        process_video(
            str(input_path),
            str(output_path),
            output_format=args.format,
            bg_color=args.bg_color,
            progress_callback=on_progress,
        )
    except Exception as exc:  # noqa: BLE001 - CLI should show any processing error
        print(f"\nError: {exc}", file=sys.stderr)
        return 1

    print(f"\nDone! Saved as: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
