"""Email tests -- SMTP invoice mail, offer broadcast, email capture.

SMTP is mocked (no real mail leaves the test process): FakeSMTP records
host/port, STARTTLS, login and sent EmailMessages.

Run: <venv python> test_email.py
"""
import itertools
import os
import shutil
import smtplib
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

WORK = tempfile.mkdtemp(prefix="email-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

CUST_PW = "CustPass123"
_counter = itertools.count(1)


def _db():
    conn = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    conn.row_factory = sqlite3.Row
    return conn


def make_client(admin=True):
    """Logged-in admin or staff client (same pattern as test_login_roles)."""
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


def make_customer_client(name, phone, pw=CUST_PW):
    """Register a customer through /register (auto-login) and return the client."""
    c = appmod.app.test_client()
    r = c.post("/register", data={
        "name": name, "phone": phone, "password": pw, "password2": pw,
    })
    assert r.status_code == 302, r.status_code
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


def customer_email(name):
    db = _db()
    row = db.execute(
        "SELECT email FROM customers WHERE UPPER(name)=UPPER(?)", (name,)
    ).fetchone()
    db.close()
    return row["email"] if row else None


def email_log_rows(kind=None):
    db = _db()
    if kind:
        rows = db.execute("SELECT * FROM email_log WHERE kind=? ORDER BY id", (kind,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM email_log ORDER BY id").fetchall()
    db.close()
    return rows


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


class FailingSMTP(FakeSMTP):
    def login(self, user, password):
        raise smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")


def patch_smtp(smtp_cls=FakeSMTP, ssl_cls=FakeSMTPSSL):
    """Patch both smtplib classes; returns the context managers to nest."""
    return (mock.patch.object(appmod.smtplib, "SMTP", smtp_cls),
            mock.patch.object(appmod.smtplib, "SMTP_SSL", ssl_cls))


def pdf_bytes_of(msg):
    """Bytes of the PDF attachment, or None."""
    for part in msg.iter_attachments():
        if part.get_content_type() == "application/pdf":
            return part.get_content()
    return None


class EmailCaptureTests(unittest.TestCase):
    def test_billing_saves_email(self):
        n = next(_counter)
        c = make_client(admin=False)
        r = c.post("/billing", data={
            "c_name": "Email Bill %d" % n, "phone_no": "987650%04d" % n,
            "email": "bill%d@test.local" % n,
            "p_id": ["P001"], "qty": ["1"], "discount": "0", "method": "Cash",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIn("/invoice/", r.headers["Location"])
        self.assertEqual(customer_email("Email Bill %d" % n), "bill%d@test.local" % n)

    def test_billing_invalid_email_warns_but_saves_bill(self):
        n = next(_counter)
        c = make_client(admin=False)
        r = c.post("/billing", data={
            "c_name": "Bad Email %d" % n, "phone_no": "987651%04d" % n,
            "email": "not-an-email",
            "p_id": ["P001"], "qty": ["1"], "discount": "0", "method": "Cash",
        }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("looks invalid", h)  # warning shown...
        self.assertIn("Tax Invoice", h)    # ...but the bill was still created
        self.assertIsNone(customer_email("Bad Email %d" % n))

    def test_billing_prefills_saved_email(self):
        n = next(_counter)
        seed_customer("Prefill %d" % n, "987652%04d" % n, "prefill%d@test.local" % n)
        c = make_client(admin=False)
        h = c.get("/billing").get_data(as_text=True)
        self.assertIn("prefill%d@test.local" % n, h)
        self.assertIn('name="email"', h)
        self.assertIn("billCustEmail", h)

    def test_profile_updates_customer_email(self):
        n = next(_counter)
        c = make_customer_client("Profile %d" % n, "987653%04d" % n)
        r = c.post("/profile", data={
            "form": "email", "email": "profile%d@test.local" % n,
        }, follow_redirects=True)
        self.assertIn("Email saved", r.get_data(as_text=True))
        self.assertEqual(customer_email("Profile %d" % n), "profile%d@test.local" % n)
        h = c.get("/profile").get_data(as_text=True)
        self.assertIn("profile%d@test.local" % n, h)
        self.assertNotIn("@customer.local", h)  # synthetic login id never shown

    def test_customers_add_and_set_email(self):
        n = next(_counter)
        c = make_client(admin=False)
        r = c.post("/customers", data={
            "form_kind": "add_customer", "cust_name": "Cust Page %d" % n,
            "phone": "987654%04d" % n, "email": "page%d@test.local" % n,
        }, follow_redirects=True)
        self.assertIn("add ho gaya", r.get_data(as_text=True))
        self.assertEqual(customer_email("Cust Page %d" % n), "page%d@test.local" % n)
        r = c.post("/customers", data={
            "form_kind": "set_email", "c_name": "Cust Page %d" % n,
            "email": "updated%d@test.local" % n,
        }, follow_redirects=True)
        self.assertIn("Email saved", r.get_data(as_text=True))
        self.assertEqual(customer_email("Cust Page %d" % n), "updated%d@test.local" % n)


class SmtpConfigTests(unittest.TestCase):
    def test_settings_saves_smtp_masked(self):
        c = make_client(admin=True)
        r = c.post("/settings", data={
            "shop_name": "Test Shop", "upi_id": "",
            "smtp_host": "smtp.test.local", "smtp_port": "587",
            "smtp_user": "shop@test.local", "smtp_password": "SmtpPass123",
            "smtp_security": "starttls", "smtp_sender": "shop@test.local",
            "smtp_sender_name": "Test Shop",
        }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Settings saved", h)
        self.assertIn("saved \u2022\u2022\u2022\u2022s123", h)  # masked, last 4 only
        self.assertNotIn("SmtpPass123", h)  # full password never rendered
        db = _db()
        self.assertEqual(db.execute(
            "SELECT value FROM settings WHERE key='smtp_host'").fetchone()[0],
            "smtp.test.local")
        db.close()

    def test_settings_test_email_success(self):
        configure_smtp()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email sent to owner@test.local", h)
        self.assertEqual(len(FakeSMTP.instances), 1)
        inst = FakeSMTP.instances[0]
        self.assertEqual((inst.host, inst.port), ("smtp.test.local", 587))
        self.assertTrue(inst.tls_started)
        self.assertEqual(inst.login_args, ("shop@test.local", "SmtpPass123"))
        self.assertEqual(len(inst.sent), 1)
        self.assertIn("owner@test.local", str(inst.sent[0]["To"]))
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "sent")
        self.assertEqual(rows[-1]["to_email"], "owner@test.local")

    def test_settings_test_email_auth_failure(self):
        configure_smtp()
        c = make_client(admin=True)
        p1, p2 = patch_smtp(smtp_cls=FailingSMTP)
        with p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Test email failed", h)
        self.assertIn("535", h)  # exact SMTP error surfaced
        rows = email_log_rows("test")
        self.assertEqual(rows[-1]["status"], "failed")

    def test_settings_test_email_no_config(self):
        clear_smtp_config()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/settings/test-email", data={
                "test_email": "owner@test.local",
            }, follow_redirects=True)
        self.assertIn("not set up yet", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 0)


class InvoiceEmailTests(unittest.TestCase):
    def setUp(self):
        configure_smtp()
        self.n = next(_counter)
        seed_customer("Inv Cust %d" % self.n, "987655%04d" % self.n,
                      "inv%d@test.local" % self.n)
        seed_order("SO-9%03d" % self.n, "Inv Cust %d" % self.n, "987655%04d" % self.n)
        self.orderno = "SO-9%03d" % self.n

    def test_invoice_email_sends_pdf(self):
        FakeSMTP.instances.clear()
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/invoice/%s/email" % self.orderno, data={}, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Invoice emailed to inv%d@test.local" % self.n, h)
        self.assertEqual(len(FakeSMTP.instances), 1)
        sent = FakeSMTP.instances[0].sent
        self.assertEqual(len(sent), 1)
        msg = sent[0]
        self.assertIn("inv%d@test.local" % self.n, str(msg["To"]))
        self.assertIn("Invoice INV-2026-", str(msg["Subject"]))
        pdf = pdf_bytes_of(msg)
        self.assertIsNotNone(pdf)
        self.assertTrue(pdf.startswith(b"%PDF"), pdf[:20])
        rows = email_log_rows("invoice")
        self.assertEqual(rows[-1]["status"], "sent")
        self.assertEqual(rows[-1]["to_email"], "inv%d@test.local" % self.n)
        self.assertEqual(rows[-1]["orderno"], self.orderno)

    def test_invoice_email_explicit_to(self):
        FakeSMTP.instances.clear()
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with p1, p2:
            c.post("/invoice/%s/email" % self.orderno,
                   data={"email": "other@test.local"}, follow_redirects=True)
        self.assertIn("other@test.local", str(FakeSMTP.instances[0].sent[0]["To"]))

    def test_invoice_email_no_customer_email_refused(self):
        n = next(_counter)
        seed_customer("No Mail %d" % n, "987656%04d" % n, None)
        seed_order("SO-8%03d" % n, "No Mail %d" % n, "987656%04d" % n)
        FakeSMTP.instances.clear()
        before = len(email_log_rows("invoice"))
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/invoice/SO-8%03d/email" % n, data={}, follow_redirects=True)
        self.assertIn("No email address", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 0)
        self.assertEqual(len(email_log_rows("invoice")), before)

    def test_invoice_email_customer_own_only(self):
        n = next(_counter)
        c = make_customer_client("Own Mail %d" % n, "987657%04d" % n)
        c.post("/profile", data={"form": "email", "email": "own%d@test.local" % n})
        seed_order("SO-7%03d" % n, "Own Mail %d" % n, "987657%04d" % n)
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with p1, p2:
            # Even typing another address, a customer only mails their own.
            r = c.post("/invoice/SO-7%03d/email" % n,
                       data={"email": "stranger@test.local"}, follow_redirects=True)
        self.assertIn("Invoice emailed to own%d@test.local" % n, r.get_data(as_text=True))
        self.assertIn("own%d@test.local" % n, str(FakeSMTP.instances[0].sent[0]["To"]))
        self.assertNotIn("stranger@test.local", str(FakeSMTP.instances[0].sent[0]["To"]))

    def test_invoice_email_other_customer_blocked(self):
        n = next(_counter)
        c = make_customer_client("Snoop %d" % n, "987658%04d" % n)
        FakeSMTP.instances.clear()
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/invoice/%s/email" % self.orderno, data={})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        self.assertEqual(len(FakeSMTP.instances), 0)

    def test_invoice_email_no_config_hint(self):
        clear_smtp_config()
        FakeSMTP.instances.clear()
        c = make_client(admin=False)
        h = c.get("/invoice/%s" % self.orderno).get_data(as_text=True)
        self.assertIn("Set up email in Settings first", h)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/invoice/%s/email" % self.orderno, data={}, follow_redirects=True)
        self.assertIn("not set up yet", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 0)

    def test_invoice_email_smtp_failure_logged(self):
        c = make_client(admin=False)
        p1, p2 = patch_smtp(smtp_cls=FailingSMTP)
        with p1, p2:
            r = c.post("/invoice/%s/email" % self.orderno, data={}, follow_redirects=True)
        self.assertIn("Could not email the invoice", r.get_data(as_text=True))
        rows = email_log_rows("invoice")
        self.assertEqual(rows[-1]["status"], "failed")
        self.assertIn("535", rows[-1]["detail"])

    def test_invoice_email_ssl_uses_smtp_ssl(self):
        configure_smtp(security="ssl", port="465")
        FakeSMTP.instances.clear()
        FakeSMTPSSL.instances.clear()
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with p1, p2:
            c.post("/invoice/%s/email" % self.orderno, data={}, follow_redirects=True)
        self.assertEqual(len(FakeSMTPSSL.instances), 1)
        inst = FakeSMTPSSL.instances[0]
        self.assertEqual((inst.host, inst.port), ("smtp.test.local", 465))
        self.assertFalse(inst.tls_started)  # SSL implies no STARTTLS
        self.assertEqual(len(FakeSMTP.instances), 0)


class BroadcastTests(unittest.TestCase):
    def _seed_three(self):
        seeded = []
        for i in range(3):
            n = next(_counter)
            seed_customer("Bcast %d" % n, "987659%04d" % n, "bcast%d@test.local" % n)
            seeded.append(("Bcast %d" % n, "bcast%d@test.local" % n))
        n = next(_counter)
        seed_customer("Bcast NoMail %d" % n, "987659%04d" % n, None)
        return seeded

    def test_broadcast_page_shows_count(self):
        self._seed_three()
        configure_smtp()
        db = _db()
        count = len(appmod._broadcast_recipients(db))
        db.close()
        c = make_client(admin=True)
        h = c.get("/notifications/send").get_data(as_text=True)
        self.assertEqual(c.get("/notifications/send").status_code, 200)
        self.assertIn("%d customers have an email address" % count, h)
        self.assertIn("Send Offers", h)

    def test_broadcast_sends_one_message_each(self):
        seeded = self._seed_three()
        configure_smtp()
        db = _db()
        recipients = appmod._broadcast_recipients(db)
        db.close()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Diwali Offer", "message": "20% off everything!",
            }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Offer sent to %d customers" % len(recipients), h)
        self.assertEqual(len(FakeSMTP.instances), 1)  # one connection
        sent = FakeSMTP.instances[0].sent
        self.assertEqual(len(sent), len(recipients))
        tos = [m["To"].addresses[0].addr_spec for m in sent]
        self.assertEqual(len(set(tos)), len(tos))  # each its own message
        self.assertEqual(set(tos), {e for _n, e in recipients})
        bodies = {m["To"].addresses[0].addr_spec: m.get_body(("text", "plain")).get_content() for m in sent}
        for m in sent:
            self.assertIsNone(m["Cc"])  # nobody sees anyone else
            self.assertIn("20% off everything!", m.get_body(("text", "plain")).get_content())
        # Each seeded customer is greeted by name in their own message.
        for name, email in seeded:
            self.assertIn(name, bodies[email])
        rows = email_log_rows("offer")
        self.assertEqual(len([r for r in rows if r["subject"] == "Diwali Offer"]), len(recipients))
        self.assertTrue(all(r["status"] == "sent" for r in rows if r["subject"] == "Diwali Offer"))

    def test_broadcast_staff_blocked(self):
        configure_smtp()
        c = make_client(admin=False)
        r = c.get("/notifications/send")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        r = c.post("/notifications/send", data={"subject": "X", "message": "Y"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")

    def test_broadcast_customer_blocked(self):
        n = next(_counter)
        c = make_customer_client("Bcast Cust %d" % n, "987660%04d" % n)
        r = c.get("/notifications/send")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")

    def test_broadcast_no_config(self):
        self._seed_three()
        clear_smtp_config()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Diwali Offer", "message": "20% off!",
            }, follow_redirects=True)
        self.assertIn("not set up yet", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 0)

    def test_broadcast_zz_cap_refuses_over_100(self):
        # Runs last (zz): seeds 101 extra customers, then cleans them up.
        names = []
        for i in range(101):
            n = next(_counter)
            name = "Cap Fill %d" % n
            names.append(name)
            seed_customer(name, "987661%04d" % n, "cap%d@test.local" % n)
        self.addCleanup(lambda: self._delete_customers(names))
        configure_smtp()
        FakeSMTP.instances.clear()
        c = make_client(admin=True)
        p1, p2 = patch_smtp()
        with p1, p2:
            r = c.post("/notifications/send", data={
                "subject": "Too Many", "message": "Should not send",
            }, follow_redirects=True)
        self.assertIn("at most 100", r.get_data(as_text=True))
        self.assertEqual(len(FakeSMTP.instances), 0)

    @staticmethod
    def _delete_customers(names):
        db = _db()
        for name in names:
            db.execute("DELETE FROM customers WHERE name=?", (name,))
        db.commit()
        db.close()


class EmailLogTests(unittest.TestCase):
    def test_email_log_admin_only(self):
        c = make_client(admin=False)
        r = c.get("/email-log")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        c = make_client(admin=True)
        r = c.get("/email-log")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Email Log", r.get_data(as_text=True))

    def test_email_log_lists_sends(self):
        configure_smtp()
        n = next(_counter)
        seed_customer("Log Cust %d" % n, "987662%04d" % n, "log%d@test.local" % n)
        seed_order("SO-6%03d" % n, "Log Cust %d" % n, "987662%04d" % n)
        c = make_client(admin=False)
        p1, p2 = patch_smtp()
        with p1, p2:
            c.post("/invoice/SO-6%03d/email" % n, data={}, follow_redirects=True)
        h = make_client(admin=True).get("/email-log").get_data(as_text=True)
        self.assertIn("log%d@test.local" % n, h)
        self.assertIn("invoice", h)
        self.assertIn("sent", h)


if __name__ == "__main__":
    unittest.main(verbosity=2)
