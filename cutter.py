import os
import subprocess
import sys

from logger import get as _log

_log = _log("ffmpeg")

_CREATION_FLAGS = 0
if sys.platform == "win32":
    _CREATION_FLAGS = subprocess.CREATE_NO_WINDOW


def _ffmpeg_path() -> str:
    if getattr(sys, "frozen", False):
        bundled = os.path.join(os.path.dirname(sys.executable), "ffmpeg.exe")
        if os.path.exists(bundled):
            return bundled
    return "ffmpeg"


def cut_video(input_path: str, start_sec: float, duration_sec: float,
              output_path: str) -> tuple[bool, str]:
    cmd = [
        _ffmpeg_path(),
        "-ss", str(start_sec),
        "-i", input_path,
        "-t", str(duration_sec),
        "-map", "0",
        "-fflags", "+genpts",
        "-c", "copy",
        "-movflags", "+faststart",
        "-avoid_negative_ts", "make_zero",
        "-ignore_editlist", "1",
        "-y",
        output_path,
    ]
    return _run_ffmpeg(cmd, os.path.basename(input_path),
                       start_sec, start_sec + duration_sec, output_path)


def _run_ffmpeg(cmd: list[str], name: str, ss: float, to: float,
                out: str) -> tuple[bool, str]:
    _log.debug("cut: %s [%.1fs → %.1fs]", name, ss, to)
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, errors="replace",
            creationflags=_CREATION_FLAGS,
        )
        if result.returncode == 0:
            return True, f"OK: {out}"
        last = result.stderr.strip().split("\n")[-1] if result.stderr.strip() else "unknown error"
        _log.error("ffmpeg failed: %s", last)
        return False, f"FFmpeg error: {last}"
    except FileNotFoundError:
        _log.error("ffmpeg not found")
        return False, "FFmpeg not found."
