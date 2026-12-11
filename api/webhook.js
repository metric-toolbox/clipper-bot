// ============================================================
// Karaoke Shorts Bot — Telegram Webhook (Vercel Serverless)
//
// Ye sirf INSTANT kaam karta hai (2 second):
//   - command samajhna (/karaoke, /shorts, /facecam)
//   - options ke inline buttons
//   - Supabase mein job insert/update
//
// Asli video processing GitHub Actions worker karta hai.
// ============================================================

const SUPABASE_URL = (process.env.SUPABASE_URL || "").replace(/\/$/, "");
const SUPABASE_KEY = process.env.SUPABASE_SERVICE_KEY || "";
const BOT_TOKEN = process.env.BOT_TOKEN || "";
const WEBHOOK_SECRET = process.env.TELEGRAM_WEBHOOK_SECRET || "";

const TG_API = `https://api.telegram.org/bot${BOT_TOKEN}`;

const DEFAULT_OPTIONS = {
  karaoke: { style: "tiktok", lang: "auto" },
  shorts: { length: 30, count: 3, format: "9:16", layout: "normal", captions: "karaoke" },
};

// Har option key ki cycle order (button dabao -> agla value)
const CYCLES = {
  length: [15, 30, 60],
  count: [1, 2, 3],
  format: ["9:16", "1:1", "16:9"],
  layout: ["normal", "pip", "split", "side"],
  captions: ["karaoke", "plain", "off"],
  style: ["tiktok", "classic"],
  lang: ["auto", "english", "urdu"],
};

const LAYOUT_NAMES = {
  normal: "Normal",
  pip: "PIP (corner cam)",
  split: "Gameplay + Cam",
  side: "Side by Side",
};

// ---------------- helpers ----------------

async function tg(method, payload) {
  const res = await fetch(`${TG_API}/${method}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!data.ok) console.error("tg error:", method, JSON.stringify(data));
  return data;
}

async function sb(path, opts = {}) {
  const res = await fetch(`${SUPABASE_URL}/rest/v1/${path}`, {
    method: opts.method || "GET",
    headers: {
      apikey: SUPABASE_KEY,
      Authorization: `Bearer ${SUPABASE_KEY}`,
      "content-type": "application/json",
      ...(opts.headers || {}),
    },
    body: opts.body,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`supabase ${path} -> ${res.status}: ${text}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

function commandOf(msg) {
  const src = (msg.text || msg.caption || "").trim();
  const m = src.match(/^\/([a-zA-Z0-9_]+)/);
  return m ? m[1].toLowerCase() : null;
}

function videoOf(msg) {
  if (!msg) return null;
  if (msg.video) {
    return {
      fileId: msg.video.file_id,
      name: msg.video.file_name || "video.mp4",
      msgId: msg.message_id,
    };
  }
  const doc = msg.document;
  if (doc) {
    const mime = doc.mime_type || "";
    const name = doc.file_name || "";
    if (mime.startsWith("video/") || /\.(mp4|mov|mkv|webm|m4v)$/i.test(name)) {
      return { fileId: doc.file_id, name: name || "video.mp4", msgId: msg.message_id };
    }
  }
  return null;
}

// message/caption mein URL dhoondo (link jobs ke liye)
function urlOf(msg) {
  if (!msg) return null;
  const src = String(msg.text || msg.caption || "");
  const m = src.match(/https?:\/\/[^\s<>"']+/);
  if (!m) return null;
  return m[0].replace(/[.,;:!?)\]}]+$/, ""); // trailing punctuation hatao
}

// legacy Markdown ke liye dynamic text escape (warna parse error)
function mdEscape(s) {
  return String(s ?? "").replace(/([_*`\[])/g, "\\$1");
}

function jobLabel(job) {
  if (job.source_url) return `🔗 ${mdEscape(job.primary_name || job.source_url)}`;
  return `📹 ${mdEscape(job.primary_name || "video")}`;
}

function label(key, val) {
  switch (key) {
    case "length": return `📏 Length: ${val}s`;
    case "count": return `🔢 Clips: ${val}`;
    case "format": return `📐 Format: ${val}`;
    case "layout": return `🎞️ Layout: ${LAYOUT_NAMES[val] || val}`;
    case "captions": return `📝 Captions: ${val === "karaoke" ? "Karaoke" : val === "plain" ? "Plain" : "Off"}`;
    case "style": return `🎨 Style: ${val === "tiktok" ? "TikTok (active word)" : "Classic (line paint)"}`;
    case "lang": return `🌐 Language: ${String(val).charAt(0).toUpperCase() + String(val).slice(1)}`;
    default: return `${key}: ${val}`;
  }
}

function statusCardText(jobId, pct, step) {
  const filled = Math.max(0, Math.min(10, Math.round(pct / 10)));
  const bar = "█".repeat(filled) + "░".repeat(10 - filled);
  return `⏳ Job #${jobId} — process ho raha hai\n${bar} ${pct}%\n${step}`;
}

function jobText(job) {
  const o = job.options || {};
  if (job.command === "karaoke") {
    return [
      `🎙️ *Karaoke Captions — Job #${job.id}*`,
      jobLabel(job),
      "",
      label("style", o.style),
      label("lang", o.lang),
      "",
      "_Buttons se options change karo, phir ✅ Generate dabao._",
    ].join("\n");
  }
  return [
    `📱 *Shorts — Job #${job.id}*`,
    jobLabel(job),
    job.secondary_file_id ? "✅ Face-cam attached" : "❌ Face-cam nahi (split ke liye pehle `/facecam` bhejo)",
    "",
    label("length", o.length),
    label("count", o.count),
    label("format", o.format),
    ...(job.secondary_file_id ? [label("layout", o.layout)] : []),
    label("captions", o.captions),
    "",
    "_Buttons se options change karo, phir ✅ Generate dabao._",
  ].join("\n");
}

function optionsKeyboard(job) {
  const o = job.options || {};
  const rows = [];
  if (job.command === "karaoke") {
    rows.push([{ text: label("style", o.style), callback_data: `o:${job.id}:style` }]);
    rows.push([{ text: label("lang", o.lang), callback_data: `o:${job.id}:lang` }]);
  } else {
    rows.push([{ text: label("length", o.length), callback_data: `o:${job.id}:length` }]);
    rows.push([{ text: label("count", o.count), callback_data: `o:${job.id}:count` }]);
    rows.push([{ text: label("format", o.format), callback_data: `o:${job.id}:format` }]);
    if (job.secondary_file_id) {
      rows.push([{ text: label("layout", o.layout), callback_data: `o:${job.id}:layout` }]);
    }
    rows.push([{ text: label("captions", o.captions), callback_data: `o:${job.id}:captions` }]);
  }
  rows.push([
    { text: "✅ Generate", callback_data: `g:${job.id}` },
    { text: "❌ Cancel", callback_data: `c:${job.id}` },
  ]);
  return { inline_keyboard: rows };
}

const HELP_TEXT = [
  "🎬 *Karaoke Shorts Bot*",
  "",
  "🎙️ `/karaoke` — video pe karaoke captions (word-by-word highlight)",
  "📱 `/shorts` — lambi video se chhote clips (Reels/Shorts ke liye)",
  "",
  "*Kaise use karein (2 tareeqe):*",
  "1️⃣ *Video upload:* video bhejo + caption mein `/karaoke` ya `/shorts`",
  "   — ya video ko *reply* karke command likho",
  "2️⃣ *Link:* seedha link bhejo 👇",
  "   `/shorts https://youtu.be/xyz`",
  "   (YouTube/TikTok/Twitter/X/Facebook… — 20MB limit nahi! max 45 min)",
  "",
  "Phir buttons se options → ✅ Generate → ~5-10 min mein result ⏳",
  "",
  "*Face-cam layouts (split/PIP/side) ke liye:*",
  "1) Pehle face-cam video bhejo caption: `/facecam`",
  "2) Phir gameplay (ya link) bhejo: `/shorts` → Layout choose karo",
  "",
  "*Limits:* upload ≤ 20MB · output ≤ 50MB · queue delay ~5 min",
].join("\n");

// ---------------- update handlers ----------------

async function handleCallback(q) {
  const parts = String(q.data || "").split(":");
  const kind = parts[0];
  const jobId = Number(parts[1]);
  const answer = async (text, showAlert = false) =>
    tg("answerCallbackQuery", { callback_query_id: q.id, text, show_alert: showAlert });

  if (!jobId) return answer("Invalid", true);

  const rows = await sb(`jobs?id=eq.${jobId}&select=*`);
  const job = rows && rows[0];
  if (!job) return answer("Job mila nahi (expired?)", true);
  if (q.from && job.user_id !== q.from.id) return answer("Ye aapka job nahi hai 🙂", true);

  const msg = q.message;
  const editPayload = msg
    ? { chat_id: msg.chat.id, message_id: msg.message_id }
    : null;

  if (kind === "o") {
    const key = parts[2];
    const cycle = CYCLES[key];
    if (!cycle) return answer("Invalid option", true);
    const cur = (job.options || {})[key];
    let idx = cycle.indexOf(cur);
    if (idx < 0) idx = 0;
    const next = cycle[(idx + 1) % cycle.length];
    const newOptions = { ...(job.options || {}), [key]: next };
    const updated = await sb(`jobs?id=eq.${jobId}&select=*`, {
      method: "PATCH",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify({ options: newOptions, updated_at: new Date().toISOString() }),
    });
    const fresh = updated[0] || job;
    if (editPayload) {
      await tg("editMessageText", {
        ...editPayload,
        text: jobText(fresh),
        parse_mode: "Markdown",
        reply_markup: optionsKeyboard(fresh),
      });
    }
    return answer(label(key, next));
  }

  if (kind === "g") {
    // Step 1: confirmation card dikhao (abhi process NAHI start hota)
    if (job.status !== "draft") return answer(`Already ${job.status}`, true);
    const o = job.options || {};
    const src = mdEscape(job.primary_name || job.source_url || "video upload");
    const lines = [
      `📋 *Job #${jobId} — confirm karein*`,
      "",
      `📎 Source: ${src}`,
      job.command === "shorts"
        ? `📱 *Shorts* · ⏱️ ${o.length}s × ${o.count} clips\n📐 ${o.format} · 🎬 ${o.layout} · ✍️ ${o.captions}`
        : `🎙️ *Karaoke* · ✍️ ${o.style} · 🌐 ${o.lang}`,
      "",
      "Process shuru karein?",
    ];
    const kb = {
      inline_keyboard: [
        [{ text: "✅ Process shuru karo", callback_data: `confirm:${jobId}` }],
        [{ text: "✏️ Options badlo", callback_data: `gback:${jobId}` }],
      ],
    };
    if (editPayload) {
      await tg("editMessageText", {
        ...editPayload,
        text: lines.join("\n"),
        parse_mode: "Markdown",
        reply_markup: kb,
      });
    }
    return answer("Confirm karein ✓");
  }

  if (kind === "confirm") {
    // Step 2: user ne confirm kiya → pending + status card (worker % live update karega)
    if (!["draft", "cancelled", "error"].includes(job.status)) {
      return answer(`Already ${job.status}`, true);
    }
    const cancelKb = {
      inline_keyboard: [[{ text: "❌ Cancel", callback_data: `c:${jobId}` }]],
    };
    await sb(`jobs?id=eq.${jobId}`, {
      method: "PATCH",
      body: JSON.stringify({
        status: "pending",
        progress: 0,
        progress_step: "queued",
        status_message_id: msg ? msg.message_id : null,
        status_chat_id: msg ? msg.chat.id : null,
        error: null,
        updated_at: new Date().toISOString(),
      }),
    });
    if (editPayload) {
      await tg("editMessageText", {
        ...editPayload,
        text: statusCardText(jobId, 0, "Queue mein — worker har 5 min check karta hai"),
        reply_markup: cancelKb,
      });
    }
    return answer("✅ Process shuru!");
  }

  if (kind === "gback") {
    // confirmation se wapas options pe
    if (editPayload) {
      await tg("editMessageText", {
        ...editPayload,
        text: jobText(job),
        parse_mode: "Markdown",
        reply_markup: optionsKeyboard(job),
      });
    }
    return answer("Options ✓");
  }

  if (kind === "c") {
    if (job.status === "done") return answer("Already done ✅", true);
    if (job.status === "error") return answer("Job fail ho chuka hai", true);
    if (job.status === "cancelled") return answer("Pehle se cancelled", true);
    const wasProcessing = job.status === "processing";
    await sb(`jobs?id=eq.${jobId}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "cancelled", updated_at: new Date().toISOString() }),
    });
    if (editPayload) {
      await tg("editMessageText", {
        ...editPayload,
        text: wasProcessing
          ? `⏹️ Job #${jobId} — cancel bhej diya.\nWorker agla step shuru hone se pehle ruk jayega.`
          : `❌ Job #${jobId} cancelled.`,
      });
    }
    return answer(wasProcessing ? "Cancel bhej diya — ruk jayega" : "Cancelled");
  }

  return answer("Unknown action", true);
}

async function getState(userId) {
  const rows = await sb(`user_state?user_id=eq.${userId}&select=*`);
  const st = rows && rows[0];
  if (!st) return null;
  // 24 ghante purana state ignore
  if (Date.now() - Date.parse(st.created_at) > 24 * 3600 * 1000) {
    await sb(`user_state?user_id=eq.${userId}`, { method: "DELETE" });
    return null;
  }
  return st;
}

async function handleMessage(msg) {
  const chatId = msg.chat.id;
  const cmd = commandOf(msg);
  const own = videoOf(msg);
  const replied = msg.reply_to_message ? videoOf(msg.reply_to_message) : null;
  // URL: is message mein ya reply ke message mein
  const url = urlOf(msg) || (msg.reply_to_message ? urlOf(msg.reply_to_message) : null);

  // --- simple commands ---
  if (cmd === "start" || cmd === "help") {
    return tg("sendMessage", { chat_id: chatId, text: HELP_TEXT, parse_mode: "Markdown" });
  }

  if (cmd === "facecam") {
    const v = own || replied;
    if (!v) {
      return tg("sendMessage", {
        chat_id: chatId,
        text: "❌ `/facecam` ke saath video chahiye.\n\n1) Face-cam video bhejo — caption mein `/facecam`\n2) Phir gameplay video bhejo — caption mein `/shorts`",
        parse_mode: "Markdown",
        reply_to_message_id: msg.message_id,
      });
    }
    await sb("user_state", {
      method: "POST",
      headers: { Prefer: "resolution=merge-duplicates" },
      body: JSON.stringify({
        user_id: msg.from.id,
        kind: "facecam",
        file_id: v.fileId,
        created_at: new Date().toISOString(),
      }),
    });
    return tg("sendMessage", {
      chat_id: chatId,
      text: "✅ Face-cam save ho gaya!\nAb *gameplay* video bhejo caption mein `/shorts` — Layout button se *Gameplay+Cam* choose kar lena.",
      parse_mode: "Markdown",
      reply_to_message_id: msg.message_id,
    });
  }

  if (cmd === "clearfacecam") {
    await sb(`user_state?user_id=eq.${msg.from.id}`, { method: "DELETE" });
    return tg("sendMessage", { chat_id: chatId, text: "🗑️ Face-cam hata diya." });
  }

  // --- main commands: karaoke / shorts (file ya link dono chalte hain) ---
  if (cmd === "karaoke" || cmd === "shorts") {
    const target = own || replied;
    if (!target && !url) {
      return tg("sendMessage", {
        chat_id: chatId,
        text: `❌ Video ya link chahiye. Koi ek karo:\n\n1️⃣ Video bhejo + caption mein \`/${cmd}\`\n2️⃣ Ya seedha link bhejo: \`/${cmd} https://youtu.be/xyz\`\n3️⃣ Ya video ko reply karke \`/${cmd}\``,
        parse_mode: "Markdown",
        reply_to_message_id: msg.message_id,
      });
    }

    // shorts ke liye saved face-cam attach karo
    let secondary = null;
    if (cmd === "shorts") {
      const st = await getState(msg.from.id);
      if (st) {
        secondary = st.file_id;
        await sb(`user_state?user_id=eq.${msg.from.id}`, { method: "DELETE" });
      }
    }

    let host = null;
    if (url && !target) {
      try { host = new URL(url).hostname.replace(/^www\./, ""); } catch { host = "link"; }
    }

    const inserted = await sb("jobs", {
      method: "POST",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify({
        chat_id: chatId,
        user_id: msg.from.id,
        command: cmd,
        primary_file_id: target ? target.fileId : null,
        source_url: target ? null : url,
        primary_name: target ? target.name : host,
        secondary_file_id: secondary,
        options: DEFAULT_OPTIONS[cmd],
        status: "draft",
      }),
    });
    const job = inserted[0];

    return tg("sendMessage", {
      chat_id: chatId,
      text: jobText(job),
      parse_mode: "Markdown",
      reply_to_message_id: target ? target.msgId : msg.message_id,
      reply_markup: optionsKeyboard(job),
    });
  }

  // video/link bina command ke -> hint (sirf private chat mein)
  if ((own || (url && !cmd)) && !cmd && msg.chat.type === "private") {
    const what = own ? "Video" : "Link";
    return tg("sendMessage", {
      chat_id: chatId,
      text: `👋 ${what} mil gaya! Command bhejo:\n\n🎙️ \`/karaoke\` — karaoke captions\n📱 \`/shorts\` — chhote vertical clips`,
      parse_mode: "Markdown",
      reply_to_message_id: msg.message_id,
    });
  }
}

async function handleUpdate(update) {
  if (update.callback_query) return handleCallback(update.callback_query);
  const msg = update.message;
  if (!msg) return;
  await handleMessage(msg);
}

// ---------------- Vercel handler ----------------

export default async function handler(req, res) {
  if (req.method === "GET") {
    return res.status(200).json({ ok: true, service: "karaoke-shorts-bot webhook" });
  }
  if (req.method !== "POST") return res.status(405).send("method not allowed");

  // webhook secret check (Telegram header ya ?token= query)
  const given =
    req.headers["x-telegram-bot-api-secret-token"] ||
    (req.query && req.query.token) ||
    "";
  if (WEBHOOK_SECRET && given !== WEBHOOK_SECRET) {
    return res.status(403).send("forbidden");
  }
  if (!SUPABASE_URL || !SUPABASE_KEY || !BOT_TOKEN) {
    console.error("missing env: SUPABASE_URL / SUPABASE_SERVICE_KEY / BOT_TOKEN");
    return res.status(500).send("server misconfigured");
  }

  let update = req.body;
  if (typeof update === "string") {
    try { update = JSON.parse(update); } catch { return res.status(400).send("bad json"); }
  }

  try {
    await handleUpdate(update || {});
  } catch (err) {
    console.error("update handler error:", err);
  }
  // Telegram ko hamesha 200 bhejo (warna wo retry karta rahega)
  return res.status(200).send("ok");
}
