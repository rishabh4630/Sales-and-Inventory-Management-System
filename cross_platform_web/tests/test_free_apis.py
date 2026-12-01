"""Free AI / free API additions: Settings keys, keyless fallback, insights, holidays."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

WORK = tempfile.mkdtemp(prefix="freeapi-test-")
SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
shutil.copy(os.path.join(SRC, "app.py"), os.path.join(WORK, "app.py"))
shutil.copy(os.path.join(SRC, "barcode_names.csv"), os.path.join(WORK, "barcode_names.csv"))
sys.path.insert(0, WORK)
os.chdir(WORK)
import app as appmod  # noqa: E402


class FakeResp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()
    def read(self, n=-1):
        return self._b
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


POLL_OK = {"choices": [{"message": {"content": "- Reorder rice first\n- Sell soap offers"}}]}


class FreeApiTests(unittest.TestCase):
    def setUp(self):
        self.c = appmod.app.test_client()
        self._saved = (appmod.GEMINI_API_KEY, appmod.GROQ_API_KEY, appmod.AI_KEYLESS_ENV)
        appmod.GEMINI_API_KEY = appmod.GROQ_API_KEY = ""
        appmod.AI_KEYLESS_ENV = True
        appmod._AI_CACHE.clear()

    def tearDown(self):
        appmod.GEMINI_API_KEY, appmod.GROQ_API_KEY, appmod.AI_KEYLESS_ENV = self._saved

    def test_keys_saved_in_settings_and_never_echoed(self):
        r = self.c.post("/settings", data={"shop_name": "S", "gemini_api_key": "AIzaTESTKEY1234", "ai_keyless": "on"}, follow_redirects=True)
        html = r.get_data(as_text=True)
        self.assertNotIn("AIzaTESTKEY1234", html)
        self.assertIn("saved", html)
        with appmod.app.test_request_context():
            self.assertEqual(appmod._gemini_key(), "AIzaTESTKEY1234")
        self.c.post("/settings", data={"shop_name": "S", "clear_gemini_api_key": "1", "ai_keyless": "on"})
        with appmod.app.test_request_context():
            self.assertEqual(appmod._gemini_key(), "")

    def test_bad_key_rejected(self):
        r = self.c.post("/settings", data={"shop_name": "S", "groq_api_key": "has space"}, follow_redirects=True)
        self.assertIn("looks invalid", r.get_data(as_text=True))

    def test_keyless_fallback_used_when_no_keys(self):
        with mock.patch.object(appmod.urllib.request, "urlopen", return_value=FakeResp(POLL_OK)):
            text, provider = appmod._ai_complete("hello")
        self.assertEqual(provider, "free")
        self.assertIn("Reorder rice", text)

    def test_keyless_can_be_disabled(self):
        appmod.AI_KEYLESS_ENV = False
        with mock.patch.object(appmod.urllib.request, "urlopen", side_effect=AssertionError("no http")):
            text, reason = appmod._ai_complete("hello")
        self.assertIsNone(text)
        self.assertEqual(reason, "no_key")

    def test_insights_endpoint_and_cache(self):
        with mock.patch.object(appmod.urllib.request, "urlopen", return_value=FakeResp(POLL_OK)) as m:
            r1 = self.c.post("/api/ai/insights", json={"topic": "daily"}).get_json()
            r2 = self.c.post("/api/ai/insights", json={"topic": "daily"}).get_json()
        self.assertIn("Reorder rice", r1["reply"])
        self.assertTrue(r2.get("cached"))
        self.assertEqual(m.call_count, 1)
        self.assertEqual(self.c.post("/api/ai/insights", json={"topic": "x"}).status_code, 400)

    def test_holidays(self):
        rows = [{"date": "2099-01-26", "name": "Republic Day"}, {"date": "2000-01-01", "name": "Old"}]
        appmod._HOLIDAY_CACHE.update(at=0.0, rows=[])
        with mock.patch.object(appmod.urllib.request, "urlopen", return_value=FakeResp(rows)):
            d = self.c.get("/api/holidays").get_json()
        self.assertEqual([h["name"] for h in d["holidays"]], ["Republic Day"])

    def test_holidays_fail_gracefully(self):
        appmod._HOLIDAY_CACHE.update(at=0.0, rows=[])
        with mock.patch.object(appmod.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertEqual(self.c.get("/api/holidays").get_json(), {"holidays": []})

    def test_pages_have_ai_widgets(self):
        self.assertIn("aiInsightBtn", self.c.get("/").get_data(as_text=True))
        self.assertIn("aiReorderBtn", self.c.get("/reorder").get_data(as_text=True))
        self.assertIn("gemini_api_key", self.c.get("/settings").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
