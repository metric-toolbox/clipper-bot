"""Link se video download (yt-dlp) — YouTube/TikTok/X/Facebook + 1000s sites.

Input ki 20MB Bot API limit yahan lagu NAHI hoti — direct download hota hai.
Sirf duration cap lagti hai (LINK_MAX_MINUTES).

Note: YouTube datacenter IPs (GitHub Actions) pe "Sign in to confirm you're
not a bot" block lagata hai — isliye default client ke baad tv/android/ios
clients se fallback try hota hai (alag API endpoints, bot-check se aksar bachte).
"""
import glob
import os
import shutil

from config import LINK_MAX_MINUTES

# YouTube bot-check bypass ke liye client fallbacks (default ke baad try hote hain)
YOUTUBE_CLIENT_FALLBACKS = [
    {"youtube": {"player_client": "tv_embedded"}},
    {"youtube": {"player_client": "android"}},
    {"youtube": {"player_client": "ios"}},
]


def _clean(dest_dir):
    for f in glob.glob(os.path.join(dest_dir, "link_input.*")):
        try:
            os.remove(f)
        except OSError:
            pass


def _is_bot_check(err):
    s = str(err)
    return "Sign in to confirm" in s or "not a bot" in s or "confirm you" in s


def download_url(url, dest_dir, max_minutes=None):
    """URL se video download karke file path return karo."""
    import yt_dlp

    max_minutes = max_minutes or LINK_MAX_MINUTES
    is_youtube = "youtube.com" in url or "youtu.be" in url

    # pehle sirf metadata — duration check (bot-check aaye to skip, download phir bhi try)
    if is_youtube:
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as y:
                info = y.extract_info(url, download=False)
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
        except ValueError:
            raise
        except Exception as e:
            if not _is_bot_check(e):
                raise
            print(f"[downlink] metadata bot-check aaya, duration skip: {e}", flush=True)

    attempts = [None] + (YOUTUBE_CLIENT_FALLBACKS if is_youtube else [])
    last_err = None
    for i, client_args in enumerate(attempts):
        _clean(dest_dir)
        outtmpl = os.path.join(dest_dir, "link_input.%(ext)s")
        dl_opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge-output-format": "mp4",
            "outtmpl": outtmpl,
        }
        if client_args:
            dl_opts["extractor_args"] = client_args
            print(f"[downlink] retry {i} with {client_args}", flush=True)
        try:
            with yt_dlp.YoutubeDL(dl_opts) as y:
                y.download([url])
            last_err = None
            break
        except Exception as e:
            last_err = e
            if is_youtube and _is_bot_check(e):
                print(f"[downlink] bot-check on attempt {i}: {e}", flush=True)
                continue
            raise

    if last_err is not None:
        raise RuntimeError(
            f"YouTube download sab clients pe fail (bot-check): {last_err}"
        )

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
