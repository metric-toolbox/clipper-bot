// Webhook logic ka local test — Telegram/Supabase ko mock karke.
// Chalane: node scripts/test_webhook.mjs
import assert from "node:assert";

process.env.BOT_TOKEN = "TEST:TOKEN";
process.env.SUPABASE_URL = "https://test.supabase.co";
process.env.SUPABASE_SERVICE_KEY = "TEST-KEY";
process.env.TELEGRAM_WEBHOOK_SECRET = "s3cret";

const calls = [];
let jobSeq = 1;

globalThis.fetch = async (url, opts = {}) => {
  const u = String(url);
  const body = opts.body ? JSON.parse(opts.body) : null;
  calls.push({ url: u, method: opts.method || "GET", body });

  // --- Telegram mock ---
  if (u.includes("api.telegram.org")) {
    if (u.includes("/sendMessage")) {
      return { ok: true, json: async () => ({ ok: true, result: {} }) };
    }
    if (u.includes("/editMessageText")) {
      return { ok: true, json: async () => ({ ok: true, result: {} }) };
    }
    if (u.includes("/answerCallbackQuery")) {
      return { ok: true, json: async () => ({ ok: true, result: true }) };
    }
    return { ok: true, json: async () => ({ ok: true, result: {} }) };
  }

  // --- Supabase mock ---
  if (u.includes("/rest/v1/jobs") && (opts.method || "GET") === "POST") {
    const job = { id: jobSeq++, ...body };
    return { ok: true, status: 201, json: async () => [job] };
  }
  if (u.includes("/rest/v1/jobs?id=eq.") && (opts.method || "GET") === "GET") {
    return { ok: true, status: 200, json: async () => [{ id: 1, user_id: 77, command: "shorts", status: "draft", primary_name: "v.mp4", options: { length: 30, count: 3, format: "9:16", layout: "normal", captions: "karaoke" } }] };
  }
  if (u.includes("/rest/v1/jobs?id=eq.") && opts.method === "PATCH") {
    return { ok: true, status: 200, json: async () => [{ id: 1, ...body }] };
  }
  if (u.includes("/rest/v1/user_state")) {
    return { ok: true, status: 200, json: async () => [] };
  }
  return { ok: true, status: 200, json: async () => [] };
};

const { default: handler } = await import("../api/webhook.js");

function fakeReq(body, headers = {}, query = {}) {
  return { method: "POST", body, headers, query };
}
function fakeRes() {
  const r = { statusCode: 0, body: null };
  r.status = (c) => { r.statusCode = c; return r; };
  r.send = (b) => { r.body = b; return r; };
  r.json = (b) => { r.body = b; return r; };
  return r;
}

// ---- test 1: secret check (galat secret -> 403) ----
{
  const res = await handler(fakeReq({}, { "x-telegram-bot-api-secret-token": "wrong" }), fakeRes());
  assert.equal(res.statusCode, 403);
  console.log("✅ secret check");
}

// ---- test 2: video + /shorts caption -> job insert + options keyboard ----
{
  calls.length = 0;
  const update = {
    message: {
      message_id: 10,
      chat: { id: 555 },
      from: { id: 77 },
      caption: "/shorts",
      video: { file_id: "FILE123", file_name: "gameplay.mp4" },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);

  const post = calls.find((c) => c.url.includes("/rest/v1/jobs") && c.method === "POST");
  assert.ok(post, "job insert hona chahiye");
  assert.equal(post.body.command, "shorts");
  assert.equal(post.body.primary_file_id, "FILE123");
  assert.equal(post.body.status, "draft");

  const send = calls.find((c) => c.url.includes("/sendMessage"));
  assert.ok(send, "options message bhejni chahiye");
  assert.ok(send.body.reply_markup.inline_keyboard.length >= 5, "keyboard rows chahiye");
  console.log("✅ /shorts draft job + keyboard");
}

// ---- test 3: reply se /karaoke ----
{
  calls.length = 0;
  const update = {
    message: {
      message_id: 11,
      chat: { id: 555 },
      from: { id: 77 },
      text: "/karaoke",
      reply_to_message: {
        message_id: 9,
        video: { file_id: "REPLYFILE", file_name: "podcast.mp4" },
      },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const post = calls.find((c) => c.url.includes("/rest/v1/jobs") && c.method === "POST");
  assert.ok(post);
  assert.equal(post.body.command, "karaoke");
  assert.equal(post.body.primary_file_id, "REPLYFILE");
  console.log("✅ reply-to-video /karaoke");
}

// ---- test 4: callback Generate -> confirmation card (abhi pending NAHI) ----
{
  calls.length = 0;
  const update = {
    callback_query: {
      id: "CB1",
      data: "g:1",
      from: { id: 77 },
      message: { message_id: 20, chat: { id: 555 } },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const patch = calls.find((c) => c.url.includes("/rest/v1/jobs?id=eq.1") && c.method === "PATCH");
  assert.ok(!patch, "confirm se pehle PATCH nahi hona chahiye");
  const edit = calls.find((c) => c.url.includes("/editMessageText"));
  assert.ok(edit, "confirmation card edit hona chahiye");
  const cbData = JSON.stringify(edit.body.reply_markup);
  assert.ok(cbData.includes("confirm:1"), "confirm button chahiye");
  assert.ok(cbData.includes("gback:1"), "back button chahiye");
  console.log("✅ Generate -> confirmation card");
}

// ---- test 4b: confirm -> pending + status card + cancel button ----
{
  calls.length = 0;
  const update = {
    callback_query: {
      id: "CB1b",
      data: "confirm:1",
      from: { id: 77 },
      message: { message_id: 20, chat: { id: 555 } },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const patch = calls.find((c) => c.url.includes("/rest/v1/jobs?id=eq.1") && c.method === "PATCH");
  assert.ok(patch, "PATCH hona chahiye");
  assert.equal(patch.body.status, "pending");
  assert.equal(patch.body.status_message_id, 20, "status message id save honi chahiye");
  assert.equal(patch.body.status_chat_id, 555, "status chat id save honi chahiye");
  const edit = calls.find((c) => c.url.includes("/editMessageText"));
  assert.ok(edit, "status card edit hona chahiye");
  const kb = JSON.stringify(edit.body.reply_markup);
  assert.ok(kb.includes("c:1"), "cancel button chahiye");
  console.log("✅ confirm -> pending + status card + cancel button");
}

// ---- test 4c: cancel -> status cancelled ----
{
  calls.length = 0;
  const update = {
    callback_query: {
      id: "CB1c",
      data: "c:1",
      from: { id: 77 },
      message: { message_id: 22, chat: { id: 555 } },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const patch = calls.find((c) => c.url.includes("/rest/v1/jobs?id=eq.1") && c.method === "PATCH");
  assert.ok(patch, "PATCH hona chahiye");
  assert.equal(patch.body.status, "cancelled");
  console.log("✅ cancel -> cancelled");
}

// ---- test 5: option cycle ----
{
  calls.length = 0;
  const update = {
    callback_query: {
      id: "CB2",
      data: "o:1:length",
      from: { id: 77 },
      message: { message_id: 21, chat: { id: 555 } },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const patch = calls.find((c) => c.url.includes("/rest/v1/jobs?id=eq.1") && c.method === "PATCH");
  assert.ok(patch);
  assert.equal(patch.body.options.length, 60, "30 -> 60 cycle hona chahiye");
  console.log("✅ option cycle 30 -> 60");
}

// ---- test 6: link + /shorts (file nahi, URL) ----
{
  calls.length = 0;
  const update = {
    message: {
      message_id: 13,
      chat: { id: 555, type: "private" },
      from: { id: 77 },
      text: "/shorts https://youtu.be/dQw4w9WgXcQ",
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const post = calls.find((c) => c.url.includes("/rest/v1/jobs") && c.method === "POST");
  assert.ok(post, "link job insert hona chahiye");
  assert.equal(post.body.source_url, "https://youtu.be/dQw4w9WgXcQ");
  assert.equal(post.body.primary_file_id, null, "file_id null hona chahiye");
  assert.equal(post.body.primary_name, "youtu.be");
  const send = calls.find((c) => c.url.includes("/sendMessage"));
  assert.ok(send.body.text.includes("youtu.be"), "options message mein link dikhna chahiye");
  console.log("✅ link + /shorts job");
}

// ---- test 7: reply se link wala message + /karaoke ----
{
  calls.length = 0;
  const update = {
    message: {
      message_id: 14,
      chat: { id: 555, type: "private" },
      from: { id: 77 },
      text: "/karaoke",
      reply_to_message: {
        message_id: 12,
        text: "Ye dekho https://example.com/video.mp4.",
      },
    },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const post = calls.find((c) => c.url.includes("/rest/v1/jobs") && c.method === "POST");
  assert.ok(post);
  assert.equal(post.body.source_url, "https://example.com/video.mp4", "trailing dot hatna chahiye");
  console.log("✅ reply-se-link /karaoke");
}

// ---- test 8: bina video/link ke command -> usage error ----
{
  calls.length = 0;
  const update = {
    message: { message_id: 15, chat: { id: 555, type: "private" }, from: { id: 77 }, text: "/shorts" },
  };
  const res = await handler(fakeReq(update, { "x-telegram-bot-api-secret-token": "s3cret" }), fakeRes());
  assert.equal(res.statusCode, 200);
  const post = calls.find((c) => c.url.includes("/rest/v1/jobs") && c.method === "POST");
  assert.ok(!post, "job insert nahi hona chahiye");
  const send = calls.find((c) => c.url.includes("/sendMessage"));
  assert.ok(send && send.body.text.includes("❌"), "usage error aana chahiye");
  console.log("✅ missing video/link usage error");
}

console.log("\n🎉 Webhook tests sab pass!");
