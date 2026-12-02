"""Brevo email tests -- HTTPS-API invoice mail, broadcast, test email.

Brevo is mocked (no real API call leaves the test process): FakeBrevo
records urlopen calls and returns canned responses. SMTP is mocked too,
so a test can prove Brevo is preferred over SMTP when its key is set
(and that SMTP is still used when no Brevo key is set).

Run: <venv python> test_brevo.py
"""
import base64
import io
import itertools
import json
import os
import shutil
import smtplib
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

WORK = tempfile.mkdtemp(prefix="brevo-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

_counter = itertools.count(1)
BREVO_KEY = "xkeysib-test-dummy"


def _db():
    conn = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    conn.row_factory = sqlite3.Row
    return conn


def make_client(admin=True):
    """Logged-in admin or staff client (same pattern as test_email)."""
    db = _db()
    if admin:
        name, email, role = "Test Admin", "admin@test.local", "admin"
    else:
        name, email, role = "Test Staff", "staff@test.local", "staff"
    db.execute(
        "INSERT OR IGNORE INTO users (name, email, role, created_on)"
        " VALUES (?,?,?,?)",
        (name, email, role, "2026-11-29"),
    )
    db.commit()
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


def seed_customer(name, phone, email=None):
    db = _db()
    db.execute(
        "INSERT OR IGNORE INTO customers (name, phone, address, email, created_on)"
        " VALUES (?,?,?,?,?)",
        (name, phone, None, email, "2026-12-02"),
    )
    if email is not None:
        db.execute("UPDATE customers SET email=? WHERE UPPER(name)=UPPER(?)", (email, name))
    db.commit()
    db.close()


def seed_order(orderno, c_name, phone, p_name="Product A", price=100, qty=1):
    db = _db()
    db.execute(
        "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name,"
        " price, qty, order_date, delivery_date, status, discount)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (orderno, c_name, None, phone, p_name, price, qty,
         "2026-12-02", "2026-12-04", "Packed", 0),
    )
    db.commit()
    db.close()


def email_log_rows(kind=None):
    db = _db()
    if kind:
        rows = db.execute("SELECT * FROM email_log WHERE kind=? ORDER BY id", (kind,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM email_log ORDER BY id").fetchall()
    db.close()
    return rows


def configure_brevo(sender="shop@test.local", key=BREVO_KEY, sender_name="Test Shop"):
    """Store a complete (test-only) Brevo config in settings."""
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
    """Store a complete (test-only) SMTP config in settings."""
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
    class attrs per test: status/body for every call, `error` to raise
    every call, or `plan` (list of (status, body) tuples / exceptions)
    to answer calls in order."""
    calls = []
    status = 201
    body = b'{"messageId":"test-message-id"}'
    error = None
    plan = None

    def __call__(self, request, timeout=None):
        type(self).calls.append((request, timeout))
        if type(self).plan is not None:
            item = type(self).plan.pop(0)
            if isinstance(item, Exception):
                raise item
            status, body = item
            return FakeBrevoResponse(status, body)
        if type(self).error is not None:
            raise type(self).error
        return FakeBrevoResponse(type(self).status, type(self).body)

    @classmethod
    def reset(cls, status=201, body=b'{"messageId":"test-message-id"}',
              error=None, plan=None):
        cls.calls = []
        cls.status = status
        cls.body = body
        cls.error = error
        cls.plan = list(plan) if plan else None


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


class BrevoConfigTests(unittest.TestCase):
    def test_settings_saves_brevo_key_masked(self):
        c = make_client(admin=True)
        r = c.post("/settings", data={
            "shop_name": "Test Shop", "upi_id": "",
            "brevo_api_key": BREVO_KEY,
        }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Settings saved", h)
        self.assertIn('name="brevo_api_key"', h)
        self.assertIn("saved \u2022\u2022\u2022\u2022ummy", h)  # masked, last 4 only
        self.assertNotIn(BREVO_KEY, h)  # full key never rendered
        db = _db()
        self.assertEqual(db.execute(
            "SELECT value FROM settings WHERE key='brevo_api_key'").fetchone()[0],
            BREVO_KEY)
        db.close()

    def test_settings_brevo_key_clear(self):
        configure_brevo()
        c = make_client(admin=True)
        r = c.post("/settings", data={
            "shop_name": "Test Shop", "upi_id": "",
            "clear_brevo_api_key": "on",
        }, follow_redirects=True)
        self.assertIn("Settings saved", r.get_data(as_text=True))
        db = _db()
        self.assertEqual(db.execute(
            "SELECT value FROM settings WHERE key='brevo_api_key'").fetchone()[0], "")
        db.close()

    def test_settings_brevo_key_with_spaces_rejected(self):
        c = make_client(admin=True)
        r = c.post("/settings", data={
            "shop_name": "Test Shop", "upi_id": "",
            "brevo_api_key": "xkeysib test dummy",
        }, follow_redirects=True)
        self.assertIn("Brevo API key looks invalid", r.get_data(as_text=True))
        db = _db()
        row = db.execute(
            "SELECT value FROM settings WHERE key='brevo_api_key'").fetchone()
        db.close()
        self.assertTrue(row is None or row[0] != "xkeysib test dummy")


class BrevoSendTests(unittest.TestCase):
    def test_test_email_via_brevo(self):
        configure_brevo()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email sent to owner@test.local", h)
        self.assertEqual(len(FakeBrevo.calls), 1)
        self.assertEqual(len(FakeSMTP.instances), 0)  # SMTP never touched
        req, payload = last_payload()
        self.assertEqual(req.full_url, "https://api.brevo.com/v3/smtp/email")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Api-key"), BREVO_KEY)
        self.assertEqual(req.get_header("Content-type"), "application/json")
        self.assertEqual(payload["sender"], {"name": "Test Shop", "email": "shop@test.local"})
        # Brevo rejects an empty-string name ("name is missing in to"),
        # so a nameless recipient is sent with the name key omitted.
        self.assertEqual(payload["to"], [{"email": "owner@test.local"}])
        self.assertNotIn("name", payload["to"][0])
        self.assertIn("Test email", payload["subject"])
        self.assertIn("email works", payload["htmlContent"])
        self.assertIn("email works", payload["textContent"])
        self.assertNotIn("attachment", payload)
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "sent")
        self.assertEqual(rows[-1]["to_email"], "owner@test.local")

    def test_brevo_preferred_over_smtp(self):
        configure_brevo()
        configure_smtp()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("Test email sent", r.get_data(as_text=True))
        self.assertEqual(len(FakeBrevo.calls), 1)
        self.assertEqual(len(FakeSMTP.instances), 0)

    def test_smtp_used_when_no_brevo_key(self):
        clear_brevo()
        configure_smtp()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("Test email sent to owner@test.local", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 1)
        self.assertEqual(len(FakeBrevo.calls), 0)

    def test_brevo_sender_falls_back_to_smtp_user(self):
        db = _db()
        appmod.set_setting(db, "brevo_api_key", BREVO_KEY)
        appmod.set_setting(db, "smtp_user", "shop@test.local")
        appmod.set_setting(db, "smtp_sender", "")
        appmod.set_setting(db, "smtp_sender_name", "Test Shop")
        db.commit()
        db.close()
        FakeBrevo.reset()
        c = make_client(admin=True)
        with patch_brevo():
            c.post("/settings/test-email", data={"test_email": "owner@test.local"},
                   follow_redirects=True)
        _req, payload = last_payload()
        self.assertEqual(payload["sender"]["email"], "shop@test.local")

    def test_brevo_skipped_without_sender(self):
        # Key set but no sender anywhere (neither smtp_sender nor
        # smtp_user): Brevo is treated as not configured, so no API
        # call is attempted and the send reports "not set up yet".
        db = _db()
        for k, v in [("brevo_api_key", BREVO_KEY),
                     ("smtp_host", "smtp.test.local"),
                     ("smtp_port", "587"),
                     ("smtp_password", "SmtpPass123"),
                     ("smtp_security", "starttls"),
                     ("smtp_sender", ""), ("smtp_user", "")]:
            appmod.set_setting(db, k, v)
        db.commit()
        db.close()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("not set up yet", r.get_data(as_text=True))
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 0)

    def test_invoice_email_via_brevo_pdf_attachment(self):
        n = next(_counter)
        seed_customer("Brevo Inv %d" % n, "987670%04d" % n, "binv%d@test.local" % n)
        seed_order("SO-B%03d" % n, "Brevo Inv %d" % n, "987670%04d" % n)
        configure_brevo()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/invoice/SO-B%03d/email" % n, data={}, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Invoice emailed to binv%d@test.local" % n, h)
        self.assertEqual(len(FakeBrevo.calls), 1)
        self.assertEqual(len(FakeSMTP.instances), 0)
        _req, payload = last_payload()
        self.assertEqual(payload["to"], [{"email": "binv%d@test.local" % n,
                                          "name": "Brevo Inv %d" % n}])
        self.assertIn("Invoice INV-2026-", payload["subject"])
        self.assertEqual(len(payload["attachment"]), 1)
        att = payload["attachment"][0]
        self.assertTrue(att["name"].endswith(".pdf"))
        pdf = base64.b64decode(att["content"])
        self.assertTrue(pdf.startswith(b"%PDF"), pdf[:20])
        rows = email_log_rows("invoice")
        self.assertEqual(rows[-1]["status"], "sent")
        self.assertEqual(rows[-1]["to_email"], "binv%d@test.local" % n)
        self.assertEqual(rows[-1]["orderno"], "SO-B%03d" % n)

    def test_invoice_email_brevo_no_config_hint(self):
        n = next(_counter)
        seed_customer("Brevo None %d" % n, "987671%04d" % n, "bnone%d@test.local" % n)
        seed_order("SO-C%03d" % n, "Brevo None %d" % n, "987671%04d" % n)
        clear_all_email_config()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=False)
        h = c.get("/invoice/SO-C%03d" % n).get_data(as_text=True)
        self.assertIn("Set up email in Settings first", h)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/invoice/SO-C%03d/email" % n, data={}, follow_redirects=True)
        self.assertIn("not set up yet", r.get_data(as_text=True))
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 0)


class BrevoFailureTests(unittest.TestCase):
    def test_brevo_401_graceful(self):
        configure_brevo()
        FakeBrevo.reset(error=brevo_http_error(
            401, b'{"message":"Invalid API key"}'))
        c = make_client(admin=True)
        with patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email failed", h)
        self.assertIn("Brevo error 401", h)
        self.assertNotIn(BREVO_KEY, h)  # key never surfaced
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "failed")
        self.assertIn("Brevo error 401", rows[-1]["detail"])
        self.assertNotIn(BREVO_KEY, rows[-1]["detail"])

    def test_brevo_429_graceful(self):
        configure_brevo()
        FakeBrevo.reset(error=brevo_http_error(
            429, b'{"message":"Too many requests"}'))
        c = make_client(admin=True)
        with patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email failed", h)
        self.assertIn("Brevo error 429", h)
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "failed")

    def test_brevo_network_error_graceful(self):
        configure_brevo()
        FakeBrevo.reset(error=urllib.error.URLError("Network is unreachable"))
        c = make_client(admin=True)
        with patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email failed", h)
        self.assertIn("Could not reach Brevo", h)
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "failed")


class BrevoBroadcastTests(unittest.TestCase):
    def _seed_three(self):
        seeded = []
        for i in range(3):
            n = next(_counter)
            seed_customer("Brevo Bcast %d" % n, "987672%04d" % n,
                          "bbcast%d@test.local" % n)
            seeded.append(("Brevo Bcast %d" % n, "bbcast%d@test.local" % n))
        return seeded

    def test_broadcast_via_brevo_one_call_each(self):
        seeded = self._seed_three()
        configure_brevo()
        db = _db()
        recipients = appmod._broadcast_recipients(db)
        db.close()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Diwali Offer", "message": "20% off everything!",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Offer sent to %d customers" % len(recipients), h)
        self.assertEqual(len(FakeBrevo.calls), len(recipients))  # one API call each
        self.assertEqual(len(FakeSMTP.instances), 0)
        tos = set()
        for req, _t in FakeBrevo.calls:
            payload = json.loads(req.data)
            self.assertEqual(len(payload["to"]), 1)
            tos.add(payload["to"][0]["email"])
            self.assertIn("20% off everything!", payload["textContent"])
        self.assertEqual(tos, {e for _n, e in recipients})
        rows = [r for r in email_log_rows("offer") if r["subject"] == "Diwali Offer"]
        self.assertEqual(len(rows), len(recipients))
        self.assertTrue(all(r["status"] == "sent" for r in rows))

    def test_broadcast_via_brevo_429_continues(self):
        self._seed_three()
        configure_brevo()
        db = _db()
        recipients = appmod._broadcast_recipients(db)
        db.close()
        n = len(recipients)
        # One recipient rate-limited mid-batch, the rest ok -- the
        # batch must not abort.
        plan = [(201, b'{"messageId":"m%d"}' % i) for i in range(n)]
        plan[1] = brevo_http_error(429, b'{"message":"Too many requests"}')
        FakeBrevo.reset(plan=plan)
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Diwali Offer 429", "message": "20% off!",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Offer sent to %d of %d customers" % (n - 1, n), h)
        self.assertEqual(len(FakeBrevo.calls), n)
        rows = [r for r in email_log_rows("offer")
                if r["subject"] == "Diwali Offer 429"]
        self.assertEqual(len(rows), n)
        self.assertEqual(sum(1 for r in rows if r["status"] == "sent"), n - 1)
        failed = [r for r in rows if r["status"] == "failed"]
        self.assertEqual(len(failed), 1)
        self.assertIn("Brevo error 429", failed[0]["detail"])

    def test_broadcast_brevo_cap_refuses_over_100(self):
        names = []
        for i in range(101):
            n = next(_counter)
            name = "Brevo Cap %d" % n
            names.append(name)
            seed_customer(name, "987673%04d" % n, "bcap%d@test.local" % n)
        self.addCleanup(lambda: self._delete_customers(names))
        configure_brevo()
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with patch_brevo(), p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Too Many", "message": "Should not send",
            }, follow_redirects=True)
        self.assertIn("at most 100", r.get_data(as_text=True))
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 0)

    @staticmethod
    def _delete_customers(names):
        db = _db()
        for name in names:
            db.execute("DELETE FROM customers WHERE name=?", (name,))
        db.commit()
        db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
