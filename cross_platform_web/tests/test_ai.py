"""Free AI features -- Gemini/Groq helper (mocked), /assistant page,
/api/ai/chat, /api/ai/describe, product image_url column + UI.

Network is MOCKED throughout: no test here depends on Gemini, Groq or
Pollinations. Run: <venv python> test_ai.py
"""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from unittest import mock

WORK = tempfile.mkdtemp(prefix="ai-test-")
shutil.copy(
    os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py"),
    os.path.join(WORK, "app.py"),
)
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "  Low stock mein 3 products hain.  "}]}}]}
GEMINI_ERR = {"error": {"code": 429, "message": "Quota exceeded"}}
GROQ_OK = {"choices": [{"message": {"content": "Groq se jawab."}}]}
FAKE_KEY = "test-key-123-never-real"


class FakeResp:
    def __init__(self, payload):
        self._payload = (
            payload.encode() if isinstance(payload, str) else json.dumps(payload).encode()
        )

    def read(self, n=-1):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _urlopen_for(mapping):
    """mapping: substring of the request URL -> FakeResp or exception."""
    def fake(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        for needle, resp in mapping.items():
            if needle in url:
                if isinstance(resp, Exception):
                    raise resp
                return FakeResp(resp)
        raise AssertionError("unexpected AI request URL: %s" % url)

    return fake


def admin_client():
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
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Admin"
        s["user_email"] = "admin@test.local"
    return c


class AiHelperTests(unittest.TestCase):
    def setUp(self):
        self._keyless = appmod.AI_KEYLESS_ENV
        appmod.AI_KEYLESS_ENV = False
        self._gemini = appmod.GEMINI_API_KEY
        self._groq = appmod.GROQ_API_KEY

    def tearDown(self):
        appmod.AI_KEYLESS_ENV = self._keyless
        appmod.GEMINI_API_KEY = self._gemini
        appmod.GROQ_API_KEY = self._groq

    def test_gemini_success_uses_flash_model(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = ""
        seen = []
        orig = _urlopen_for({"generativelanguage": GEMINI_OK})

        def spy(req, timeout=None):
            seen.append(req.full_url)
            return orig(req, timeout)

        with mock.patch.object(urllib.request, "urlopen", spy):
            text, provider = appmod._ai_complete("low stock kya hai?")
        self.assertEqual(text, "Low stock mein 3 products hain.")
        self.assertEqual(provider, "gemini")
        self.assertIn("gemini-3.8-flash", seen[0])
        # The key is in the outbound request URL (Gemini's documented
        # auth), never in the returned text.
        self.assertNotIn(FAKE_KEY, text)

    def test_gemini_429_falls_back_to_groq(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = "test-groq-key-456"
        mapping = {
            "generativelanguage": GEMINI_ERR,
            "groq": GROQ_OK,
        }
        with mock.patch.object(
            urllib.request, "urlopen", _urlopen_for(mapping)
        ):
            text, provider = appmod._ai_complete("aaj ki sale?")
        self.assertEqual(text, "Groq se jawab.")
        self.assertEqual(provider, "groq")

    def test_no_keys_returns_no_key(self):
        appmod.GEMINI_API_KEY = ""
        appmod.GROQ_API_KEY = ""
        with mock.patch.object(
            urllib.request, "urlopen", side_effect=AssertionError("no HTTP without a key")
        ):
            text, reason = appmod._ai_complete("kuch bhi")
        self.assertIsNone(text)
        self.assertEqual(reason, "no_key")

    def test_timeout_is_graceful_error_not_exception(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = ""
        with mock.patch.object(
            urllib.request, "urlopen",
            side_effect=urllib.error.URLError("timed out"),
        ):
            text, reason = appmod._ai_complete("kuch bhi")
        self.assertIsNone(text)
        self.assertEqual(reason, "error")

    def test_both_providers_failing_is_error(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = "test-groq-key-456"
        with mock.patch.object(
            urllib.request, "urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ):
            text, reason = appmod._ai_complete("kuch bhi")
        self.assertIsNone(text)
        self.assertEqual(reason, "error")

    def test_shop_summary_never_leaks_customer_details(self):
        db = sqlite3.connect(os.path.join(WORK, "inventory.db"))
        db.row_factory = sqlite3.Row
        db.execute(
            "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name,"
            " price, qty, order_date, status) VALUES (?,?,?,?,?,?,?,?,?)",
            ("ORD-TEST-1", "Secret Customer", "Secret Address", "9876543210",
             "Ceiling Fan", 100, 2, "2026-11-30", "Packed"),
        )
        db.commit()
        summary = appmod._shop_summary(db)
        db.close()
        self.assertNotIn("Secret Customer", summary)
        self.assertNotIn("9876543210", summary)
        self.assertNotIn("Secret Address", summary)
        self.assertIn("Ceiling Fan", summary)  # top sellers may name it


class AiEndpointTests(unittest.TestCase):
    def setUp(self):
        self._keyless = appmod.AI_KEYLESS_ENV
        appmod.AI_KEYLESS_ENV = False
        self._gemini = appmod.GEMINI_API_KEY
        self._groq = appmod.GROQ_API_KEY
        self.c = admin_client()

    def tearDown(self):
        appmod.AI_KEYLESS_ENV = self._keyless
        appmod.GEMINI_API_KEY = self._gemini
        appmod.GROQ_API_KEY = self._groq

    def test_chat_requires_login(self):
        # Role-based login since 2 Dec 2026: anonymous chat is sent to
        # /login; a logged-in user with no key gets the no_key answer.
        appmod.GEMINI_API_KEY = ""
        appmod.GROQ_API_KEY = ""
        anon = appmod.app.test_client()
        r = anon.post("/api/ai/chat", json={"message": "hi"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))
        r = self.c.post("/api/ai/chat", json={"message": "hi"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json().get("error"), "no_key")

    def test_assistant_page_requires_login(self):
        anon = appmod.app.test_client()
        r = anon.get("/assistant")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))

    def test_assistant_page_loads_without_key_and_explains(self):
        appmod.GEMINI_API_KEY = ""
        appmod.GROQ_API_KEY = ""
        r = self.c.get("/assistant")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("AI Assistant", html)
        self.assertIn("aiChatInput", html)
        self.assertIn("aiSpeakToggle", html)
        self.assertIn("ai-mic", html)
        # Speaker emoji sits right before the auto-speak checkbox label.
        self.assertIn("🔊 <label><input type=\"checkbox\" id=\"aiSpeakToggle\"> Jawab bol kar sunayein</label>", html)
        # The no-key notice names the env var to set, in Hinglish.
        self.assertIn("GEMINI_API_KEY", html)
        self.assertIn("key chahiye", html)

    def test_assistant_page_with_key_has_no_notice(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        r = self.c.get("/assistant")
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn("aiChatInput", html)
        self.assertNotIn("key chahiye", html)

    def test_chat_success_never_leaks_key(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = ""
        with mock.patch.object(
            urllib.request, "urlopen",
            _urlopen_for({"generativelanguage": GEMINI_OK}),
        ):
            r = self.c.post("/api/ai/chat", json={"message": "low stock kya hai?"})
        self.assertEqual(r.status_code, 200)
        body = r.get_data(as_text=True)
        self.assertNotIn(FAKE_KEY, body)
        data = r.get_json()
        self.assertEqual(data["reply"], "Low stock mein 3 products hain.")
        self.assertEqual(data["provider"], "gemini")

    def test_chat_no_key_is_graceful(self):
        appmod.GEMINI_API_KEY = ""
        appmod.GROQ_API_KEY = ""
        r = self.c.post("/api/ai/chat", json={"message": "low stock?"})
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["error"], "no_key")
        self.assertTrue(data["needs_key"])
        self.assertIn("GEMINI_API_KEY", data["message"])

    def test_chat_too_long_and_empty(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        r = self.c.post("/api/ai/chat", json={"message": "x" * 501})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/ai/chat", json={"message": "   "})
        self.assertEqual(r.status_code, 400)

    def test_describe_success(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        appmod.GROQ_API_KEY = ""
        with mock.patch.object(
            urllib.request, "urlopen",
            _urlopen_for({"generativelanguage": GEMINI_OK}),
        ):
            r = self.c.post(
                "/api/ai/describe",
                json={"name": "Ceiling Fan", "category": "Electronics"},
            )
        self.assertEqual(r.status_code, 200)
        data = r.get_json()
        self.assertEqual(data["description"], "Low stock mein 3 products hain.")
        self.assertNotIn(FAKE_KEY, r.get_data(as_text=True))

    def test_describe_requires_name(self):
        appmod.GEMINI_API_KEY = FAKE_KEY
        r = self.c.post("/api/ai/describe", json={"name": ""})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/ai/describe", json={"name": "x" * 121})
        self.assertEqual(r.status_code, 400)

    def test_describe_no_key(self):
        appmod.GEMINI_API_KEY = ""
        appmod.GROQ_API_KEY = ""
        r = self.c.post("/api/ai/describe", json={"name": "Fan"})
        data = r.get_json()
        self.assertEqual(data["error"], "no_key")


class ImageUrlTests(unittest.TestCase):
    def setUp(self):
        self.c = admin_client()

    def _db(self):
        return sqlite3.connect(os.path.join(WORK, "inventory.db"))

    def test_migration_adds_image_url_to_old_db(self):
        db = self._db()
        cols = {r[1] for r in db.execute("PRAGMA table_info(products)").fetchall()}
        self.assertIn("image_url", cols)
        db.execute("ALTER TABLE products DROP COLUMN image_url")
        db.commit()
        cols = {r[1] for r in db.execute("PRAGMA table_info(products)").fetchall()}
        self.assertNotIn("image_url", cols)
        appmod._migrate(db)
        db.commit()
        cols = {r[1] for r in db.execute("PRAGMA table_info(products)").fetchall()}
        self.assertIn("image_url", cols)
        db.close()

    def test_add_product_saves_image_url(self):
        img = "https://image.pollinations.ai/prompt/test?width=512&height=512&seed=7"
        r = self.c.post("/products", data={
            "p_name": "AI Photo Fan", "cat_id": "CT02", "qty": "5",
            "mesure": "pcs", "price": "100", "sprice": "150",
            "p_desc": "", "supplier": "", "image_url": img,
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        db = self._db()
        row = db.execute(
            "SELECT image_url FROM products WHERE p_name=?", ("AI Photo Fan",)
        ).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], img)

    def test_bad_image_url_is_dropped_not_saved(self):
        r = self.c.post("/products", data={
            "p_name": "Bad URL Fan", "cat_id": "CT02", "qty": "1",
            "mesure": "pcs", "price": "10", "sprice": "20",
            "image_url": "ftp://evil.example/x.jpg",
        }, follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        db = self._db()
        row = db.execute(
            "SELECT image_url FROM products WHERE p_name=?", ("Bad URL Fan",)
        ).fetchone()
        db.close()
        self.assertIsNotNone(row)
        self.assertIsNone(row[0])

    def test_products_page_shows_thumbnail_and_ai_buttons(self):
        img = "https://image.pollinations.ai/prompt/test?width=512&height=512&seed=9"
        self.c.post("/products", data={
            "p_name": "Thumb Fan", "cat_id": "CT02", "qty": "2",
            "mesure": "pcs", "price": "10", "sprice": "20", "image_url": img,
        }, follow_redirects=True)
        r = self.c.get("/products", query_string={"q": "Thumb Fan"})
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        # & in the URL is HTML-escaped to &amp; in the page source.
        self.assertIn(img.replace("&", "&amp;"), html)
        self.assertIn("AI se likho", html)
        self.assertIn("AI se photo banao", html)
        self.assertIn("ai-mic", html)
        self.assertIn('name="image_url"', html)
        self.assertIn('href="/assistant"', html)

    def test_labels_page_shows_product_image(self):
        img = "https://image.pollinations.ai/prompt/test?width=512&height=512&seed=11"
        self.c.post("/products", data={
            "p_name": "Label Fan", "cat_id": "CT02", "qty": "2",
            "mesure": "pcs", "price": "10", "sprice": "20", "image_url": img,
        }, follow_redirects=True)
        r = self.c.get("/products/labels")
        self.assertEqual(r.status_code, 200)
        self.assertIn(img.replace("&", "&amp;"), r.get_data(as_text=True))

    def test_edit_page_prefills_image_url(self):
        img = "https://image.pollinations.ai/prompt/test?width=512&height=512&seed=13"
        self.c.post("/products", data={
            "p_name": "Edit Fan", "cat_id": "CT02", "qty": "2",
            "mesure": "pcs", "price": "10", "sprice": "20", "image_url": img,
        }, follow_redirects=True)
        db = self._db()
        pid = db.execute(
            "SELECT p_id FROM products WHERE p_name=?", ("Edit Fan",)
        ).fetchone()[0]
        db.close()
        r = self.c.get("/products/edit/%s" % pid)
        html = r.get_data(as_text=True)
        self.assertEqual(r.status_code, 200)
        self.assertIn('value="%s"' % img.replace("&", "&amp;"), html)
        self.assertIn("AI se likho", html)
        self.assertIn("AI se photo banao", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
