"""FFmpeg/ffprobe helpers."""
import json
import os
import subprocess

from config import SEND_LIMIT


class FFmpegError(RuntimeError):
    pass


def run(args, cwd=None, timeout=3600):
    """Run a command, raise with stderr tail on failure."""
    p = subprocess.run(
        args, cwd=cwd, capture_output=True, text=True, timeout=timeout
    )
    if p.returncode != 0:
        tail = (p.stderr or "")[-2500:]
        raise FFmpegError(f"command failed: {' '.join(map(str, args[:10]))}\n{tail}")
    return p


def ffprobe(path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_format", "-show_streams", path],
        capture_output=True, text=True, check=True, timeout=300,
    )
    return json.loads(p.stdout)


def video_info(path):
    info = ffprobe(path)
    dur = float(info.get("format", {}).get("duration") or 0)
    w = h = 0
    has_audio = False
    for s in info.get("streams", []):
        if s.get("codec_type") == "video" and not w:
            w, h = int(s.get("width", 0)), int(s.get("height", 0))
        if s.get("codec_type") == "audio":
            has_audio = True
    if not w:
        raise FFmpegError("video stream nahi mila")
    return {"duration": dur, "width": w, "height": h, "has_audio": has_audio}


def extract_wav(video, wav):
    run(["ffmpeg", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", wav])


def file_size(path):
    return os.path.getsize(path)


def ensure_sendable(path):
    """Re-encode if file > Telegram 50MB limit. Returns final path."""
    if file_size(path) <= SEND_LIMIT:
        return path
    small = path + ".small.mp4"
    run(["ffmpeg", "-y", "-i", path,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
         "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", small])
    if file_size(small) <= SEND_LIMIT:
        os.replace(small, path)
        return path
    # still too big -> shrink resolution
    smaller = path + ".smaller.mp4"
    run(["ffmpeg", "-y", "-i", small,
         "-vf", "scale=trunc(iw*0.75/2)*2:trunc(ih*0.75/2)*2",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
         "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", smaller])
    if file_size(smaller) <= SEND_LIMIT:
        os.replace(smaller, path)
        os.remove(small)
        return path
    raise FFmpegError(
        f"output bahut bari hai ({file_size(path)//1024//1024}MB) — Telegram 50MB limit"
    )
