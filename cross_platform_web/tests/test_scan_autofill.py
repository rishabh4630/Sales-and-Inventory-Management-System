"""Scan-to-autofill suite -- barcode memory + GS1 expiry + Add Product
scanner. Covers: GS1 AI (17) parsing, by-code barcode lookup, Add
Product prefill (name from OFF, price/expiry from the saved barcode),
duplicate-barcode guard, Edit Product barcode, and the Scan button in
the Add Product form.

Honest limits this suite pins down: OFF returns name/brand/image only
(no price, no expiry); a plain EAN carries no expiry; only a GS1 code
with AI (17) yields an expiry; a new barcode's price is filled by the
user once, then remembered with the barcode.

Run: <venv python> test_scan_autofill.py
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

WORK = tempfile.mkdtemp(prefix="scanfill-test-")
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


def add_product(c, name, barcode=None, price="100", sprice="299",
                expiry="2026-06-30", cat_id="CT01"):
    data = {"p_name": name, "cat_id": cat_id, "qty": "10", "price": price,
            "sprice": sprice, "mesure": "Piece", "supplier": "Gupta Electronics",
            "expiry_date": expiry, "p_desc": ""}
    if barcode:
        data["barcode"] = barcode
    return c.post("/products", data=data, follow_redirects=True)


class Gs1ParseTests(unittest.TestCase):
    def test_parenthesised_gs1(self):
        r = appmod.parse_gs1("(01)08901111111111(17)251231(10)LOT9")
        self.assertEqual(r["gtin"], "08901111111111")
        self.assertEqual(r["expiry"], "2025-12-31")

    def test_symbology_prefix_stripped(self):
        r = appmod.parse_gs1("]C1(01)08901111111111(17)250228")
        self.assertEqual(r["gtin"], "08901111111111")
        self.assertEqual(r["expiry"], "2025-02-28")

    def test_raw_fnc1_form(self):
        r = appmod.parse_gs1("010890111111111117251231\x1d10LOT9")
        self.assertEqual(r["gtin"], "08901111111111")
        self.assertEqual(r["expiry"], "2025-12-31")

    def test_expiry_only(self):
        r = appmod.parse_gs1("(17)260101")
        self.assertIsNone(r["gtin"])
        self.assertEqual(r["expiry"], "2026-01-01")

    def test_day_zero_means_month_end(self):
        r = appmod.parse_gs1("(17)250200")
        self.assertEqual(r["expiry"], "2025-02-28")

    def test_plain_ean_has_no_gs1_data(self):
        for code in ["8901234567890", "89012345", "8901030895554", ""]:
            r = appmod.parse_gs1(code)
            self.assertIsNone(r["gtin"], code)
            self.assertIsNone(r["expiry"], code)

    def test_invalid_gs1_date_rejected(self):
        r = appmod.parse_gs1("(17)251332")
        self.assertIsNone(r["expiry"])
        r = appmod.parse_gs1("(17)251301")
        self.assertIsNone(r["expiry"])

    def test_none_safe(self):
        self.assertEqual(appmod.parse_gs1(None),
                         {"gtin": None, "expiry": None})


class ByCodeBarcodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)
        add_product(cls.c, "Scan Test Soap", barcode="8901234567890",
                    sprice="149", expiry="2026-06-30")

    def test_found_by_barcode(self):
        j = self.c.get("/api/product/by-code?code=8901234567890").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Scan Test Soap")
        self.assertEqual(j["price"], 149)
        self.assertEqual(j["expiry"], "2026-06-30")
        self.assertEqual(j["barcode"], "8901234567890")

    def test_found_by_gs1_string(self):
        j = self.c.get(
            "/api/product/by-code?code=(01)08901234567890(17)251231").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Scan Test Soap")
        # Batch expiry off THIS scan, not the stored one.
        self.assertEqual(j["gs1_expiry"], "2025-12-31")

    def test_gtin14_stored_ean13_scanned(self):
        add_product(self.c, "GTIN14 Item", barcode="08907776665555",
                    sprice="199", expiry="2026-12-31")
        # Plain EAN-13 scan must find the GTIN-14 saved on the product.
        j = self.c.get("/api/product/by-code?code=8907776665555").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "GTIN14 Item")

    def test_found_by_pid_still_works(self):
        j = self.c.get("/api/product/by-code?code=P001").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["code"], "P001")

    def test_unknown_code_404_carries_gs1(self):
        r = self.c.get(
            "/api/product/by-code?code=(01)09999999999999(17)260630")
        self.assertEqual(r.status_code, 404)
        j = r.get_json()
        self.assertFalse(j["found"])
        self.assertEqual(j["gtin"], "09999999999999")
        self.assertEqual(j["gs1_expiry"], "2026-06-30")

    def test_unknown_plain_code_404_no_gs1(self):
        r = self.c.get("/api/product/by-code?code=8909999999999")
        self.assertEqual(r.status_code, 404)
        j = r.get_json()
        self.assertIsNone(j["gtin"])
        self.assertIsNone(j["gs1_expiry"])


class PrefillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_new_code_name_expiry_prefilled(self):
        h = self.c.get(
            "/products?new_code=8901111222333&new_name=Test%20Biscuit"
            "&new_expiry=2025-12-31").get_data(as_text=True)
        self.assertIn('name="barcode" value="8901111222333"', h)
        self.assertIn('name="p_name" value="Test Biscuit"', h)
        self.assertIn('name="expiry_date" type="date" value="2025-12-31"', h)
        # Product Code stays blank (auto P-number), not the barcode.
        self.assertIn('name="p_id" value=""', h)

    def test_bad_expiry_ignored(self):
        h = self.c.get(
            "/products?new_code=8901111222333&new_expiry=not-a-date"
        ).get_data(as_text=True)
        self.assertNotIn('value="not-a-date"', h)
        self.assertIn('name="expiry_date" type="date" value=""', h)

    def test_search_finds_by_barcode(self):
        add_product(self.c, "Barcode Search Item", barcode="8902222333444")
        h = self.c.get("/products?q=8902222333444").get_data(as_text=True)
        self.assertIn("Barcode Search Item", h)


class DuplicateBarcodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_second_product_same_barcode_rejected(self):
        add_product(self.c, "Dup One", barcode="8903333444555")
        db = _db()
        n_before = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        db.close()
        r = add_product(self.c, "Dup Two", barcode="8903333444555")
        self.assertIn("already saved on another product", r.get_data(as_text=True))
        db = _db()
        n_after = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        self.assertEqual(n_after, n_before, "duplicate must not be inserted")
        self.assertIsNone(db.execute(
            "SELECT p_id FROM products WHERE p_name='Dup Two'").fetchone())
        db.close()

    def test_edit_rejects_barcode_of_another_product(self):
        add_product(self.c, "Edit Guard A", barcode="8904444555666")
        add_product(self.c, "Edit Guard B", barcode="8905555666777")
        db = _db()
        pid_b = db.execute(
            "SELECT p_id FROM products WHERE p_name='Edit Guard B'").fetchone()[0]
        db.close()
        r = self.c.post("/products/edit/" + pid_b, data={
            "p_name": "Edit Guard B", "cat_id": "CT01", "qty": "10",
            "price": "200", "sprice": "299", "mesure": "Piece",
            "supplier": "Gupta Electronics", "expiry_date": "2026-06-30",
            "barcode": "8904444555666", "p_desc": ""}, follow_redirects=True)
        self.assertIn("already saved on another product", r.get_data(as_text=True))
        db = _db()
        kept = db.execute(
            "SELECT barcode FROM products WHERE p_id=?", (pid_b,)).fetchone()[0]
        db.close()
        self.assertEqual(kept, "8905555666777")

    def test_edit_attaches_barcode_to_seed_product(self):
        r = self.c.post("/products/edit/P001", data={
            "p_name": "LED Bulb 9W", "cat_id": "CT01", "qty": "45",
            "price": "96", "sprice": "120", "mesure": "Piece",
            "supplier": "Gupta Electronics", "expiry_date": "2027-06-30",
            "barcode": "8906666777888", "p_desc": ""}, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        j = self.c.get("/api/product/by-code?code=8906666777888").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["code"], "P001")
        self.assertEqual(j["name"], "LED Bulb 9W")


class OffNoPriceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_off_returns_no_price_no_expiry(self):
        # OpenFoodFacts knows name/brand/image -- never a price or an
        # expiry. The route must not invent them.
        with mock.patch.object(
            appmod, "openfoodfacts_lookup",
            return_value={"name": "Test Choco", "brand": "X",
                          "image": "http://x/i.jpg", "category": "Snacks"}):
            j = self.c.get(
                "/api/product/openfoodfacts?code=8901234567890").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Test Choco")
        self.assertNotIn("price", j)
        self.assertNotIn("sprice", j)
        self.assertNotIn("expiry", j)


class AddFormScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)
        cls.html = cls.c.get("/products").get_data(as_text=True)

    def test_scan_button_in_add_product_form(self):
        # The Scan button sits with the Barcode field inside the Add
        # Product form (type=button, so it never submits the form).
        self.assertIn('data-scan-open data-scan-mode="addproduct"', self.html)
        self.assertIn('name="barcode"', self.html)

    def test_addproduct_js_present(self):
        for marker in ["fillAddForm", "lookupOnlineAdd",
                       "matchShopCategory", "parseQtyUnit",
                       "mode === 'addproduct'", "data-scan-mode"]:
            self.assertIn(marker, self.html, marker)

    def test_scan_script_syntax(self):
        src = open(APP_SRC).read()
        m = re.search(r'SCAN_SCRIPT = """\n(.*?)"""\n', src, re.S)
        self.assertIsNotNone(m, "SCAN_SCRIPT not found")
        js = re.sub(r"</?script[^>]*>", "", m.group(1))
        path = os.path.join(WORK, "scan_script_check.js")
        open(path, "w").write(js)
        node = shutil.which("node")
        if node is None:
            self.skipTest("node not installed")
        proc = subprocess.run([node, "--check", path],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
