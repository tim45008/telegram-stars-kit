"""Telegram Stars payments kit (aiogram 3): one-time purchases, 30-day subscriptions, refunds.

Run:  BOT_TOKEN=123:ABC ADMIN_IDS=111,222 python bot.py
Digital goods in Telegram bots must be sold for Stars (currency XTR): this kit follows that rule.
"""
import asyncio
import logging
import os
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice,
                           Message, PreCheckoutQuery)

from shop import PRODUCTS, SUB_PERIOD, DAY, check_payload, make_payload
from store import FOREVER, Store

router = Router()
store = Store(os.environ.get("STARS_DB", "stars.db"))
ADMINS = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
SUPPORT = os.environ.get("SUPPORT_CONTACT", "@your_support")


def menu() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=f"{p['title']} — {p['stars']} ⭐", callback_data=f"buy:{pid}")]
            for pid, p in PRODUCTS.items()]
    rows.append([InlineKeyboardButton(text="Мой доступ", callback_data="status")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(CommandStart())
async def start(msg: Message):
    await msg.answer("Выберите тариф. Оплата — Telegram Stars.", reply_markup=menu())


@router.callback_query(F.data.startswith("buy:"))
async def buy(q: CallbackQuery, bot: Bot):
    pid = q.data.split(":", 1)[1]
    p = PRODUCTS.get(pid)
    await q.answer()
    if not p:
        return
    payload = make_payload(pid, q.from_user.id)
    prices = [LabeledPrice(label=p["title"], amount=p["stars"])]
    if p["kind"] == "sub":
        link = await bot.create_invoice_link(title=p["title"], description=p["description"], payload=payload,
                                             currency="XTR", prices=prices, subscription_period=SUB_PERIOD)
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"Оформить за {p['stars']} ⭐", url=link)]])
        await q.message.answer(f"{p['title']}: {p['stars']} ⭐ каждые 30 дней.", reply_markup=kb)
    else:
        await bot.send_invoice(chat_id=q.from_user.id, title=p["title"], description=p["description"],
                               payload=payload, currency="XTR", prices=prices)


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = check_payload(q.invoice_payload, q.from_user.id, q.currency, q.total_amount) is not None
    await q.answer(ok=ok, error_message=None if ok else "Счёт устарел. Нажмите /start и выберите тариф заново.")


@router.message(F.successful_payment)
async def paid(msg: Message):
    sp = msg.successful_payment
    pid = check_payload(sp.invoice_payload, msg.from_user.id, sp.currency, sp.total_amount)
    if not pid:
        logging.warning("payment with unknown payload %s", sp.invoice_payload)
        return
    p = PRODUCTS[pid]
    if p["kind"] == "sub" and sp.subscription_expiration_date:
        expires = int(sp.subscription_expiration_date)
    elif p.get("days"):
        expires = int(time.time()) + p["days"] * DAY
    else:
        expires = FOREVER
    until = store.record_payment(sp.telegram_payment_charge_id, msg.from_user.id, pid, sp.total_amount,
                                 expires, recurring=bool(getattr(sp, "is_recurring", False)))
    await msg.answer(f"Оплата получена: {p['title']}. Доступ до {time.strftime('%d.%m.%Y', time.gmtime(until))}.")


@router.message(F.refunded_payment)
async def refunded(msg: Message):
    rp = msg.refunded_payment
    store.refund(rp.telegram_payment_charge_id)
    await msg.answer("Платёж возвращён, доступ по нему отключён.")


@router.callback_query(F.data == "status")
async def status(q: CallbackQuery):
    await q.answer()
    lines = []
    for pid, p in PRODUCTS.items():
        until = store.access_until(q.from_user.id, pid)
        if until:
            lines.append(f"{p['title']}: до {time.strftime('%d.%m.%Y', time.gmtime(until))}")
    await q.message.answer("\n".join(lines) or "Активного доступа нет.")


@router.message(Command("cancel"))
async def cancel_sub(msg: Message, bot: Bot):
    charge = store.last_charge(msg.from_user.id, "pro_month")
    if not charge:
        await msg.answer("Активной подписки нет.")
        return
    await bot.edit_user_star_subscription(user_id=msg.from_user.id, telegram_payment_charge_id=charge,
                                          is_canceled=True)
    await msg.answer("Автопродление отключено. Доступ сохранится до конца оплаченного периода.")


@router.message(Command("refund"))
async def refund(msg: Message, bot: Bot):
    """Admin: /refund USER_ID CHARGE_ID"""
    if msg.from_user.id not in ADMINS:
        return
    try:
        _, uid, charge = msg.text.split()
        await bot.refund_star_payment(user_id=int(uid), telegram_payment_charge_id=charge)
        store.refund(charge)
        await msg.answer("Возврат выполнен.")
    except Exception as e:
        await msg.answer(f"Не получилось: {e}")


@router.message(Command("paysupport"))
async def paysupport(msg: Message):
    await msg.answer(f"Вопросы по оплате: {SUPPORT}. Ответим в течение 24 часов; при ошибке вернём Stars.")


@router.message(Command("terms"))
async def terms(msg: Message):
    await msg.answer("Оплата — Telegram Stars. Подписка продлевается каждые 30 дней, её можно отменить командой "
                     "/cancel. Возврат — через /paysupport, если услуга не оказана.")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"])
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
