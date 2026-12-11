"""Link se video download (yt-dlp) — YouTube/TikTok/X/Facebook + 1000s sites.

Input ki 20MB Bot API limit yahan lagu NAHI hoti — direct download hota hai.
Sirf duration cap lagti hai (LINK_MAX_MINUTES).
"""
import glob
import os

from config import LINK_MAX_MINUTES


def download_url(url, dest_dir, max_minutes=None):
    """URL se video download karke file path return karo."""
    import yt_dlp

    max_minutes = max_minutes or LINK_MAX_MINUTES

    # pehle sirf metadata (bina download) — duration check ke liye
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as y:
        info = y.extract_info(url, download=False)

    # playlist ka pehla item (noplaylist se aksar seedha video aata hai)
    if info.get("_type") == "playlist" or info.get("entries") is not None:
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise ValueError("Link mein koi video nahi mili (playlist khali?)")
        info = entries[0]

    dur = info.get("duration") or 0
    if dur and dur > max_minutes * 60:
        raise ValueError(
            f"Video bahut lambi hai ({int(dur // 60)} min) — max {max_minutes} min allowed"
        )

    outtmpl = os.path.join(dest_dir, "link_input.%(ext)s")
    dl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        # 1080p tak, mp4 pasand, warna best available
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge-output-format": "mp4",
        "outtmpl": outtmpl,
    }
    with yt_dlp.YoutubeDL(dl_opts) as y:
        y.download([url])

    files = [
        f for f in sorted(glob.glob(os.path.join(dest_dir, "link_input.*")))
        if not f.endswith((".part", ".json", ".ytdl"))
    ]
    if not files:
        raise RuntimeError("yt-dlp: download ke baad file nahi mili")
    for f in files:  # mp4 prefer karo
        if f.endswith(".mp4"):
            return f
    return files[0]
