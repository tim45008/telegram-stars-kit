// Telegram Stars shop bot on Cloudflare Workers — no server, free plan.
// One-time purchases and 30-day subscriptions for Stars (XTR), access delivery, personal invite links to a
// private channel, refunds, /paysupport, and an hourly cron that removes members whose access has ended.
// Settings: secret BOT_TOKEN, variable ADMIN_ID (your Telegram id), variable PRODUCTS (JSON, see README),
// D1 binding DB, cron trigger "0 * * * *". Open https://<worker>/setup once to connect the bot.
// MIT License, https://github.com/tim45008/telegram-stars-kit

const TXT = {
  ru: {
    hello: "Здравствуйте! Выберите, что хотите купить. Оплата — Telegram Stars прямо в Telegram.",
    empty: "Товаров пока нет.",
    sub_btn: "Оформить подписку",
    sub_msg: "Подписка «{title}»: {price} ⭐ каждые 30 дней. Отменить можно в любой момент в настройках Telegram.",
    paid: "Оплата получена, спасибо! Доступ к «{title}» открыт{until}.",
    until: " до {date}",
    link: "Ваша личная ссылка в канал (одноразовая, действует 24 часа):\n{link}",
    refunded: "Возврат по «{title}» оформлен, доступ закрыт.",
    status_none: "Активных покупок нет.",
    status: "Ваши доступы:\n{list}",
    forever: "бессрочно",
    ended: "Доступ к «{title}» закончился. Продлить можно здесь: /start",
    support: "Напишите, что случилось, и укажите дату оплаты — ответим в течение 24 часов. Вернуть Stars можно по правилам из /terms.",
    terms: "Условия: цифровой доступ, оплата в Telegram Stars. Если доступ не открылся или товар не соответствует описанию, напишите /paysupport — вернём Stars.",
    wrong_user: "Этот счёт оформлен для другого пользователя. Откройте /start и выберите товар заново.",
    bad_invoice: "Счёт устарел. Откройте /start и выберите товар заново.",
  },
  en: {
    hello: "Hi! Choose what you'd like to buy. You pay with Telegram Stars right in Telegram.",
    empty: "No products yet.",
    sub_btn: "Subscribe",
    sub_msg: "Subscription “{title}”: {price} ⭐ every 30 days. Cancel any time in Telegram settings.",
    paid: "Payment received, thank you! Access to “{title}” is open{until}.",
    until: " until {date}",
    link: "Your personal channel link (single use, valid for 24 hours):\n{link}",
    refunded: "Refund for “{title}” is done; access is closed.",
    status_none: "No active purchases.",
    status: "Your access:\n{list}",
    forever: "no end date",
    ended: "Your access to “{title}” has ended. Renew here: /start",
    support: "Tell us what happened and the payment date — we reply within 24 hours. Refunds follow /terms.",
    terms: "Terms: digital access paid with Telegram Stars. If access didn't open or the product isn't as described, send /paysupport and we'll refund your Stars.",
    wrong_user: "This invoice was created for another user. Open /start and choose again.",
    bad_invoice: "This invoice is outdated. Open /start and choose again.",
  },
};
const RU = new Set(["ru", "uk", "be", "kk", "ky", "uz", "tg", "hy", "az", "ka"]);
const SUB_PERIOD = 2592000; // Telegram accepts only 30 days for Stars subscriptions
const SUB_GRACE = 43200;    // renewals arrive around the expiry time: wait 12 h before removing a subscriber

const SCHEMA = [
  "CREATE TABLE IF NOT EXISTS updates(update_id INTEGER PRIMARY KEY, ts INTEGER)",
  "CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, lang TEXT)",
  "CREATE TABLE IF NOT EXISTS payments(charge_id TEXT PRIMARY KEY, user_id INTEGER, product TEXT, amount INTEGER, " +
    "ts INTEGER, until INTEGER, refunded INTEGER DEFAULT 0)",
  "CREATE TABLE IF NOT EXISTS access(user_id INTEGER, product TEXT, until INTEGER, channel_id TEXT, " +
    "removed INTEGER DEFAULT 0, PRIMARY KEY(user_id, product))",
];
let ready = false;
async function ensureSchema(env) {
  if (!ready) { await env.DB.batch(SCHEMA.map((s) => env.DB.prepare(s))); ready = true; }
}

const now = () => Math.floor(Date.now() / 1000);
const fmt = (s, v) => s.replace(/\{(\w+)\}/g, (_, k) => (v[k] ?? ""));
const day = (ts) => new Date(ts * 1000).toISOString().slice(0, 10);

async function sha256hex(s) {
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
const hookSecret = async (env) => (await sha256hex("hook:" + env.BOT_TOKEN)).slice(0, 48);

export function products(env) {
  // [{"id":"pro","title":"PRO","description":"...","price":100,"kind":"sub"|"once","days":30,"channel_id":"-100..."}]
  const list = JSON.parse(env.PRODUCTS || "[]");
  for (const p of list) {
    if (!/^[a-z0-9_]{1,24}$/.test(p.id) || !(p.price >= 1) || !["once", "sub"].includes(p.kind)) throw new Error("bad product " + JSON.stringify(p));
  }
  return list;
}

async function tg(env, method, params) {
  const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(params),
  });
  const res = await r.json();
  if (!res.ok) throw new Error(`${method}: ${res.description}`);
  return res.result;
}
const send = (env, chat, text, kb) =>
  tg(env, "sendMessage", { chat_id: chat, text, ...(kb ? { reply_markup: { inline_keyboard: kb } } : {}) });
const admin = async (env, text) => { if (env.ADMIN_ID) try { await send(env, Number(env.ADMIN_ID), text); } catch (e) { console.log(e.message); } };

async function langOf(env, from) {
  const code = ((from && from.language_code) || "en").split("-")[0];
  const lang = RU.has(code) ? "ru" : "en";
  await env.DB.prepare("INSERT INTO users(user_id, lang) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET lang=excluded.lang").bind(from.id, lang).run();
  return lang;
}
async function storedLang(env, userId) {
  const r = await env.DB.prepare("SELECT lang FROM users WHERE user_id=?").bind(userId).first();
  return r && TXT[r.lang] ? r.lang : "en";
}

export function makePayload(productId, userId) {
  return `${productId}:${userId}:${Math.random().toString(36).slice(2, 10)}`;
}
export function checkPayload(env, payload, fromId, currency, amount) {
  const [pid, uid] = String(payload || "").split(":");
  const p = products(env).find((x) => x.id === pid);
  if (!p || currency !== "XTR" || amount !== p.price) return { ok: false, why: "bad_invoice" };
  if (Number(uid) !== fromId) return { ok: false, why: "wrong_user" };
  return { ok: true, product: p };
}

async function showShop(env, chat, lang) {
  const list = products(env);
  if (!list.length) return send(env, chat, TXT[lang].empty);
  return send(env, chat, TXT[lang].hello, list.map((p) => [{ text: `${p.title} — ${p.price} ⭐`, callback_data: "buy:" + p.id }]));
}

async function buy(env, from, lang, pid) {
  const p = products(env).find((x) => x.id === pid);
  if (!p) return showShop(env, from.id, lang);
  const base = { title: p.title, description: p.description || p.title, payload: makePayload(p.id, from.id),
    currency: "XTR", prices: [{ label: p.title, amount: p.price }] };
  if (p.kind === "sub") {
    const link = await tg(env, "createInvoiceLink", { ...base, subscription_period: SUB_PERIOD });
    return send(env, from.id, fmt(TXT[lang].sub_msg, { title: p.title, price: p.price }), [[{ text: TXT[lang].sub_btn, url: link }]]);
  }
  return tg(env, "sendInvoice", { chat_id: from.id, ...base });
}

async function onPaid(env, m, lang) {
  const sp = m.successful_payment;
  const [pid] = sp.invoice_payload.split(":");
  const p = products(env).find((x) => x.id === pid);
  if (!p) return admin(env, `Оплата без товара: ${sp.invoice_payload} (${sp.telegram_payment_charge_id})`);
  const until = sp.subscription_expiration_date || (p.days ? now() + p.days * 86400 : 0);
  await env.DB.prepare("INSERT OR IGNORE INTO payments(charge_id,user_id,product,amount,ts,until) VALUES(?,?,?,?,?,?)")
    .bind(sp.telegram_payment_charge_id, m.from.id, p.id, sp.total_amount, now(), until).run();
  await env.DB.prepare("INSERT INTO access(user_id,product,until,channel_id,removed) VALUES(?,?,?,?,0) " +
    "ON CONFLICT(user_id,product) DO UPDATE SET until=excluded.until, channel_id=excluded.channel_id, removed=0")
    .bind(m.from.id, p.id, until, p.channel_id || null).run();
  await send(env, m.chat.id, fmt(TXT[lang].paid, { title: p.title, until: until ? fmt(TXT[lang].until, { date: day(until) }) : "" }));
  if (p.channel_id) {
    try { await tg(env, "unbanChatMember", { chat_id: p.channel_id, user_id: m.from.id, only_if_banned: true }); } catch (e) { /* not banned */ }
    const inv = await tg(env, "createChatInviteLink", { chat_id: p.channel_id, member_limit: 1, expire_date: now() + 86400, name: `${p.id}:${m.from.id}` });
    await send(env, m.chat.id, fmt(TXT[lang].link, { link: inv.invite_link }));
  }
  return admin(env, `Оплата ${sp.total_amount} ⭐: ${p.id}, user ${m.from.id}${sp.is_recurring ? " (продление)" : ""}`);
}

async function closeAccess(env, userId, productId, channelId, endNow) {
  if (channelId) {
    try {
      await tg(env, "banChatMember", { chat_id: channelId, user_id: userId });
      await tg(env, "unbanChatMember", { chat_id: channelId, user_id: userId, only_if_banned: true });
    } catch (e) { console.log("remove failed:", e.message); }
  }
  if (endNow) await env.DB.prepare("UPDATE access SET removed=1, until=? WHERE user_id=? AND product=?").bind(now(), userId, productId).run();
  else await env.DB.prepare("UPDATE access SET removed=1 WHERE user_id=? AND product=?").bind(userId, productId).run();
}

async function onRefunded(env, m, lang) {
  const rp = m.refunded_payment;
  const pay = await env.DB.prepare("SELECT * FROM payments WHERE charge_id=?").bind(rp.telegram_payment_charge_id).first();
  const pid = pay ? pay.product : rp.invoice_payload.split(":")[0];
  await env.DB.prepare("UPDATE payments SET refunded=1 WHERE charge_id=?").bind(rp.telegram_payment_charge_id).run();
  const acc = await env.DB.prepare("SELECT * FROM access WHERE user_id=? AND product=?").bind(m.from.id, pid).first();
  await closeAccess(env, m.from.id, pid, acc && acc.channel_id, true);
  const p = products(env).find((x) => x.id === pid);
  await send(env, m.chat.id, fmt(TXT[lang].refunded, { title: p ? p.title : pid }));
  return admin(env, `Возврат ${rp.total_amount} ⭐: ${pid}, user ${m.from.id}`);
}

async function onCommand(env, m, lang, cmd, args) {
  const isAdmin = String(m.from.id) === String(env.ADMIN_ID);
  if (cmd === "start") return showShop(env, m.chat.id, lang);
  if (cmd === "terms") return send(env, m.chat.id, env.TERMS || TXT[lang].terms);
  if (cmd === "paysupport") {
    await admin(env, `/paysupport от user ${m.from.id}${m.from.username ? " @" + m.from.username : ""}`);
    return send(env, m.chat.id, TXT[lang].support);
  }
  if (cmd === "status") {
    const rows = (await env.DB.prepare("SELECT * FROM access WHERE user_id=? AND removed=0").bind(m.from.id).all()).results
      .filter((a) => a.until === 0 || a.until > now());
    if (!rows.length) return send(env, m.chat.id, TXT[lang].status_none);
    const byId = Object.fromEntries(products(env).map((p) => [p.id, p.title]));
    const list = rows.map((a) => `• ${byId[a.product] || a.product}: ${a.until ? day(a.until) : TXT[lang].forever}`).join("\n");
    return send(env, m.chat.id, fmt(TXT[lang].status, { list }));
  }
  if (cmd === "refund" && isAdmin && args[0]) {
    const pay = await env.DB.prepare("SELECT * FROM payments WHERE charge_id=?").bind(args[0]).first();
    if (!pay) return send(env, m.chat.id, "Платёж не найден.");
    await tg(env, "refundStarPayment", { user_id: pay.user_id, telegram_payment_charge_id: pay.charge_id });
    return send(env, m.chat.id, "Возврат отправлен; доступ закроется, когда придёт refunded_payment.");
  }
  return showShop(env, m.chat.id, lang);
}

export async function handleUpdate(env, u) {
  await ensureSchema(env);
  const ins = await env.DB.prepare("INSERT OR IGNORE INTO updates(update_id, ts) VALUES(?,?)").bind(u.update_id, now()).run();
  if (ins.meta && ins.meta.changes === 0) return;
  if (u.pre_checkout_query) {
    const q = u.pre_checkout_query;
    const lang = await langOf(env, q.from);
    const c = checkPayload(env, q.invoice_payload, q.from.id, q.currency, q.total_amount);
    return tg(env, "answerPreCheckoutQuery", c.ok ? { pre_checkout_query_id: q.id, ok: true }
      : { pre_checkout_query_id: q.id, ok: false, error_message: TXT[lang][c.why] });
  }
  if (u.callback_query) {
    const q = u.callback_query;
    const lang = await langOf(env, q.from);
    try { await tg(env, "answerCallbackQuery", { callback_query_id: q.id }); } catch (e) { /* cosmetic */ }
    if ((q.data || "").startsWith("buy:")) return buy(env, q.from, lang, q.data.slice(4));
    return showShop(env, q.from.id, lang);
  }
  const m = u.message;
  if (!m || !m.from || m.chat.type !== "private") return;
  const lang = await langOf(env, m.from);
  if (m.successful_payment) return onPaid(env, m, lang);
  if (m.refunded_payment) return onRefunded(env, m, lang);
  const text = m.text || "";
  if (text.startsWith("/")) {
    const parts = text.split(/\s+/);
    return onCommand(env, m, lang, parts[0].slice(1).split("@")[0].toLowerCase(), parts.slice(1));
  }
  return showShop(env, m.chat.id, lang);
}

export async function sweep(env) {
  await ensureSchema(env);
  const kinds = Object.fromEntries(products(env).map((p) => [p.id, p.kind]));
  const rows = (await env.DB.prepare("SELECT * FROM access WHERE removed=0 AND until>0 AND until<?").bind(now()).all()).results
    .filter((a) => kinds[a.product] !== "sub" || a.until + SUB_GRACE < now());
  for (const a of rows) {
    await closeAccess(env, a.user_id, a.product, a.channel_id);
    const p = products(env).find((x) => x.id === a.product);
    try { await send(env, a.user_id, fmt(TXT[await storedLang(env, a.user_id)].ended, { title: p ? p.title : a.product })); } catch (e) { /* user blocked the bot */ }
  }
  return rows.length;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "POST" && url.pathname === "/tg") {
      if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== (await hookSecret(env))) return new Response("forbidden", { status: 403 });
      try { await handleUpdate(env, await request.json()); } catch (e) { console.log("update failed:", e.stack || e.message); }
      return new Response("ok");
    }
    if (url.pathname === "/setup") {
      products(env); // fail early on a broken PRODUCTS value
      await ensureSchema(env);
      await tg(env, "setWebhook", { url: `${url.origin}/tg`, secret_token: await hookSecret(env),
        allowed_updates: ["message", "callback_query", "pre_checkout_query"] });
      await tg(env, "setMyCommands", { commands: [{ command: "start", description: "Shop" }, { command: "status", description: "My access" },
        { command: "paysupport", description: "Payment support" }, { command: "terms", description: "Terms" }] });
      return new Response(JSON.stringify({ ok: true, webhook: `${url.origin}/tg`, products: products(env).length }),
        { headers: { "content-type": "application/json" } });
    }
    return new Response("Telegram Stars shop bot is running", { status: 200 });
  },
  async scheduled(event, env, ctx) {
    ctx.waitUntil(sweep(env));
  },
};
