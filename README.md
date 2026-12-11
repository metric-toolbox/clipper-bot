# 🎬 Karaoke Shorts Bot

Telegram bot jo **video pe karaoke captions** lagata hai aur **lambi video se chhote vertical clips (Reels/Shorts)** banata hai — **bilkul free** (koi Render/Railway/VPS nahi!).

```
🎙️ /karaoke → word-by-word highlighted karaoke captions
📱 /shorts  → auto clips: 15/30/60s, 9:16, captions ke saath
🔗 Link     → YouTube/TikTok/X/Facebook URL direct bhejo (20MB limit nahi!)
🎮 Layouts  → Normal | Gameplay+Cam (split) | PIP | Side-by-Side
```

---

## ⚙️ Architecture (Zero Hosting Cost)

```
User ──video+command──▶ Telegram
                          │
                          ▼
              ① Vercel (webhook, 2 sec ka kaam)
                 - command/buttons samajhna
                 - Supabase mein job daalna
                          │
                          ▼
              ② Supabase (job queue + DB)
                          │
                          ▼
              ③ GitHub Actions (har 5 min cron)  ← ASLI WORKER
                 - video download (≤20MB)
                 - FFmpeg + faster-whisper processing
                 - result wapas Telegram pe bhejna
```

| Service | Kaam | Free Limit |
|---|---|---|
| Vercel | Webhook (instant replies + buttons) | Bahut zyada |
| Supabase | Job queue + database | 500MB DB |
| GitHub Actions | Video processing (worker) | **Public repo = UNLIMITED** ⭐ |
| Telegram API | Bot + file transfer | Free |

> ⚠️ **Public repo banane ki Salah:** private repo mein GitHub sirf 2000 min/month deta hai; **public repo pe unlimited free minutes** hain.

---

## 🚀 Setup (Step-by-Step)

### Step 0 — Prerequisites
- GitHub account
- Telegram account + [@BotFather](https://t.me/BotFather)
- [Supabase](https://supabase.com) account (free)
- [Vercel](https://vercel.com) account (free)

### Step 1 — GitHub pe repo dalo
```bash
# is project folder se:
git init
git add .
git commit -m "karaoke shorts bot"
git remote add origin https://github.com/YOUR-NAME/karaoke-shorts-bot.git
git push -u origin main
```
Repo **Public** rakhna (unlimited Actions minutes ke liye).

### Step 2 — Bot banao (BotFather)
1. Telegram mein [@BotFather](https://t.me/BotFather) kholo
2. `/newbot` → naam do (e.g. `My Clips Bot`) → username do (e.g. `myclipsxyz_bot`)
3. **Token** mil jayega (aisa: `123456789:AA...`) — ye `BOT_TOKEN` hai

### Step 3 — Supabase project + table
1. [supabase.com](https://supabase.com) → **New Project**
2. Dashboard → **SQL Editor** → poora [`supabase/schema.sql`](supabase/schema.sql) paste → **Run**
3. **Project Settings → API** se copy karo:
   - `Project URL` → `SUPABASE_URL`
   - `service_role` key → `SUPABASE_SERVICE_KEY`

> ⏳ *Purani schema pehle se run ho chuki hai?* `schema.sql` mein upgrade lines hain — dobara run karna safe hai (idempotent), `source_url` column add ho jayega.

### Step 4 — Vercel pe deploy (webhook)
```bash
# Vercel CLI se (ya GitHub integration se dashboard se import karo)
npm i -g vercel
cd telegram-video-bot
vercel deploy
```
Phir **Project Settings → Environment Variables** mein daalo:

| Name | Value |
|---|---|
| `BOT_TOKEN` | Step 2 ka token |
| `SUPABASE_URL` | Step 3 ka URL |
| `SUPABASE_SERVICE_KEY` | Step 3 ka service key |
| `TELEGRAM_WEBHOOK_SECRET` | Koi bhi random 32+ char string (e.g. `openssl rand -hex 24`) |

Deploy ke baad URL milega: `https://karaoke-shorts-bot-xxx.vercel.app`

### Step 5 — Telegram ko webhook batao
```bash
BOT_TOKEN="123456789:AA..." \
WEBHOOK_URL="https://karaoke-shorts-bot-xxx.vercel.app/api/webhook" \
SECRET="wahi-random-string-jo-step-4-mein-daala" \
./scripts/set_webhook.sh
```
Success mein `"ok":true` dikhega. ✅

### Step 6 — GitHub Secrets + Actions
Repo → **Settings → Secrets and variables → Actions**:

**Secrets** (saare 4):
- `BOT_TOKEN`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_KEY`
- `TELEGRAM_WEBHOOK_SECRET`

**Variables** (optional):
- `WHISPER_MODEL` = `base` (default) — chhota model `tiny`/`small` = tez, `base`/`small` = zyada accurate

Phir **Actions** tab → workflows enable karo (pehli baar "I understand my workflows" click). Har 5 min worker khud chalega!

> Testing ke liye: Actions → *Video Worker* → **Run workflow** button se manually bhi chala sakte ho.

### Step 7 — Test karo! 🎉
Apne bot ko Telegram pe kholo:
```
/video bhejo (caption mein): /karaoke
→ buttons choose karo → ✅ Generate
→ ~5-10 min mein karaoke captions wala video aa jayega
```

---

## 📱 Commands & Usage

| Command | Kya karta hai |
|---|---|
| `/start`, `/help` | Welcome + usage guide |
| `/karaoke` | Video pe karaoke captions (file ya link — dono chalte hain) |
| `/shorts` | Auto vertical clips (options buttons milte hain) |
| `/facecam` | Face-cam video save karo (split/PIP/side layout ke liye) |
| `/clearfacecam` | Saved face-cam hatao |

### Link support (yt-dlp) 🔗
```
/shorts https://youtu.be/xyz
karaoke https://www.tiktok.com/@user/video/123
```
- YouTube, TikTok, Twitter/X, Facebook + 1000s sites (yt-dlp)
- **Input ki 20MB limit nahi lagti** — direct download hota hai
- Max duration: **45 min** (`LINK_MAX_MINUTES` se change ho sakta hai)
- Download 1080p tak, processing same pipeline se

### Shorts options (buttons se)
- **Length:** 15s / 30s / 60s
- **Clips:** 1 / 2 / 3
- **Format:** 9:16 (Reels) / 1:1 (Square) / 16:9 (Wide)
- **Layout:** Normal · PIP · Gameplay+Cam (split) · Side-by-Side
  - *Layout row sirf tab dikhta hai jab `/facecam` se video save ho*
- **Captions:** Karaoke / Plain / Off

### Face-cam layouts ka flow
```
1) Face-cam video bhejo     → caption: /facecam
2) Gameplay video bhejo     → caption: /shorts
3) Layout button            → "Gameplay+Cam" select
4) ✅ Generate
```

---

## 🧪 Local Testing (optional)

```bash
# sirf webhook logic (koi token nahi chahiye — sab mock):
node scripts/test_webhook.mjs

# worker chalana (env vars chahiye):
cd worker
pip install -r requirements.txt   # + system mein ffmpeg hona chahiye
export BOT_TOKEN=... SUPABASE_URL=... SUPABASE_SERVICE_KEY=...
python main.py                    # ek run = queue ke jobs process
```

---

## ⚠️ Limits (honest baat)

| Limit | Value | Workaround |
|---|---|---|
| Video upload | **20MB** (Bot API) | Ya **link use karo** — uski limit nahi! |
| Link video | **45 min** max length | `LINK_MAX_MINUTES` env se badlo |
| Result video send | **50MB** | Bot khud compress karta hai |
| Queue delay | **~5 min** (cron) | Manual "Run workflow" se turant |
| Processing time | ~1-3 min / job | — |
| Whisper language | Auto-detect (en/ur/…) | Roman Urdu ka accuracy kam ho sakta hai |
| Face-cam sync | Same start maana jata hai | Trim/pad khud karo |

---

## 📂 Project Structure

```
karaoke-shorts-bot/
├── api/webhook.js          # Vercel: Telegram webhook + buttons
├── supabase/schema.sql     # jobs + user_state tables + claim function
├── .github/workflows/worker.yml  # har 5 min video processing
├── worker/
│   ├── main.py             # worker: claim → process → send
│   ├── downlink.py         # link se video download (yt-dlp)
│   ├── karaoke.py          # whisper → ASS → FFmpeg burn-in
│   ├── shorts.py           # speech detect → clips → layouts
│   ├── transcribe.py       # faster-whisper (word timestamps)
│   ├── ass_builder.py      # karaoke subtitle styles
│   ├── tg.py / sb.py       # Telegram + Supabase API
│   └── ffmpeg_utils.py     # ffprobe/ffmpeg helpers + size limit
├── scripts/
│   ├── set_webhook.sh      # Telegram webhook setup
│   └── test_webhook.mjs    # local webhook tests (mock)
└── README.md
```

---

## 🛠️ Troubleshooting

| Problem | Solution |
|---|---|
| Bot reply hi nahi de raha | `getWebhookInfo` check karo (set_webhook.sh last mein chalata hai); Vercel logs dekho |
| `Missing env vars` (Actions mein) | GitHub Secrets check karo — naam EXACT hona chahiye |
| Actions cron chal hi nahi raha | Actions tab → workflow Enable karo; public repo par better |
| Video nahi aa rahi | Actions logs → job ka error; Supabase `jobs.status='error'` column |
| `getFile failed` | Video 20MB+ hai — chhoti bhejo |
| Captions galat language | `/karaoke` → Language button se `urdu`/`english` lock karo |
| Font alag dikhta hai | Runner pe DejaVu Sans hota hai; style change `ass_builder.py` mein |

---

## 🗺️ Roadmap (aage kya ho sakta hai)

- [ ] Saved presets (`/settings`) — Supabase mein user ki default style
- [ ] AI face-detection — ek video se bhi streamer alag layer
- [ ] Auto highlight scoring — bot khud best moments chune
- [ ] Urdu/Roman Urdu caption templates + styles
- [ ] Background music + watermark support
- [ ] >20MB videos ke liye local Bot API server

---

**Cost: ₹0/month** · **Hosting: ₹0** · Bas Telegram + Supabase + Vercel + GitHub free tiers! 🚀
