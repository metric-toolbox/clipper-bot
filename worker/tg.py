"""Telegram Bot API helpers (sirf API calls, koi framework nahi)."""
import os

import requests

from config import BOT_TOKEN, DOWNLOAD_LIMIT

API = f"https://api.telegram.org/bot{BOT_TOKEN}"


def send_message(chat_id, text, reply_to=None):
    data = {"chat_id": chat_id, "text": text}
    if reply_to:
        data["reply_to_message_id"] = reply_to
    r = requests.post(f"{API}/sendMessage", json=data, timeout=60)
    j = r.json()
    if not j.get("ok"):
        print(f"[tg] sendMessage failed: {j}")
    return j


def edit_message(chat_id, message_id, text, cancel_job_id=None):
    """Status card edit karo (live progress). cancel_job_id → ❌ Cancel button."""
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text[:4096]}
    if cancel_job_id is not None:
        payload["reply_markup"] = {
            "inline_keyboard": [[{"text": "❌ Cancel", "callback_data": f"c:{cancel_job_id}"}]]
        }
    r = requests.post(f"{API}/editMessageText", json=payload, timeout=60)
    j = r.json()
    if not j.get("ok"):
        # message delete/old ho sakta hai — progress ke liye critical nahi
        print(f"[tg] editMessageText failed: {j}")
    return j


def get_file_path(file_id):
    r = requests.get(f"{API}/getFile", params={"file_id": file_id}, timeout=60)
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"getFile failed: {j}")
    return j["result"]["file_path"]


def download(file_id, dest, max_bytes=DOWNLOAD_LIMIT):
    """Telegram se file download (Bot API limit: 20MB)."""
    file_path = get_file_path(file_id)
    url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{file_path}"
    total = 0
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(
                        "Video 20MB se bari hai — Telegram Bot API limit. "
                        "Chhoti/compressed video bhejo."
                    )
                f.write(chunk)
    return dest


def send_video(chat_id, path, caption=""):
    with open(path, "rb") as f:
        r = requests.post(
            f"{API}/sendVideo",
            data={
                "chat_id": chat_id,
                "caption": caption[:1024],
                "supports_streaming": "true",
            },
            files={"video": (os.path.basename(path), f, "video/mp4")},
            timeout=900,
        )
    j = r.json()
    if not j.get("ok"):
        raise RuntimeError(f"sendVideo failed: {j}")
    return j
