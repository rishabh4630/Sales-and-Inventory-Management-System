"""OpenFoodFacts barcode lookup -- new route /api/product/openfoodfacts.

Network is MOCKED throughout: no test here depends on the real API.
Run: <venv python> test_openfoodfacts.py
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

WORK = tempfile.mkdtemp(prefix="off-test-")
shutil.copy(
    os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py"),
    os.path.join(WORK, "app.py"),
)
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

OFF_PRODUCT = {
    "status": 1,
    "product": {
        "product_name": "Nutella",
        "brands": "Ferrero",
        "image_url": "https://images.openfoodfacts.org/nutella.jpg",
        "categories": "Desserts, Spreads",
        "quantity": "750 g",
    },
}


class FakeResp:
    def __init__(self, status, payload):
        self.status = status
        self._payload = (
            payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
        )

    def read(self, n=-1):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def admin_client():
    db = sqlite3.connect(os.path.join(WORK, "inventory.db"))
    db.execute(
        "INSERT INTO users (name, email, role, created_on)"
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


class OffRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = admin_client()

    def test_found_full(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, OFF_PRODUCT)
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Nutella")
        self.assertEqual(j["brand"], "Ferrero")
        self.assertEqual(j["category"], "Desserts")
        self.assertEqual(j["quantity"], "750 g")
        self.assertIn("nutella.jpg", j["image"])
        self.assertEqual(j["code"], "3017620422003")

    def test_found_name_fallback_en(self):
        payload = {
            "status": 1,
            "product": {"product_name_en": "Milk Choco", "brands": "X"},
        }
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, payload)
        ):
            j = self.c.get(
                "/api/product/openfoodfacts?code=8901030895554"
            ).get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Milk Choco")

    def test_found_name_fallback_generic(self):
        payload = {
            "status": 1,
            "product": {"generic_name": "Biscuits", "brands": ""},
        }
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, payload)
        ):
            j = self.c.get(
                "/api/product/openfoodfacts?code=8901030895554"
            ).get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["name"], "Biscuits")
        self.assertEqual(j["brand"], "")
        self.assertEqual(j["category"], "")

    def test_not_found_status0(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, {"status": 0})
        ):
            r = self.c.get("/api/product/openfoodfacts?code=0000000000000")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_api_down_urlerror(self):
        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("no route"),
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_api_timeout(self):
        with mock.patch.object(
            urllib.request, "urlopen", side_effect=TimeoutError("slow")
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_non_200(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(500, {})
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_bad_json(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, "not json{")
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_status1_but_no_name(self):
        payload = {"status": 1, "product": {"brands": "X"}}
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, payload)
        ):
            r = self.c.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_helper_never_raises(self):
        # Direct helper call with a dead network must return None, not raise.
        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("down"),
        ):
            self.assertIsNone(appmod.openfoodfacts_lookup("3017620422003"))

    def test_invalid_codes_400(self):
        for bad in ["", "abc", "123", "1234567", "123456789012345",
                    "3017620422003x", "12 34", "P001", "30176-20422003"]:
            r = self.c.get("/api/product/openfoodfacts?code=" + bad)
            self.assertEqual(r.status_code, 400, "code=%r" % bad)
            self.assertFalse(r.get_json()["found"])

    def test_valid_lengths_accepted(self):
        with mock.patch.object(
            appmod, "openfoodfacts_lookup",
            return_value={"name": "X", "brand": "", "image": "", "category": ""},
        ):
            for good in ["12345678", "12345678901234"]:
                r = self.c.get("/api/product/openfoodfacts?code=" + good)
                self.assertEqual(r.status_code, 200, "code=%r" % good)
                self.assertTrue(r.get_json()["found"])

    def test_requires_login(self):
        # Role-based login since 2 Dec 2026: anonymous lookup -> /login.
        anon = appmod.app.test_client()
        r = anon.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_frontend_products_page(self):
        h = self.c.get("/products").get_data(as_text=True)
        self.assertIn("Online se dhoondho", h)
        self.assertIn("lookupOnline", h)
        self.assertIn("/api/product/openfoodfacts", h)
        self.assertIn("scanOffBtn", h)

    def test_frontend_orders_page(self):
        h = self.c.get("/orders").get_data(as_text=True)
        self.assertIn("Online se dhoondho", h)
        self.assertIn("lookupOnline", h)
        self.assertIn("/api/product/openfoodfacts", h)

    def test_prefill_name_and_code(self):
        h = self.c.get(
            "/products?new_code=3017620422003&new_name=Nutella"
        ).get_data(as_text=True)
        self.assertIn('value="Nutella"', h)
        self.assertIn('value="3017620422003"', h)

    def test_prefill_escapes_html(self):
        h = self.c.get("/products?new_name=%3Cscript%3E").get_data(as_text=True)
        self.assertIn('value="&lt;script&gt;"', h)

    def test_route_count(self):
        rules = list(appmod.app.url_map.iter_rules())
        self.assertEqual(len(rules), 82)


if __name__ == "__main__":
    unittest.main(verbosity=1)
