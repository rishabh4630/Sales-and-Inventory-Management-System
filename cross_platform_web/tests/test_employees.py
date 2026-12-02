"""Employee fields tests -- /employees add form + list.

Employee ID is automatic (E01, E02... via _next_id, no ID input in the
form). Email and Shift Timing are stored columns; Profile Photo is an
optional JPG/PNG upload (max 2 MB) saved under static/emp_photos/ and
shown as a 48px thumbnail in the list.

Run: <venv python> test_employees.py
"""
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

WORK = tempfile.mkdtemp(prefix="employees-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

# 1x1 transparent PNG fixture.
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _db():
    db = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    db.row_factory = sqlite3.Row
    return db


def make_client():
    db = _db()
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


def make_customer_client():
    db = _db()
    db.execute(
        "INSERT OR IGNORE INTO users (name, email, role, created_on, phone)"
        " VALUES (?,?,?,?,?)",
        ("Test Customer", "cust@test.local", "customer", "2026-11-29", "9876500101"),
    )
    db.commit()
    uid = db.execute(
        "SELECT id FROM users WHERE email='cust@test.local'"
    ).fetchone()[0]
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = "Test Customer"
        s["user_email"] = "cust@test.local"
    return c


def _wipe_employees():
    # Fresh DB seeds 5 demo employees (E01-E05); wipe so each test sees
    # exactly the employees it adds (and _next_id restarts at E01).
    db = _db()
    db.execute("DELETE FROM employees")
    db.commit()
    db.close()


class EmployeeFieldsTests(unittest.TestCase):
    def setUp(self):
        self.c = make_client()
        _wipe_employees()

    def _add(self, **over):
        data = {
            "ename": "Amit Kumar",
            "eadd": "Lucknow",
            "pno": "98765 43210",
            "doj": "2026-01-15",
            "basic": "18000",
            "email": "amit@shop.com",
            "shift": "9 AM - 6 PM",
        }
        data.update(over)
        # Aadhar card is mandatory: every _add submit carries a valid
        # one unless the caller says otherwise.
        if "aadhar" not in data:
            data["aadhar"] = (io.BytesIO(PNG_1X1), "aadhar.png")
        return self.c.post(
            "/employees", data=data,
            content_type="multipart/form-data", follow_redirects=True,
        )

    def test_add_employee_with_email_and_shift(self):
        r = self._add()
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        self.assertIn("Amit Kumar", b)
        self.assertIn("amit@shop.com", b)
        self.assertIn("9 AM - 6 PM", b)
        db = _db()
        row = db.execute("SELECT * FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        self.assertIsNotNone(row)
        # Employee ID is automatic: first employee after wipe is E01.
        self.assertEqual(row[0], "E01")
        self.assertEqual(row["email"], "amit@shop.com")
        self.assertEqual(row["shift"], "9 AM - 6 PM")
        self.assertIn("E01", b)

    def test_invalid_email_rejected(self):
        r = self._add(email="not-an-email")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Email address galat hai.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_employee_without_photo_saves(self):
        r = self._add()
        self.assertEqual(r.status_code, 200)
        db = _db()
        row = db.execute("SELECT photo FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        self.assertIsNone(row[0])

    def test_photo_upload(self):
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "eadd": "Lucknow",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "email": "amit@shop.com",
                "shift": "9 AM - 6 PM",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        db = _db()
        row = db.execute("SELECT photo FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        self.assertEqual(row[0], "/static/emp_photos/E01.png")
        self.assertTrue(os.path.isfile(os.path.join(WORK, "static", "emp_photos", "E01.png")))
        # The list shows the thumbnail and the photo is served.
        self.assertIn("/static/emp_photos/E01.png", r.get_data(as_text=True))
        img = self.c.get("/static/emp_photos/E01.png")
        self.assertEqual(img.status_code, 200)
        img.close()

    def test_bad_photo_extension_rejected(self):
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(b"GIF89a"), "face.gif"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("Profile photo must be a JPG or PNG image.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_oversize_photo_rejected(self):
        big = b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024 + 1)
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(big), "face.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("Profile photo must be under 2 MB.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_delete_removes_row_and_photo(self):
        self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        photo_path = os.path.join(WORK, "static", "emp_photos", "E01.png")
        self.assertTrue(os.path.isfile(photo_path))
        r = self.c.post("/employees/delete/E01", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        # The name still appears in the form placeholder ("e.g. Amit
        # Kumar"), so assert on the table cell, not the raw name.
        self.assertNotIn("<td>Amit Kumar</td>", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)
        self.assertFalse(os.path.exists(photo_path))


class AadharTests(unittest.TestCase):
    """Aadhar card upload -- same shape as the profile photo, but the
    image is an ID document: it is served only through the authenticated
    /employees/aadhar/<empid> route, never from the public static route.
    """

    def setUp(self):
        self.c = make_client()
        _wipe_employees()

    def _add_with_aadhar(self, aadhar="default", **over):
        data = {
            "ename": "Amit Kumar",
            "eadd": "Lucknow",
            "pno": "98765 43210",
            "doj": "2026-01-15",
            "basic": "18000",
            "email": "amit@shop.com",
            "shift": "9 AM - 6 PM",
        }
        data.update(over)
        # Fresh stream per call: a BytesIO default argument would be
        # created once and closed by the test client after first use.
        if aadhar == "default":
            aadhar = (io.BytesIO(PNG_1X1), "aadhar.png")
        if aadhar is not None:
            data["aadhar"] = aadhar
        return self.c.post(
            "/employees", data=data,
            content_type="multipart/form-data", follow_redirects=True,
        )

    def test_aadhar_upload(self):
        r = self._add_with_aadhar()
        self.assertEqual(r.status_code, 200)
        db = _db()
        row = db.execute("SELECT aadhar FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        self.assertEqual(row[0], "/static/emp_aadhar/E01.png")
        self.assertTrue(os.path.isfile(os.path.join(WORK, "static", "emp_aadhar", "E01.png")))
        # The list links the thumbnail to the authenticated route.
        self.assertIn("/employees/aadhar/E01", r.get_data(as_text=True))
        # The route serves the image to a signed-in admin.
        img = self.c.get("/employees/aadhar/E01")
        self.assertEqual(img.status_code, 200)
        self.assertEqual(img.data, PNG_1X1)
        img.close()

    def test_photo_and_aadhar_together(self):
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        db = _db()
        row = db.execute("SELECT photo, aadhar FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        self.assertEqual(row["photo"], "/static/emp_photos/E01.png")
        self.assertEqual(row["aadhar"], "/static/emp_aadhar/E01.png")
        self.assertTrue(os.path.isfile(os.path.join(WORK, "static", "emp_photos", "E01.png")))
        self.assertTrue(os.path.isfile(os.path.join(WORK, "static", "emp_aadhar", "E01.png")))

    def test_aadhar_route_blocked_for_anonymous_and_customer(self):
        self._add_with_aadhar()
        anon = appmod.app.test_client()
        r = anon.get("/employees/aadhar/E01")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/login"))
        self.assertNotIn(b"\x89PNG", r.data)
        cust = make_customer_client()
        r = cust.get("/employees/aadhar/E01")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        self.assertNotIn(b"\x89PNG", r.data)

    def test_aadhar_static_path_not_public(self):
        # The file lives under static/emp_aadhar/, but the login guard
        # excludes that prefix from the anonymous static allow-list, so
        # the public static route must not serve it.
        self._add_with_aadhar()
        anon = appmod.app.test_client()
        r = anon.get("/static/emp_aadhar/E01.png")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn(b"\x89PNG", r.data)
        cust = make_customer_client()
        r = cust.get("/static/emp_aadhar/E01.png")
        self.assertEqual(r.status_code, 302)
        self.assertNotIn(b"\x89PNG", r.data)

    def test_aadhar_route_404_when_missing(self):
        r = self.c.get("/employees/aadhar/E99")
        self.assertEqual(r.status_code, 404)

    def test_bad_aadhar_extension_rejected(self):
        r = self._add_with_aadhar(aadhar=(io.BytesIO(b"GIF89a"), "card.gif"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Aadhar card must be a JPG or PNG image.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_oversize_aadhar_rejected(self):
        big = b"\x89PNG\r\n\x1a\n" + b"x" * (2 * 1024 * 1024 + 1)
        r = self._add_with_aadhar(aadhar=(io.BytesIO(big), "card.png"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("Aadhar card must be under 2 MB.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_bad_aadhar_does_not_orphan_photo(self):
        # Both files are validated before either is written: a bad
        # Aadhar must not leave the valid photo on disk.
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(b"GIF89a"), "card.gif"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("Aadhar card must be a JPG or PNG image.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)
        self.assertFalse(os.path.exists(os.path.join(WORK, "static", "emp_photos", "E01.png")))

    def test_employee_without_aadhar_rejected(self):
        # Aadhar card is MANDATORY: a valid form with everything
        # except the Aadhar file is not saved, and the alert names it.
        r = self._add_with_aadhar(aadhar=None)
        self.assertEqual(r.status_code, 200)
        self.assertIn("Aadhar card upload karna zaroori hai.", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_delete_removes_row_and_aadhar(self):
        self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        aadhar_path = os.path.join(WORK, "static", "emp_aadhar", "E01.png")
        photo_path = os.path.join(WORK, "static", "emp_photos", "E01.png")
        self.assertTrue(os.path.isfile(aadhar_path))
        self.assertTrue(os.path.isfile(photo_path))
        r = self.c.post("/employees/delete/E01", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)
        self.assertFalse(os.path.exists(aadhar_path))
        self.assertFalse(os.path.exists(photo_path))


class ShiftTimingPresetsTests(unittest.TestCase):
    # Shift Timing: a <datalist> with 3 presets on the input -- pick one
    # or type any custom timing. The POST handler stores the raw string
    # as-is (preset or custom); no allow-list.
    PRESETS = ("9 AM – 6 PM", "10 AM – 7 PM", "12 PM – 9 PM")

    def setUp(self):
        self.c = make_client()
        _wipe_employees()

    def _add(self, shift):
        return self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "shift": shift,
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )

    def _shift_in_db(self):
        db = _db()
        row = db.execute("SELECT shift FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        return row[0] if row else None

    def test_datalist_with_three_presets(self):
        r = self.c.get("/employees")
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        self.assertIn('<input name="shift" list="shiftOptions"', b)
        self.assertIn('<datalist id="shiftOptions">', b)
        for preset in self.PRESETS:
            self.assertIn('<option value="%s">' % preset, b)
        self.assertIn('placeholder="e.g. 9 AM – 6 PM"', b)

    def test_preset_shift_saves(self):
        r = self._add("10 AM – 7 PM")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._shift_in_db(), "10 AM – 7 PM")
        self.assertIn("10 AM – 7 PM", r.get_data(as_text=True))

    def test_custom_typed_shift_saves(self):
        # A manually typed timing (not one of the presets) saves as-is.
        r = self._add("8 AM – 4 PM")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._shift_in_db(), "8 AM – 4 PM")
        self.assertIn("8 AM – 4 PM", r.get_data(as_text=True))

    def test_empty_shift_still_saves(self):
        r = self._add("")
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(self._shift_in_db())


class EmployeeValidationTests(unittest.TestCase):
    """Strict add-form validation: only the essential fields are
    mandatory (Name, Phone, Date of Joining, Basic Salary, Aadhar
    Card); the rest stay optional but must be valid when filled. On
    ANY error the employee is NOT saved, no file is written, and ONE
    alert names every bad field.
    """

    def setUp(self):
        self.c = make_client()
        _wipe_employees()

    def _add(self, **over):
        data = {
            "ename": "Amit Kumar",
            "eadd": "Lucknow",
            "pno": "98765 43210",
            "doj": "2026-01-15",
            "basic": "18000",
            "email": "amit@shop.com",
            "shift": "9 AM - 6 PM",
        }
        data.update(over)
        # Aadhar card is mandatory: every _add submit carries a valid
        # one unless the caller says otherwise.
        if "aadhar" not in data:
            data["aadhar"] = (io.BytesIO(PNG_1X1), "aadhar.png")
        return self.c.post(
            "/employees", data=data,
            content_type="multipart/form-data", follow_redirects=True,
        )

    def _count(self):
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        db.close()
        return n

    def _row(self):
        db = _db()
        row = db.execute("SELECT * FROM employees WHERE ename=?", ("Amit Kumar",)).fetchone()
        db.close()
        return row

    def test_missing_name_rejected(self):
        r = self._add(ename="")
        self.assertIn("Name bharna zaroori hai.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_missing_phone_rejected(self):
        r = self._add(pno="")
        self.assertIn("Phone number bharna zaroori hai.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_missing_joining_date_rejected(self):
        r = self._add(doj="")
        self.assertIn("Joining date bharna zaroori hai.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_missing_salary_rejected(self):
        r = self._add(basic="")
        self.assertIn("Basic salary bharna zaroori hai.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_short_phone_rejected(self):
        r = self._add(pno="987654321")
        self.assertIn("Phone number galat hai — 10 digit ka number daalo.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_phone_with_letters_rejected(self):
        r = self._add(pno="98765abcde")
        self.assertIn("Phone number galat hai — 10 digit ka number daalo.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_phone_not_starting_with_mobile_digit_rejected(self):
        r = self._add(pno="5876543210")
        self.assertIn("Phone number galat hai — 10 digit ka number daalo.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_plus91_phone_saves_cleaned(self):
        r = self._add(pno="+91 98765 43210")
        self.assertEqual(r.status_code, 200)
        row = self._row()
        self.assertIsNotNone(row)
        self.assertEqual(row["pno"], "9876543210")

    def test_zero_salary_rejected(self):
        r = self._add(basic="0")
        self.assertIn("Salary 0 se zyada honi chahiye.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_negative_salary_rejected(self):
        r = self._add(basic="-5000")
        self.assertIn("Salary 0 se zyada honi chahiye.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_non_numeric_salary_rejected(self):
        r = self._add(basic="eighteen")
        self.assertIn("Basic salary ek number honi chahiye.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_future_joining_date_rejected(self):
        r = self._add(doj="2099-01-01")
        self.assertIn("Joining date aane wale din ki nahi ho sakti.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_unparseable_joining_date_rejected(self):
        r = self._add(doj="not-a-date")
        self.assertIn("Joining date galat hai — sahi date daalo.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)

    def test_two_bad_fields_both_named(self):
        # One submit with two bad fields: nothing saved, and the
        # single alert names BOTH problems.
        r = self._add(pno="123", basic="0")
        b = r.get_data(as_text=True)
        self.assertIn("Phone number galat hai — 10 digit ka number daalo.", b)
        self.assertIn("Salary 0 se zyada honi chahiye.", b)
        self.assertEqual(self._count(), 0)

    def test_bad_fields_with_valid_photo_writes_no_file(self):
        # A bad submit with a valid photo: no employee, no file left
        # on disk. (An earlier test in this module may have written
        # the same path, so clear it first.)
        photo_path = os.path.join(WORK, "static", "emp_photos", "E01.png")
        if os.path.exists(photo_path):
            os.remove(photo_path)
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "123",
                "doj": "2026-01-15",
                "basic": "18000",
                "photo": (io.BytesIO(PNG_1X1), "face.png"),
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertIn("Phone number galat hai — 10 digit ka number daalo.", r.get_data(as_text=True))
        self.assertEqual(self._count(), 0)
        self.assertFalse(os.path.exists(os.path.join(WORK, "static", "emp_photos", "E01.png")))

    def test_valid_minimal_form_saves(self):
        # Only the mandatory fields (the four text fields + the
        # Aadhar file): optional ones stay empty.
        r = self.c.post(
            "/employees",
            data={
                "ename": "Amit Kumar",
                "pno": "98765 43210",
                "doj": "2026-01-15",
                "basic": "18000",
                "aadhar": (io.BytesIO(PNG_1X1), "aadhar.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(r.status_code, 200)
        row = self._row()
        self.assertIsNotNone(row)
        self.assertEqual(row["empid"], "E01")
        self.assertEqual(row["pno"], "9876543210")
        self.assertEqual(row["doj"], "2026-01-15")
        self.assertEqual(row["basic"], 18000.0)
        self.assertIsNone(row["email"])
        self.assertIsNone(row["shift"])
        self.assertIsNone(row["eadd"])

    def test_mandatory_inputs_have_required_attribute(self):
        # First line of defence in the browser; the server check is
        # the real guarantee.
        r = self.c.get("/employees")
        b = r.get_data(as_text=True)
        self.assertIn('<input name="pno" placeholder="98765 43210" required>', b)
        self.assertIn('<input name="doj" type="date" required>', b)
        self.assertIn('name="basic" type="number" step="0.01" min="0.01" placeholder="18000" required', b)


class MandatoryStarTests(unittest.TestCase):
    """Red star on the mandatory field labels only: Name, Phone, Date
    of Joining, Basic Salary, Aadhar Card. The four optional fields
    (Email, Address, Shift Timing, Profile Photo) show no star. The
    star survives the Hindi translation (the _BODY_HI entries carry
    the same span), so it is checked in both languages.
    """
    MANDATORY = (
        "Name",
        "Phone",
        "Date of Joining",
        "Basic Salary (&#8377;)",
        "Aadhar Card",
    )
    OPTIONAL = ("Address", "Email Address", "Shift Timing", "Profile Photo")
    MANDATORY_HI = (
        "नाम",
        "फ़ोन",
        "शामिल होने की तारीख",
        "मूल वेतन (&#8377;)",
        "आधार कार्ड",
    )

    def setUp(self):
        self.c = make_client()
        _wipe_employees()

    def test_mandatory_labels_have_red_star(self):
        r = self.c.get("/employees")
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        # The red-star class itself is in the page stylesheet.
        self.assertIn(".req { color: #dc2626; }", b)
        for label in self.MANDATORY:
            self.assertIn(
                '<label>%s <span class="req">*</span></label>' % label, b
            )
        # Exactly five stars on the whole form -- one per mandatory
        # field, none anywhere else.
        self.assertEqual(b.count('<span class="req">*</span>'), 5)

    def test_optional_labels_have_no_star(self):
        r = self.c.get("/employees")
        b = r.get_data(as_text=True)
        for label in self.OPTIONAL:
            self.assertIn("<label>%s</label>" % label, b)
            self.assertNotIn(
                '<label>%s <span class="req">*</span></label>' % label, b
            )

    def test_hindi_starred_labels(self):
        self.c.get("/lang/hi")
        r = self.c.get("/employees")
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        for label in self.MANDATORY_HI:
            self.assertIn(
                '<label>%s <span class="req">*</span></label>' % label, b
            )
        self.assertEqual(b.count('<span class="req">*</span>'), 5)
        # No English starred label survives the translation.
        for label in self.MANDATORY:
            self.assertNotIn(
                '<label>%s <span class="req">*</span></label>' % label, b
            )


if __name__ == "__main__":
    unittest.main()
