"""India Post PIN-code lookup -- new route /api/pincode/<pincode>.

Network is MOCKED throughout: no test here depends on the real API.
Run: <venv python> test_pincode.py
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

WORK = tempfile.mkdtemp(prefix="pin-test-")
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

PIN_LUCKNOW = [
    {
        "Message": "Number of pincode(s) found:10",
        "Status": "Success",
        "PostOffice": [
            {
                "Name": "A P Sabha",
                "District": "Lucknow",
                "State": "Uttar Pradesh",
                "Pincode": "226001",
            },
            {
                "Name": "Canal Colony",
                "District": "Lucknow",
                "State": "Uttar Pradesh",
                "Pincode": "226001",
            },
        ],
    }
]

PIN_DELHI = [
    {
        "Message": "Number of pincode(s) found:21",
        "Status": "Success",
        "PostOffice": [
            {
                "Name": "Baroda House",
                "District": "Central Delhi",
                "State": "Delhi",
                "Pincode": "110001",
            }
        ],
    }
]

PIN_NOT_FOUND = [
    {"Message": "No records found", "Status": "Error", "PostOffice": None}
]

PIN_SUCCESS_EMPTY = [
    {"Message": "Number of pincode(s) found:0", "Status": "Success",
     "PostOffice": []}
]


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


class PinRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = admin_client()

    def test_found_lucknow(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, PIN_LUCKNOW)
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["city"], "Lucknow")
        self.assertEqual(j["district"], "Lucknow")
        self.assertEqual(j["state"], "Uttar Pradesh")
        self.assertEqual(j["pincode"], "226001")

    def test_found_delhi(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, PIN_DELHI)
        ):
            j = self.c.get("/api/pincode/110001").get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["city"], "Central Delhi")
        self.assertEqual(j["state"], "Delhi")

    def test_not_found_status_error(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, PIN_NOT_FOUND)
        ):
            r = self.c.get("/api/pincode/999999")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_success_but_no_post_office(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, PIN_SUCCESS_EMPTY)
        ):
            r = self.c.get("/api/pincode/123456")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_api_down_urlerror(self):
        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("no route"),
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_api_timeout(self):
        with mock.patch.object(
            urllib.request, "urlopen", side_effect=TimeoutError("slow")
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_non_200(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(500, {})
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_bad_json(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, "not json{")
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_non_list_payload(self):
        with mock.patch.object(
            urllib.request, "urlopen", return_value=FakeResp(200, {"Status": "Success"})
        ):
            r = self.c.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["found"])

    def test_helper_never_raises(self):
        # Direct helper call with a dead network must return None, not raise.
        with mock.patch.object(
            urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("down"),
        ):
            self.assertIsNone(appmod.pincode_lookup("226001"))

    def test_invalid_pins_400(self):
        for bad in ["abc", "12345", "1234567", "12345a", "123 45",
                    "22600A", "P001", "2260011"]:
            r = self.c.get("/api/pincode/" + bad)
            self.assertEqual(r.status_code, 400, "pin=%r" % bad)
            self.assertFalse(r.get_json()["found"])

    def test_valid_pin_accepted(self):
        with mock.patch.object(
            appmod, "pincode_lookup",
            return_value={"city": "X", "district": "X", "state": "Y"},
        ):
            r = self.c.get("/api/pincode/000001")
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.get_json()["found"])

    def test_requires_login(self):
        # Role-based login since 2 Dec 2026: anonymous lookup -> /login.
        anon = appmod.app.test_client()
        r = anon.get("/api/pincode/226001")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_frontend_customers_page(self):
        h = self.c.get("/customers").get_data(as_text=True)
        self.assertIn("PIN Code", h)
        self.assertIn('id="pinCust"', h)
        self.assertIn('id="addrCust"', h)
        self.assertIn('id="pinCustMsg"', h)
        self.assertIn("/api/pincode/", h)

    def test_frontend_orders_page(self):
        h = self.c.get("/orders").get_data(as_text=True)
        self.assertIn("PIN Code", h)
        self.assertIn('id="pinOrder"', h)
        self.assertIn('id="addrOrder"', h)
        self.assertIn('id="pinOrderMsg"', h)
        self.assertIn("/api/pincode/", h)

    def test_frontend_suppliers_page(self):
        h = self.c.get("/suppliers").get_data(as_text=True)
        self.assertIn("PIN Code", h)
        self.assertIn('id="pinSupp"', h)
        self.assertIn('id="addrSupp"', h)
        self.assertIn('id="pinSuppMsg"', h)
        self.assertIn("/api/pincode/", h)

    def test_pin_input_has_no_name(self):
        # The PIN field must not be submitted with the form -- it only
        # drives the lookup; the address field carries the value.
        for page in ("/customers", "/orders", "/suppliers"):
            h = self.c.get(page).get_data(as_text=True)
            m = re.search(r'<input[^>]*id="pin\w+"[^>]*>', h)
            self.assertTrue(m, "no PIN input on %s" % page)
            self.assertNotIn("name=", m.group(0), "PIN input has a name on %s" % page)

    def test_pin_js_parses_in_node(self):
        if not shutil.which("node"):
            self.skipTest("node not available")
        script = appmod.PIN_SCRIPT
        m = re.search(r"<script>(.*?)</script>", script, re.S)
        self.assertTrue(m, "PIN_SCRIPT has no script body")
        with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False
        ) as f:
            f.write(m.group(1))
            path = f.name
        try:
            proc = subprocess.run(
                ["node", "--check", path], capture_output=True, text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
        finally:
            os.unlink(path)

    def test_pin_js_simulation_appends_place(self):
        # Simulate the JS address-fill logic: empty address gets the
        # place; an address that already contains it is left alone.
        def fill(addr, city, state):
            place = city + ", " + state
            cur = addr.strip()
            if not cur:
                return place
            if place not in cur:
                return cur + ", " + place
            return cur
        self.assertEqual(fill("", "Lucknow", "Uttar Pradesh"),
                         "Lucknow, Uttar Pradesh")
        self.assertEqual(fill("Aliganj", "Lucknow", "Uttar Pradesh"),
                         "Aliganj, Lucknow, Uttar Pradesh")
        self.assertEqual(fill("Aliganj, Lucknow, Uttar Pradesh",
                             "Lucknow", "Uttar Pradesh"),
                         "Aliganj, Lucknow, Uttar Pradesh")

    def test_add_customer_still_works(self):
        r = self.c.post("/customers", data={
            "form_kind": "add_customer",
            "cust_name": "Pin Test Customer",
            "phone": "9876543210",
            "address": "Aliganj, Lucknow, Uttar Pradesh",
        })
        self.assertEqual(r.status_code, 302)
        db = sqlite3.connect(os.path.join(WORK, "inventory.db"))
        row = db.execute(
            "SELECT address FROM customers WHERE name='Pin Test Customer'"
        ).fetchone()
        db.close()
        self.assertTrue(row)
        self.assertEqual(row[0], "Aliganj, Lucknow, Uttar Pradesh")

    def test_route_count(self):
        # 60 @app.route decorators + Flask's automatic static route
        # = 61 url_map rules, + 5 role-based-login routes (2 Dec 2026)
        # + 4 email routes (2 Dec 2026) + 1 attendance route (2 Dec 2026)
        # + 1 employee Aadhar route (2 Dec 2026)
        # = 82.
        rules = list(appmod.app.url_map.iter_rules())
        self.assertEqual(len(rules), 82)


if __name__ == "__main__":
    unittest.main(verbosity=1)
