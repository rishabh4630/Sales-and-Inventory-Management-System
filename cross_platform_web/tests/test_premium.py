"""Premium UI pass: products pagination/filters/export, quick-search API, layout bits."""
import os, shutil, sys, tempfile, unittest

WORK = tempfile.mkdtemp(prefix="premium-test-")
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


def _admin_client():
    """Logged-in admin client. Role-based login (2 Dec 2026) means a bare
    test_client() is anonymous and redirects to /login."""
    c = appmod.app.test_client()
    c.get("/")  # first request creates the DB tables
    db = appmod.sqlite3.connect(os.path.join(WORK, "inventory.db"))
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
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin"
        s["user_email"] = "admin@test.local"
    return c


class PremiumTests(unittest.TestCase):
    def setUp(self):
        self.c = _admin_client()

    def test_products_paginated(self):
        b = self.c.get("/products").get_data(as_text=True)
        self.assertLessEqual(b.count("<tr data-detail="), 25)
        self.assertIn("srv-pager", b)
        self.assertIn("Showing 1&ndash;25 of", b)

    def test_products_filters_and_sort(self):
        for qs in ("stock=low", "stock=out", "stock=in&sort=price_hi", "page=999", "page=abc", "sort=bogus", "q=LED&cat=C001"):
            r = self.c.get("/products?" + qs)
            self.assertEqual(r.status_code, 200, qs)
        low = self.c.get("/products?stock=out").get_data(as_text=True)
        self.assertNotIn("In stock</span>", low.split("<table", 1)[1].split("</table>")[0])

    def test_products_csv(self):
        r = self.c.get("/products/export.csv")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.mimetype.startswith("text/csv"))
        self.assertGreater(len(r.get_data(as_text=True).splitlines()), 100)

    def test_csv_safe(self):
        self.assertEqual(appmod._csv_safe("=1+1"), "'=1+1")
        self.assertEqual(appmod._csv_safe("Soap"), "Soap")

    def test_quick_search(self):
        d = self.c.get("/api/quick-search?q=led").get_json()
        self.assertTrue(any(x["group"] == "Products" for x in d["results"]))
        self.assertEqual(self.c.get("/api/quick-search?q=l").get_json()["results"], [])

    def test_layout_has_user_chip_and_palette(self):
        b = self.c.get("/").get_data(as_text=True)
        self.assertIn("user-avatar", b)
        self.assertIn('id="cmdk"', b)
        self.assertNotIn("tabler", b)


if __name__ == "__main__":
    unittest.main()


class ReorderTests(unittest.TestCase):
    def setUp(self):
        self.c = appmod.app.test_client()

    def test_reorder_page_and_csv(self):
        b = self.c.get("/reorder").get_data(as_text=True)
        self.assertIn("Reorder List", b)
        self.assertIn("Restock", b)
        r = self.c.get("/reorder/export.csv")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Suggested Qty", r.get_data(as_text=True))

    def test_restock_adds_stock_and_returns_to_reorder(self):
        db = appmod.sqlite3.connect(os.path.join(WORK, "inventory.db"))
        pid, qty, sup = db.execute("SELECT p_id, qty, supplier FROM products WHERE qty < 10 AND supplier IS NOT NULL LIMIT 1").fetchone()
        r = self.c.post("/purchase", data={"p_id": pid, "s_name": sup, "qty": "25", "next": "/reorder"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/reorder"))
        self.assertEqual(db.execute("SELECT qty FROM products WHERE p_id=?", (pid,)).fetchone()[0], qty + 25)
        r = self.c.post("/purchase", data={"p_id": pid, "s_name": sup, "qty": "1", "next": "//evil.com"})
        self.assertTrue(r.headers["Location"].endswith("/purchase"))
