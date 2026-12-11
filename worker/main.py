"""
Karaoke Shorts Bot — Worker (GitHub Actions / local)

Har run mein:
  1. Supabase se ek pending job claim karo
  2. Video download karo (Telegram Bot API, <=20MB)
  3. Process karo (karaoke captions ya shorts)
  4. Result wapas Telegram pe bhejo
"""
import os
import shutil
import tempfile
import traceback

import config
import sb
import tg
from downlink import download_url
from karaoke import make_karaoke
from shorts import make_shorts


def process(job):
    chat_id = job["chat_id"]
    job_id = job["id"]
    cmd = job["command"]
    opts = job.get("options") or {}
    source_url = job.get("source_url")

    workdir = tempfile.mkdtemp(prefix=f"job{job_id}_", dir=None)
    try:
        src_desc = "link" if source_url else "video"
        tg.send_message(chat_id, f"⏳ Job #{job_id}: {src_desc} process ho raha hai ({cmd})...")

        in_path = os.path.join(workdir, "input.mp4")
        if source_url:
            # link job — yt-dlp se direct download (20MB limit nahi)
            got = download_url(source_url, workdir)
            os.replace(got, in_path)
        else:
            tg.download(job["primary_file_id"], in_path)

        sec_path = None
        if job.get("secondary_file_id"):
            candidate = os.path.join(workdir, "secondary.mp4")
            try:
                tg.download(job["secondary_file_id"], candidate)
                sec_path = candidate
            except Exception as e:
                print(f"[job {job_id}] secondary download fail (normal layout se chalega): {e}", flush=True)

        if cmd == "karaoke":
            out_path = os.path.join(workdir, "karaoke.mp4")
            res = make_karaoke(in_path, out_path, opts)
            if res.get("status") == "no_speech":
                tg.send_message(chat_id, f"❌ Job #{job_id}: video mein speech nahi mili (sirf music/silence?).")
                sb.update_job(job_id, {"status": "error", "error": "no_speech"})
                return
            tg.send_video(
                chat_id, out_path,
                caption=f"🎬 Karaoke captions ready ✅ ({res['language']}, {res['words']} words)",
            )
            sb.update_job(job_id, {"status": "done", "result": f"words={res['words']}"})

        elif cmd == "shorts":
            results, lang = make_shorts(in_path, sec_path, workdir, opts)
            n = len(results)
            fmt = opts.get("format", "9:16")
            for i, r in enumerate(results, 1):
                cap = f"📱 Clip {i}/{n} · {int(r['duration'])}s · {fmt}"
                if r["layout"] != "normal":
                    cap += f" · {r['layout']}"
                if opts.get("captions", "karaoke") != "off" and lang and lang != "?":
                    cap += f" · cc:{lang}"
                tg.send_video(chat_id, r["path"], caption=cap)
            sb.update_job(job_id, {"status": "done", "result": f"clips={n}"})
            tg.send_message(chat_id, f"✅ Job #{job_id} complete — {n} clip(s) bhej diye 🎬")
        else:
            raise ValueError(f"unknown command: {cmd}")

    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main():
    config.validate()
    print(f"[worker] start | whisper={config.WHISPER_MODEL} | max_jobs={config.MAX_JOBS_PER_RUN}", flush=True)

    processed = 0
    while processed < config.MAX_JOBS_PER_RUN:
        try:
            job = sb.claim_job()
        except Exception as e:
            print(f"[worker] claim failed: {e}", flush=True)
            break
        if not job:
            break

        print(f"[job {job['id']}] claimed: {job['command']} status={job['status']}", flush=True)
        try:
            process(job)
            print(f"[job {job['id']}] done", flush=True)
        except Exception as e:
            tb = traceback.format_exc()
            print(f"[job {job['id']}] FAILED:\n{tb}", flush=True)
            try:
                sb.update_job(job["id"], {"status": "error", "error": str(e)[:1000]})
                tg.send_message(
                    job["chat_id"],
                    f"❌ Job #{job['id']} fail: {str(e)[:400]}",
                )
            except Exception as e2:
                print(f"[job {job['id']}] error notify failed: {e2}", flush=True)
        processed += 1

    print(f"[worker] finished, processed={processed}", flush=True)


if __name__ == "__main__":
    main()
