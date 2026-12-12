# Оплата Telegram Stars для бота (aiogram 3)

Готовый модуль: разовые покупки и подписка на 30 дней за Telegram Stars, выдача доступа, возвраты.
С 17.11.2026 Telegram проверяет ботов и блокирует без предупреждения тех, кто продаёт цифровые товары
и услуги не за Stars. Этот набор проводит оплату так, как требуют правила.

## Что умеет
- Разовая покупка (`send_invoice`, валюта `XTR`) и подписка на 30 дней (`create_invoice_link` с `subscription_period`).
- Проверка счёта перед оплатой: товар, пользователь, цена, валюта.
- Выдача и продление доступа; повторный платёж не засчитывается дважды.
- Возврат администратором (`/refund USER_ID CHARGE_ID`) и обработка `refunded_payment` — доступ снимается.
- Отмена автопродления пользователем (`/cancel`), команды `/paysupport` и `/terms`, которые требуют правила платежей Telegram.

## Запуск
```
pip install "aiogram>=3.15"
BOT_TOKEN=123:ABC ADMIN_IDS=111111 SUPPORT_CONTACT=@support python bot.py
```
Товары и цены — в `shop.py`. Данные — SQLite `stars.db` (путь меняется переменной `STARS_DB`).

## Перевод бота с карт или крипты на Stars
1. Замените провайдера оплаты на валюту `XTR` (без `provider_token`).
2. Действующим подписчикам отправьте ссылку на новую подписку; старые продления отключите.
3. Храните `telegram_payment_charge_id` — без него нельзя сделать возврат.
4. Выручка в Stars выводится через Fragment: удержание 21 день, минимум 1 000 Stars, для вывода нужен KYC
   (проверено 12.12.2026).

## Тесты
`python test_kit.py` — проверка счёта, продления, возвратов (без сети).

---

# Telegram Stars payments for your bot (aiogram 3)

One-time purchases and 30-day subscriptions for Stars, access delivery, refunds, `/paysupport` and `/terms`.
Since 17 Nov 2026 Telegram checks bots and may block, without warning, those selling digital goods outside Stars.
Run: `pip install "aiogram>=3.15"`, then `BOT_TOKEN=... ADMIN_IDS=... python bot.py`. Products live in `shop.py`.

MIT License. Made by ProtoFirst Studio — custom bots, mini apps and TON payments; you see a working prototype before you pay.
