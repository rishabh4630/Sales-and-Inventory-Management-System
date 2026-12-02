"""USB / Bluetooth / serial barcode scanner support (keyboard-wedge listener + setup dialog)."""
import os, shutil, sys, tempfile, unittest

WORK = tempfile.mkdtemp(prefix="hw-test-")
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


class HwScannerTests(unittest.TestCase):
    def test_every_page_has_scanner_ui(self):
        c = _admin_client()
        for path in ("/", "/billing", "/products/scan-add", "/products"):
            b = c.get(path, follow_redirects=True).get_data(as_text=True)
            self.assertIn('id="hw-btn"', b, path)
            self.assertIn("hwModal", b, path)
            self.assertIn("Web Serial".lower(), b.lower(), path)

    def test_bluetooth_and_usb_help(self):
        b = _admin_client().get("/billing", follow_redirects=True).get_data(as_text=True)
        self.assertIn("Bluetooth scanner", b)
        self.assertIn("HID", b)


if __name__ == "__main__":
    unittest.main()
