"""Auto-shorts: speech segments -> clips -> layouts -> optional captions.

Layouts:
  normal : blurred background pad (default)
  split  : upar gameplay + neeche face-cam (vstack)
  pip    : gameplay full + corner mein face-cam
  side   : left gameplay + right face-cam (hstack)
"""
import os
import re
import subprocess
import tempfile

from ass_builder import build_ass
from ffmpeg_utils import ensure_sendable, run, video_info
from transcribe import transcribe, Word

FORMATS = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}

Y_RATIO = {
    "normal": 0.74,
    "pip": 0.60,
    "split": 0.36,   # captions gameplay (upar wale) layer par
    "side": 0.74,
}


# ---------------- speech detection ----------------

def detect_speech(video, duration, noise="-32dB", min_silence=0.7):
    """silencedetect se speech intervals nikalo -> [(start, end), ...]"""
    p = subprocess.run(
        ["ffmpeg", "-i", video, "-af",
         f"silencedetect=noise={noise}:d={min_silence}", "-f", "null", "-"],
        capture_output=True, text=True, timeout=1800,
    )
    err = p.stderr
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", err)]

    # speech = silences ke BEECH ke gaps
    n = min(len(starts), len(ends))
    silences = sorted((starts[i], ends[i]) for i in range(n))
    segs = []
    prev_end = 0.0
    for s, e in silences:
        if s - prev_end >= 1.0:
            segs.append((prev_end, s))
        prev_end = max(prev_end, e)
    if duration - prev_end >= 1.0:
        segs.append((prev_end, duration))

    # paas wale speech chunks ko merge karo (chhote gaps < 2.5s ke saath)
    merged = []
    for s, e in segs:
        if merged and s - merged[-1][1] < 2.5:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))

    # filter chhoti segments
    merged = [(s, e) for s, e in merged if e - s >= 5.0]
    return merged


# ---------------- clip selection ----------------

def _overlap(a, b):
    return not (a[1] <= b[0] or b[1] <= a[0])


def select_clips(speech, duration, length, count):
    """Best `count` clips of ~`length` seconds choose karo."""
    if duration <= length + 1:
        if duration >= 8:
            return [(0.0, duration)]
        return []

    candidates = []
    for s, e in speech:
        if e - s < 5:
            continue
        if e - s >= length:
            candidates.append((s, s + length))
        else:
            candidates.append((s, e))

    # prefer full-length clips, phir lambi clips
    candidates.sort(key=lambda c: ((c[1] - c[0]) >= length, c[1] - c[0]), reverse=True)
    chosen = []
    for c in candidates:
        if len(chosen) >= count:
            break
        if not any(_overlap(c, o) for o in chosen):
            chosen.append(c)

    # fallback: evenly spread clips (speech na mile to)
    if len(chosen) < count:
        need = count - len(chosen)
        for i in range(need):
            if duration > length:
                st = (duration - length) * ((i + 0.5) / need)
            else:
                st = 0.0
            en = min(duration, st + length)
            if en - st < 8:
                continue
            cand = (st, en)
            if not any(_overlap(cand, o) for o in chosen):
                chosen.append(cand)

    chosen.sort()
    return chosen[:count]


# ---------------- layout filter graphs ----------------

def _fill_bg_chain(W, H, label_in="0", label_out=""):
    """Blurred background pad — normal fill effect.
    label_out empty ho to chain unlabeled end hoti hai (aage append ho sakti hai)."""
    return (
        f"[{label_in}]split=2[bg][fg];"
        f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,"
        f"crop={W}:{H},boxblur=luma_radius=25:luma_power=1[bv];"
        f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease[fp];"
        f"[bv][fp]overlay=(W-w)/2:(H-h)/2,setsar=1"
        + (f"[{label_out}]" if label_out else "")
    )


def build_video_graph(layout, W, H, dur, has_secondary):
    """
    Returns (filter_graph_unlabeled, needs_secondary).
    Graph KE AAKHIR mein label NAHI lagta — make_shorts final
    `,ass=...,format=yuv420p[vout]` append karta hai.
    Inputs assumed: [0]=primary clip, [1]=secondary (agar ho).
    """
    if layout == "split" and has_secondary:
        top = int(H * 0.6)
        top += top % 2
        bot = H - top
        g = (
            f"[0:v]scale={W}:{top}:force_original_aspect_ratio=increase,"
            f"crop={W}:{top},setsar=1[t];"
            f"[1:v]trim=0:{dur:.3f},setpts=PTS-STARTPTS,"
            f"scale={W}:{bot}:force_original_aspect_ratio=increase,"
            f"crop={W}:{bot},setsar=1[b];"
            f"[t][b]vstack=inputs=2"
        )
        return g, True

    if layout == "pip" and has_secondary:
        pw = max(240, int(W * 0.36))
        pw += pw % 2
        g = (
            f"[1:v]trim=0:{dur:.3f},setpts=PTS-STARTPTS,"
            f"scale={pw}:-2,setsar=1,"
            f"pad=iw+16:ih+16:8:8:color=white[pc];"
            + _fill_bg_chain(W, H, "0", "bgv") +
            f";[bgv][pc]overlay=W-w-24:H-h-24"
        )
        return g, True

    if layout == "side" and has_secondary:
        lw = W // 2
        rw = W - lw
        g = (
            f"[0:v]scale={lw}:{H}:force_original_aspect_ratio=increase,"
            f"crop={lw}:{H},setsar=1[l];"
            f"[1:v]trim=0:{dur:.3f},setpts=PTS-STARTPTS,"
            f"scale={rw}:{H}:force_original_aspect_ratio=increase,"
            f"crop={rw}:{H},setsar=1[r];"
            f"[l][r]hstack=inputs=2"
        )
        return g, True

    # normal (ya fallback: secondary nahi hai)
    return _fill_bg_chain(W, H, "0"), False


# ---------------- main ----------------

def make_shorts(input_path, secondary_path, out_dir, options=None, progress_cb=None):
    """
    returns: ({clips: [{path, start, end, duration}], language}, )
    progress_cb: optional fn(pct, step) — live progress ke liye
    """
    options = options or {}
    length = int(options.get("length", 30))
    count = int(options.get("count", 3))
    fmt = options.get("format", "9:16")
    layout = options.get("layout", "normal")
    captions = options.get("captions", "karaoke")

    if fmt not in FORMATS:
        fmt = "9:16"
    W, H = FORMATS[fmt]

    info = video_info(input_path)
    duration = info["duration"]
    if duration < 8:
        raise ValueError(f"Video bohot chhoti hai ({duration:.0f}s) — 8s+ chahiye")

    # secondary nahi to normal layout
    sec_dur = 0.0
    if secondary_path:
        try:
            sec_dur = video_info(secondary_path)["duration"]
        except Exception:
            secondary_path = None
    if layout != "normal" and not secondary_path:
        print(f"[shorts] layout={layout} ke liye secondary nahi — normal use ho raha", flush=True)
        layout = "normal"

    if progress_cb:
        progress_cb(30, "Speech segments dhoond rahe hain ⏳")
    speech = detect_speech(input_path, duration)
    print(f"[shorts] speech segments: {len(speech)} | duration={duration:.1f}s", flush=True)

    clips = select_clips(speech, duration, length, count)
    if not clips:
        raise ValueError("Koi clip nahi ban saki (video bohot chhoti?)")
    print(f"[shorts] clips: {clips}", flush=True)
    if progress_cb:
        progress_cb(40, f"{len(clips)} clip(s) mili ✅")

    # captions ke liye poora video ek baar transcribe karo
    words_all, lang = [], "?"
    if captions != "off":
        if progress_cb:
            progress_cb(45, "Whisper transcribe kar raha hai ⏳ (pehli baar model download)")
        words_all, lang = transcribe(input_path)
        print(f"[shorts] transcribe: {len(words_all)} words (lang={lang})", flush=True)
        if progress_cb:
            progress_cb(55, f"Transcription done — {len(words_all)} words ✅")

    results = []
    for idx, (st, en) in enumerate(clips, 1):
        dur = en - st
        graph, needs_sec = build_video_graph(layout, W, H, dur, bool(secondary_path))

        # clip ke liye words slice karo
        clip_words = []
        if words_all:
            for w in words_all:
                if w.end <= st or w.start >= en:
                    continue
                ns = max(0.0, w.start - st)
                ne = min(dur, w.end - st)
                if ne > ns:
                    clip_words.append(Word(w.text, ns, ne))

        clip_dir = tempfile.mkdtemp(prefix=f"clip{idx}_", dir=out_dir)
        out_path = os.path.join(clip_dir, f"clip_{idx}.mp4")

        args = ["ffmpeg", "-y"]
        # primary seek (input level, accurate enough with re-encode)
        args += ["-ss", f"{st:.3f}", "-i", os.path.abspath(input_path)]
        # secondary input
        if needs_sec:
            if sec_dur < dur:
                args += ["-stream_loop", "-1"]
            args += ["-i", os.path.abspath(secondary_path)]

        # captions: ass filter graph mein add karo
        final_graph = graph
        if captions != "off" and clip_words:
            ass = build_ass(clip_words, W, H,
                            mode=("tiktok" if captions == "karaoke" else "classic"),
                            y_ratio=Y_RATIO.get(layout, 0.74))
            # classic karaoke ke liye plain bhi same builder (style se mode)
            ass_path = os.path.join(clip_dir, "subs.ass")
            with open(ass_path, "w", encoding="utf-8") as f:
                f.write(ass)
            final_graph = graph + ",ass=subs.ass"
        final_graph += ",format=yuv420p[vout]"

        args += [
            "-filter_complex", final_graph,
            "-map", "[vout]",
            "-map", "0:a:0?",
            "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            out_path,
        ]

        print(f"[shorts] encode clip {idx}: {st:.1f}-{en:.1f}s layout={layout}", flush=True)
        run(args, cwd=clip_dir)
        ensure_sendable(out_path)
        results.append({
            "path": out_path,
            "start": st,
            "end": en,
            "duration": dur,
            "layout": layout,
        })
        if progress_cb:
            progress_cb(55 + 30 * idx // len(clips), f"Clip {idx}/{len(clips)} render ho gaya ✅")

    if progress_cb:
        progress_cb(85, "Sab clips ready — upload ho rahe hain ⏳")
    return results, lang
