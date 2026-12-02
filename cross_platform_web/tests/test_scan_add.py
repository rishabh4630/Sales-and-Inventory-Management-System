"""Scan & Add: one scan -> auto-filled product, AI price/category guess, re-scan = +stock."""
import json, os, shutil, sqlite3, sys, tempfile, unittest
from unittest import mock

WORK = tempfile.mkdtemp(prefix="scanadd-test-")
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


class ScanAddTests(unittest.TestCase):
    def setUp(self):
        # Role-based login (2 Dec 2026): a bare test_client() is
        # anonymous and redirects to /login, so log in as admin.
        self.c = appmod.app.test_client()
        self.c.get("/")  # init DB
        db = sqlite3.connect(os.path.join(WORK, "inventory.db"))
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
        with self.c.session_transaction() as s:
            s["user_id"] = uid
            s["user_name"] = "Test Admin"
            s["user_email"] = "admin@test.local"
        self.db = sqlite3.connect(os.path.join(WORK, "inventory.db"))
        self.db.row_factory = sqlite3.Row

    def test_page(self):
        b = self.c.get("/products/scan-add").get_data(as_text=True)
        self.assertIn("saCode", b)
        self.assertIn("Scan &amp; Add", b)

    def test_camera_resumes_after_scan(self):
        # Regression guard (2 Dec 2026): after pause() the html5-qrcode
        # state is PAUSED (3), not SCANNING (2). ready() used to guard
        # resume() on state 2, so the camera never resumed after the
        # first scan and the page sat on "Scanner paused" even though
        # the status line said "Ready -- scan the next product."
        b = self.c.get("/products/scan-add").get_data(as_text=True)
        self.assertIn("function resumeCam()", b)
        self.assertIn("getState() === 3", b)
        self.assertEqual(b.count("scanner.resume()"), 1)  # only inside resumeCam
        self.assertGreaterEqual(b.count("resumeCam()"), 4)  # def + ready + 2 error paths
        self.assertIn("codeIn.focus(); resumeCam();", b)  # ready()
        self.assertIn("say(d.error, true); busy = false; resumeCam(); return;", b)
        self.assertIn("busy = false; resumeCam(); });", b)  # fetch catch
        # the pause guard (pause only while SCANNING) must stay as-is
        self.assertIn("getState() === 2) { try { scanner.pause(true);", b)

    def test_new_product_from_openfoodfacts(self):
        off = {"name": "Parle-G Biscuits", "brand": "Parle", "image": "https://x/y.jpg", "category": "Biscuits and cakes", "quantity": "100 g"}
        with mock.patch.object(appmod, "openfoodfacts_lookup", return_value=off), \
             mock.patch.object(appmod, "_catalogue_name", return_value=None):
            d = self.c.get("/api/product/scan-info?code=8901719101234").get_json()
        self.assertEqual(d["status"], "new")
        self.assertEqual(d["name"], "Parle-G Biscuits 100 g")
        self.assertEqual(d["barcode"], "8901719101234")
        self.assertEqual(d["name_source"], "openfoodfacts")
        self.assertTrue(d["category_id"])  # a shop category matched by keyword

    def test_unknown_barcode_is_new_without_name(self):
        with mock.patch.object(appmod, "openfoodfacts_lookup", return_value=None), \
             mock.patch.object(appmod, "_catalogue_name", return_value=None):
            d = self.c.get("/api/product/scan-info?code=1234567890128").get_json()
        self.assertEqual((d["status"], d["name"]), ("new", ""))

    def test_existing_product_and_add_stock(self):
        row = self.db.execute("SELECT p_id, qty FROM products LIMIT 1").fetchone()
        d = self.c.get("/api/product/scan-info?code=" + row["p_id"]).get_json()
        self.assertEqual(d["status"], "exists")
        r = self.c.post("/api/product/add-stock", json={"code": row["p_id"], "qty": 5}).get_json()
        self.assertTrue(r["ok"])
        self.assertEqual(r["stock"], row["qty"] + 5)
        self.assertEqual(self.db.execute("SELECT qty FROM products WHERE p_id=?", (row["p_id"],)).fetchone()[0], row["qty"] + 5)

    def test_add_stock_validation(self):
        self.assertEqual(self.c.post("/api/product/add-stock", json={"code": "NOPE", "qty": 1}).status_code, 404)
        self.assertEqual(self.c.post("/api/product/add-stock", json={"code": "P001", "qty": 0}).status_code, 400)
        self.assertEqual(self.c.post("/api/product/add-stock", json={"code": "P001", "qty": "x"}).status_code, 400)

    def test_ai_guess_parses_json(self):
        cat = self.db.execute("SELECT cat_id, cat_name FROM categories LIMIT 1").fetchone()
        reply = 'Sure: {"mrp": 45, "category": "%s"}' % cat["cat_name"]
        with mock.patch.object(appmod, "_ai_complete", return_value=(reply, "gemini")):
            g = self.c.post("/api/ai/product-guess", json={"name": "Parle-G 100 g"}).get_json()
        self.assertEqual(g["price"], 45.0)
        self.assertEqual(g["category_id"], cat["cat_id"])

    def test_ai_guess_rejects_nonsense_and_failure(self):
        with mock.patch.object(appmod, "_ai_complete", return_value=('{"mrp": 99999999, "category": "Nope"}', "groq")):
            g = self.c.post("/api/ai/product-guess", json={"name": "X"}).get_json()
        self.assertIsNone(g["price"]); self.assertIsNone(g["category_id"])
        with mock.patch.object(appmod, "_ai_complete", return_value=(None, "no_key")):
            g = self.c.post("/api/ai/product-guess", json={"name": "X"}).get_json()
        self.assertEqual(g["error"], "no_key")
        self.assertEqual(self.c.post("/api/ai/product-guess", json={}).status_code, 400)

    def test_quick_add_then_rescan_is_exists(self):
        cid = self.db.execute("SELECT cat_id FROM categories LIMIT 1").fetchone()[0]
        r = self.c.post("/api/product/quick-add", json={"name": "Test Item", "cat_id": cid, "sprice": 20, "qty": 1, "barcode": "8901234567890"})
        self.assertEqual(r.status_code, 201)
        d = self.c.get("/api/product/scan-info?code=8901234567890").get_json()
        self.assertEqual(d["status"], "exists")
        self.assertEqual(d["name"], "Test Item")


if __name__ == "__main__":
    unittest.main()
