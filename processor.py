"""Video background removal using rembg + OpenCV."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove

ProgressCallback = Callable[[int, int], None]

SUPPORTED_OUTPUT_FORMATS = ("webm", "mp4_greenscreen", "mp4_color")


def parse_hex_color(hex_str: str) -> tuple[int, int, int]:
    value = hex_str.strip().lstrip("#")
    if len(value) != 6:
        return (0, 255, 0)
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))


def process_frame_bgr(frame_bgr: np.ndarray, session) -> np.ndarray:
    """Convert a BGR frame to RGBA with background removed."""
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_image = Image.fromarray(frame_rgb)
    result_pil = remove(pil_image, session=session)
    return np.array(result_pil)


def composite_rgba_on_color(rgba: np.ndarray, color_rgb: tuple[int, int, int]) -> np.ndarray:
    """Blend RGBA foreground onto a solid RGB background. Returns BGR for OpenCV."""
    rgb = rgba[:, :, :3].astype(np.float32)
    alpha = rgba[:, :, 3:4].astype(np.float32) / 255.0
    background = np.array(color_rgb, dtype=np.float32).reshape(1, 1, 3)
    blended = (rgb * alpha + background * (1.0 - alpha)).astype(np.uint8)
    return cv2.cvtColor(blended, cv2.COLOR_RGB2BGR)


def _process_mp4_composite(
    cap: cv2.VideoCapture,
    output_path: str,
    fps: float,
    width: int,
    height: int,
    total_frames: int,
    session,
    color_rgb: tuple[int, int, int],
    progress_callback: Optional[ProgressCallback] = None,
) -> str:
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    if not writer.isOpened():
        raise RuntimeError("Could not create MP4 output file.")

    frame_idx = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            rgba = process_frame_bgr(frame, session)
            writer.write(composite_rgba_on_color(rgba, color_rgb))
            frame_idx += 1

            if progress_callback:
                progress_callback(frame_idx, total_frames)
    finally:
        writer.release()

    return output_path


def _process_webm_alpha(
    cap: cv2.VideoCapture,
    output_path: str,
    fps: float,
    total_frames: int,
    session,
    progress_callback: Optional[ProgressCallback] = None,
) -> str:
    ffmpeg = _find_ffmpeg()
    if ffmpeg is None:
        raise RuntimeError(
            "FFmpeg is required for transparent WebM output. Install FFmpeg and add it to PATH."
        )

    frame_idx = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            rgba = process_frame_bgr(frame, session)
            frame_path = os.path.join(tmpdir, f"frame_{frame_idx:06d}.png")
            Image.fromarray(rgba, mode="RGBA").save(frame_path)
            frame_idx += 1

            if progress_callback:
                progress_callback(frame_idx, total_frames)

        if progress_callback:
            progress_callback(-1, -1)

        pattern = os.path.join(tmpdir, "frame_%06d.png")
        cmd = [
            ffmpeg,
            "-y",
            "-framerate",
            str(fps),
            "-i",
            pattern,
            "-c:v",
            "libvpx-vp9",
            "-pix_fmt",
            "yuva420p",
            "-auto-alt-ref",
            "0",
            output_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "FFmpeg failed to encode WebM.")

    return output_path


def _find_ffmpeg() -> Optional[str]:
    import os
    import platform
    from shutil import which

    found = which("ffmpeg")
    if found:
        return found

    if platform.system() != "Windows":
        return None

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        os.path.join(local_app_data, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    ]

    packages_dir = os.path.join(local_app_data, "Microsoft", "WinGet", "Packages")
    if os.path.isdir(packages_dir):
        for root, _, files in os.walk(packages_dir):
            if "ffmpeg.exe" in files and root.endswith("bin"):
                candidates.append(os.path.join(root, "ffmpeg.exe"))

    for path in candidates:
        if path and os.path.isfile(path):
            return path

    return None


def process_video(
    input_path: str,
    output_path: str,
    output_format: str = "webm",
    bg_color: str = "00FF00",
    progress_callback: Optional[ProgressCallback] = None,
) -> str:
    if output_format not in SUPPORTED_OUTPUT_FORMATS:
        raise ValueError(f"Unsupported output format: {output_format}")

    input_file = Path(input_path)
    if not input_file.exists():
        raise FileNotFoundError(f"Input video not found: {input_path}")

    cap = cv2.VideoCapture(str(input_file))
    if not cap.isOpened():
        raise ValueError("Could not open video file. Use MP4, MOV, or WebM.")

    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    if width <= 0 or height <= 0:
        cap.release()
        raise ValueError("Could not read video dimensions.")

    session = new_session("u2net")

    try:
        if output_format == "webm":
            return _process_webm_alpha(cap, output_path, fps, total_frames, session, progress_callback)

        color_rgb = (0, 255, 0) if output_format == "mp4_greenscreen" else parse_hex_color(bg_color)
        return _process_mp4_composite(
            cap,
            output_path,
            fps,
            width,
            height,
            total_frames,
            session,
            color_rgb,
            progress_callback,
        )
    finally:
        cap.release()
