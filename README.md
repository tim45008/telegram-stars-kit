# Telegram Stars & TON payments kit

**Бесплатно / Free:** [проверка бота на правила оплаты и калькулятор Stars](https://tim45008.github.io/telegram-stars-kit/) · [bot check & Stars calculator](https://tim45008.github.io/telegram-stars-kit/?lang=en)

Четыре открытых модуля для ботов Telegram — под правила платежей, которые Telegram проверяет с 17.11.2026.

| Модуль | Что делает |
| --- | --- |
| [`stars_kit`](stars_kit/) | Оплата цифровых товаров за Telegram Stars (aiogram 3): разовые покупки, подписки на 30 дней, проверка счёта, выдача доступа, возвраты, `/paysupport` |
| [`paywall_kit`](paywall_kit/) | Платный доступ в закрытый канал за Stars: ссылка-подписка Telegram или тарифы бота, личные ссылки, удаление по окончании доступа |
| [`ton_pay`](ton_pay/) | Приём GRAM и USDT в сети TON без шлюза: счёт с уникальной суммой, ссылка Tonkeeper, проверка платежа в блокчейне |
| [`stars_worker`](stars_worker/) | Бот-магазин за Stars **без сервера** — один файл для бесплатного Cloudflare Workers: покупки, подписки, канал, возвраты, cron |

Все модули покрыты тестами, которые запускаются без сети: `python stars_kit/test_kit.py`, `python paywall_kit/test_paywall.py`, `python ton_pay/test_ton_pay.py`, `node --experimental-sqlite stars_worker/test_stars_worker.mjs`.

**Нужно сделать под ключ?** ProtoFirst Studio переведёт оплату вашего бота на Stars за 24 часа или настроит криптооперации в GRAM. Сначала покажем, что всё работает, оплата — после проверки: [@ProtoFirstStudioBot](https://t.me/ProtoFirstStudioBot?start=gh). Партнёрам — 20% с оплаченных заказов приведённых клиентов: [/partner](https://t.me/ProtoFirstStudioBot?start=partner).

---

Four open modules for Telegram bots that follow the payment rules Telegram enforces since 17 Nov 2026: Stars payments for digital goods (`stars_kit`), paid access to private channels (`paywall_kit`), GRAM/USDT on TON with on-chain verification (`ton_pay`) and a serverless Stars shop bot for the free Cloudflare Workers plan (`stars_worker`). Need it done for you? [@ProtoFirstStudioBot](https://t.me/ProtoFirstStudioBot?start=gh) — you see it working before you pay.

MIT License.
