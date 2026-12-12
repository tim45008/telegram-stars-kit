# stars_worker — бот с оплатой Telegram Stars без сервера

Один файл `worker.js` для Cloudflare Workers: бесплатный план, без VPS и без карты.

- Разовые покупки и подписки на 30 дней за Stars (валюта `XTR`).
- Проверка счёта в `pre_checkout_query`: товар, сумма, покупатель.
- Выдача доступа, `/status`, личная одноразовая ссылка в закрытый канал.
- Возвраты: `/refund <charge_id>` для админа и обработка `refunded_payment`.
- `/paysupport` и `/terms`, как требуют условия Telegram Stars.
- Каждый час cron удаляет из канала тех, у кого закончился доступ. Подписчикам даётся 12 часов на продление.

## Товары

Переменная `PRODUCTS` — JSON-список:

```json
[
  {"id": "pack", "title": "Пакет материалов", "description": "PDF и видео", "price": 50, "kind": "once", "days": 7},
  {"id": "club", "title": "Закрытый клуб", "price": 100, "kind": "sub", "channel_id": "-1001234567890"}
]
```

Поля:
- `kind`: `once` — разовая покупка, `sub` — подписка, Telegram продлевает её сам каждые 30 дней.
- `days`: срок разового доступа; 0 — бессрочно.
- `channel_id`: закрытый канал. Бот должен быть в нём админом с правом приглашать и блокировать.

## Запуск, около 10 минут

1. Cloudflare → D1 → Create database.
2. Workers & Pages → Create → Hello World. Затем Edit code → вставьте `worker.js` → Deploy.
3. Settings → Bindings → D1 database, имя переменной `DB`.
4. Settings → Variables and Secrets:
   - `BOT_TOKEN` (Secret) — токен из @BotFather;
   - `ADMIN_ID` — ваш Telegram id;
   - `PRODUCTS` — JSON с товарами.
5. Settings → Triggers → Cron: `0 * * * *`.
6. Откройте `https://<имя>.<поддомен>.workers.dev/setup` — бот подключится.

Тест без сети: `node --experimental-sqlite test_stars_worker.mjs`.

---

**EN.** A Telegram Stars shop bot in one Cloudflare Worker file (free plan, no server): one-time purchases and 30-day subscriptions in XTR, pre-checkout validation, access delivery, personal single-use channel invites, refunds (`/refund`, `refunded_payment`), `/paysupport`, `/terms`, and an hourly cron that removes expired members (12-hour renewal grace for subscribers). Configure `BOT_TOKEN`, `ADMIN_ID`, `PRODUCTS` and a D1 binding `DB`, add the cron `0 * * * *`, then open `/setup`.

Нужно настроить под ваш бот? [@ProtoFirstStudioBot](https://t.me/ProtoFirstStudioBot?start=gh_worker) — сначала прототип, потом оплата.
