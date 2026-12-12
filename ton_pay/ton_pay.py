#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Accept GRAM (TON) and USDT on TON without a payment processor: invoices with a unique amount and
comment, payment links, and on-chain verification through tonapi.io (toncenter.com as fallback).

    from ton_pay import Invoice, fetch_incoming, match
    inv = Invoice.new(address, asset="USDT", amount=30, order_id="A-17")
    inv.tonkeeper_link()          # deep link with every field filled in
    paid = match([inv], fetch_incoming(address))

Read-only: the module never holds keys and never sends funds.
Telegram rule (checked 12.12.2026): crypto payments inside bots and mini apps must use GRAM;
use USDT on your website or outside Telegram.
"""
import base64
import random
from dataclasses import dataclass, field
from urllib.parse import quote

import requests

USDT_MASTER = "EQCxE6mUtQJKFnGfaROTKOt1lZbDiiX1kCixRv7Nw2Id_sDs"
DECIMALS = {"GRAM": 9, "USDT": 6}


def crc16(data: bytes) -> int:
    reg = 0
    for byte in data:
        reg ^= byte << 8
        for _ in range(8):
            reg = ((reg << 1) ^ 0x1021) if reg & 0x8000 else (reg << 1)
            reg &= 0xFFFF
    return reg


def to_raw(addr: str) -> str:
    """User-friendly ('UQ…', 'EQ…') or raw address -> '0:hex' (checksum verified)."""
    a = (addr or "").strip()
    if ":" in a:
        wc, h = a.split(":", 1)
        return f"{int(wc)}:{h.lower()}"
    b = base64.urlsafe_b64decode(a.replace("+", "-").replace("/", "_") + "=" * (-len(a) % 4))
    if len(b) != 36 or crc16(b[:34]) != int.from_bytes(b[34:], "big"):
        raise ValueError("invalid TON address")
    wc = b[1] if b[1] < 128 else b[1] - 256
    return f"{wc}:{b[2:34].hex()}"


def same(a: str, b: str) -> bool:
    try:
        return to_raw(a) == to_raw(b)
    except ValueError:
        return False


USDT_RAW = to_raw(USDT_MASTER)


def boc_comment(b64: str) -> str:
    """Text comment (op 0) from a base64 BOC payload; '' when absent."""
    try:
        b = base64.b64decode(b64)
        if b[:4] != bytes.fromhex("b5ee9c72"):
            return ""
        flags, off = b[4], b[5]
        size = flags & 7
        p = 6

        def rd(n):
            return int.from_bytes(b[p:p + n], "big")
        cells = rd(size); p += size
        roots = rd(size); p += size
        p += size + off
        root_ids = []
        for _ in range(roots):
            root_ids.append(rd(size)); p += size
        if flags & 0x80:
            p += cells * off
        parsed = []
        for _ in range(cells):
            d1, d2 = b[p], b[p + 1]; p += 2
            data = b[p:p + (d2 + 1) // 2]; p += (d2 + 1) // 2
            if d2 % 2:
                data = data[:-1]
            refs = []
            for _ in range(d1 & 7):
                refs.append(rd(size)); p += size
            parsed.append((data, refs))
        data, refs = parsed[root_ids[0] if root_ids else 0]
        if data[:4] != b"\x00\x00\x00\x00":
            return ""
        out = bytearray(data[4:])
        while refs:
            data, refs = parsed[refs[0]]
            out += data
        return out.decode("utf-8", "replace")
    except Exception:
        return ""


@dataclass
class Invoice:
    address: str
    asset: str          # "GRAM" or "USDT"
    units: int          # amount in minimal units, unique per open invoice
    order_id: str
    status: str = "open"
    tx: str = ""
    extra: dict = field(default_factory=dict)

    @classmethod
    def new(cls, address, asset, amount, order_id, taken=()):
        """Adds 0.01–0.99 to the amount so the payment can be matched even without a comment."""
        unit = 10 ** DECIMALS[asset]
        base = int(round(float(amount) * 100)) * unit // 100
        for _ in range(500):
            units = base + random.randint(1, 99) * unit // 100
            if units not in set(taken):
                return cls(to_raw(address) and address, asset, units, order_id)
        raise RuntimeError("no free unique amount")

    @property
    def amount(self) -> str:
        return f"{self.units / 10 ** DECIMALS[self.asset]:.2f}"

    def tonkeeper_link(self) -> str:
        q = f"amount={self.units}&text={quote(self.order_id)}"
        if self.asset == "USDT":
            q = f"jetton={USDT_MASTER}&" + q
        return f"https://app.tonkeeper.com/transfer/{self.address}?{q}"

    def ton_link(self) -> str:
        return self.tonkeeper_link().replace("https://app.tonkeeper.com/transfer/", "ton://transfer/")


def parse_tonapi_events(data, address):
    """tonapi /v2/accounts/{id}/events -> incoming TonTransfer and USDT JettonTransfer."""
    out = []
    for ev in data.get("events", []):
        for a in ev.get("actions", []):
            if a.get("status", "ok") != "ok":
                continue
            if a.get("type") == "TonTransfer":
                t = a.get("TonTransfer") or {}
                asset = "GRAM"
            elif a.get("type") == "JettonTransfer":
                t = a.get("JettonTransfer") or {}
                if not same((t.get("jetton") or {}).get("address", ""), USDT_MASTER):
                    continue
                asset = "USDT"
            else:
                continue
            if not same((t.get("recipient") or {}).get("address", ""), address):
                continue
            out.append({"tx": ev.get("event_id"), "ts": ev.get("timestamp"), "asset": asset,
                        "units": int(t.get("amount", 0)), "comment": t.get("comment") or "",
                        "sender": (t.get("sender") or {}).get("address", "")})
    return out


def parse_toncenter_jettons(data, address):
    """toncenter /api/v3/jetton/transfers (direction=in) -> incoming USDT."""
    out = []
    for t in data.get("jetton_transfers", []):
        if not same(t.get("destination", ""), address) or not same(t.get("jetton_master", ""), USDT_MASTER):
            continue
        dec = t.get("decoded_forward_payload")
        comment = (dec or {}).get("comment", "") if isinstance(dec, dict) else ""
        if not comment and t.get("forward_payload"):
            comment = boc_comment(t["forward_payload"])
        out.append({"tx": t.get("transaction_hash"), "ts": t.get("transaction_now"), "asset": "USDT",
                    "units": int(t.get("amount", 0)), "comment": comment, "sender": t.get("source", "")})
    return out


def fetch_incoming(address, limit=100, api_key=None):
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        r = requests.get(f"https://tonapi.io/v2/accounts/{address}/events", params={"limit": limit},
                         headers=headers, timeout=30)
        r.raise_for_status()
        return parse_tonapi_events(r.json(), address)
    except Exception:
        r = requests.get("https://toncenter.com/api/v3/jetton/transfers",
                         params={"owner_address": address, "jetton_master": USDT_MASTER, "direction": "in",
                                 "limit": min(limit, 100), "sort": "desc"}, timeout=30)
        r.raise_for_status()
        return parse_toncenter_jettons(r.json(), address)


def match(invoices, transfers, seen=()):
    """Marks open invoices as paid. Exact unique amount wins; otherwise comment + amount >= invoice."""
    paid = []
    seen = set(seen)
    for t in sorted(transfers, key=lambda x: x.get("ts") or 0):
        if t["tx"] in seen:
            continue
        open_ = [i for i in invoices if i.status == "open" and i.asset == t["asset"]]
        inv = next((i for i in open_ if i.units == t["units"]), None)
        if not inv and t["comment"]:
            inv = next((i for i in open_ if i.order_id.upper() in t["comment"].upper() and t["units"] >= i.units),
                       None)
        if inv:
            inv.status, inv.tx = "paid", t["tx"]
            paid.append((inv, t))
        seen.add(t["tx"])
    return paid
