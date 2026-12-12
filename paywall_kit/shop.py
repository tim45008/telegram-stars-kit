"""Products sold for Telegram Stars. Edit this file to change what the bot sells."""
import secrets

DAY = 86400
SUB_PERIOD = 30 * DAY  # Telegram allows only 30-day subscriptions (2592000 s)

PRODUCTS = {
    "pro_month": {
        "kind": "sub",  # recurring subscription via an invoice link
        "title": "PRO на 30 дней",
        "description": "Доступ ко всем функциям бота. Продлевается каждые 30 дней, отменить можно в любой момент.",
        "stars": 100,
    },
    "pack_once": {
        "kind": "once",  # one-time purchase
        "title": "Пакет на 7 дней",
        "description": "Разовый доступ к PRO-функциям на 7 дней, без автопродления.",
        "stars": 50,
        "days": 7,
    },
}


def make_payload(product_id: str, user_id: int) -> str:
    return f"{product_id}:{user_id}:{secrets.token_hex(4)}"


def check_payload(payload: str, user_id: int, currency: str, total: int):
    """Returns the product id if the invoice is valid for this user, else None."""
    try:
        product_id, uid, _ = payload.split(":")
    except ValueError:
        return None
    p = PRODUCTS.get(product_id)
    if not p or int(uid) != user_id or currency != "XTR" or total != p["stars"]:
        return None
    return product_id
