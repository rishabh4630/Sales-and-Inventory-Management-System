"""Label-OCR UI tests -- the Add Product form on /products carries the
OCR toolbar and the page loads tesseract.js from the CDN.

Run: <venv python> test_ocr_ui.py
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

WORK = tempfile.mkdtemp(prefix="ocr-ui-test-")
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
        uid = 999999  # no such user row -> not admin (staff view)
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin" if admin else "Staff"
        s["user_email"] = "admin@test.local" if admin else "staff@test.local"
    return c


class OcrUiTests(unittest.TestCase):
    def test_products_page_has_ocr_toolbar(self):
        h = make_client().get("/products").get_data(as_text=True)
        self.assertIn("Label Photo se Bharo (OCR)", h)
        self.assertIn('id="ocrBtn"', h)
        self.assertIn('id="ocrFile"', h)
        self.assertIn('accept="image/*"', h)
        self.assertIn('id="ocrStatus"', h)
        self.assertIn("OCR ne kya padha", h)

    def test_products_page_loads_tesseract_cdn(self):
        h = make_client().get("/products").get_data(as_text=True)
        self.assertIn(
            "https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js", h
        )

    def test_products_page_includes_ocr_script(self):
        h = make_client().get("/products").get_data(as_text=True)
        self.assertIn("parseLabelText", h)
        self.assertIn("initLabelOcr", h)
        # The barcode field is untouched by the OCR wiring.
        self.assertIn('name="barcode"', h)

    def test_ocr_not_on_quick_add_or_other_pages(self):
        # Scope: Products page only. The quick-add modal lives on the
        # same page but the OCR toolbar must appear exactly once, and
        # other pages (Orders) must not carry it.
        h = make_client().get("/products").get_data(as_text=True)
        self.assertEqual(h.count("Label Photo se Bharo (OCR)"), 1)
        h2 = make_client().get("/orders").get_data(as_text=True)
        self.assertNotIn("Label Photo se Bharo (OCR)", h2)

    def test_products_page_has_auto_add(self):
        # Auto-add: checkbox (checked by default) + hint next to the
        # OCR toolbar, the countdown note next to the Add Product
        # button, the Roko affordance, and the pure autoAddReady
        # function + the shared readiness check in the served page.
        h = make_client().get("/products").get_data(as_text=True)
        self.assertIn('id="autoAddChk" checked', h)
        self.assertIn("Auto-add: label photo ke baad product khud add ho jaye", h)
        self.assertIn("Sirf tab add hoga jab naam aur MRP (selling price) dono mil jayein", h)
        self.assertIn("Roko", h)
        self.assertIn('id="autoAddNote"', h)
        self.assertIn("// BEGIN autoAddReady", h)
        self.assertIn("// END autoAddReady", h)
        self.assertIn("window.__maybeAutoAdd", h)
        self.assertIn("Sab bhar gaya", h)
        self.assertIn("MRP nahi mila", h)
        # The auto-add submit is behind the countdown guard, and the
        # checkbox is on the Products page only.
        self.assertIn("autoAddSubmitted", h)
        h2 = make_client().get("/orders").get_data(as_text=True)
        self.assertNotIn('id="autoAddChk"', h2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
