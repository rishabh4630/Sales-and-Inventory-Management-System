"""USB / Bluetooth / serial barcode scanner support (keyboard-wedge listener + setup dialog)."""
import os, shutil, sys, tempfile, unittest

WORK = tempfile.mkdtemp(prefix="hw-test-")
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


class HwScannerTests(unittest.TestCase):
    def test_every_page_has_scanner_ui(self):
        c = appmod.app.test_client()
        for path in ("/", "/billing", "/products/scan-add", "/products"):
            b = c.get(path, follow_redirects=True).get_data(as_text=True)
            self.assertIn('id="hw-btn"', b, path)
            self.assertIn("hwModal", b, path)
            self.assertIn("Web Serial".lower(), b.lower(), path)

    def test_bluetooth_and_usb_help(self):
        b = appmod.app.test_client().get("/billing", follow_redirects=True).get_data(as_text=True)
        self.assertIn("Bluetooth scanner", b)
        self.assertIn("HID", b)


if __name__ == "__main__":
    unittest.main()
