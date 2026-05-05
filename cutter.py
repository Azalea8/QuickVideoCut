import subprocess


def cut_video(input_path: str, start_sec: float, duration_sec: float,
              output_path: str) -> tuple[bool, str]:
    """Cut a segment from input_path using FFmpeg stream copy.

    Returns (success, message).
    """
    cmd = [
        "ffmpeg",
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
        )
        if result.returncode == 0:
            return True, f"OK: {output_path}"
        else:
            # FFmpeg writes info to stderr, errors are obvious
            last_line = result.stderr.strip().split("\n")[-1] if result.stderr.strip() else "unknown error"
            return False, f"FFmpeg error: {last_line}"
    except FileNotFoundError:
        return False, "FFmpeg not found in PATH. Install FFmpeg or add it to your system PATH."
