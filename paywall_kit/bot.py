"""Paid access to a private Telegram channel for Stars (aiogram 3).

Two ways to sell access:
  * Native subscription link (simplest): admin sends /sublink 150 -> the bot creates a channel invite link
    with a 30-day Stars subscription; Telegram itself charges, renews and removes members.
  * Bot-managed tariffs (shop.py): one-time passes and 30-day subscriptions; after payment the bot sends a
    personal one-time invite link and removes the member when access expires.

Run:  BOT_TOKEN=... CHANNEL_ID=-100123... ADMIN_IDS=111 python bot.py
The bot must be an admin of the channel with the rights to invite users and ban users.
"""
import asyncio
import logging
import os
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, LabeledPrice, Message,
                           PreCheckoutQuery)

from shop import DAY, PRODUCTS, SUB_PERIOD, check_payload, make_payload
from store import FOREVER, Store

router = Router()
store = Store(os.environ.get("PAYWALL_DB", "paywall.db"))
CHANNEL_ID = int(os.environ.get("CHANNEL_ID", "0"))
ADMINS = {int(x) for x in os.environ.get("ADMIN_IDS", "").split(",") if x.strip()}
SUPPORT = os.environ.get("SUPPORT_CONTACT", "@your_support")
CHECK_EVERY = 600  # seconds between expiry checks


def tariffs() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{p['title']} — {p['stars']} ⭐", callback_data=f"buy:{pid}")]
        for pid, p in PRODUCTS.items()])


@router.message(CommandStart())
async def start(msg: Message):
    until = store.any_access_until(msg.from_user.id)
    if until:
        await msg.answer(f"Доступ активен до {time.strftime('%d.%m.%Y', time.gmtime(until))}.")
    await msg.answer("Доступ в закрытый канал. Выберите тариф, оплата — Telegram Stars.", reply_markup=tariffs())


@router.callback_query(F.data.startswith("buy:"))
async def buy(q: CallbackQuery, bot: Bot):
    await q.answer()
    pid = q.data.split(":", 1)[1]
    p = PRODUCTS.get(pid)
    if not p:
        return
    payload, prices = make_payload(pid, q.from_user.id), [LabeledPrice(label=p["title"], amount=p["stars"])]
    if p["kind"] == "sub":
        link = await bot.create_invoice_link(title=p["title"], description=p["description"], payload=payload,
                                             currency="XTR", prices=prices, subscription_period=SUB_PERIOD)
        await q.message.answer(f"{p['title']}: {p['stars']} ⭐ каждые 30 дней.", reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="Оформить подписку", url=link)]]))
    else:
        await bot.send_invoice(chat_id=q.from_user.id, title=p["title"], description=p["description"],
                               payload=payload, currency="XTR", prices=prices)


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    ok = check_payload(q.invoice_payload, q.from_user.id, q.currency, q.total_amount) is not None
    await q.answer(ok=ok, error_message=None if ok else "Счёт устарел, нажмите /start.")


@router.message(F.successful_payment)
async def paid(msg: Message, bot: Bot):
    sp = msg.successful_payment
    pid = check_payload(sp.invoice_payload, msg.from_user.id, sp.currency, sp.total_amount)
    if not pid:
        return
    p = PRODUCTS[pid]
    if p["kind"] == "sub" and sp.subscription_expiration_date:
        expires = int(sp.subscription_expiration_date)
    else:
        expires = int(time.time()) + p.get("days", 0) * DAY if p.get("days") else FOREVER
    store.record_payment(sp.telegram_payment_charge_id, msg.from_user.id, pid, sp.total_amount, expires,
                         recurring=bool(getattr(sp, "is_recurring", False)))
    store.clear_removed(msg.from_user.id)
    await bot.unban_chat_member(CHANNEL_ID, msg.from_user.id, only_if_banned=True)
    invite = await bot.create_chat_invite_link(chat_id=CHANNEL_ID, member_limit=1, expire_date=int(time.time()) + DAY,
                                               name=f"user {msg.from_user.id}")
    await msg.answer("Оплата получена. Ваша личная ссылка (действует сутки, на одного человека):",
                     reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                         InlineKeyboardButton(text="Вступить в канал", url=invite.invite_link)]]))


@router.message(F.refunded_payment)
async def refunded(msg: Message, bot: Bot):
    store.refund(msg.refunded_payment.telegram_payment_charge_id)
    if not store.any_access_until(msg.from_user.id):
        await remove_member(bot, msg.from_user.id)


async def remove_member(bot: Bot, user_id: int):
    """Ban + unban removes the member without blocking a future return."""
    try:
        await bot.ban_chat_member(CHANNEL_ID, user_id)
        await bot.unban_chat_member(CHANNEL_ID, user_id, only_if_banned=True)
    except Exception as e:
        logging.warning("remove %s failed: %s", user_id, e)
    store.mark_removed(user_id)
    try:
        await bot.send_message(user_id, "Доступ к каналу закончился. Продлить:", reply_markup=tariffs())
    except Exception:
        pass


async def expiry_loop(bot: Bot):
    while True:
        for uid in store.due_for_removal():
            await remove_member(bot, uid)
        await asyncio.sleep(CHECK_EVERY)


@router.message(Command("sublink"))
async def sublink(msg: Message, bot: Bot):
    """Admin: /sublink 150 — native Telegram subscription link for the channel (30 days, price in Stars)."""
    if msg.from_user.id not in ADMINS:
        return
    try:
        price = int(msg.text.split()[1])
        link = await bot.create_chat_subscription_invite_link(chat_id=CHANNEL_ID, subscription_period=SUB_PERIOD,
                                                              subscription_price=price, name=f"{price} stars / 30 days")
        await msg.answer(f"Ссылка-подписка: {link.invite_link}\nTelegram сам списывает {price} ⭐ раз в 30 дней "
                         "и убирает тех, кто не продлил.")
    except Exception as e:
        await msg.answer(f"Не получилось: {e}")


@router.message(Command("paysupport"))
async def paysupport(msg: Message):
    await msg.answer(f"Вопросы по оплате: {SUPPORT}. При ошибке вернём Stars.")


@router.message(Command("terms"))
async def terms(msg: Message):
    await msg.answer("Оплата — Telegram Stars. Доступ действует оплаченный срок; подписка продлевается каждые 30 дней.")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(os.environ["BOT_TOKEN"])
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(expiry_loop(bot))
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
