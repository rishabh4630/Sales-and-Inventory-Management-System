"""Pass-3 polish: bottom nav, shortcuts sheet, back-to-top, billing receipt layout."""
import os, shutil, sys, tempfile, unittest

WORK = tempfile.mkdtemp(prefix="p3-test-")
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


def _admin_client():
    """Logged-in admin client. Role-based login (2 Dec 2026) means a bare
    test_client() is anonymous and redirects to /login."""
    c = appmod.app.test_client()
    c.get("/")  # first request creates the DB tables
    db = appmod.sqlite3.connect(os.path.join(WORK, "inventory.db"))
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
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin"
        s["user_email"] = "admin@test.local"
    return c


class Polish3Tests(unittest.TestCase):
    def test_layout_extras_on_pages(self):
        c = _admin_client()
        for p in ("/", "/billing", "/products", "/invoices"):
            b = c.get(p, follow_redirects=True).get_data(as_text=True)
            for k in ('id="bnav"', 'id="totop"', 'id="keys"', "PASS 3"):
                self.assertIn(k, b, (p, k))

    def test_billing_still_works(self):
        c = _admin_client()
        b = c.get("/billing").get_data(as_text=True)
        self.assertIn('id="billForm"', b)
        self.assertIn("Generate Bill", b)


if __name__ == "__main__":
    unittest.main()
