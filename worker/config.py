import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")

WORK_DIR = os.getenv("WORK_DIR", "temp")
MAX_JOBS_PER_RUN = int(os.getenv("MAX_JOBS_PER_RUN", "5"))

# Link jobs (yt-dlp): max video duration
LINK_MAX_MINUTES = int(os.getenv("LINK_MAX_MINUTES", "45"))

# Telegram Bot API limits
DOWNLOAD_LIMIT = 20 * 1024 * 1024   # getFile se download max 20MB
SEND_LIMIT = 49 * 1024 * 1024        # sendVideo max 50MB (thoda margin)


def validate():
    missing = [
        k for k, v in {
            "BOT_TOKEN": BOT_TOKEN,
            "SUPABASE_URL": SUPABASE_URL,
            "SUPABASE_SERVICE_KEY": SUPABASE_KEY,
        }.items() if not v
    ]
    if missing:
        raise SystemExit(f"❌ Missing env vars: {', '.join(missing)} (GitHub Secrets check karo)")
