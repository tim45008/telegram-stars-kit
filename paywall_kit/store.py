"""SQLite storage for Telegram Stars payments and access rights."""
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS payments(
  charge_id TEXT PRIMARY KEY, user_id INTEGER, product TEXT, stars INTEGER,
  ts INTEGER, expires_at INTEGER, recurring INTEGER DEFAULT 0, status TEXT DEFAULT 'paid');
CREATE TABLE IF NOT EXISTS access(
  user_id INTEGER, product TEXT, expires_at INTEGER, PRIMARY KEY(user_id, product));
CREATE TABLE IF NOT EXISTS kicked(
  user_id INTEGER PRIMARY KEY, at INTEGER);
"""
FOREVER = 2 ** 31 - 1


class Store:
    def __init__(self, path="stars.db"):
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)

    def record_payment(self, charge_id, user_id, product, stars, expires_at, recurring=False, now=None):
        now = int(now or time.time())
        self.con.execute(
            "INSERT OR IGNORE INTO payments(charge_id,user_id,product,stars,ts,expires_at,recurring) "
            "VALUES(?,?,?,?,?,?,?)", (charge_id, user_id, product, stars, now, expires_at, int(recurring)))
        cur = self.access_until(user_id, product, now=now)
        new_until = max(cur or 0, expires_at)
        self.con.execute(
            "INSERT INTO access(user_id,product,expires_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id,product) DO UPDATE SET expires_at=excluded.expires_at",
            (user_id, product, new_until))
        self.con.commit()
        return new_until

    def access_until(self, user_id, product, now=None):
        now = int(now or time.time())
        r = self.con.execute("SELECT expires_at FROM access WHERE user_id=? AND product=?",
                             (user_id, product)).fetchone()
        return r["expires_at"] if r and r["expires_at"] > now else None

    def has_access(self, user_id, product, now=None):
        return self.access_until(user_id, product, now) is not None

    def refund(self, charge_id):
        p = self.con.execute("SELECT * FROM payments WHERE charge_id=?", (charge_id,)).fetchone()
        if not p or p["status"] == "refunded":
            return None
        self.con.execute("UPDATE payments SET status='refunded' WHERE charge_id=?", (charge_id,))
        # access falls back to the best remaining paid payment for this product
        best = self.con.execute(
            "SELECT MAX(expires_at) m FROM payments WHERE user_id=? AND product=? AND status='paid'",
            (p["user_id"], p["product"])).fetchone()["m"] or 0
        self.con.execute("UPDATE access SET expires_at=? WHERE user_id=? AND product=?",
                         (best, p["user_id"], p["product"]))
        self.con.commit()
        return dict(p)

    def last_charge(self, user_id, product):
        r = self.con.execute(
            "SELECT charge_id FROM payments WHERE user_id=? AND product=? AND status='paid' ORDER BY ts DESC LIMIT 1",
            (user_id, product)).fetchone()
        return r["charge_id"] if r else None

    def payments_of(self, user_id):
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM payments WHERE user_id=? ORDER BY ts DESC", (user_id,))]

    # ---- channel membership helpers (paywall)
    def any_access_until(self, user_id, now=None):
        now = int(now or time.time())
        r = self.con.execute("SELECT MAX(expires_at) m FROM access WHERE user_id=?", (user_id,)).fetchone()
        return r["m"] if r and r["m"] and r["m"] > now else None

    def due_for_removal(self, now=None):
        """Users whose every access has expired and who were not removed yet."""
        now = int(now or time.time())
        rows = self.con.execute(
            "SELECT user_id, MAX(expires_at) m FROM access GROUP BY user_id HAVING m <= ?", (now,)).fetchall()
        kicked = {r["user_id"] for r in self.con.execute("SELECT user_id FROM kicked")}
        return [r["user_id"] for r in rows if r["user_id"] not in kicked]

    def mark_removed(self, user_id, now=None):
        self.con.execute("INSERT OR REPLACE INTO kicked(user_id, at) VALUES(?, ?)", (user_id, int(now or time.time())))
        self.con.commit()

    def clear_removed(self, user_id):
        self.con.execute("DELETE FROM kicked WHERE user_id=?", (user_id,))
        self.con.commit()
