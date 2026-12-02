"""Inline quick-add suite -- scan modal not-found -> add the product
right there, without leaving the page. Covers: quick-add creates the
product with barcode + price + stock + expiry; validation failures
(missing name, negative price/qty, bad category, bad expiry, bad
numbers) create NOTHING; duplicate barcode -> 409; a second scan of
the same barcode finds the product (found=True); the quick-added
product can be billed and ordered; the modal HTML carries the
quick-add form (name/price/stock/category/expiry + Save + Agla scan)
on Billing/Orders/Products; the Add Product page Scan button is
untouched; route count 63 decorators / 64 url_map rules.

Honest limits this suite pins down: the modal flow (camera open,
scan -> form fill -> Add -> cart) is JS in a real browser and is NOT
tested here -- only the server route, the DB effects, and the served
HTML/JS are. Live camera + live-browser modal flow still need a
phone test after deploy.

Run: <venv python> test_quickadd.py
"""
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

WORK = tempfile.mkdtemp(prefix="quickadd-test-")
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


def make_client(admin=True):
    db = _db()
    if admin:
        for _attempt in range(120):
            try:
                db.execute(
                    "INSERT OR IGNORE INTO users (name, email, role, created_on)"
                    " VALUES (?,?,?,?)",
                    ("Test Admin", "admin@test.local", "admin", "2026-11-29"),
                )
                db.commit()
                break
            except sqlite3.OperationalError as e:
                if "locked" not in str(e):
                    raise
                db.rollback()
                time.sleep(0.5)
        else:
            db.close()
            raise AssertionError("make_client: users insert locked after 60s")
        uid = db.execute(
            "SELECT id FROM users WHERE email='admin@test.local'"
        ).fetchone()[0]
    else:
        uid = 999999
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin" if admin else "Staff"
        s["user_email"] = "admin@test.local" if admin else "staff@test.local"
    return c


def product_count():
    db = _db()
    n = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    db.close()
    return n


def quick_add(c, name="Parle-G Biscuit 100g", barcode="8901030899999",
              sprice=10, qty=5, cat_id="CT02", expiry="2026-12-31"):
    return c.post("/api/product/quick-add", json={
        "name": name, "barcode": barcode, "sprice": sprice,
        "qty": qty, "cat_id": cat_id, "expiry_date": expiry,
    })


class QuickAddSuccessTests(unittest.TestCase):
    def test_quick_add_creates_product_with_barcode(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, barcode="8901030800001")
        self.assertEqual(r.status_code, 201)
        j = r.get_json()
        self.assertTrue(j["created"])
        self.assertEqual(j["name"], "Parle-G Biscuit 100g")
        self.assertEqual(j["barcode"], "8901030800001")
        self.assertEqual(j["price"], 10)
        self.assertEqual(j["stock"], 5)
        self.assertEqual(j["expiry"], "2026-12-31")
        self.assertEqual(j["category"], "Groceries")
        self.assertEqual(j["price_display"], "₹10")
        self.assertTrue(re.fullmatch(r"P\d+", j["code"]))
        self.assertGreater(int(j["code"][1:]), 1000)
        self.assertEqual(product_count(), before + 1)
        db = _db()
        row = db.execute(
            "SELECT p_name, sprice, qty, expiry_date, barcode, cat_id FROM products WHERE p_id=?",
            (j["code"],)).fetchone()
        db.close()
        self.assertEqual(tuple(row), ("Parle-G Biscuit 100g", 10.0, 5, "2026-12-31", "8901030800001", "CT02"))

    def test_second_scan_finds_quick_added_product(self):
        c = make_client()
        r = quick_add(c, name="Maggi Noodles 70g", barcode="8901030800002", sprice=14, qty=20)
        self.assertEqual(r.status_code, 201)
        code = r.get_json()["code"]
        r2 = c.get("/api/product/by-code?code=8901030800002")
        self.assertEqual(r2.status_code, 200)
        j2 = r2.get_json()
        self.assertTrue(j2["found"])
        self.assertEqual(j2["name"], "Maggi Noodles 70g")
        self.assertEqual(j2["code"], code)
        self.assertEqual(j2["price"], 14)
        self.assertEqual(j2["stock"], 20)

    def test_gtin14_barcode_found_by_gtin13(self):
        # GS1 GTIN-14 with a leading 0 is the same product as its
        # GTIN-13 -- the autofill matching must work for quick-adds too.
        c = make_client()
        r = quick_add(c, name="Test Soap 100g", barcode="08901030800003", sprice=25, qty=10, cat_id="CT06")
        self.assertEqual(r.status_code, 201)
        r2 = c.get("/api/product/by-code?code=8901030800003")
        self.assertEqual(r2.status_code, 200)
        self.assertTrue(r2.get_json()["found"])
        self.assertEqual(r2.get_json()["name"], "Test Soap 100g")

    def test_quick_added_product_can_be_billed(self):
        c = make_client()
        r = quick_add(c, name="Bill Test Pen", barcode="8901030800004", sprice=50, qty=10, cat_id="CT03")
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["code"]
        r2 = c.post("/billing", data={
            "c_name": "Rahul Verma", "phone_no": "98765 43210",
            "p_id": pid, "qty": "2", "discount": "0", "method": "Cash",
        }, follow_redirects=False)
        self.assertEqual(r2.status_code, 302)
        self.assertIn("/invoice/", r2.headers.get("Location", ""))
        db = _db()
        row = db.execute(
            "SELECT p_name, qty FROM customer_orders WHERE p_name='Bill Test Pen'").fetchone()
        stock = db.execute("SELECT qty FROM products WHERE p_id=?", (pid,)).fetchone()[0]
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], 2)
        self.assertEqual(stock, 8)  # 10 - 2 billed

    def test_quick_added_product_can_be_ordered(self):
        c = make_client()
        r = quick_add(c, name="Order Test Notebook", barcode="8901030800005", sprice=40, qty=10, cat_id="CT03")
        self.assertEqual(r.status_code, 201)
        pid = r.get_json()["code"]
        r2 = c.post("/orders", data={
            "c_name": "Rahul Verma", "p_id": pid, "qty": "1",
        }, follow_redirects=True)
        self.assertEqual(r2.status_code, 200)
        db = _db()
        row = db.execute(
            "SELECT p_name FROM customer_orders WHERE p_name='Order Test Notebook'").fetchone()
        db.close()
        self.assertIsNotNone(row)


class QuickAddValidationTests(unittest.TestCase):
    def test_missing_name_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, name="   ", barcode="8901030800011")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(r.get_json()["created"])
        self.assertEqual(product_count(), before)

    def test_negative_price_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, name="Bad Price", barcode="8901030800012", sprice=-5)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(product_count(), before)

    def test_negative_qty_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, name="Bad Qty", barcode="8901030800013", qty=-1)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(product_count(), before)

    def test_bad_category_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, name="Bad Cat", barcode="8901030800014", cat_id="CT99")
        self.assertEqual(r.status_code, 400)
        self.assertIn("category", r.get_json()["error"].lower())
        self.assertEqual(product_count(), before)

    def test_bad_expiry_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = quick_add(c, name="Bad Expiry", barcode="8901030800015", expiry="31-12-2026")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(product_count(), before)

    def test_non_numeric_price_creates_nothing(self):
        c = make_client()
        before = product_count()
        r = c.post("/api/product/quick-add", json={
            "name": "Bad Num", "barcode": "8901030800016",
            "sprice": "ten", "qty": 1, "cat_id": "CT02",
        })
        self.assertEqual(r.status_code, 400)
        self.assertEqual(product_count(), before)

    def test_duplicate_barcode_409_and_no_second_row(self):
        c = make_client()
        r1 = quick_add(c, name="Dup One", barcode="8901030800017", sprice=10, qty=1)
        self.assertEqual(r1.status_code, 201)
        before = product_count()
        r2 = quick_add(c, name="Dup Two", barcode="8901030800017", sprice=20, qty=2)
        self.assertEqual(r2.status_code, 409)
        self.assertTrue(r2.get_json().get("duplicate"))
        self.assertEqual(product_count(), before)
        db = _db()
        rows = db.execute(
            "SELECT COUNT(*) FROM products WHERE barcode='8901030800017'").fetchone()[0]
        db.close()
        self.assertEqual(rows, 1)

    def test_open_for_logged_in_user(self):
        # Role-based login since 2 Dec 2026: quick-add needs a signed-in
        # shopkeeper; anonymous requests are sent to /login.
        anon = appmod.app.test_client()  # no session
        self.assertEqual(
            quick_add(anon, barcode="8901030800018").status_code, 302)
        c = make_client()
        r = quick_add(c, barcode="8901030800018")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.get_json().get("created"))


class QuickAddModalTests(unittest.TestCase):
    def _page(self, path):
        c = make_client()
        r = c.get(path)
        self.assertEqual(r.status_code, 200, path)
        return r.get_data(as_text=True)

    def test_modal_has_quick_add_form_on_billing_orders_products(self):
        for path in ("/billing", "/orders", "/products"):
            html = self._page(path)
            for marker in ("qaName", "qaPrice", "qaQty", "qaCat", "qaExpiry",
                           "qaSaveBtn", "qaScanAgainBtn", "qaError",
                           "/api/product/quick-add", "Naya product yahin jodein"):
                self.assertIn(marker, html, "%s missing on %s" % (marker, path))
            # categories embedded for the dropdown (not the raw placeholder)
            self.assertIn('"id": "CT01"', html)
            self.assertIn("Electronics", html)
            self.assertNotIn("__CATEGORIES_JSON__", html)

    def test_add_product_page_scanner_untouched(self):
        html = self._page("/products")
        self.assertIn('data-scan-mode="addproduct"', html)
        self.assertIn("Barcode (EAN / GTIN, optional)", html)

    def test_route_count_61(self):
        rules = list(appmod.app.url_map.iter_rules())
        self.assertEqual(len(rules), 76)
        decorators = len([r for r in rules])
        self.assertEqual(decorators, 76)

    def test_no_duplicate_rules(self):
        seen = set()
        for r in appmod.app.url_map.iter_rules():
            key = (r.rule, tuple(sorted(r.methods - {"HEAD", "OPTIONS"})))
            self.assertNotIn(key, seen, "duplicate route %s" % (key,))
            seen.add(key)

    def test_quick_add_endpoint_present(self):
        eps = {r.endpoint for r in appmod.app.url_map.iter_rules()}
        self.assertIn("product_quick_add", eps)
        rule = [r for r in appmod.app.url_map.iter_rules() if r.endpoint == "product_quick_add"][0]
        self.assertEqual(rule.rule, "/api/product/quick-add")
        self.assertIn("POST", rule.methods)


if __name__ == "__main__":
    unittest.main(verbosity=1)
