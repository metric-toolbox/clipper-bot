"""
Karaoke Shorts Bot — Worker (GitHub Actions / local)

Har run mein:
  1. Supabase se ek pending job claim karo
  2. Video download karo (Telegram Bot API, <=20MB)
  3. Process karo (karaoke captions ya shortcuts) — LIVE progress % ke saath
  4. Result wapas Telegram pe bhejo
  5. User cancel kare to ruk jaye (har step pe status check)
"""
import os
import shutil
import tempfile
import traceback
from datetime import datetime, timezone

import config
import sb
import tg
from downlink import download_url
from karaoke import make_karaoke
from shorts import make_shorts


class JobCancelled(Exception):
    """User ne process cancel kiya — worker ko rukna hai."""


def report(job, pct, step, final=False):
    """Live progress: DB update (sirf agar abhi processing) + status card edit.

    Agar status processing nahi raha (user ne cancel kiya) → JobCancelled raise.
    """
    pct = max(0, min(100, int(pct)))
    row = sb.update_job_if_processing(
        job["id"],
        {
            "progress": pct,
            "progress_step": step,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    if row is None:
        raise JobCancelled(job["id"])

    cid, mid = job.get("status_chat_id"), job.get("status_message_id")
    if cid and mid:
        filled = max(0, min(10, round(pct / 10)))
        bar = "█" * filled + "░" * (10 - filled)
        if final:
            text = f"✅ Job #{job['id']} — done!\n{bar} 100%\n{step}"
        else:
            text = f"⏳ Job #{job['id']} — process ho raha hai\n{bar} {pct}%\n{step}"
        tg.edit_message(cid, mid, text, cancel_job_id=None if final else job["id"])


def finalize(job, result, text):
    """Done update + final status card edit (cancel race avoid ke liye conditional)."""
    row = sb.update_job_if_processing(
        job["id"],
        {"status": "done", "progress": 100, "progress_step": "done",
         "result": result, "updated_at": datetime.now(timezone.utc).isoformat()},
    )
    if row is None:
        raise JobCancelled(job["id"])
    cid, mid = job.get("status_chat_id"), job.get("status_message_id")
    if cid and mid:
        tg.edit_message(cid, mid, f"✅ Job #{job['id']} — done!\n██████████ 100%\n{text}")
    else:
        tg.send_message(job["chat_id"], f"✅ Job #{job['id']} complete — {text}")


def process(job):
    chat_id = job["chat_id"]
    job_id = job["id"]
    cmd = job["command"]
    opts = job.get("options") or {}
    source_url = job.get("source_url")

    # status card nahi (purana/test job) → chat mein ek start message
    if not job.get("status_message_id"):
        tg.send_message(chat_id, f"⏳ Job #{job_id}: process start ({cmd})...")

    workdir = tempfile.mkdtemp(prefix=f"job{job_id}_", dir=None)
    try:
        report(job, 5, "Worker ne job claim ki ✅")

        in_path = os.path.join(workdir, "input.mp4")
        if source_url:
            # link job — yt-dlp se direct download (20MB limit nahi)
            got = download_url(source_url, workdir)
            os.replace(got, in_path)
        else:
            tg.download(job["primary_file_id"], in_path)
        report(job, 20, "Video download ho gaya ✅")

        sec_path = None
        if job.get("secondary_file_id"):
            candidate = os.path.join(workdir, "secondary.mp4")
            try:
                tg.download(job["secondary_file_id"], candidate)
                sec_path = candidate
                report(job, 25, "Face-cam video bhi ready ✅")
            except Exception as e:
                print(f"[job {job_id}] secondary download fail (normal layout se chalega): {e}", flush=True)
                report(job, 25, "Source taiyar ✅")
        else:
            report(job, 25, "Source taiyar ✅")

        if cmd == "karaoke":
            out_path = os.path.join(workdir, "karaoke.mp4")
            res = make_karaoke(
                in_path, out_path, opts,
                progress_cb=lambda p, s: report(job, p, s),
            )
            if res.get("status") == "no_speech":
                upd = sb.update_job_if_processing(
                    job_id, {"status": "error", "error": "no_speech"}
                )
                if upd:
                    tg.send_message(chat_id, f"❌ Job #{job_id}: video mein speech nahi mili (sirf music/silence?).")
                    cid, mid = job.get("status_chat_id"), job.get("status_message_id")
                    if cid and mid:
                        tg.edit_message(cid, mid, f"❌ Job #{job_id} — speech nahi mili ❌")
                return
            report(job, 92, "Telegram pe bhej rahe hain…")
            tg.send_video(
                chat_id, out_path,
                caption=f"🎬 Karaoke captions ready ✅ ({res['language']}, {res['words']} words)",
            )
            finalize(job, f"words={res['words']}", f"Karaoke clip aa gaya 🎬 ({res['words']} words)")

        elif cmd == "shorts":
            results, lang = make_shorts(
                in_path, sec_path, workdir, opts,
                progress_cb=lambda p, s: report(job, p, s),
            )
            n = len(results)
            fmt = opts.get("format", "9:16")
            for i, r in enumerate(results, 1):
                report(job, 85 + (10 * i) // n, f"Clip {i}/{n} Telegram pe bhej rahe hain…")
                cap = f"📱 Clip {i}/{n} · {int(r['duration'])}s · {fmt}"
                if r["layout"] != "normal":
                    cap += f" · {r['layout']}"
                if opts.get("captions", "karaoke") != "off" and lang and lang != "?":
                    cap += f" · cc:{lang}"
                tg.send_video(chat_id, r["path"], caption=cap)
            finalize(job, f"clips={n}", f"{n} clip(s) bhej diye 🎬")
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
        except JobCancelled as e:
            # user ne cancel kiya — status pehle se 'cancelled', message webhook ne edit kar diya
            print(f"[job {e}] cancelled by user — ruk gaya", flush=True)
        except Exception as e:
            tb = traceback.format_exc()
            print(f"[job {job['id']}] FAILED:\n{tb}", flush=True)
            try:
                upd = sb.update_job_if_processing(
                    job["id"], {"status": "error", "error": str(e)[:1000]}
                )
                if upd:
                    tg.send_message(
                        job["chat_id"],
                        f"❌ Job #{job['id']} fail: {str(e)[:400]}",
                    )
                    cid, mid = job.get("status_chat_id"), job.get("status_message_id")
                    if cid and mid:
                        tg.edit_message(cid, mid, f"❌ Job #{job['id']} — fail: {str(e)[:200]}")
            except Exception as e2:
                print(f"[job {job['id']}] error notify failed: {e2}", flush=True)
        processed += 1

    print(f"[worker] finished, processed={processed}", flush=True)


if __name__ == "__main__":
    main()
