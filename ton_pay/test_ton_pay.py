import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ton_pay as tp  # noqa: E402

ADDR = "UQDdlX7yXE3tw83MnXuBhkNmf5XP-B9GNTjjH2LoZIrv9elg"
RAW = "0:dd957ef25c4dedc3cdcc9d7b818643667f95cff81f463538e31f62e8648aeff5"


def boc(text):
    data = b"\x00\x00\x00\x00" + text.encode()
    cell = bytes([0x00, len(data) * 2]) + data
    return base64.b64encode(bytes.fromhex("b5ee9c72") + bytes([1, 1, 1, 1, 0, len(cell), 0]) + cell).decode()


def test_address():
    assert tp.to_raw(ADDR) == RAW and tp.same(ADDR, RAW)
    try:
        tp.to_raw(ADDR[:-1] + "a")
        raise AssertionError("checksum not checked")
    except ValueError:
        pass


def test_invoice_links():
    inv = tp.Invoice.new(ADDR, "USDT", 30, "A-17")
    assert 30_000_000 < inv.units < 31_000_000
    assert f"jetton={tp.USDT_MASTER}" in inv.tonkeeper_link() and inv.ton_link().startswith("ton://transfer/")
    g = tp.Invoice.new(ADDR, "GRAM", 5, "B-2")
    assert 5_000_000_000 < g.units < 6_000_000_000 and "jetton" not in g.tonkeeper_link()


def test_parse_and_match():
    usdt = tp.Invoice(ADDR, "USDT", 30_170_000, "A-17")
    gram = tp.Invoice(ADDR, "GRAM", 5_230_000_000, "B-2")
    other = tp.Invoice(ADDR, "USDT", 60_450_000, "C-3")
    events = {"events": [
        {"event_id": "e1", "timestamp": 1, "actions": [{"type": "TonTransfer", "status": "ok", "TonTransfer": {
            "sender": {"address": "0:" + "aa" * 32}, "recipient": {"address": RAW},
            "amount": 5_230_000_000, "comment": "B-2"}}]},
        {"event_id": "e2", "timestamp": 2, "actions": [{"type": "JettonTransfer", "status": "ok", "JettonTransfer": {
            "sender": {"address": "0:" + "bb" * 32}, "recipient": {"address": RAW}, "amount": "30170000",
            "jetton": {"address": tp.USDT_RAW}}}]},
        {"event_id": "e3", "timestamp": 3, "actions": [{"type": "JettonTransfer", "status": "ok", "JettonTransfer": {
            "sender": {"address": RAW}, "recipient": {"address": "0:" + "cc" * 32}, "amount": "1000000",
            "jetton": {"address": tp.USDT_RAW}}}]},
    ]}
    tr = tp.parse_tonapi_events(events, ADDR)
    assert [t["tx"] for t in tr] == ["e1", "e2"]
    toncenter = {"jetton_transfers": [{"transaction_hash": "t9", "transaction_now": 4, "amount": "61000000",
                                       "source": "0:" + "dd" * 32, "destination": RAW,
                                       "jetton_master": tp.USDT_RAW, "forward_payload": boc("order c-3")}]}
    tr += tp.parse_toncenter_jettons(toncenter, ADDR)
    paid = tp.match([usdt, gram, other], tr)
    assert {i.order_id for i, _ in paid} == {"A-17", "B-2", "C-3"}
    assert tp.match([usdt, gram, other], tr) == []  # nothing open any more


if __name__ == "__main__":
    test_address()
    test_invoice_links()
    test_parse_and_match()
    print("ton_pay tests ok")
