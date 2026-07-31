"""
Shared FFmpeg utility functions.
Consolidates find_ffmpeg/find_ffprobe/run_ffmpeg from video_engine, i2v_engine, quality_gate.
"""
import json
import os
import subprocess
from typing import Any, Dict, List


def find_ffmpeg() -> str:
    """Locate the FFmpeg binary."""
    for name in ["ffmpeg", "ffmpeg.exe"]:
        try:
            result = subprocess.run([name, "-version"], capture_output=True, timeout=5)
            if result.returncode == 0:
                return name
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            continue

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    common_paths = [
        os.path.join(project_root, "bin", "ffmpeg.exe"),
        os.path.join(project_root, "bin", "ffmpeg-master-latest-win64-gpl", "bin", "ffmpeg.exe"),
        r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
        os.path.expanduser(r"~\ffmpeg\bin\ffmpeg.exe"),
    ]
    for p in common_paths:
        if os.path.isfile(p):
            return p

    raise FileNotFoundError("FFmpeg not found. Please install FFmpeg and add it to PATH.")


def find_ffprobe() -> str:
    """Locate the FFprobe binary."""
    candidates = ["ffprobe", "ffprobe.exe"]
    for name in candidates:
        try:
            result = subprocess.run([name, "-version"], capture_output=True, timeout=5)
            if result.returncode == 0:
                return name
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            continue

    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    common_paths = [
        r"C:\ProgramData\chocolatey\bin\ffprobe.exe",
        r"C:\ffmpeg\bin\ffprobe.exe",
        os.path.expanduser(r"~\ffmpeg\bin\ffprobe.exe"),
        os.path.join(project_root, "bin", "ffprobe.exe"),
    ]
    for p in common_paths:
        if os.path.isfile(p):
            return p
    return "ffprobe"


def run_ffmpeg(cmd: List[str], timeout: int = 600):
    """Run an FFmpeg command with error handling."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg failed:\n{result.stderr[-2000:]}")
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"FFmpeg execution timed out ({timeout // 60} minutes)")


def get_duration(video_path: str) -> float:
    """Get the duration of a video file using ffprobe."""
    ffprobe = find_ffprobe()
    cmd = [ffprobe, "-v", "quiet", "-show_entries", "format=duration", "-of", "json", video_path]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        data = json.loads(result.stdout)
        return float(data["format"]["duration"])
    except Exception:
        return 5.0


def probe_media(media_path: str) -> Dict[str, Any]:
    """Return stream/format metadata for release validation without guessing."""
    if not media_path or not os.path.isfile(media_path):
        return {}
    cmd = [find_ffprobe(), "-v", "error", "-show_streams", "-show_format", "-of", "json", media_path]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            return {}
        payload = json.loads(result.stdout)
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}
