// Offline test: D1 emulated with node:sqlite, Telegram API mocked.
// Run: node --experimental-sqlite kits/stars_worker/test_stars_worker.mjs
import { DatabaseSync } from "node:sqlite";
import { copyFileSync } from "node:fs";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";

const here = new URL(".", import.meta.url).pathname;
copyFileSync(here + "worker.js", "/tmp/stars_worker_test.mjs");
const W = await import("/tmp/stars_worker_test.mjs");

const raw = new DatabaseSync(":memory:");
class Stmt {
  constructor(sql, args = []) { this.sql = sql; this.args = args; }
  bind(...a) { return new Stmt(this.sql, a); }
  async first() { return raw.prepare(this.sql).get(...this.args) ?? null; }
  async all() { return { results: raw.prepare(this.sql).all(...this.args) }; }
  async run() { const r = raw.prepare(this.sql).run(...this.args); return { meta: { changes: Number(r.changes) } }; }
}
const env = {
  BOT_TOKEN: "42:T", ADMIN_ID: "1000",
  PRODUCTS: JSON.stringify([
    { id: "pack", title: "Pack", description: "Files", price: 50, kind: "once", days: 7 },
    { id: "club", title: "Club", price: 100, kind: "sub", channel_id: "-1001" },
  ]),
  DB: { prepare: (sql) => new Stmt(sql), batch: async (st) => Promise.all(st.map((s) => s.run())) },
};
const HOOK = createHash("sha256").update("hook:42:T").digest("hex").slice(0, 48);

const calls = [];
globalThis.fetch = async (url, opts) => {
  const method = String(url).split("/").pop();
  const params = JSON.parse(opts.body);
  calls.push({ method, params });
  const result = method === "createInvoiceLink" ? "https://t.me/$abc" : method === "createChatInviteLink" ? { invite_link: "https://t.me/+xyz" } : true;
  return { json: async () => ({ ok: true, result }) };
};
const of = (m) => calls.filter((c) => c.method === m);
let id = 1;
const hit = (u, secret = HOOK) => W.default.fetch(new Request("https://shop.example.workers.dev/tg", {
  method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": secret }, body: JSON.stringify({ update_id: id++, ...u }),
}), env);
const ann = { id: 7, first_name: "Ann", language_code: "ru" };
const msg = (extra) => ({ message: { chat: { id: 7, type: "private" }, from: ann, ...extra } });

assert.equal((await hit(msg({ text: "/start" }), "bad")).status, 403);

// shop with two products
await hit(msg({ text: "/start" }));
let last = of("sendMessage").pop();
assert.ok(last.params.text.startsWith("Здравствуйте"));
assert.deepEqual(last.params.reply_markup.inline_keyboard.map((r) => r[0].callback_data), ["buy:pack", "buy:club"]);

// one-time purchase: invoice in XTR, pre-checkout validation, payment, refund
await hit({ callback_query: { id: "q1", from: ann, data: "buy:pack" } });
const inv = of("sendInvoice").pop().params;
assert.equal(inv.currency, "XTR"); assert.equal(inv.prices[0].amount, 50);
await hit({ pre_checkout_query: { id: "p1", from: ann, currency: "XTR", total_amount: 50, invoice_payload: inv.payload } });
assert.equal(of("answerPreCheckoutQuery").pop().params.ok, true);
await hit({ pre_checkout_query: { id: "p2", from: { id: 8, language_code: "en" }, currency: "XTR", total_amount: 50, invoice_payload: inv.payload } });
let pc = of("answerPreCheckoutQuery").pop().params;
assert.equal(pc.ok, false); assert.ok(pc.error_message.startsWith("This invoice was created for another user"));
await hit({ pre_checkout_query: { id: "p3", from: ann, currency: "XTR", total_amount: 49, invoice_payload: inv.payload } });
assert.equal(of("answerPreCheckoutQuery").pop().params.ok, false);
await hit(msg({ successful_payment: { currency: "XTR", total_amount: 50, invoice_payload: inv.payload, telegram_payment_charge_id: "ch1" } }));
assert.ok(of("sendMessage").some((c) => c.params.chat_id === 7 && c.params.text.startsWith("Оплата получена")));
assert.ok(of("sendMessage").some((c) => c.params.chat_id === 1000 && c.params.text.startsWith("Оплата 50")));
let acc = raw.prepare("SELECT * FROM access WHERE user_id=7 AND product='pack'").get();
assert.ok(acc.until > Date.now() / 1000 + 6 * 86400 && acc.removed === 0);
await hit(msg({ text: "/status" }));
assert.ok(of("sendMessage").pop().params.text.includes("Pack"));
// admin refund command, then Telegram's refunded_payment closes access
await hit({ message: { chat: { id: 1000, type: "private" }, from: { id: 1000, language_code: "ru" }, text: "/refund ch1" } });
assert.deepEqual(of("refundStarPayment").pop().params, { user_id: 7, telegram_payment_charge_id: "ch1" });
await hit(msg({ refunded_payment: { currency: "XTR", total_amount: 50, invoice_payload: inv.payload, telegram_payment_charge_id: "ch1" } }));
acc = raw.prepare("SELECT * FROM access WHERE user_id=7 AND product='pack'").get();
assert.equal(acc.removed, 1);
assert.equal(raw.prepare("SELECT refunded FROM payments WHERE charge_id='ch1'").get().refunded, 1);

// subscription with a channel: invoice link with the 30-day period, personal invite link after payment
await hit({ callback_query: { id: "q2", from: ann, data: "buy:club" } });
const link = of("createInvoiceLink").pop().params;
assert.equal(link.subscription_period, 2592000);
const exp = Math.floor(Date.now() / 1000) + 2592000;
await hit(msg({ successful_payment: { currency: "XTR", total_amount: 100, invoice_payload: link.payload, telegram_payment_charge_id: "ch2",
  subscription_expiration_date: exp, is_recurring: true, is_first_recurring: true } }));
assert.equal(of("createChatInviteLink").pop().params.member_limit, 1);
assert.ok(of("sendMessage").some((c) => c.params.text.includes("https://t.me/+xyz")));

// cron: an expired one-time access is removed at once; an expired subscription waits for the renewal grace
raw.prepare("INSERT OR REPLACE INTO access(user_id,product,until,channel_id,removed) VALUES(9,'pack',?,NULL,0)").run(Math.floor(Date.now() / 1000) - 10);
raw.prepare("UPDATE access SET until=? WHERE user_id=7 AND product='club'").run(Math.floor(Date.now() / 1000) - 3600);
assert.equal(await W.sweep(env), 1);
raw.prepare("UPDATE access SET until=? WHERE user_id=7 AND product='club'").run(Math.floor(Date.now() / 1000) - 50000);
assert.equal(await W.sweep(env), 1);
assert.ok(of("banChatMember").some((c) => c.params.user_id === 7 && c.params.chat_id === "-1001"));
assert.equal(raw.prepare("SELECT removed FROM access WHERE user_id=7 AND product='club'").get().removed, 1);

// duplicate update is ignored
const n = calls.length;
await W.handleUpdate(env, { update_id: 5, message: { chat: { id: 7, type: "private" }, from: ann, text: "/start" } });
assert.equal(calls.length, n);

// setup
const res = await (await W.default.fetch(new Request("https://shop.example.workers.dev/setup"), env)).json();
assert.equal(res.products, 2);
assert.deepEqual(of("setWebhook").pop().params.allowed_updates, ["message", "callback_query", "pre_checkout_query"]);
console.log("stars worker tests ok:", calls.length, "API calls");
