# Приём GRAM и USDT в сети TON без платёжного шлюза

Модуль на Python: счёт с уникальной суммой и комментарием, ссылка на оплату в Tonkeeper и проверка платежа
прямо в блокчейне через tonapi.io (запасной вариант — toncenter.com). Деньги идут сразу на ваш адрес:
без посредника, комиссии сервиса и KYC. Модуль не хранит ключи и ничего не переводит — только читает блокчейн.

## Как это работает
1. `Invoice.new(адрес, "USDT", 30, "A-17")` добавляет к сумме 0,01–0,99, чтобы платёж узнавался даже без комментария.
2. `invoice.tonkeeper_link()` — ссылка, в которой уже заполнены адрес, сумма, токен и комментарий.
3. `match(invoices, fetch_incoming(адрес))` отмечает оплаченные счета: сначала по точной сумме, затем по комментарию.

## Правила Telegram (проверено 12.12.2026)
Внутри ботов и мини-аппов криптоплатежи — только в GRAM, а цифровые товары — только за Stars.
USDT принимайте на сайте или вне Telegram; в боте используйте GRAM для физических товаров и услуг.

## Тесты
`python test_ton_pay.py` — адреса, ссылки, разбор ответов tonapi и toncenter, сверка платежей (без сети).

---

# Accept GRAM and USDT on TON without a payment gateway
Invoices with a unique amount and comment, Tonkeeper deep links, on-chain verification via tonapi.io
(toncenter.com fallback). Funds go straight to your address; the module never holds keys or sends funds.

MIT License. Made by ProtoFirst Studio — custom bots, mini apps and TON payments; you see a working prototype before you pay.
