import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from store import Store  # noqa: E402


def test_expiry_and_removal():
    with tempfile.TemporaryDirectory() as d:
        s = Store(os.path.join(d, "p.db"))
        now = 1_800_000_000
        s.record_payment("a1", 1, "pack_once", 50, now + 100, now=now)      # expires soon
        s.record_payment("b1", 2, "pro_month", 100, now + 10_000, now=now)  # long access
        s.record_payment("c1", 3, "pack_once", 50, now + 100, now=now)
        s.record_payment("c2", 3, "pro_month", 100, now + 5_000, now=now)   # renewed with another tariff
        assert s.due_for_removal(now=now) == []
        due = s.due_for_removal(now=now + 200)
        assert due == [1]                                    # user 3 still has the subscription
        s.mark_removed(1, now=now + 200)
        assert s.due_for_removal(now=now + 300) == []        # not removed twice
        s.record_payment("a2", 1, "pack_once", 50, now + 900, now=now + 300)  # comes back and pays
        s.clear_removed(1)
        assert s.any_access_until(1, now=now + 400) == now + 900
        assert sorted(s.due_for_removal(now=now + 20_000)) == [1, 2, 3]


if __name__ == "__main__":
    test_expiry_and_removal()
    print("paywall tests ok")
