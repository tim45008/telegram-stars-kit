import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from shop import PRODUCTS, check_payload, make_payload  # noqa: E402
from store import Store  # noqa: E402


def test_payload():
    p = make_payload("pro_month", 42)
    assert check_payload(p, 42, "XTR", PRODUCTS["pro_month"]["stars"]) == "pro_month"
    assert check_payload(p, 43, "XTR", PRODUCTS["pro_month"]["stars"]) is None      # other user
    assert check_payload(p, 42, "USD", PRODUCTS["pro_month"]["stars"]) is None      # wrong currency
    assert check_payload(p, 42, "XTR", 1) is None                                   # wrong price
    assert check_payload("garbage", 42, "XTR", 100) is None


def test_store_access_and_refund():
    with tempfile.TemporaryDirectory() as d:
        s = Store(os.path.join(d, "t.db"))
        now = 1_800_000_000
        s.record_payment("c1", 42, "pack_once", 50, now + 7 * 86400, now=now)
        assert s.has_access(42, "pack_once", now=now + 1)
        s.record_payment("c2", 42, "pack_once", 50, now + 14 * 86400, now=now)  # extension
        assert s.access_until(42, "pack_once", now=now) == now + 14 * 86400
        s.record_payment("c2", 42, "pack_once", 50, now + 14 * 86400, now=now)  # duplicate ignored
        assert len(s.payments_of(42)) == 2
        s.refund("c2")
        assert s.access_until(42, "pack_once", now=now) == now + 7 * 86400
        s.refund("c1")
        assert not s.has_access(42, "pack_once", now=now)
        assert s.refund("c1") is None


if __name__ == "__main__":
    test_payload()
    test_store_access_and_refund()
    print("stars kit tests ok")
