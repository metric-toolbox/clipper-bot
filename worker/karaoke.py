"""Karaoke captions: whisper -> ASS -> FFmpeg burn-in."""
import os
import tempfile

from ass_builder import build_ass
from ffmpeg_utils import ensure_sendable, run, video_info
from transcribe import transcribe


def make_karaoke(input_path, out_path, options=None, progress_cb=None):
    """
    options: {style: tiktok|classic, lang: auto|english|urdu}
    progress_cb: optional fn(pct, step) — live progress ke liye
    returns: {status: ok|no_speech, language, words}
    """
    options = options or {}
    style = options.get("style", "tiktok")
    lang = options.get("lang", "auto")
    if lang == "english":
        lang = "en"
    elif lang == "urdu":
        lang = "ur"

    info = video_info(input_path)
    w, h = info["width"], info["height"]

    # 1080p se bari video scale karo (speed + size)
    if h > 1080:
        final_h = 1080
        final_w = int(w * 1080 / h)
        final_w += final_w % 2
    else:
        final_w, final_h = w, h

    words, detected = transcribe(input_path, lang)
    if not words:
        return {"status": "no_speech"}
    if progress_cb:
        progress_cb(55, f"Speech nikal gaya — {len(words)} words ✅")

    ass = build_ass(words, final_w, final_h, mode=style, y_ratio=0.74)

    if progress_cb:
        progress_cb(65, "Captions video par burn ho rahe hain ⏳")

    with tempfile.TemporaryDirectory() as td:
        ass_path = os.path.join(td, "subs.ass")
        with open(ass_path, "w", encoding="utf-8") as f:
            f.write(ass)

        vf = []
        if (final_w, final_h) != (w, h):
            vf.append(f"scale={final_w}:{final_h}")
        vf.append("ass=subs.ass")  # cwd=td se resolve hota hai

        run([
            "ffmpeg", "-y", "-i", os.path.abspath(input_path),
            "-vf", ",".join(vf),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-c:a", "aac", "-b:a", "160k",
            "-movflags", "+faststart",
            os.path.abspath(out_path),
        ], cwd=td)

    ensure_sendable(out_path)
    if progress_cb:
        progress_cb(90, "Video taiyar ✅")
    return {"status": "ok", "language": detected, "words": len(words)}
