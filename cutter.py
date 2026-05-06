import os
import subprocess
import sys


def _ffmpeg_path() -> str:
    """Return path to bundled ffmpeg, or fall back to system PATH."""
    if getattr(sys, "frozen", False):
        # Running as PyInstaller bundle — ffmpeg is next to the exe
        bundled = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
        if os.path.exists(bundled):
            return bundled
    return "ffmpeg"  # system PATH fallback


def cut_video(input_path: str, start_sec: float, duration_sec: float,
              output_path: str) -> tuple[bool, str]:
    """Cut a segment from input_path using FFmpeg stream copy.

    Returns (success, message).
    """
    cmd = [
        _ffmpeg_path(),
        "-ss", str(start_sec),
        "-i", input_path,
        "-t", str(duration_sec),
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        "-y",
        output_path,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
        )
        if result.returncode == 0:
            return True, f"OK: {output_path}"
        else:
            last_line = result.stderr.strip().split("\n")[-1] if result.stderr.strip() else "unknown error"
            return False, f"FFmpeg error: {last_line}"
    except FileNotFoundError:
        return False, "FFmpeg not found. Please install FFmpeg or add it to PATH."
