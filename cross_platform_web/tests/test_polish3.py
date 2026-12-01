"""Pass-3 polish: bottom nav, shortcuts sheet, back-to-top, billing receipt layout."""
import os, shutil, sys, tempfile, unittest

WORK = tempfile.mkdtemp(prefix="p3-test-")
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


class Polish3Tests(unittest.TestCase):
    def test_layout_extras_on_pages(self):
        c = appmod.app.test_client()
        for p in ("/", "/billing", "/products", "/invoices"):
            b = c.get(p, follow_redirects=True).get_data(as_text=True)
            for k in ('id="bnav"', 'id="totop"', 'id="keys"', "PASS 3"):
                self.assertIn(k, b, (p, k))

    def test_billing_still_works(self):
        c = appmod.app.test_client()
        b = c.get("/billing").get_data(as_text=True)
        self.assertIn('id="billForm"', b)
        self.assertIn("Generate Bill", b)


if __name__ == "__main__":
    unittest.main()
