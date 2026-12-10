#!/usr/bin/env bash
# Telegram webhook set karo — Vercel deploy ke baad chalao.
#
# Usage:
#   BOT_TOKEN=123:ABC WEBHOOK_URL=https://your-app.vercel.app/api/webhook \
#   SECRET=your-random-secret ./scripts/set_webhook.sh
set -euo pipefail

: "${BOT_TOKEN:?BOT_TOKEN do}"
: "${WEBHOOK_URL:?WEBHOOK_URL do (https://.../api/webhook)}"
: "${SECRET:?SECRET do (TELEGRAM_WEBHOOK_SECRET wahi)}"

curl -s "https://api.telegram.org/bot${BOT_TOKEN}/setWebhook" \
  --data-urlencode "url=${WEBHOOK_URL}?token=${SECRET}" \
  --data-urlencode "secret_token=${SECRET}" \
  --data-urlencode 'allowed_updates=["message","callback_query"]'
echo
curl -s "https://api.telegram.org/bot${BOT_TOKEN}/getWebhookInfo"
echo
