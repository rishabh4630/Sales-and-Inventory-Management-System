"""Customer ledger Show more tests -- /customers renders one panel per
customer; with more than 5 customers the first 5 show and the rest hide
behind the same Show more / Show less toggle the Returns page uses.

The fresh test DB already seeds 12 demo ledger names (from the seed
customer_orders), so each test first wipes the ledger tables and then
seeds exactly the names it needs.

Run: <venv python> test_customers.py
"""
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest

WORK = tempfile.mkdtemp(prefix="customers-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402


def _db():
    return sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)


def make_client():
    db = _db()
    db.execute(
        "INSERT OR IGNORE INTO users (name, email, role, created_on)"
        " VALUES (?,?,?,?)",
        ("Test Admin", "admin@test.local", "admin", "2026-11-29"),
    )
    db.commit()
    uid = db.execute(
        "SELECT id FROM users WHERE email='admin@test.local'"
    ).fetchone()[0]
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin"
        s["user_email"] = "admin@test.local"
    return c


def _wipe_ledger():
    # Fresh DB seeds 12 demo names via customer_orders; wipe the ledger
    # so each test sees exactly the customers it seeds.
    db = _db()
    db.execute("DELETE FROM payments")
    db.execute("DELETE FROM customer_orders")
    db.execute("DELETE FROM customers")
    db.commit()
    db.close()


class CustomerLedgerShowMoreTests(unittest.TestCase):
    def setUp(self):
        self.c = make_client()
        _wipe_ledger()

    def _seed(self, names):
        db = _db()
        for n in names:
            db.execute(
                "INSERT INTO customers (name, phone, address, email, created_on)"
                " VALUES (?,?,?,?,?)",
                (n, None, None, None, "2026-12-02"),
            )
        db.commit()
        db.close()

    def _panel_names(self, html):
        # Ledger panel headings only -- the sidebar, the Add Customer /
        # Record a Payment forms and the payment dropdown all carry
        # <h3> or name text too, so match the panel wrapper exactly.
        return re.findall(r'<div class="panel"><h3>([^<]+)</h3>', html)

    def test_show_more_after_five(self):
        names = ["SM0%d %s" % (i, w) for i, w in enumerate(
            ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf"], 1)]
        self._seed(names)
        h = self.c.get("/customers").get_data(as_text=True)
        self.assertEqual(self.c.get("/customers").status_code, 200)
        # Same toggle shape as the Returns page.
        self.assertIn('id="custMore" hidden', h)
        self.assertIn('data-more="Show more"', h)
        self.assertIn('data-less="Show less"', h)
        self.assertIn(">Show more</button>", h)
        self.assertIn("getElementById('custMore')", h)
        # First 5 ledger panels visible (after the two form panels),
        # 6th/7th inside the hidden container.
        before, _, after = h.partition('id="custMore"')
        self.assertEqual(
            self._panel_names(before)[-5:],
            ["SM01 Alpha", "SM02 Bravo", "SM03 Charlie", "SM04 Delta", "SM05 Echo"])
        self.assertEqual(
            self._panel_names(after), ["SM06 Foxtrot", "SM07 Golf"])

    def test_no_show_more_with_three(self):
        names = ["SMFew Alpha", "SMFew Bravo", "SMFew Charlie"]
        self._seed(names)
        h = self.c.get("/customers").get_data(as_text=True)
        self.assertEqual(self.c.get("/customers").status_code, 200)
        self.assertNotIn('id="custMore"', h)
        self.assertNotIn(">Show more</button>", h)
        self.assertNotIn('data-more="Show more"', h)
        self.assertEqual(
            self._panel_names(h), ["Add Customer", "Record a Payment"] + names)

    def test_show_more_hindi(self):
        names = ["SMHI0%d %s" % (i, w) for i, w in enumerate(
            ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf"], 1)]
        self._seed(names)
        self.c.get("/lang/hi")
        h = self.c.get("/customers").get_data(as_text=True)
        self.assertEqual(self.c.get("/customers").status_code, 200)
        self.assertIn('id="custMore" hidden', h)
        self.assertIn(">और दिखाएं</button>", h)
        self.assertIn('data-more="और दिखाएं"', h)
        self.assertIn('data-less="कम दिखाएं"', h)
        self.assertNotIn(">Show more</button>", h)


if __name__ == "__main__":
    unittest.main()
