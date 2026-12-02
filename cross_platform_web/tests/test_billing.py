"""Billing (POS) suite -- mall-counter flow: customer name + phone, then
products by scan/search into a cart (same product twice merges qty), then
Generate Bill. Covers validation (empty bill / missing name / bad product /
over-stock / bad discount all create NOTHING), success paths (1-product,
multi-product with GST math, duplicate p_id merged server-side), new
customer auto-save, invoice listing all lines, single-product invoice
unchanged, billing-page JS (node --check), and old-DB migration of
customer_orders from the orderno-PK schema to the new id-PK schema.

Run: <venv python> test_billing.py
"""
import base64
import io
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
import urllib.error
from unittest import mock

WORK = tempfile.mkdtemp(prefix="billing-test-")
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
    db = _db()
    if admin:
        # Idempotent + lock-resilient: several tests/classes call this
        # in one process (INSERT OR IGNORE), and a slow WeasyPrint
        # render in an earlier test can hold a read lock on the DB
        # while this insert waits -- retry instead of failing.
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
        uid = 999999  # no such user row -> not admin (staff view)
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin" if admin else "Staff"
        s["user_email"] = "admin@test.local" if admin else "staff@test.local"
    return c


def _orders_count():
    db = _db()
    n = db.execute("SELECT COUNT(*) FROM customer_orders").fetchone()[0]
    db.close()
    return n


def _stock(pid):
    db = _db()
    row = db.execute("SELECT qty, sprice, p_name FROM products WHERE p_id=?", (pid,)).fetchone()
    db.close()
    return row  # (qty, sprice, p_name)


def _set_stock(pid, qty):
    db = _db()
    db.execute("UPDATE products SET qty=? WHERE p_id=?", (qty, pid))
    db.commit()
    db.close()


def _order_rows(orderno):
    db = _db()
    rows = db.execute(
        "SELECT p_name, price, qty, discount FROM customer_orders WHERE orderno=? ORDER BY id",
        (orderno,),
    ).fetchall()
    db.close()
    return rows


def post_bill(c, lines, name="Bill Test", phone="98765 43210", discount="0", method="Cash", email=None):
    """lines: list of (p_id, qty). Posts the same shape the billing page's
    cart sends (one p_id + qty pair per cart line)."""
    data = {"c_name": name, "phone_no": phone, "discount": discount, "method": method}
    if email is not None:
        data["email"] = email
    # Flask test client: pass lists for repeated fields.
    data["p_id"] = [p for p, _ in lines]
    data["qty"] = [str(q) for _, q in lines]
    return c.post("/billing", data=data)


# --- Auto-email test doubles (same pattern as test_brevo.py) -----------
BREVO_KEY = "xkeysib-test-dummy"


def email_log_rows(kind=None):
    db = _db()
    db.row_factory = sqlite3.Row
    if kind:
        rows = db.execute("SELECT * FROM email_log WHERE kind=? ORDER BY id", (kind,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM email_log ORDER BY id").fetchall()
    db.close()
    return rows


def configure_brevo(sender="shop@test.local", key=BREVO_KEY, sender_name="Test Shop"):
    db = _db()
    for k, v in [("brevo_api_key", key), ("smtp_sender", sender),
                 ("smtp_sender_name", sender_name)]:
        appmod.set_setting(db, k, v)
    db.commit()
    db.close()


def clear_brevo():
    db = _db()
    appmod.set_setting(db, "brevo_api_key", "")
    db.commit()
    db.close()


def configure_smtp(security="starttls", port="587", password="SmtpPass123"):
    db = _db()
    for key, val in [
        ("smtp_host", "smtp.test.local"),
        ("smtp_port", port),
        ("smtp_user", "shop@test.local"),
        ("smtp_password", password),
        ("smtp_security", security),
        ("smtp_sender", "shop@test.local"),
        ("smtp_sender_name", "Test Shop"),
    ]:
        appmod.set_setting(db, key, val)
    db.commit()
    db.close()


def clear_smtp_config():
    db = _db()
    for key in ("smtp_host", "smtp_port", "smtp_user", "smtp_password",
                "smtp_security", "smtp_sender", "smtp_sender_name"):
        appmod.set_setting(db, key, "")
    db.commit()
    db.close()


def clear_all_email_config():
    clear_brevo()
    clear_smtp_config()


class FakeSMTP:
    """Records connections; never touches the network."""
    instances = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.sent = []
        self.tls_started = False
        self.login_args = None
        type(self).instances.append(self)

    def ehlo(self):
        return (250, b"OK")

    def starttls(self):
        self.tls_started = True
        return (220, b"OK")

    def login(self, user, password):
        self.login_args = (user, password)
        return (235, b"OK")

    def send_message(self, msg):
        self.sent.append(msg)
        return {}

    def quit(self):
        return (221, b"OK")


class FakeSMTPSSL(FakeSMTP):
    instances = []


def patch_smtp(smtp_cls=FakeSMTP, ssl_cls=FakeSMTPSSL):
    return (mock.patch.object(appmod.smtplib, "SMTP", smtp_cls),
            mock.patch.object(appmod.smtplib, "SMTP_SSL", ssl_cls))


class FakeBrevoResponse:
    """Minimal urlopen response: status + JSON body, context-manager."""
    def __init__(self, status=201, body=b'{"messageId":"test-message-id"}'):
        self._status = status
        self._body = body

    def getcode(self):
        return self._status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeBrevo:
    """Records urlopen calls; returns canned Brevo responses. Set the
    class attrs per test: status/body for every call, or `error` to
    raise every call."""
    calls = []
    status = 201
    body = b'{"messageId":"test-message-id"}'
    error = None

    def __call__(self, request, timeout=None):
        type(self).calls.append((request, timeout))
        if type(self).error is not None:
            raise type(self).error
        return FakeBrevoResponse(type(self).status, type(self).body)

    @classmethod
    def reset(cls, status=201, body=b'{"messageId":"test-message-id"}', error=None):
        cls.calls = []
        cls.status = status
        cls.body = body
        cls.error = error


def patch_brevo():
    return mock.patch.object(appmod.urllib.request, "urlopen", FakeBrevo())


def brevo_http_error(code, body):
    return urllib.error.HTTPError(
        "https://api.brevo.com/v3/smtp/email", code, "Error", {},
        io.BytesIO(body))


def last_payload():
    """(Request, parsed JSON body) of the most recent Brevo call."""
    req, _timeout = FakeBrevo.calls[-1]
    return req, json.loads(req.data)


class BillingRouteTests(unittest.TestCase):
    def test_route_inventory_has_billing(self):
        rules = [str(r) for r in appmod.app.url_map.iter_rules()]
        self.assertEqual(len(rules), 80, "80 url_map rules expected")
        self.assertIn("/billing", rules)
        endpoints = {r.endpoint for r in appmod.app.url_map.iter_rules()}
        self.assertIn("billing", endpoints)

    def test_anonymous_get_redirects_to_login(self):
        # Role-based login since 2 Dec 2026: anonymous billing -> /login.
        r = appmod.app.test_client().get("/billing")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_anonymous_post_redirects_to_login(self):
        r = appmod.app.test_client().post("/billing", data={
            "c_name": "X", "p_id": "P001", "qty": "1", "discount": "0",
        })
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_page_renders(self):
        c = make_client()
        h = c.get("/billing").get_data(as_text=True)
        self.assertEqual(c.get("/billing").status_code, 200)
        for needle in [
            "<h2>Billing</h2>",
            "Generate Bill",
            "Customer Name",
            "Phone",
            "Search Product",
            "Scan Barcode",
            "Bill Summary",
            "CGST @ 9%",
            "SGST @ 9%",
            "billSearch",
            "billCartBody",
            "billFormError",
            "billCustomerList",
            "__billingAddProduct",  # scan hook + billing JS define it
            'href="/billing" class="active"',
            "scanModal",
            "data-scan-open",
        ]:
            self.assertIn(needle, h, "missing on /billing: %s" % needle)
        # Product JSON is embedded for the autocomplete (id/name/stock/price).
        m = re.search(r"var PRODS = (\[.*?\]);", h, re.S)
        self.assertIsNotNone(m, "PRODS JSON missing")
        prods = json.loads(m.group(1))
        self.assertGreaterEqual(len(prods), 500)
        self.assertEqual({"id", "name", "stock", "price"}, set(prods[0].keys()))
        # Customer datalist options are present (seed customers exist).
        self.assertIn("<option value=", h)

    def test_billing_script_passes_node_check(self):
        c = make_client()
        h = c.get("/billing").get_data(as_text=True)
        scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
        bill_js = [s for s in scripts if "billSearch" in s]
        self.assertEqual(len(bill_js), 1, "exactly one billing script block expected")
        js_path = os.path.join(WORK, "billing-page.js")
        with open(js_path, "w") as f:
            f.write(bill_js[0])
        r = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "node --check failed: %s" % r.stderr)
        # Merge logic: same product twice must add qty, never a second line.
        self.assertIn("if (line) {", bill_js[0])
        self.assertIn("line.qty += 1", bill_js[0])
        self.assertIn("data-inc", bill_js[0])
        self.assertIn("data-dec", bill_js[0])
        self.assertIn("data-del", bill_js[0])


def _upi_json_from_page(h):
    m = re.search(r"var UPI = (\{.*?\});", h, re.S)
    assert m is not None, "UPI JSON missing on /billing"
    return json.loads(m.group(1))


class BillingUpiQrTests(unittest.TestCase):
    """Bill Summary UPI QR: shown only for UPI or QR method with a saved UPI
    ID; hint instead when no UPI ID is saved."""

    def setUp(self):
        db = _db()
        self._prev_upi = appmod.get_setting(db, "upi_id")
        self._prev_shop = appmod.get_setting(db, "shop_name")
        db.close()
        self.c = make_client()

    def tearDown(self):
        db = _db()
        for key, prev in (("upi_id", self._prev_upi),
                          ("shop_name", self._prev_shop)):
            if prev:
                appmod.set_setting(db, key, prev)
            else:
                db.execute("DELETE FROM settings WHERE key=?", (key,))
        db.commit()
        db.close()

    def _set_upi(self, upi_id, shop_name="Test Shop"):
        db = _db()
        appmod.set_setting(db, "upi_id", upi_id)
        appmod.set_setting(db, "shop_name", shop_name)
        db.commit()
        db.close()

    def test_qr_block_present_with_upi_id(self):
        self._set_upi("shop@okhdfcbank")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertEqual(self.c.get("/billing").status_code, 200)
        for needle in [
            'id="billMethod"',  # payment-method select has an id for the JS
            'id="billUpiQrBlock"',
            'id="billUpiQr"',
            'id="billUpiQrText"',
            'id="billUpiQrHint"',
            "UPI ID Settings mein daalein",  # hint text (hidden until needed)
            "updateUpiQr",  # the QR refresh function
            "upi://pay?pa=",  # UPI-link builder
            "encodeURIComponent",
            "new QRCode",
        ]:
            self.assertIn(needle, h, "missing on /billing: %s" % needle)
        upi = _upi_json_from_page(h)
        self.assertEqual(upi["upi_id"], "shop@okhdfcbank")
        self.assertEqual(upi["shop_name"], "Test Shop")

    def test_qr_hint_without_upi_id(self):
        self._set_upi("")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertEqual(self.c.get("/billing").status_code, 200)
        # Hint is rendered; the embedded UPI data carries no UPI ID, so
        # no QR can be built for one.
        self.assertIn("UPI ID Settings mein daalein", h)
        self.assertIn('id="billUpiQrHint"', h)
        upi = _upi_json_from_page(h)
        self.assertEqual(upi["upi_id"], "")

    def test_qr_js_tracks_live_total_and_method(self):
        self._set_upi("shop@okhdfcbank")
        h = self.c.get("/billing").get_data(as_text=True)
        scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
        bill_js = [s for s in scripts if "billSearch" in s]
        self.assertEqual(len(bill_js), 1)
        js = bill_js[0]
        # QR refreshes from totals() (cart/qty/discount changes) and on
        # payment-method change; amount is 2-decimal like the invoice.
        self.assertIn("updateUpiQr(total);", js)
        self.assertIn("methodSelect.addEventListener('change'", js)
        self.assertIn("&am=' + Number(total).toFixed(2) + '&cu=INR'", js)
        self.assertIn("correctLevel: QRCode.CorrectLevel.M", js)
        # No-QRCode fallback shows the UPI ID + amount as plain text.
        self.assertIn("if (!window.QRCode)", js)


class BillingQrMethodTests(unittest.TestCase):
    """QR as its own payment method: billing select + validation + the
    same UPI QR shown for QR as for UPI, Record Payment accepts QR."""

    def setUp(self):
        db = _db()
        self._prev_upi = appmod.get_setting(db, "upi_id")
        self._prev_shop = appmod.get_setting(db, "shop_name")
        db.close()
        self.c = make_client()
        _set_stock("P001", 10)

    def tearDown(self):
        db = _db()
        for key, prev in (("upi_id", self._prev_upi),
                          ("shop_name", self._prev_shop)):
            if prev:
                appmod.set_setting(db, key, prev)
            else:
                db.execute("DELETE FROM settings WHERE key=?", (key,))
        db.commit()
        db.close()

    def _set_upi(self, upi_id, shop_name="Test Shop"):
        db = _db()
        appmod.set_setting(db, "upi_id", upi_id)
        appmod.set_setting(db, "shop_name", shop_name)
        db.commit()
        db.close()

    def _bill_js(self):
        h = self.c.get("/billing").get_data(as_text=True)
        scripts = re.findall(r"<script>(.*?)</script>", h, re.S)
        bill_js = [s for s in scripts if "billSearch" in s]
        self.assertEqual(len(bill_js), 1)
        return h, bill_js[0]

    def test_billing_select_has_qr_option_in_order(self):
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertEqual(self.c.get("/billing").status_code, 200)
        m = re.search(r'<select name="method" id="billMethod">(.*?)</select>', h, re.S)
        self.assertIsNotNone(m, "billMethod select missing")
        opts = re.findall(r"<option>(.*?)</option>", m.group(1))
        self.assertEqual(opts, ["Cash", "UPI", "QR", "Card"])

    def test_qr_bill_saves_with_method_qr(self):
        r = post_bill(self.c, [("P001", 1)], name="QR Bill Test", method="QR")
        self.assertEqual(r.status_code, 302)
        orderno = r.headers["Location"].rsplit("/", 1)[-1]
        db = _db()
        row = db.execute(
            "SELECT method FROM payments WHERE orderno=? ORDER BY id DESC LIMIT 1",
            (orderno,)).fetchone()
        db.close()
        self.assertIsNotNone(row, "no payment row for QR bill %s" % orderno)
        self.assertEqual(row[0], "QR")

    def test_qr_bill_invoice_shows_same_upi_qr(self):
        self._set_upi("shop@okhdfcbank")
        _, price, _name = _stock("P001")
        r = post_bill(self.c, [("P001", 2)], name="QR Invoice Test", method="QR")
        self.assertEqual(r.status_code, 302)
        orderno = r.headers["Location"].rsplit("/", 1)[-1]
        math = appmod._invoice_math(price, 2, 0.0)
        h = self.c.get("/invoice/%s" % orderno).get_data(as_text=True)
        self.assertEqual(self.c.get("/invoice/%s" % orderno).status_code, 200)
        # Same scannable QR as a UPI bill: upi://pay link with the live
        # invoice total, rendered by the invoice's QR block (not method-gated).
        self.assertIn("qr-lg", h)
        self.assertIn("upi://pay?pa=shop%40okhdfcbank", h)
        # The link is HTML-escaped in the page (& -> &amp;).
        self.assertIn("&amp;am=%.2f&amp;cu=INR" % math["total"], h)
        self.assertIn(appmod._rs(math["total"]), h)

    def test_record_payment_form_and_post_accept_qr(self):
        # The Record Payment select offers QR too.
        h = self.c.get("/customers").get_data(as_text=True)
        self.assertEqual(self.c.get("/customers").status_code, 200)
        m = re.search(r'<select name="method">(.*?)</select>', h, re.S)
        self.assertIsNotNone(m, "record-payment method select missing")
        opts = re.findall(r"<option>(.*?)</option>", m.group(1))
        self.assertEqual(opts, ["Cash", "UPI", "QR", "Card", "Bank Transfer"])
        # ... and a QR payment records with method "QR".
        post_bill(self.c, [("P001", 1)], name="QR Pay Test", method="Cash")
        r = self.c.post("/customers", data={
            "c_name": "QR Pay Test", "amount": "50", "method": "QR",
            "pay_date": "2026-12-02", "orderno": "", "note": "QR test",
        })
        self.assertEqual(r.status_code, 302)
        db = _db()
        row = db.execute(
            "SELECT method, amount FROM payments WHERE c_name=? ORDER BY id DESC LIMIT 1",
            ("QR Pay Test",)).fetchone()
        db.close()
        self.assertIsNotNone(row, "no payment row recorded")
        self.assertEqual(row[0], "QR")
        self.assertEqual(row[1], 50.0)

    def test_qr_shows_hint_without_upi_id_not_a_crash(self):
        self._set_upi("")
        h, js = self._bill_js()
        self.assertEqual(self.c.get("/billing").status_code, 200)
        # QR is gated by the same conditions as UPI: no UPI ID -> the
        # hint, never a QR block or a crash.
        self.assertIn("methodSelect.value !== 'QR'", js)
        self.assertIn('id="billUpiQrHint"', h)
        self.assertIn("UPI ID Settings mein daalein", h)


class BillingValidationTests(unittest.TestCase):
    def setUp(self):
        self.c = make_client()
        _set_stock("P001", 10)
        _set_stock("P002", 5)
        self.before = _orders_count()
        self.stock1 = _stock("P001")[0]
        self.stock2 = _stock("P002")[0]

    def assert_nothing_created(self):
        self.assertEqual(_orders_count(), self.before)
        self.assertEqual(_stock("P001")[0], self.stock1)
        self.assertEqual(_stock("P002")[0], self.stock2)

    def test_empty_cart_rejected(self):
        r = post_bill(self.c, [], name="Bill Test")
        self.assertEqual(r.status_code, 302)
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("Bill khaali hai", h)
        self.assert_nothing_created()

    def test_missing_customer_name_rejected(self):
        r = post_bill(self.c, [("P001", 1)], name="")
        self.assertEqual(r.status_code, 302)
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("naam bharna zaroori hai", h)
        self.assert_nothing_created()

    def test_whitespace_only_name_rejected(self):
        r = post_bill(self.c, [("P001", 1)], name="   ")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("naam bharna zaroori hai", h)
        self.assert_nothing_created()

    def test_bad_product_rejected(self):
        for bad in ["", "NOPE123"]:
            r = post_bill(self.c, [(bad, 1)])
            h = self.c.get("/billing").get_data(as_text=True)
            self.assertIn("nahi mila", h)
            self.assert_nothing_created()

    def test_qty_zero_rejected(self):
        r = post_bill(self.c, [("P001", 0)])
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("quantity galat hai", h)
        self.assert_nothing_created()

    def test_qty_negative_rejected(self):
        r = post_bill(self.c, [("P001", -2)])
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("quantity galat hai", h)
        self.assert_nothing_created()

    def test_qty_non_numeric_rejected(self):
        r = self.c.post("/billing", data={
            "c_name": "Bill Test", "phone_no": "98765 43210",
            "p_id": ["P001"], "qty": ["abc"], "discount": "0", "method": "Cash",
        })
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("Quantity galat hai", h)
        self.assert_nothing_created()

    def test_out_of_stock_line_rejected(self):
        r = post_bill(self.c, [("P001", 11)])  # stock is 10
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("stock kam hai", h)
        self.assert_nothing_created()

    def test_one_bad_line_rejects_whole_bill(self):
        # A good line + an over-stock line must create NOTHING (atomic).
        r = post_bill(self.c, [("P001", 1), ("P002", 99)])
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("stock kam hai", h)
        self.assert_nothing_created()

    def test_discount_over_subtotal_rejected(self):
        r = post_bill(self.c, [("P001", 1)], discount="999999")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("Discount 0 se", h)
        self.assert_nothing_created()

    def test_negative_discount_rejected(self):
        r = post_bill(self.c, [("P001", 1)], discount="-50")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("Discount 0 se", h)
        self.assert_nothing_created()

    def test_bad_payment_method_rejected(self):
        r = post_bill(self.c, [("P001", 1)], method="Barter")
        h = self.c.get("/billing").get_data(as_text=True)
        self.assertIn("Payment method galat hai", h)
        self.assert_nothing_created()


class BillingSuccessTests(unittest.TestCase):
    def setUp(self):
        self.c = make_client()
        _set_stock("P001", 10)
        _set_stock("P002", 5)
        _set_stock("P003", 8)

    def _bill(self, lines, **kw):
        r = post_bill(self.c, lines, **kw)
        self.assertEqual(r.status_code, 302, "bill should redirect to invoice")
        loc = r.headers["Location"]
        self.assertTrue(loc.startswith("/invoice/SO-"), "redirect not to invoice: %s" % loc)
        return loc.rsplit("/", 1)[-1]

    def test_one_product_bill(self):
        qty_before, price, name = _stock("P001")
        orderno = self._bill([("P001", 2)], name="Rahul Verma", phone="9876543210", method="UPI")
        rows = _order_rows(orderno)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], name)
        self.assertEqual(rows[0][2], 2)  # qty
        self.assertEqual(_stock("P001")[0], qty_before - 2)
        # One deliveries row, one payment row (taxable = pre-GST, by design).
        db = _db()
        self.assertEqual(db.execute(
            "SELECT COUNT(*) FROM deliveries WHERE orderno=?", (orderno,)).fetchone()[0], 1)
        pay = db.execute(
            "SELECT amount, method FROM payments WHERE orderno=?", (orderno,)).fetchone()
        db.close()
        math = appmod._invoice_math_lines([(price, 2, 0.0)])
        self.assertEqual(pay[0], math["taxable"])
        self.assertEqual(pay[1], "UPI")
        # Invoice renders the single line with the same totals as before.
        h = self.c.get("/invoice/%s" % orderno).get_data(as_text=True)
        self.assertIn(name, h)
        self.assertIn(appmod._rs(math["total"]), h)
        self.assertIn(appmod._rs(math["cgst"]), h)

    def test_multi_product_bill_with_discount_and_gst(self):
        _, price1, name1 = _stock("P001")
        _, price2, name2 = _stock("P002")
        _, price3, name3 = _stock("P003")
        orderno = self._bill(
            [("P001", 2), ("P002", 3), ("P003", 1)],
            name="Meena Gupta", discount="100", method="Card",
        )
        rows = _order_rows(orderno)
        self.assertEqual(len(rows), 3, "one order row per product")
        self.assertEqual([r[0] for r in rows], [name1, name2, name3])
        # Discount lives on the first line only.
        self.assertEqual(rows[0][3], 100.0)
        self.assertEqual(rows[1][3], 0.0)
        self.assertEqual(rows[2][3], 0.0)
        # Stock decremented per line.
        self.assertEqual(_stock("P001")[0], 8)
        self.assertEqual(_stock("P002")[0], 2)
        self.assertEqual(_stock("P003")[0], 7)
        # GST math via the shared helper.
        math = appmod._invoice_math_lines([
            (price1, 2, 100.0), (price2, 3, 0.0), (price3, 1, 0.0),
        ])
        expected_total = round(price1 * 2 + price2 * 3 + price3 * 1, 2)
        self.assertEqual(math["subtotal"], expected_total)
        self.assertEqual(math["taxable"], round(expected_total - 100, 2))
        self.assertEqual(math["cgst"], round(math["taxable"] * 0.09, 2))
        self.assertEqual(math["sgst"], math["cgst"])
        self.assertEqual(math["total"], round(math["taxable"] + 2 * math["cgst"], 2))
        # Invoice lists ALL lines and the grand total.
        h = self.c.get("/invoice/%s" % orderno).get_data(as_text=True)
        for nm in (name1, name2, name3):
            self.assertIn(nm, h, "invoice missing line: %s" % nm)
        self.assertIn(appmod._rs(math["total"]), h)
        # Payment row = taxable amount (pre-GST), method Card.
        db = _db()
        pay = db.execute(
            "SELECT amount, method FROM payments WHERE orderno=?", (orderno,)).fetchone()
        db.close()
        self.assertEqual(pay[0], math["taxable"])
        self.assertEqual(pay[1], "Card")

    def test_duplicate_pid_merged_server_side(self):
        qty_before, _, _ = _stock("P001")
        orderno = self._bill([("P001", 1), ("P001", 2)], name="Merge Test")
        rows = _order_rows(orderno)
        self.assertEqual(len(rows), 1, "duplicate p_id must merge to one row")
        self.assertEqual(rows[0][2], 3, "qty must be summed")
        self.assertEqual(_stock("P001")[0], qty_before - 3)

    def test_new_customer_auto_saved(self):
        db = _db()
        before = db.execute(
            "SELECT COUNT(*) FROM customers WHERE UPPER(name)=UPPER(?)", ("Neha Sharma",)).fetchone()[0]
        db.close()
        self.assertEqual(before, 0)
        self._bill([("P001", 1)], name="Neha Sharma", phone="9123456789")
        db = _db()
        row = db.execute(
            "SELECT name, phone FROM customers WHERE UPPER(name)=UPPER(?)", ("Neha Sharma",)).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "Neha Sharma")
        self.assertEqual(row[1], "9123456789")

    def test_existing_customer_not_duplicated_case_insensitive(self):
        self._bill([("P001", 1)], name="Anita Devi", phone="9111111111")
        db = _db()
        n1 = db.execute(
            "SELECT COUNT(*) FROM customers WHERE UPPER(name)=UPPER(?)", ("Anita Devi",)).fetchone()[0]
        db.close()
        self.assertEqual(n1, 1)
        # Same name, different case, no phone: no second row, phone kept.
        self._bill([("P001", 1)], name="anita devi", phone="")
        db = _db()
        rows = db.execute(
            "SELECT name, phone FROM customers WHERE UPPER(name)=UPPER(?)", ("Anita Devi",)).fetchall()
        db.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "Anita Devi")
        self.assertEqual(rows[0][1], "9111111111")

    def test_existing_customer_phone_backfilled(self):
        db = _db()
        db.execute(
            "INSERT INTO customers (name, phone, address, created_on) VALUES (?,?,?,?)",
            ("NoPhone Kumar", None, None, "2026-11-29"),
        )
        db.commit()
        db.close()
        self._bill([("P001", 1)], name="NoPhone Kumar", phone="9000000000")
        db = _db()
        row = db.execute(
            "SELECT phone FROM customers WHERE name=?", ("NoPhone Kumar",)).fetchone()
        db.close()
        self.assertEqual(row[0], "9000000000")

    def test_activity_log_written(self):
        orderno = self._bill([("P001", 1)], name="Log Test")
        db = _db()
        row = db.execute(
            "SELECT detail FROM activity_logs WHERE action='billing' AND detail LIKE ?",
            ("%" + orderno + "%",),
        ).fetchone()
        db.close()
        self.assertIsNotNone(row, "billing activity log missing")


class BillingAutoEmailTests(unittest.TestCase):
    """Generate Bill auto-emails the invoice when a recipient email is
    known -- same PDF mail as the manual Email-invoice button, via the
    shared _send_invoice_email helper. A failed send must never block
    or undo the sale."""

    def setUp(self):
        clear_all_email_config()
        self.c = make_client()
        _set_stock("P001", 10)

    def tearDown(self):
        clear_all_email_config()

    def _bill_with_email(self, name, phone, email):
        r = post_bill(self.c, [("P001", 1)], name=name, phone=phone, email=email)
        self.assertEqual(r.status_code, 302, "bill should redirect to invoice")
        loc = r.headers["Location"]
        self.assertTrue(loc.startswith("/invoice/SO-"), "redirect not to invoice: %s" % loc)
        return loc.rsplit("/", 1)[-1], loc

    def test_bill_with_email_brevo_sends(self):
        configure_brevo()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            orderno, loc = self._bill_with_email(
                "Auto Brevo", "98765 00001", "cust@test.local")
        rows = _order_rows(orderno)
        self.assertEqual(len(rows), 1)
        self.assertEqual(_stock("P001")[0], 9)
        h = self.c.get(loc).get_data(as_text=True)
        self.assertIn("Bill %s ban gaya" % orderno, h)
        self.assertIn("Bill cust@test.local ko email kar diya", h)
        self.assertEqual(len(FakeBrevo.calls), 1)
        self.assertEqual(len(FakeSMTP.instances), 0)  # SMTP never touched
        req, payload = last_payload()
        self.assertEqual(req.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(payload["to"], [{"email": "cust@test.local", "name": "Auto Brevo"}])
        self.assertIn("Invoice INV-", payload["subject"])
        att = payload["attachment"]
        self.assertEqual(len(att), 1)
        self.assertTrue(att[0]["name"].endswith(".pdf"))
        self.assertTrue(base64.b64decode(att[0]["content"]).startswith(b"%PDF"))
        log = email_log_rows("invoice")
        self.assertEqual(log[-1]["status"], "sent")
        self.assertEqual(log[-1]["to_email"], "cust@test.local")
        self.assertEqual(log[-1]["orderno"], orderno)

    def test_bill_with_email_brevo_fails_bill_still_created(self):
        configure_brevo()
        FakeBrevo.reset(error=brevo_http_error(
            401, b'{"message":"Key not found","code":"unauthorized"}'))
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            orderno, loc = self._bill_with_email(
                "Auto Brevo Fail", "98765 00002", "fail@test.local")
        # The sale stands: order + stock + delivery + payment all there.
        self.assertEqual(len(_order_rows(orderno)), 1)
        self.assertEqual(_stock("P001")[0], 9)
        db = _db()
        self.assertEqual(db.execute(
            "SELECT COUNT(*) FROM deliveries WHERE orderno=?", (orderno,)).fetchone()[0], 1)
        self.assertEqual(db.execute(
            "SELECT COUNT(*) FROM payments WHERE orderno=?", (orderno,)).fetchone()[0], 1)
        db.close()
        h = self.c.get(loc).get_data(as_text=True)
        self.assertIn("Bill %s ban gaya" % orderno, h)
        self.assertIn("Email nahi bhej paye", h)
        self.assertIn("Key not found", h)
        self.assertEqual(len(FakeBrevo.calls), 1)
        log = email_log_rows("invoice")
        self.assertEqual(log[-1]["status"], "failed")
        self.assertEqual(log[-1]["to_email"], "fail@test.local")

    def test_bill_without_email_no_send(self):
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        before = len(email_log_rows("invoice"))
        p1, p2 = patch_smtp()
        # Plain bill, no email field (and no address known for the phone).
        with patch_brevo(), p1, p2:
            r = post_bill(self.c, [("P001", 1)], name="Auto No Email", phone="98765 00003")
        self.assertEqual(r.status_code, 302)
        loc = r.headers["Location"]
        orderno = loc.rsplit("/", 1)[-1]
        self.assertEqual(len(_order_rows(orderno)), 1)
        self.assertEqual(_stock("P001")[0], 9)
        h = self.c.get(loc).get_data(as_text=True)
        self.assertIn("Bill %s ban gaya" % orderno, h)
        self.assertNotIn("ko email kar diya", h)
        self.assertNotIn("Email nahi bhej paye", h)
        self.assertNotIn("Settings mein Brevo", h)
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 0)
        self.assertEqual(len(email_log_rows("invoice")), before)

    def test_bill_with_email_no_transport_hint(self):
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        before = len(email_log_rows("invoice"))
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            orderno, loc = self._bill_with_email(
                "Auto No Transport", "98765 00004", "hint@test.local")
        self.assertEqual(len(_order_rows(orderno)), 1)
        self.assertEqual(_stock("P001")[0], 9)
        h = self.c.get(loc).get_data(as_text=True)
        self.assertIn("Bill %s ban gaya" % orderno, h)
        self.assertIn("Settings mein Brevo API key ya SMTP details daalein", h)
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 0)
        self.assertEqual(len(email_log_rows("invoice")), before)

    def test_bill_with_email_smtp_only(self):
        clear_brevo()
        configure_smtp()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            orderno, loc = self._bill_with_email(
                "Auto Smtp", "98765 00005", "smtp@test.local")
        self.assertEqual(len(_order_rows(orderno)), 1)
        self.assertEqual(_stock("P001")[0], 9)
        h = self.c.get(loc).get_data(as_text=True)
        self.assertIn("Bill %s ban gaya" % orderno, h)
        self.assertIn("Bill smtp@test.local ko email kar diya", h)
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 1)
        sent = FakeSMTP.instances[0].sent
        self.assertEqual(len(sent), 1)
        self.assertIn("smtp@test.local", sent[0]["To"])
        atts = [p for p in sent[0].walk() if p.get_content_disposition() == "attachment"]
        self.assertEqual(len(atts), 1)
        self.assertTrue(atts[0].get_filename().endswith(".pdf"))
        self.assertTrue(atts[0].get_payload(decode=True).startswith(b"%PDF"))
        log = email_log_rows("invoice")
        self.assertEqual(log[-1]["status"], "sent")
        self.assertEqual(log[-1]["to_email"], "smtp@test.local")


class BillingInvoiceTests(unittest.TestCase):
    def test_invoice_math_lines_equals_old_math_single_line(self):
        # Single-product invoices must render exactly as before.
        for price, qty, disc in [(100.0, 1, 0.0), (499.0, 3, 50.0), (1299.99, 2, 0.0)]:
            old = appmod._invoice_math(price, qty, disc)
            new = appmod._invoice_math_lines([(price, qty, disc)])
            self.assertEqual(old, new, "math mismatch for %s x %s disc %s" % (price, qty, disc))

    def test_orders_single_product_invoice_unchanged(self):
        c = make_client()
        _set_stock("P001", 10)
        _, price, name = _stock("P001")
        r = c.post("/orders", data={
            "c_name": "Old Flow Test", "p_id": "P001", "qty": "2", "discount": "10",
        })
        self.assertEqual(r.status_code, 302)
        # /orders on success redirects back to /orders with a flash (it does
        # NOT go to the invoice) -- read the new orderno from the DB.
        self.assertEqual(r.headers["Location"], "/orders")
        db = _db()
        orderno = db.execute(
            "SELECT orderno FROM customer_orders ORDER BY id DESC LIMIT 1").fetchone()[0]
        db.close()
        math = appmod._invoice_math(price, 2, 10.0)
        h = c.get("/invoice/%s" % orderno).get_data(as_text=True)
        self.assertIn(name, h)
        self.assertIn(appmod._rs(math["total"]), h)
        self.assertIn(appmod._rs(math["cgst"]), h)
        self.assertIn(appmod._rs(math["sgst"]), h)
        # And the same orderno renders identically via the multi-line path.
        db = _db()
        db.row_factory = sqlite3.Row  # _invoice_data indexes rows by name
        data = appmod._invoice_data(db, orderno)
        db.close()
        self.assertEqual(len(data["lines"]), 1)
        self.assertEqual(data["math"], math)

    def test_invoices_list_renders_with_multi_line_bill(self):
        c = make_client()
        _set_stock("P001", 10)
        _set_stock("P002", 5)
        r = post_bill(c, [("P001", 1), ("P002", 1)], name="List Test")
        self.assertEqual(r.status_code, 302)
        orderno = r.headers["Location"].rsplit("/", 1)[-1]
        h = c.get("/invoices").get_data(as_text=True)
        self.assertEqual(c.get("/invoices").status_code, 200)
        self.assertIn(orderno, h)


class BillingMigrationTests(unittest.TestCase):
    """Old-DB migration: hand-build a database with the PRE-POS schema
    (customer_orders orderno TEXT PRIMARY KEY, no id column, no discount
    column -- the pre-PIN live shape is orderno PK + discount, so this
    covers both), one old order in it, then import the app copy and let
    init_db() migrate it. Runs in a subprocess so the import happens
    after the old DB is in place."""

    HELPER = r'''
import os, sqlite3, sys
WORK = sys.argv[1]
os.chdir(WORK)
sys.path.insert(0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web"))
sys.path.insert(0, WORK)
db_path = os.path.join(WORK, "inventory.db")
db = sqlite3.connect(db_path)
db.execute("""CREATE TABLE products (
    p_id TEXT PRIMARY KEY, p_name TEXT NOT NULL, category TEXT,
    qty INTEGER DEFAULT 0, unit TEXT, sprice REAL, cprice REAL,
    barcode TEXT, description TEXT, image TEXT, expiry_date TEXT)""")
db.execute("INSERT INTO products (p_id, p_name, category, qty, unit, sprice, cprice) VALUES ('P001','Mig Product','General',10,'pcs',100.0,80.0)")
db.execute("INSERT INTO products (p_id, p_name, category, qty, unit, sprice, cprice) VALUES ('P002','Mig Product Two','General',5,'pcs',50.0,40.0)")
# OLD customer_orders: orderno is the PK, no id, no discount.
db.execute("""CREATE TABLE customer_orders (
    orderno TEXT PRIMARY KEY, c_name TEXT, address TEXT, phone_no TEXT,
    p_name TEXT, price REAL, qty INTEGER, order_date TEXT,
    delivery_date TEXT, status TEXT)""")
db.execute("INSERT INTO customer_orders (orderno, c_name, p_name, price, qty, order_date, delivery_date, status) VALUES ('SO-099','Old Customer','Mig Product',100.0,2,'2026-11-28','2026-11-30','Packed')")
db.commit()
db.close()
import app as appmod
db = sqlite3.connect(db_path)
cols = [r[1] for r in db.execute("PRAGMA table_info(customer_orders)").fetchall()]
pk = [r[1] for r in db.execute("PRAGMA table_info(customer_orders)").fetchall() if r[5]]
row = db.execute("SELECT orderno, c_name, p_name, qty FROM customer_orders WHERE orderno='SO-099'").fetchone()
print("COLS", cols)
print("PK", pk)
print("OLD_ROW", row)
assert pk == ["id"], "pk should be id after migration, got %r" % pk
assert "discount" in cols, "discount column missing after migration"
assert row == ("SO-099", "Old Customer", "Mig Product", 2), "old order lost: %r" % (row,)
# A multi-line bill must now work on the migrated DB.
c = appmod.app.test_client()
db.execute("INSERT OR IGNORE INTO users (name, email, role, created_on) VALUES ('T','a@t.local','admin','2026-11-29')")
db.commit()
uid = db.execute("SELECT id FROM users WHERE email='a@t.local'").fetchone()[0]
db.close()
with c.session_transaction() as s:
    s["user_id"] = uid; s["user_name"] = "T"; s["user_email"] = "a@t.local"
r = c.post("/billing", data={"c_name": "Mig New", "phone_no": "9000000000", "p_id": ["P001", "P002"], "qty": ["1", "2"], "discount": "0", "method": "Cash"})
print("BILL_STATUS", r.status_code, r.headers.get("Location"))
assert r.status_code == 302 and r.headers.get("Location", "").startswith("/invoice/SO-"), "multi-line bill failed on migrated DB"
db = sqlite3.connect(db_path)
n = db.execute("SELECT COUNT(*) FROM customer_orders WHERE orderno LIKE 'SO-%' AND orderno != 'SO-099'").fetchone()[0]
print("NEW_LINES", n)
assert n == 2, "expected 2 lines for the new bill, got %s" % n
print("MIGRATION_OK")
'''

    def test_old_db_migrates_and_multi_line_bill_works(self):
        work = tempfile.mkdtemp(prefix="billing-mig-")
        shutil.copy(APP_SRC, os.path.join(work, "app.py"))
        helper = os.path.join(work, "mig_check.py")
        with open(helper, "w") as f:
            f.write(self.HELPER)
        r = subprocess.run(
            [sys.executable, helper, work],
            capture_output=True, text=True, timeout=300,
        )
        self.assertEqual(r.returncode, 0, "migration helper failed:\n%s\n%s" % (r.stdout, r.stderr))
        self.assertIn("MIGRATION_OK", r.stdout)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
