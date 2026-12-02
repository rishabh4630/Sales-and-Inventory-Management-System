"""Role-based login tests -- login page, admin first-run setup, customer
registration, customer isolation, staff limits, profile password change.

Run: <venv python> test_login_roles.py
"""
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest

WORK = tempfile.mkdtemp(prefix="login-roles-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402
from werkzeug.security import check_password_hash  # noqa: E402

ADMIN_PW = "AdminPass123"
STAFF_PW = "StaffPass123"
CUST_PW = "CustPass123"


def _db():
    conn = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    conn.row_factory = sqlite3.Row
    return conn


def _clear_admin_password():
    """Restore first-run state: admin@local with no password hash, so the
    /login setup form renders. Needed because test classes share one DB
    and other classes set the admin password first."""
    db = _db()
    db.execute("UPDATE users SET password_hash=NULL WHERE email='admin@local'")
    db.commit()
    db.close()


def make_client(admin=True):
    """Logged-in client. admin=False inserts a REAL staff row (a stale
    user_id with no DB row is anonymous now and redirects to /login)."""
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


def ensure_admin_password(pw=ADMIN_PW):
    """Set the local admin (admin@local) password directly in the DB."""
    from werkzeug.security import generate_password_hash

    db = _db()
    db.execute(
        "INSERT OR IGNORE INTO users (name, email, role, created_on)"
        " VALUES (?,?,?,?)",
        ("Admin", "admin@local", "admin", "2026-11-29"),
    )
    db.execute(
        "UPDATE users SET password_hash=? WHERE email='admin@local'",
        (generate_password_hash(pw),),
    )
    db.commit()
    db.close()


def login_as_admin(c, pw=ADMIN_PW):
    ensure_admin_password(pw)
    r = c.post("/login", data={
        "form": "login", "kind": "shopkeeper", "identifier": "Admin",
        "password": pw,
    })
    assert r.status_code == 302, r.status_code
    return c


def register_customer(c, name, phone, pw=CUST_PW, **kw):
    return c.post("/register", data={
        "name": name, "phone": phone, "password": pw, "password2": pw,
    }, **kw)


def login_customer(c, phone, pw=CUST_PW):
    return c.post("/login", data={
        "form": "login", "kind": "customer", "phone": phone, "password": pw,
    })


def add_order(orderno, c_name, phone, p_name="Product A", price=100, qty=1,
              status="Packed"):
    db = _db()
    db.execute(
        "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name,"
        " price, qty, order_date, delivery_date, status, discount)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (orderno, c_name, None, phone, p_name, price, qty,
         "2026-12-02", "2026-12-04", status, 0),
    )
    db.commit()
    db.close()


def user_row(email):
    db = _db()
    row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    db.close()
    return row


class LoginPageTests(unittest.TestCase):
    def test_login_renders_both_options(self):
        _clear_admin_password()
        c = appmod.app.test_client()
        r = c.get("/login")
        self.assertEqual(r.status_code, 200)
        h = r.get_data(as_text=True)
        self.assertIn("Customer", h)
        self.assertIn("Shopkeeper", h)
        self.assertIn('name="phone"', h)
        self.assertIn('name="identifier"', h)
        self.assertIn("Admin setup", h)  # fresh DB: admin has no password yet
        self.assertNotIn("Firebase", h)

    def test_admin_setup_once_then_disappears(self):
        _clear_admin_password()
        c = appmod.app.test_client()
        # Too short -> rejected, form stays.
        r = c.post("/login", data={
            "form": "setup", "password": "short", "password2": "short",
        }, follow_redirects=True)
        self.assertIn("at least 8 characters", r.get_data(as_text=True))
        # Mismatch -> rejected.
        r = c.post("/login", data={
            "form": "setup", "password": "AdminPass123", "password2": "OtherPass123",
        }, follow_redirects=True)
        self.assertIn("do not match", r.get_data(as_text=True))
        # Valid -> set, and the form never renders again.
        r = c.post("/login", data={
            "form": "setup", "password": ADMIN_PW, "password2": ADMIN_PW,
        }, follow_redirects=True)
        self.assertIn("Admin password set", r.get_data(as_text=True))
        h = c.get("/login").get_data(as_text=True)
        self.assertNotIn("Admin setup", h)
        # The stored value is a hash, never the plaintext.
        row = user_row("admin@local")
        self.assertIsNotNone(row["password_hash"])
        self.assertNotEqual(row["password_hash"], ADMIN_PW)
        self.assertTrue(check_password_hash(row["password_hash"], ADMIN_PW))
        # Admin can now log in by NAME (email is the placeholder admin@local).
        r = c.post("/login", data={
            "form": "login", "kind": "shopkeeper", "identifier": "Admin",
            "password": ADMIN_PW,
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")

    def test_wrong_credentials_stay_on_login(self):
        ensure_admin_password()
        c = appmod.app.test_client()
        r = c.post("/login", data={
            "form": "login", "kind": "shopkeeper", "identifier": "Admin",
            "password": "definitely-wrong",
        }, follow_redirects=True)
        h = r.get_data(as_text=True)
        self.assertIn("Wrong login details", h)
        self.assertIn("Log in as Customer", h)  # still on the login page
        self.assertEqual(c.get("/").status_code, 302)
        # Wrong identifier is equally vague.
        r = c.post("/login", data={
            "form": "login", "kind": "shopkeeper", "identifier": "Nobody",
            "password": ADMIN_PW,
        }, follow_redirects=True)
        self.assertIn("Wrong login details", r.get_data(as_text=True))

    def test_anonymous_redirects_to_login(self):
        anon = appmod.app.test_client()
        for path in ["/", "/orders", "/products", "/users", "/settings",
                     "/reports", "/customers", "/billing", "/invoices"]:
            r = anon.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertIn("/login", r.headers["Location"], path)
        self.assertEqual(anon.get("/login").status_code, 200)
        self.assertEqual(anon.get("/register").status_code, 200)
        r = anon.get("/logout")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_logout_clears_session(self):
        c = login_as_admin(appmod.app.test_client())
        self.assertEqual(c.get("/").status_code, 200)
        c.get("/logout")
        r = c.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login", r.headers["Location"])

    def test_login_page_hindi(self):
        c = appmod.app.test_client()
        # Switch language via the allowed /lang route, then re-check login.
        c.get("/lang/hi", follow_redirects=True)
        h = c.get("/login").get_data(as_text=True)
        self.assertIn("लॉग इन करें", h)
        self.assertIn("ग्राहक", h)


class RegisterTests(unittest.TestCase):
    def test_register_success_auto_login(self):
        c = appmod.app.test_client()
        r = register_customer(c, "Meera Joshi", "9876500101")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        h = c.get("/").get_data(as_text=True)
        self.assertIn("Meera Joshi", h)
        self.assertIn("Total orders", h)
        # Customer dashboard: no shop-wide totals.
        self.assertNotIn("Today's Revenue", h)
        self.assertNotIn("Total Expenses", h)
        self.assertNotIn("Items Out of Stock", h)
        row = user_row("9876500101@customer.local")
        self.assertIsNotNone(row)
        self.assertEqual(row["role"], "customer")
        self.assertEqual(row["phone"], "9876500101")
        self.assertNotEqual(row["password_hash"], CUST_PW)
        self.assertTrue(check_password_hash(row["password_hash"], CUST_PW))
        # customers table kept in sync.
        db = _db()
        crow = db.execute(
            "SELECT * FROM customers WHERE name=?", ("Meera Joshi",)
        ).fetchone()
        db.close()
        self.assertIsNotNone(crow)
        self.assertEqual(crow["phone"], "9876500101")

    def test_register_duplicate_phone_rejected(self):
        c = appmod.app.test_client()
        self.assertEqual(register_customer(c, "Dup One", "9876500102").status_code, 302)
        r = register_customer(c, "Dup Two", "9876500102")
        self.assertEqual(r.status_code, 302)
        db = _db()
        n = db.execute(
            "SELECT COUNT(*) FROM users WHERE phone=?", ("9876500102",)
        ).fetchone()[0]
        db.close()
        self.assertEqual(n, 1)

    def test_register_duplicate_phone_flash(self):
        c = appmod.app.test_client()
        register_customer(c, "Dup Three", "9876500103")
        r = register_customer(c, "Dup Four", " 98765 00103 ", follow_redirects=True)
        self.assertIn("already exists", r.get_data(as_text=True))

    def test_register_validation(self):
        c = appmod.app.test_client()
        for data, msg in [
            ({"name": "", "phone": "9876500104", "password": CUST_PW, "password2": CUST_PW}, "name"),
            ({"name": "Bad", "phone": "12345", "password": CUST_PW, "password2": CUST_PW}, "10-digit"),
            ({"name": "Bad", "phone": "9876500104", "password": "123", "password2": "123"}, "at least 6"),
            ({"name": "Bad", "phone": "9876500104", "password": CUST_PW, "password2": "Other123"}, "do not match"),
        ]:
            r = c.post("/register", data=data, follow_redirects=True)
            self.assertIn(msg, r.get_data(as_text=True), data)
            self.assertIsNone(user_row("9876500104@customer.local"))

    def test_customer_login_by_phone(self):
        c = appmod.app.test_client()
        register_customer(c, "Login Test", "9876500105")
        c.get("/logout")
        r = login_customer(c, "9876500105")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        self.assertIn("Login Test", c.get("/").get_data(as_text=True))
        # Spaces in the typed phone still match.
        c.get("/logout")
        r = login_customer(c, " 98765 00105 ")
        self.assertEqual(r.status_code, 302)


class CustomerIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin_password()
        # Two customers with distinct orders (one stored with +91 prefix
        # to prove phone normalisation matches both spellings).
        c = appmod.app.test_client()
        register_customer(c, "Cust A", "9876500201")
        c.get("/logout")
        register_customer(c, "Cust B", "9876500202")
        add_order("SO-A1", "Cust A", "9876500201", price=250, qty=2, status="Delivered")
        add_order("SO-A2", "Cust A", "+91 98765 00201", price=100, qty=1, status="Packed")
        add_order("SO-B1", "Cust B", "9876500202", price=500, qty=1, status="Packed")

    def _login_a(self):
        c = appmod.app.test_client()
        login_customer(c, "9876500201")
        return c

    def test_customer_sees_only_own_orders(self):
        c = self._login_a()
        h = c.get("/orders").get_data(as_text=True)
        self.assertIn("SO-A1", h)
        self.assertIn("SO-A2", h)
        self.assertNotIn("SO-B1", h)
        h = c.get("/invoices").get_data(as_text=True)
        self.assertIn("SO-A1", h)
        self.assertNotIn("SO-B1", h)

    def test_customer_blocked_from_other_invoice(self):
        c = self._login_a()
        r = c.get("/invoice/SO-B1")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        r = c.get("/invoice/SO-B1/pdf")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        self.assertEqual(c.get("/invoice/SO-A1").status_code, 200)

    def test_customer_blocked_from_admin_pages(self):
        c = self._login_a()
        for path in ["/users", "/settings", "/reports", "/customers",
                     "/billing", "/returns", "/audit", "/search", "/backup",
                     "/employees", "/suppliers", "/purchase", "/deliveries",
                     "/expenses", "/assistant", "/activity"]:
            r = c.get(path)
            self.assertEqual(r.status_code, 302, path)
            self.assertEqual(r.headers["Location"], "/", path)

    def test_customer_cannot_post_orders_or_products(self):
        c = self._login_a()
        db = _db()
        n_orders = db.execute("SELECT COUNT(*) FROM customer_orders").fetchone()[0]
        n_products = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        db.close()
        r = c.post("/orders", data={
            "c_name": "Cust A", "p_id": "P001", "qty": "1", "discount": "0",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        r = c.post("/products", data={
            "p_name": "Sneaky", "cat_id": "C01", "qty": "1",
            "price": "1", "sprice": "2",
        })
        self.assertEqual(r.status_code, 302)
        db = _db()
        self.assertEqual(db.execute("SELECT COUNT(*) FROM customer_orders").fetchone()[0], n_orders)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], n_products)
        self.assertIsNone(db.execute("SELECT * FROM products WHERE p_name='Sneaky'").fetchone())
        db.close()
        r = c.post("/products/delete/P001")
        self.assertEqual(r.status_code, 302)
        db = _db()
        self.assertIsNotNone(db.execute("SELECT * FROM products WHERE p_id='P001'").fetchone())
        db.close()

    def test_customer_products_readonly(self):
        c = self._login_a()
        h = c.get("/products").get_data(as_text=True)
        self.assertEqual(c.get("/products").status_code, 200)
        self.assertNotIn("Add Product", h)
        self.assertNotIn('id="addProduct"', h)
        # Real form inputs / links only (the literal strings also occur
        # inside JS strings in AI_SCRIPT / the HW-scanner script, which
        # are dead code without the add form and whose routes are
        # guard-blocked; a real link has the product code right after
        # /edit/, the JS string has a quote + concatenation instead).
        self.assertNotIn('<input name="p_name"', h)
        self.assertIsNone(re.search(r'href="/products/edit/[A-Za-z0-9]', h))
        self.assertNotIn("Cost Price", h)
        self.assertNotIn("Export CSV", h)

    def test_customer_dashboard_personal_only(self):
        c = self._login_a()
        h = c.get("/").get_data(as_text=True)
        self.assertIn("Total orders", h)
        self.assertIn("Total spent", h)
        self.assertIn("SO-A1", h)
        self.assertNotIn("SO-B1", h)
        self.assertNotIn("Today's Revenue", h)
        self.assertNotIn("Total Expenses", h)

    def test_customer_sidebar_and_topbar(self):
        c = self._login_a()
        h = c.get("/").get_data(as_text=True)
        for href in ['href="/"', 'href="/orders"', 'href="/invoices"',
                     'href="/products"', 'href="/profile"']:
            self.assertIn(href, h, href)
        self.assertIn("My Orders", h)
        for href in ['href="/users"', 'href="/billing"', 'href="/customers"',
                     'href="/reports"', 'href="/settings"', 'href="/backup"',
                     'href="/search"']:
            self.assertNotIn(href, h, href)
        self.assertIn("Log out", h)
        self.assertIn("customer", h)


class StaffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_admin_password()
        admin = login_as_admin(appmod.app.test_client())
        r = admin.post("/users/add", data={
            "name": "Staff One", "email": "staff1@shop.com", "role": "staff",
            "phone": "", "password": STAFF_PW,
        })
        assert r.status_code == 302, r.status_code

    def _login_staff(self):
        c = appmod.app.test_client()
        r = c.post("/login", data={
            "form": "login", "kind": "shopkeeper", "identifier": "staff1@shop.com",
            "password": STAFF_PW,
        })
        self.assertEqual(r.status_code, 302)
        return c

    def test_staff_login_and_operational_pages(self):
        c = self._login_staff()
        for path in ["/", "/products", "/orders", "/invoices", "/reports",
                     "/customers", "/billing", "/returns"]:
            self.assertEqual(c.get(path).status_code, 200, path)

    def test_staff_blocked_from_users(self):
        c = self._login_staff()
        r = c.get("/users")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers["Location"], "/")
        r = c.post("/users/add", data={
            "name": "Sneaky", "email": "sneaky@shop.com", "role": "staff",
            "phone": "", "password": "Sneaky123",
        })
        self.assertEqual(r.status_code, 302)
        self.assertIsNone(user_row("sneaky@shop.com"))

    def test_staff_cannot_see_cost(self):
        c = self._login_staff()
        h = c.get("/products").get_data(as_text=True)
        self.assertNotIn("Cost Price", h)
        self.assertIn("Hidden (admin only)", h)
        self.assertIn("Add Product", h)  # staff CAN add products

    def test_staff_settings_view_only(self):
        admin = login_as_admin(appmod.app.test_client())
        self.assertEqual(admin.post("/settings", data={
            "upi_id": "", "shop_name": "Real Shop",
        }).status_code, 302)
        c = self._login_staff()
        self.assertEqual(c.get("/settings").status_code, 200)
        r = c.post("/settings", data={"upi_id": "", "shop_name": "Hacked Shop"})
        self.assertEqual(r.status_code, 302)
        db = _db()
        row = db.execute(
            "SELECT value FROM settings WHERE key='shop_name'").fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["value"], "Real Shop")

    def test_staff_sidebar_hides_admin_sections(self):
        c = self._login_staff()
        h = c.get("/").get_data(as_text=True)
        for href in ['href="/users"', 'href="/backup"', 'href="/settings"']:
            self.assertNotIn(href, h, href)
        for href in ['href="/reports"', 'href="/profile"', 'href="/products"']:
            self.assertIn(href, h, href)

    def test_admin_add_user_and_set_password(self):
        admin = login_as_admin(appmod.app.test_client())
        self.assertIn("Add User", admin.get("/users").get_data(as_text=True))
        r = admin.post("/users/add", data={
            "name": "Staff Two", "email": "staff2@shop.com", "role": "staff",
            "phone": "", "password": "TempPass123",
        })
        self.assertEqual(r.status_code, 302)
        row = user_row("staff2@shop.com")
        self.assertIsNotNone(row)
        self.assertEqual(row["role"], "staff")
        # Admin resets the password; the new one works, the old one fails.
        r = admin.post("/users/set-password/%d" % row["id"], data={
            "password": "NewPass456",
        })
        self.assertEqual(r.status_code, 302)
        c = appmod.app.test_client()
        r = c.post("/login", data={
            "form": "login", "kind": "shopkeeper",
            "identifier": "staff2@shop.com", "password": "NewPass456",
        })
        self.assertEqual(r.status_code, 302)
        c2 = appmod.app.test_client()
        r = c2.post("/login", data={
            "form": "login", "kind": "shopkeeper",
            "identifier": "staff2@shop.com", "password": "TempPass123",
        }, follow_redirects=True)
        self.assertIn("Wrong login details", r.get_data(as_text=True))

    def test_last_admin_demotion_guard(self):
        admin = login_as_admin(appmod.app.test_client())
        db = _db()
        admins = [r["id"] for r in db.execute(
            "SELECT id FROM users WHERE role='admin' ORDER BY id"
        ).fetchall()]
        db.close()
        # Demote every admin except the first, then the last one must refuse.
        for uid in admins[1:]:
            admin.post("/users/role/%d" % uid, data={"role": "staff"})
        db = _db()
        remaining = db.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        db.close()
        self.assertEqual(remaining, 1)
        r = admin.post("/users/role/%d" % admins[0], data={"role": "staff"},
                       follow_redirects=True)
        self.assertIn("Cannot demote the only admin", r.get_data(as_text=True))


class ProfileTests(unittest.TestCase):
    def test_profile_change_password(self):
        c = appmod.app.test_client()
        register_customer(c, "Profile User", "9876500301")
        h = c.get("/profile").get_data(as_text=True)
        self.assertIn("9876500301", h)
        self.assertIn("Change Password", h)
        # Wrong current password -> rejected.
        r = c.post("/profile", data={
            "current": "nope123", "new": "NewCust999", "confirm": "NewCust999",
        }, follow_redirects=True)
        self.assertIn("Current password is wrong", r.get_data(as_text=True))
        # Correct current -> changed; new password logs in, old one fails.
        r = c.post("/profile", data={
            "current": CUST_PW, "new": "NewCust999", "confirm": "NewCust999",
        }, follow_redirects=True)
        self.assertIn("Password changed", r.get_data(as_text=True))
        c.get("/logout")
        r = login_customer(c, "9876500301", "NewCust999")
        self.assertEqual(r.status_code, 302)
        c.get("/logout")
        # The old password no longer works.
        self.assertIn("Wrong login details",
                      c.post("/login", data={
                          "form": "login", "kind": "customer",
                          "phone": "9876500301", "password": CUST_PW,
                      }, follow_redirects=True).get_data(as_text=True))

    def test_admin_sidebar_shows_everything(self):
        c = login_as_admin(appmod.app.test_client())
        h = c.get("/").get_data(as_text=True)
        for href in ['href="/users"', 'href="/backup"', 'href="/settings"',
                     'href="/reports"', 'href="/profile"', 'href="/billing"',
                     'href="/customers"', 'href="/search"']:
            self.assertIn(href, h, href)
        self.assertIn("Log out", h)
        self.assertIn("admin", h)


if __name__ == "__main__":
    unittest.main()
