"""Barcode-name catalogue suite -- Indian product list (PackSense India,
~22,000 named products, ODbL) as a scan-autofill hint. Covers: the
catalogue file loads next to app.py; known barcodes map to the right
names; the Maxo refill barcode 8902102162544 is NOT in it (honest
limit -- that one still needs a one-time manual name); /api/product/
by-code returns name_hint + name_source on a DB miss for a catalogue
code (GTIN-14 form too) and no hint for an unknown code; a DB product
still returns found=True with no hint; a hinted name quick-adds and
the next scan finds it; the served Billing modal JS carries the
catalogue prefill; a missing catalogue file degrades to no hints
instead of crashing.

Honest limits this suite pins down: the catalogue knows ~22k Indian
products (mostly food + some household) -- it does NOT know every
product, and it NEVER has prices (no source does). The modal flow
(scan -> prefilled name -> Add -> cart) is JS in a real browser and
is NOT tested here -- only the server route, the DB effects, and the
served HTML/JS are. Live camera + live-browser modal flow still need
a phone test after deploy.

Run: <venv python> test_barcode_catalogue.py
"""
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

WORK = tempfile.mkdtemp(prefix="catalogue-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
CAT_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/barcode_names.csv")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
shutil.copy(CAT_SRC, os.path.join(WORK, "barcode_names.csv"))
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
                    "INSERT OR IGNORE INTO users (name, email, firebase_uid, role, created_on)"
                    " VALUES (?,?,?,?,?)",
                    ("Test Admin", "admin@test.local", "uid-admin", "admin", "2026-11-29"),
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


class CatalogueFileTests(unittest.TestCase):
    def test_catalogue_loads_with_known_names(self):
        names = appmod._load_barcode_names()
        self.assertGreaterEqual(len(names), 21000)
        self.assertEqual(names.get("8900017562619"), "Bun Maska")
        self.assertEqual(names.get("89000717"), "Maggi rich tomato sauce")
        self.assertEqual(names.get("89000724"), "Kinley")

    def test_maxo_refill_not_in_catalogue(self):
        # The user's own case: 8902102162544 (Maxo Genius refill) is in
        # NEITHER the shop DB NOR Open Food Facts NOR this catalogue.
        # It still needs a one-time manual name -- the suite pins that
        # so nobody claims the catalogue covers everything.
        names = appmod._load_barcode_names()
        self.assertNotIn("8902102162544", names)
        self.assertIsNone(appmod._catalogue_name("8902102162544"))

    def test_catalogue_cached_and_missing_file_degrades(self):
        first = appmod._load_barcode_names()
        self.assertIs(appmod._load_barcode_names(), first)
        os.rename(
            os.path.join(WORK, "barcode_names.csv"),
            os.path.join(WORK, "barcode_names.csv.bak"),
        )
        try:
            appmod._BARCODE_NAMES = None
            self.assertEqual(appmod._load_barcode_names(), {})
            self.assertIsNone(appmod._catalogue_name("8900017562619"))
        finally:
            os.rename(
                os.path.join(WORK, "barcode_names.csv.bak"),
                os.path.join(WORK, "barcode_names.csv"),
            )
            appmod._BARCODE_NAMES = None
            appmod._load_barcode_names()


class ByCodeHintTests(unittest.TestCase):
    def test_by_code_miss_returns_catalogue_hint(self):
        c = make_client()
        r = c.get("/api/product/by-code?code=8900017562619")
        self.assertEqual(r.status_code, 404)
        j = r.get_json()
        self.assertFalse(j["found"])
        self.assertEqual(j["name_hint"], "Bun Maska")
        self.assertEqual(j["name_source"], "catalogue")
        self.assertEqual(j["code"], "8900017562619")

    def test_by_code_gtin14_variant_returns_same_hint(self):
        c = make_client()
        r = c.get("/api/product/by-code?code=08900017562619")
        self.assertEqual(r.status_code, 404)
        j = r.get_json()
        self.assertEqual(j["name_hint"], "Bun Maska")

    def test_by_code_unknown_code_has_no_hint(self):
        c = make_client()
        r = c.get("/api/product/by-code?code=8909999999999")
        self.assertEqual(r.status_code, 404)
        j = r.get_json()
        self.assertFalse(j["found"])
        self.assertNotIn("name_hint", j)

    def test_by_code_found_product_has_no_hint(self):
        c = make_client()
        r = c.get("/api/product/by-code?code=P001")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["found"])
        self.assertNotIn("name_hint", j)

    def test_hinted_name_quick_adds_and_next_scan_finds_it(self):
        c = make_client()
        r = c.get("/api/product/by-code?code=8900017562619")
        hint = r.get_json()["name_hint"]
        r2 = c.post("/api/product/quick-add", json={
            "name": hint, "barcode": "8900017562619", "sprice": 25,
            "qty": 4, "cat_id": "CT02", "expiry_date": "",
        })
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r2.get_json()["name"], "Bun Maska")
        r3 = c.get("/api/product/by-code?code=8900017562619")
        self.assertEqual(r3.status_code, 200)
        self.assertTrue(r3.get_json()["found"])
        self.assertEqual(r3.get_json()["name"], "Bun Maska")


class ModalPrefillTests(unittest.TestCase):
    def test_billing_modal_js_carries_catalogue_prefill(self):
        c = make_client()
        r = c.get("/billing")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("name_hint", html)
        self.assertIn("Indian product catalogue", html)

    def test_products_page_modal_js_carries_catalogue_prefill(self):
        c = make_client()
        r = c.get("/products")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("name_hint", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
