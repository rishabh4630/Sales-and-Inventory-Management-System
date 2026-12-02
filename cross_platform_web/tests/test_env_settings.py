"""Env-backed settings tests -- Render env vars survive deploys.

The SQLite DB lives inside the container and is wiped on every deploy
(no persistent disk), so the Brevo key, SMTP details, UPI ID and shop
name can live in Render environment variables instead. Env wins over
the DB setting; an absent/empty env var falls back to the DB value.

Env vars are patched with mock.patch.dict(os.environ, ...) (cleared
after each test) -- the app reads them lazily at call time, so the
patched values take effect. Brevo/SMTP are mocked: no real network
call leaves the test process.

Run: <venv python> test_env_settings.py
"""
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
from contextlib import contextmanager
from unittest import mock

WORK = tempfile.mkdtemp(prefix="env-settings-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

_counter = itertools.count(1)

# Every env var the app reads for shop/email settings.
ENV_KEYS = ["BREVO_API_KEY", "SMTP_HOST", "SMTP_PORT", "SMTP_USER",
            "SMTP_PASSWORD", "SMTP_SECURITY", "SMTP_SENDER",
            "SMTP_SENDER_NAME", "UPI_ID", "SHOP_NAME"]


@contextmanager
def env_vars(values):
    """os.environ with exactly `values` set for the app's env keys
    (any of those keys previously present are restored afterwards)."""
    saved = {k: os.environ.pop(k) for k in ENV_KEYS if k in os.environ}
    try:
        with mock.patch.dict(os.environ, values):
            yield
    finally:
        for k in ENV_KEYS:
            os.environ.pop(k, None)
        os.environ.update(saved)


def _db():
    conn = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    conn.row_factory = sqlite3.Row
    return conn


def make_client(admin=True):
    """Logged-in admin or staff client (same pattern as test_brevo)."""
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


def db_setting(key):
    db = _db()
    row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    db.close()
    return row["value"] if row else None


def clear_db_keys(keys):
    """Delete settings rows so the test models 'no DB value saved'."""
    db = _db()
    for k in keys:
        db.execute("DELETE FROM settings WHERE key=?", (k,))
    db.commit()
    db.close()


def set_db_settings(pairs):
    db = _db()
    for k, v in pairs.items():
        appmod.set_setting(db, k, v)
    db.commit()
    db.close()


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
    """Records urlopen calls; returns canned Brevo responses."""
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


def last_payload():
    """(Request, parsed JSON body) of the most recent Brevo call."""
    req, _timeout = FakeBrevo.calls[-1]
    return req, json.loads(req.data)


class EnvBrevoTests(unittest.TestCase):
    def test_brevo_from_env_only(self):
        """No DB email config at all: env key + env sender send via Brevo."""
        c = make_client(admin=True)
        FakeBrevo.reset()
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_SENDER": "envshop@test.local",
                       "SMTP_SENDER_NAME": "Env Shop"}), \
                patch_brevo(), p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email sent to owner@test.local", h)
        self.assertEqual(len(FakeBrevo.calls), 1)
        self.assertEqual(len(FakeSMTP.instances), 0)
        req, payload = last_payload()
        self.assertEqual(req.get_header("Api-key"), "xkeysib-env-dummy")
        self.assertEqual(payload["sender"], {"name": "Env Shop",
                                             "email": "envshop@test.local"})
        self.assertIsNone(db_setting("brevo_api_key"))

    def test_env_beats_db_brevo_key(self):
        """DB key present, env key set: the env key is the one sent."""
        set_db_settings({"brevo_api_key": "xkeysib-db-dummy",
                         "smtp_sender": "dbshop@test.local",
                         "smtp_sender_name": "DB Shop"})
        c = make_client(admin=True)
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy"}), patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("Test email sent", r.get_data(as_text=True))
        req, payload = last_payload()
        self.assertEqual(req.get_header("Api-key"), "xkeysib-env-dummy")
        # Sender still comes from the DB (no env sender set).
        self.assertEqual(payload["sender"]["email"], "dbshop@test.local")
        # The DB key itself is untouched.
        self.assertEqual(db_setting("brevo_api_key"), "xkeysib-db-dummy")

    def test_empty_env_falls_back_to_db(self):
        """An empty env var counts as not set: the DB key is used."""
        set_db_settings({"brevo_api_key": "xkeysib-db-dummy",
                         "smtp_sender": "dbshop@test.local",
                         "smtp_sender_name": "DB Shop"})
        c = make_client(admin=True)
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": ""}), patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("Test email sent", r.get_data(as_text=True))
        req, _payload = last_payload()
        self.assertEqual(req.get_header("Api-key"), "xkeysib-db-dummy")

    def test_env_sender_resolution_order(self):
        """SMTP_SENDER env > smtp_sender DB > SMTP_USER env > smtp_user DB."""
        set_db_settings({"brevo_api_key": "xkeysib-db-dummy",
                         "smtp_sender": "dbshop@test.local",
                         "smtp_user": "dbuser@test.local"})
        c = make_client(admin=True)
        # SMTP_SENDER env wins over the DB sender.
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_SENDER": "envsender@test.local",
                       "SMTP_USER": "envuser@test.local"}), patch_brevo():
            c.post("/settings/test-email", data={"test_email": "o@test.local"},
                   follow_redirects=True)
        _req, payload = last_payload()
        self.assertEqual(payload["sender"]["email"], "envsender@test.local")
        # No SMTP_SENDER anywhere: SMTP_USER env wins over the DB sender.
        set_db_settings({"smtp_sender": ""})
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_USER": "envuser@test.local"}), patch_brevo():
            c.post("/settings/test-email", data={"test_email": "o@test.local"},
                   follow_redirects=True)
        _req, payload = last_payload()
        self.assertEqual(payload["sender"]["email"], "envuser@test.local")


class EnvSmtpTests(unittest.TestCase):
    def test_smtp_from_env_only(self):
        """No DB SMTP config: env host/port/user/password/sender send."""
        clear_db_keys(["smtp_host", "smtp_port", "smtp_user", "smtp_password",
                       "smtp_security", "smtp_sender", "smtp_sender_name",
                       "brevo_api_key"])
        n = next(_counter)
        seed_customer("Env Buyer %d" % n, "9000000%03d" % n, "buyer@test.local")
        seed_order("SO-ENV%d" % n, "Env Buyer %d" % n, "9000000%03d" % n)
        c = make_client(admin=True)
        FakeSMTP.instances.clear()
        FakeBrevo.reset()
        p1, p2 = patch_smtp()
        with env_vars({
                "SMTP_HOST": "smtp.env.local", "SMTP_PORT": "2525",
                "SMTP_USER": "envuser@test.local",
                "SMTP_PASSWORD": "EnvPass123",
                "SMTP_SECURITY": "starttls",
                "SMTP_SENDER": "envshop@test.local",
                "SMTP_SENDER_NAME": "Env Shop"}), p1, p2, patch_brevo():
            r = c.post("/invoice/SO-ENV%d/email" % n, data={
                "email": "buyer@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Invoice emailed to buyer@test.local", h)
        self.assertEqual(len(FakeBrevo.calls), 0)
        self.assertEqual(len(FakeSMTP.instances), 1)
        inst = FakeSMTP.instances[0]
        self.assertEqual(inst.host, "smtp.env.local")
        self.assertEqual(inst.port, 2525)
        self.assertTrue(inst.tls_started)
        self.assertEqual(inst.login_args, ("envuser@test.local", "EnvPass123"))
        self.assertEqual(len(inst.sent), 1)
        self.assertIn("INV-", inst.sent[0]["Subject"])
        self.assertIsNone(db_setting("smtp_host"))

    def test_env_beats_db_smtp_host(self):
        """DB SMTP host set, env host set: the env host is dialled."""
        set_db_settings({"smtp_host": "smtp.db.local", "smtp_port": "587",
                         "smtp_user": "dbuser@test.local",
                         "smtp_password": "DbPass123",
                         "smtp_security": "starttls",
                         "smtp_sender": "dbshop@test.local"})
        n = next(_counter)
        seed_customer("Env Buyer %d" % n, "9000000%03d" % n, "buyer@test.local")
        seed_order("SO-ENV%d" % n, "Env Buyer %d" % n, "9000000%03d" % n)
        c = make_client(admin=True)
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with env_vars({"SMTP_HOST": "smtp.env.local"}), p1, p2:
            r = c.post("/invoice/SO-ENV%d/email" % n, data={
                "email": "buyer@test.local",
            }, follow_redirects=True)
        self.assertIn("Invoice emailed", r.get_data(as_text=True))
        self.assertEqual(FakeSMTP.instances[0].host, "smtp.env.local")
        self.assertEqual(db_setting("smtp_host"), "smtp.db.local")


class EnvSettingsPageTests(unittest.TestCase):
    def test_settings_get_shows_env_status(self):
        """Env-backed values show 'set via environment'; secrets are
        never rendered in full."""
        c = make_client(admin=True)
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_PASSWORD": "EnvPass123",
                       "SMTP_HOST": "smtp.env.local",
                       "UPI_ID": "envshop@okhdfcbank",
                       "SHOP_NAME": "Env Shop"}):
            h = c.get("/settings").get_data(as_text=True)
        self.assertIn("set via environment", h)
        self.assertNotIn("xkeysib-env-dummy", h)
        self.assertNotIn("EnvPass123", h)
        # Env-backed text fields are disabled and show the env value.
        self.assertIn('value="smtp.env.local"', h)
        self.assertIn('value="envshop@okhdfcbank"', h)
        self.assertIn('value="Env Shop"', h)
        self.assertIn("disabled", h)

    def test_settings_post_does_not_clobber_env(self):
        """A form save (even with hostile values + clear ticked) leaves
        env-backed values and their DB fallbacks untouched."""
        set_db_settings({"brevo_api_key": "xkeysib-db-dummy",
                         "smtp_host": "smtp.db.local",
                         "smtp_port": "587",
                         "smtp_user": "dbuser@test.local",
                         "smtp_password": "DbPass123",
                         "smtp_security": "starttls",
                         "smtp_sender": "dbshop@test.local",
                         "smtp_sender_name": "DB Shop",
                         "upi_id": "dbshop@okhdfcbank",
                         "shop_name": "DB Shop"})
        c = make_client(admin=True)
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_HOST": "smtp.env.local",
                       "UPI_ID": "envshop@okhdfcbank"}):
            r = c.post("/settings", data={
                "shop_name": "Attacker Shop", "upi_id": "evil@okhdfcbank",
                "smtp_host": "smtp.evil.local", "smtp_port": "2525",
                "smtp_user": "evil@test.local",
                "smtp_sender": "evil@test.local",
                "smtp_sender_name": "Evil",
                "smtp_security": "ssl",
                "brevo_api_key": "xkeysib-attacker",
                "clear_brevo_api_key": "on",
                "smtp_password": "AttackerPass",
                "clear_smtp_password": "on",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Settings saved", h)
        # DB fallbacks unchanged, including the cleared-key attempt.
        self.assertEqual(db_setting("brevo_api_key"), "xkeysib-db-dummy")
        self.assertEqual(db_setting("smtp_host"), "smtp.db.local")
        self.assertEqual(db_setting("upi_id"), "dbshop@okhdfcbank")
        # Non-env fields still save normally.
        self.assertEqual(db_setting("shop_name"), "Attacker Shop")
        # Effective config is still the env values.
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_SENDER": "envshop@test.local"}), patch_brevo():
            c.post("/settings/test-email", data={"test_email": "o@test.local"},
                   follow_redirects=True)
        req, _payload = last_payload()
        self.assertEqual(req.get_header("Api-key"), "xkeysib-env-dummy")

    def test_settings_post_saves_db_when_no_env(self):
        """With no env vars set, the form still saves to the DB."""
        c = make_client(admin=True)
        r = c.post("/settings", data={
            "shop_name": "DB Shop", "upi_id": "dbshop@okhdfcbank",
            "smtp_host": "smtp.db.local", "smtp_port": "587",
            "smtp_user": "dbuser@test.local",
            "smtp_sender": "dbshop@test.local",
            "smtp_sender_name": "DB Shop",
            "smtp_security": "starttls",
            "brevo_api_key": "xkeysib-db-new",
        }, follow_redirects=True)
        self.assertIn("Settings saved", r.get_data(as_text=True))
        self.assertEqual(db_setting("brevo_api_key"), "xkeysib-db-new")
        self.assertEqual(db_setting("smtp_host"), "smtp.db.local")
        self.assertEqual(db_setting("upi_id"), "dbshop@okhdfcbank")
        # And the clear checkbox still removes a DB key when no env.
        r = c.post("/settings", data={"clear_brevo_api_key": "on"},
                   follow_redirects=True)
        self.assertEqual(db_setting("brevo_api_key"), "")


class EnvUpiShopTests(unittest.TestCase):
    def test_upi_and_shop_from_env_on_billing_and_invoice(self):
        """Env UPI_ID / SHOP_NAME appear in the billing QR data and on
        the invoice, with no DB values saved."""
        clear_db_keys(["upi_id", "shop_name"])
        n = next(_counter)
        seed_customer("Env Buyer %d" % n, "9000000%03d" % n, "buyer@test.local")
        seed_order("SO-ENV%d" % n, "Env Buyer %d" % n, "9000000%03d" % n)
        c = make_client(admin=True)
        with env_vars({"UPI_ID": "envupi@okhdfcbank",
                       "SHOP_NAME": "Env Shop"}):
            h = c.get("/billing").get_data(as_text=True)
            self.assertIn('"upi_id": "envupi@okhdfcbank"', h)
            self.assertIn('"shop_name": "Env Shop"', h)
            inv = c.get("/invoice/SO-ENV%d" % n).get_data(as_text=True)
            self.assertIn("envupi@okhdfcbank", inv)
            self.assertIn("Env Shop", inv)
            self.assertIn("upi://pay?pa=envupi%40okhdfcbank", inv)
        self.assertIsNone(db_setting("upi_id"))
        self.assertIsNone(db_setting("shop_name"))

    def test_shop_name_from_env_on_test_email(self):
        """The test-email subject carries the env shop name."""
        c = make_client(admin=True)
        FakeBrevo.reset()
        with env_vars({"BREVO_API_KEY": "xkeysib-env-dummy",
                       "SMTP_SENDER": "envshop@test.local",
                       "SHOP_NAME": "Env Shop"}), patch_brevo():
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("Test email sent", r.get_data(as_text=True))
        _req, payload = last_payload()
        self.assertIn("Env Shop", payload["subject"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
