"""Regression suite -- recreated after the original 172-test files were
lost when /tmp vanished (29 Nov). Covers the same areas the original
suites covered: route inventory, login forms, auth gates, page smoke
tests, 1000-product seed, scanner by-code, UPI settings, returns,
expenses, GST report, Hindi toggle, sales estimate, stock audit, PWA,
invoice PDF, customers (new), and old-DB migration.

Run: <venv python> test_regression.py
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

WORK = tempfile.mkdtemp(prefix="regr-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402


def _db():
    # Long timeout: PDF routes hold a read connection open during the
    # slow WeasyPrint render; a 5s default would spuriously lock writers.
    return sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)


def make_client(admin=True):
    # Idempotent + lock-resilient: several tests/classes call this
    # in one process (INSERT OR IGNORE), and a slow WeasyPrint
    # render in an earlier test can hold a read lock on the DB
    # while this insert waits -- retry instead of failing.
    # admin=False inserts a REAL staff row: a stale user_id with no
    # DB row is anonymous now (redirects to /login), so the old
    # uid=999999 "staff view" no longer works.
    name, email, role = (
        ("Test Admin", "admin@test.local", "admin") if admin
        else ("Staff", "staff@test.local", "staff")
    )
    db = _db()
    for _attempt in range(120):
        try:
            db.execute(
                "INSERT OR IGNORE INTO users (name, email, role, created_on)"
                " VALUES (?,?,?,?)",
                (name, email, role, "2026-11-29"),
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
        "SELECT id FROM users WHERE email=?", (email,)
    ).fetchone()[0]
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = name
        s["user_email"] = email
    return c


def first_orderno():
    db = _db()
    row = db.execute(
        "SELECT orderno FROM customer_orders WHERE qty >= 1 ORDER BY orderno LIMIT 1"
    ).fetchone()
    db.close()
    return row[0]


class RouteInventoryTests(unittest.TestCase):
    def test_route_count_61(self):
        rules = list(appmod.app.url_map.iter_rules())
        self.assertEqual(len(rules), 82)

    def test_no_duplicate_rules(self):
        seen = set()
        for r in appmod.app.url_map.iter_rules():
            key = (r.rule, tuple(sorted(r.methods - {"HEAD", "OPTIONS"})))
            self.assertNotIn(key, seen, "duplicate route %s" % (key,))
            seen.add(key)

    def test_expected_endpoints_present(self):
        eps = {r.endpoint for r in appmod.app.url_map.iter_rules()}
        for ep in [
            "home", "products", "categories", "suppliers", "employees", "attendance",
            "employee_aadhar", "orders", "supplier_orders", "purchase", "deliveries", "search",
            "invoices", "invoice_view",
            "invoice_pdf", "reports", "gst_report", "customers", "backup",
            "activity", "notifications", "stock_history", "users",
            "product_by_code", "product_openfoodfacts", "audit_list",
            "audit_detail", "expenses", "returns", "settings", "manifest",
            "service_worker", "icon_192", "icon_512", "set_lang",
            "product_labels", "delivery_receipt", "assistant",
            "api_ai_chat", "api_ai_describe",
            "login", "logout", "register", "add_user", "set_user_password",
            "invoice_email", "send_offers", "email_log", "settings_test_email",
        ]:
            self.assertIn(ep, eps, "missing endpoint %s" % ep)


class LoginTests(unittest.TestCase):
    # Role-based login since 2 Dec 2026: /login and /logout exist, the
    # old Firebase auth route is gone, anonymous users are sent to /login.
    def test_login_logout_routes_exist(self):
        c = appmod.app.test_client()
        r = c.get("/login")
        self.assertEqual(r.status_code, 200)
        h = r.get_data(as_text=True)
        self.assertIn("Customer", h)
        self.assertIn("Shopkeeper", h)
        self.assertNotIn("Firebase", h)
        self.assertEqual(c.get("/logout").status_code, 302)
        # The old Firebase auth route is gone: anonymous users are sent
        # to /login before Flask would 404 (the login guard runs first).
        r = c.get("/auth/firebase")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_homepage_redirects_anonymous_to_login(self):
        c = appmod.app.test_client()
        r = c.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))


class AuthTests(unittest.TestCase):
    def test_pages_redirect_anonymous_to_login(self):
        anon = appmod.app.test_client()
        for path in ["/", "/products", "/invoices", "/reports/gst",
                     "/audit", "/settings", "/customers", "/expenses",
                     "/billing", "/users", "/profile"]:
            r = anon.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertTrue(r.headers["Location"].endswith("/login"), path)

    def test_openfoodfacts_requires_login(self):
        anon = appmod.app.test_client()
        r = anon.get("/api/product/openfoodfacts?code=3017620422003")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))


class NavigationTests(unittest.TestCase):
    def test_sidebar_and_topbar_without_valid_user(self):
        # Stale session: user_id set but no matching users row -- the
        # session is anonymous now, so /products redirects to /login.
        # The login page shows only Log in / Create an account links.
        stale = appmod.app.test_client()
        with stale.session_transaction() as sess:
            sess["user_id"] = 999999
            sess["user_name"] = "Ghost"
            sess["user_email"] = "ghost@test.local"
        r = stale.get("/products")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))
        h = stale.get("/products", follow_redirects=True).get_data(as_text=True)
        self.assertIn('href="/login"', h)
        self.assertIn('href="/register"', h)
        self.assertNotIn('<div class="user-chip">', h)
        self.assertNotIn('class="signout', h)

    def test_sidebar_active_section_highlight(self):
        c = make_client(admin=True)
        self.assertIn(
            'href="/orders" class="active"',
            c.get("/orders").get_data(as_text=True),
        )
        self.assertIn(
            'href="/" class="active"',
            c.get("/").get_data(as_text=True),
        )

    def test_user_chip_with_valid_user(self):
        c = make_client(admin=True)
        h = c.get("/products").get_data(as_text=True)
        self.assertIn('<div class="user-chip">', h)
        self.assertIn("Test Admin", h)
        # Signed-in users get a Log out link in the topbar now.
        self.assertIn('class="signout', h)
        self.assertIn('href="/logout"', h)

    def test_sidebar_links_redirect_anonymous_to_login(self):
        anon = appmod.app.test_client()
        for path in ["/", "/products", "/orders", "/customers"]:
            r = anon.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertTrue(r.headers["Location"].endswith("/login"), path)


class PageSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)
        cls.orderno = first_orderno()
        db = _db()
        cls.did = db.execute("SELECT id FROM deliveries LIMIT 1").fetchone()[0]
        db.close()

    def test_pages_200(self):
        paths = [
            "/", "/products", "/categories", "/suppliers", "/employees",
            "/orders", "/supplier-orders", "/purchase", "/deliveries",
            "/search", "/invoices", "/returns", "/expenses", "/reports",
            "/reports/gst", "/audit", "/settings", "/notifications",
            "/activity", "/customers", "/backup", "/stock-history",
            "/users", "/profile", "/products/labels", "/products/import",
            "/search?q=bulb", "/invoice/%s" % self.orderno,
            "/delivery/%s/receipt" % self.did,
        ]
        for p in paths:
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)

    def test_csv_exports_200(self):
        for p in ["/orders/export.csv", "/reports/export/csv",
                  "/reports/gst/export.csv"]:
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)

    def test_dashboard_estimate_card(self):
        h = self.c.get("/").get_data(as_text=True)
        self.assertIn("Next 7 days estimate", h)

    def test_dashboard_kpis(self):
        h = self.c.get("/").get_data(as_text=True)
        for marker in ["1000 products", "Total Revenue", "Low Stock"]:
            self.assertIn(marker, h, marker)


class SeedTests(unittest.TestCase):
    def test_1000_products(self):
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        self.assertEqual(n, 1000)
        codes = [r[0] for r in db.execute("SELECT p_id FROM products")]
        self.assertEqual(len(set(codes)), 1000)
        self.assertIn("P001", codes)
        self.assertIn("P029", codes)
        self.assertIn("P1000", codes)
        bad = db.execute(
            "SELECT COUNT(*) FROM products WHERE price >= sprice"
        ).fetchone()[0]
        self.assertEqual(bad, 0, "every product must cost less than it sells for")
        out = db.execute("SELECT COUNT(*) FROM products WHERE qty <= 0").fetchone()[0]
        low = db.execute(
            "SELECT COUNT(*) FROM products WHERE qty > 0 AND qty < 10"
        ).fetchone()[0]
        self.assertEqual(out, 18)
        self.assertEqual(low, 76)
        db.close()


class ByCodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = make_client(admin=True)
        cls.staff = make_client(admin=False)

    def test_found(self):
        r = self.admin.get("/api/product/by-code?code=P001")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["found"])
        self.assertEqual(j["code"], "P001")
        self.assertIn("product", j)

    def test_not_found_404(self):
        r = self.admin.get("/api/product/by-code?code=NOPE123")
        self.assertEqual(r.status_code, 404)
        self.assertFalse(r.get_json()["found"])

    def test_staff_no_cost(self):
        j = self.staff.get("/api/product/by-code?code=P001").get_json()
        self.assertNotIn("cost", j)
        self.assertNotIn("cost", j["product"])

    def test_admin_sees_cost(self):
        j = self.admin.get("/api/product/by-code?code=P001").get_json()
        self.assertIn("cost", j["product"])


class ScannerUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_products_scan_ui(self):
        h = self.c.get("/products").get_data(as_text=True)
        for marker in ["Scan Barcode", "html5-qrcode", "scanModal",
                       "scanLookupBtn", "Online se dhoondho"]:
            self.assertIn(marker, h, marker)

    def test_orders_scan_ui(self):
        h = self.c.get("/orders").get_data(as_text=True)
        for marker in ["Scan Barcode", "html5-qrcode", "scanModal",
                       "Online se dhoondho"]:
            self.assertIn(marker, h, marker)


class AutocompleteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)
        cls.html = cls.c.get("/orders").get_data(as_text=True)
        m = re.search(r"var PRODS = (\[.*?\]);", cls.html, re.S)
        assert m, "embedded product JSON not found"
        cls.prods = json.loads(m.group(1))
        sm = re.search(
            r"<script>\n(\(function \(\) \{\n  var input = document\.getElementById\('prodSearch'\);.*?\n\}\)\(\);)\n</script>",
            cls.html, re.S,
        )
        cls.script = sm.group(1) if sm else ""  # inner JS only, no <script> tags

    def test_search_input_and_hidden_field(self):
        self.assertIn('id="prodSearch"', self.html)
        self.assertIn('placeholder="Search product by name or code', self.html)
        self.assertIn('type="hidden" name="p_id" id="prodId"', self.html)
        self.assertIn('id="prodSuggest"', self.html)

    def test_no_plain_product_dropdown(self):
        self.assertNotIn('<select name="p_id"', self.html)

    def test_embedded_json_1000_items(self):
        self.assertEqual(len(self.prods), 1000)
        by_id = {p["id"]: p for p in self.prods}
        self.assertEqual(by_id["P001"]["name"], "LED Bulb 9W")
        self.assertEqual(by_id["P001"]["stock"], 45)
        for p in self.prods:
            self.assertEqual(set(p.keys()), {"id", "name", "stock"})

    def test_filter_matches_name_or_code(self):
        # Same algorithm as the page JS: case-insensitive substring
        # on name or code, max 8 results.
        def suggest(q):
            q = q.strip().lower()
            if not q:
                return []
            return [p for p in self.prods
                    if q in p["name"].lower() or q in p["id"].lower()][:8]

        hits = suggest("bulb")
        self.assertTrue(any(p["id"] == "P001" for p in hits))
        self.assertLessEqual(len(hits), 8)
        self.assertTrue(any(p["id"] == "P001" for p in suggest("p001")))
        self.assertTrue(any(p["id"] == "P001" for p in suggest("LED BULB")))
        self.assertEqual(suggest("zzzqqq-no-such-product"), [])

    def test_js_parses_in_node(self):
        if not shutil.which("node"):
            self.skipTest("node not available")
        self.assertTrue(self.script, "autocomplete script not found in page")
        with tempfile.NamedTemporaryFile(
            "w", suffix=".js", delete=False
        ) as f:
            f.write(self.script)
            path = f.name
        try:
            proc = subprocess.run(
                ["node", "--check", path], capture_output=True, text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
        finally:
            os.unlink(path)

    def test_scanner_sets_hidden_field(self):
        self.assertIn("getElementById('prodId')", self.html)
        self.assertIn("getElementById('prodSearch')", self.html)

    def test_order_valid_pid_still_works(self):
        r = self.c.post("/orders", data={
            "c_name": "Auto Test", "p_id": "P001", "qty": "1", "discount": "0",
        })
        self.assertEqual(r.status_code, 302)

    def test_order_missing_or_bogus_pid_rejected(self):
        for bad in ["", "NOPE123"]:
            r = self.c.post("/orders", data={
                "c_name": "Auto Test", "p_id": bad, "qty": "1", "discount": "0",
            }, follow_redirects=True)
            self.assertEqual(r.status_code, 200)
            self.assertIn("Choose a valid product", r.get_data(as_text=True))


class UpiSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)
        cls.orderno = first_orderno()

    def test_settings_page_has_upi(self):
        h = self.c.get("/settings").get_data(as_text=True)
        self.assertIn("UPI", h)
        self.assertIn('name="upi_id"', h)

    def test_set_upi_id_then_invoice_shows_upi_link(self):
        r = self.c.post("/settings", data={
            "upi_id": "testshop@okhdfc", "shop_name": "Test Shop",
        })
        self.assertEqual(r.status_code, 302)
        h = self.c.get("/settings").get_data(as_text=True)
        self.assertIn("testshop@okhdfc", h)
        inv = self.c.get("/invoice/%s" % self.orderno).get_data(as_text=True)
        self.assertIn("upi://pay", inv)

    def test_invalid_upi_id_rejected(self):
        r = self.c.post("/settings", data={
            "upi_id": "no-at-sign", "shop_name": "Test Shop",
        })
        self.assertEqual(r.status_code, 302)
        h = self.c.get("/settings").get_data(as_text=True)
        self.assertNotIn("Payment QR is ON", h)


class ReturnsTests(unittest.TestCase):
    def test_return_restocks(self):
        c = make_client(admin=True)
        orderno = first_orderno()
        db = _db()
        pname = db.execute(
            "SELECT p_name FROM customer_orders WHERE orderno=?", (orderno,)
        ).fetchone()[0]
        before = db.execute(
            "SELECT qty FROM products WHERE p_name=?", (pname,)
        ).fetchone()[0]
        db.close()
        r = c.post("/returns", data={
            "orderno": orderno, "qty": "1", "reason": "test return",
        })
        self.assertEqual(r.status_code, 302)
        h = c.get("/returns").get_data(as_text=True)
        self.assertIn(orderno, h)
        self.assertIn("test return", h)
        db = _db()
        after = db.execute(
            "SELECT qty FROM products WHERE p_name=?", (pname,)
        ).fetchone()[0]
        db.close()
        self.assertEqual(after, before + 1)


class ExpensesTests(unittest.TestCase):
    def test_record_expense(self):
        c = make_client(admin=True)
        r = c.post("/expenses", data={
            "category": "Rent", "amount": "5000", "note": "test rent",
            "exp_date": "2026-11-29",
        })
        self.assertEqual(r.status_code, 302)
        h = c.get("/expenses").get_data(as_text=True)
        self.assertIn("5,000", h)
        self.assertIn("test rent", h)


class GstTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_gst_report(self):
        h = self.c.get("/reports/gst").get_data(as_text=True)
        self.assertIn("CGST", h)
        self.assertIn("SGST", h)

    def test_reports_pdf_200(self):
        r = self.c.get("/reports/export/pdf")
        self.assertEqual(r.status_code, 200)


class HindiTests(unittest.TestCase):
    def test_hindi_toggle(self):
        c = make_client(admin=True)
        r = c.get("/lang/hi")
        self.assertEqual(r.status_code, 302)
        h = c.get("/").get_data(as_text=True)
        self.assertIn("बिक्री", h)
        c.get("/lang/en")
        h2 = c.get("/").get_data(as_text=True)
        self.assertNotIn("बिक्री", h2)


class AuditTests(unittest.TestCase):
    def test_audit_flow(self):
        c = make_client(admin=True)
        self.assertIn("Start a New Audit", c.get("/audit").get_data(as_text=True))
        r = c.post("/audit", data={"note": "test audit"})
        self.assertEqual(r.status_code, 302)
        db = _db()
        aid = db.execute(
            "SELECT id FROM audit_sessions ORDER BY id DESC LIMIT 1"
        ).fetchone()[0]
        db.close()
        self.assertEqual(c.get("/audit/%d" % aid).status_code, 200)
        # by-code nested product shape (audit contract)
        j = c.get("/api/product/by-code?code=P001").get_json()
        self.assertIn("product", j)
        self.assertEqual(j["product"]["code"], "P001")


class PwaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = make_client(admin=True)

    def test_manifest(self):
        r = self.c.get("/manifest.json")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Sales & Inventory", r.get_data(as_text=True))

    def test_service_worker(self):
        self.assertEqual(self.c.get("/sw.js").status_code, 200)

    def test_icons(self):
        self.assertEqual(self.c.get("/icon-192.png").status_code, 200)
        self.assertEqual(self.c.get("/icon-512.png").status_code, 200)


class InvoicePdfTests(unittest.TestCase):
    def test_invoice_pdf_200(self):
        c = make_client(admin=True)
        orderno = first_orderno()
        r = c.get("/invoice/%s/pdf" % orderno)
        self.assertEqual(r.status_code, 200)
        self.assertIn("pdf", r.headers.get("Content-Type", ""))


class CustomersTests(unittest.TestCase):
    def test_add_customer_happy_path(self):
        c = make_client(admin=True)
        self.assertIn("Add Customer", c.get("/customers").get_data(as_text=True))
        r = c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "Ramesh Kumar",
            "phone": "9876543210", "address": "Lucknow",
        })
        self.assertEqual(r.status_code, 302)
        db = _db()
        row = db.execute(
            "SELECT name, phone, address FROM customers WHERE name=?",
            ("Ramesh Kumar",),
        ).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[1], "9876543210")
        self.assertEqual(row[2], "Lucknow")

    def test_add_customer_duplicate_graceful(self):
        c = make_client(admin=True)
        c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "Sita Devi",
        })
        r = c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "sita devi",
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("pehle se hai", r.get_data(as_text=True))
        db = _db()
        n = db.execute(
            "SELECT COUNT(*) FROM customers WHERE UPPER(name)=UPPER(?)",
            ("Sita Devi",),
        ).fetchone()[0]
        db.close()
        self.assertEqual(n, 1)

    def test_add_customer_empty_name(self):
        c = make_client(admin=True)
        r = c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "   ",
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("naam bharna zaroori hai", r.get_data(as_text=True))

    def test_new_customer_in_payment_dropdown(self):
        c = make_client(admin=True)
        c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "Geeta Sharma",
        })
        h = c.get("/customers").get_data(as_text=True)
        self.assertIn("<option>Geeta Sharma</option>", h)

    def test_orders_datalist_and_free_text_order(self):
        c = make_client(admin=True)
        c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "Mohan Lal",
        })
        h = c.get("/orders").get_data(as_text=True)
        self.assertIn('list="customerList"', h)
        self.assertIn("<option value=\"Mohan Lal\">", h)
        # Free-text new name still places an order exactly as before.
        db = _db()
        p = db.execute(
            "SELECT p_id FROM products WHERE qty > 5 LIMIT 1"
        ).fetchone()[0]
        db.close()
        r = c.post("/orders", data={
            "c_name": "Bilkul Naya Naam", "p_id": p, "qty": "1",
            "discount": "0",
        })
        self.assertEqual(r.status_code, 302)
        db = _db()
        row = db.execute(
            "SELECT c_name FROM customer_orders WHERE c_name=?",
            ("Bilkul Naya Naam",),
        ).fetchone()
        db.close()
        self.assertIsNotNone(row)

    def test_payment_still_works(self):
        c = make_client(admin=True)
        orderno = first_orderno()
        db = _db()
        cname = db.execute(
            "SELECT c_name FROM customer_orders WHERE orderno=?", (orderno,)
        ).fetchone()[0]
        db.close()
        r = c.post("/customers", data={
            "c_name": cname, "amount": "100", "method": "Cash",
            "pay_date": "2026-11-29",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn(cname, c.get("/customers").get_data(as_text=True))


class MigrationTests(unittest.TestCase):
    def test_old_db_keeps_29_products_no_reseed(self):
        helper = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "migrate_check.py"
        )
        if not os.path.exists(helper):
            helper = os.path.expanduser(
                "~/workspace/sales-openfoodfacts/migrate_check.py"
            )
        proc = subprocess.run(
            [sys.executable, helper, APP_SRC],
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("MIGRATION-OK", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=1)
