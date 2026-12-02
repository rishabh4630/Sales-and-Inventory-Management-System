"""Employee attendance tests -- /attendance daily marking + monthly summary.

One row per employee per day (UNIQUE(empid, att_date)); re-marking a day
updates the row, never duplicates it. Future dates and bad statuses are
rejected. Customers cannot reach the page (same guard as /employees).
Deleting an employee removes their attendance rows.

Run: <venv python> test_attendance.py
"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta

WORK = tempfile.mkdtemp(prefix="attendance-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402


def _db():
    db = sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)
    db.row_factory = sqlite3.Row
    return db


def _client(role="admin"):
    db = _db()
    if role == "admin":
        name, email = "Test Admin", "admin@test.local"
    else:
        name, email = "Test Customer", "cust@test.local"
    db.execute(
        "INSERT OR IGNORE INTO users (name, email, role, created_on, phone)"
        " VALUES (?,?,?,?,?)",
        (name, email, role, "2026-11-29", "9876500101" if role == "customer" else None),
    )
    db.commit()
    uid = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()[0]
    db.close()
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["user_id"] = uid
        s["user_name"] = name
        s["user_email"] = email
    return c


def _seed_employees(*names):
    # Fresh DB seeds 5 demo employees; wipe so each test sees exactly the
    # employees it adds, and wipe attendance too.
    db = _db()
    db.execute("DELETE FROM attendance")
    db.execute("DELETE FROM employees")
    for i, name in enumerate(names, start=1):
        db.execute(
            "INSERT INTO employees (empid, ename, eadd, pno, doj, basic) VALUES (?,?,?,?,?,?)",
            ("E%02d" % i, name, "Lucknow", "98765 43210", "2026-01-15", 12000),
        )
    db.commit()
    db.close()


class AttendanceTests(unittest.TestCase):
    def setUp(self):
        self.c = _client("admin")
        _seed_employees("Amit Kumar", "Rita Sharma", "Vikram Singh", "Sunita Devi")

    def _mark(self, att_date, marks, **kw):
        data = {"att_date": att_date}
        for empid, status in marks.items():
            data["status_" + empid] = status
        data.update(kw)
        return self.c.post("/attendance", data=data, follow_redirects=True)

    def test_page_loads_for_admin(self):
        r = self.c.get("/attendance")
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        self.assertIn("Attendance", b)
        for name in ("Amit Kumar", "Rita Sharma", "Vikram Singh", "Sunita Devi"):
            self.assertIn(name, b)
        self.assertIn("Save Attendance", b)
        self.assertIn("Monthly Summary", b)

    def test_mark_all_four_statuses(self):
        r = self._mark(
            "2026-11-20",
            {"E01": "Present", "E02": "Absent", "E03": "Half Day", "E04": "Leave"},
            note_E01="On time",
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("Attendance saved for 4 employee(s)", r.get_data(as_text=True))
        db = _db()
        rows = db.execute("SELECT empid, status, note FROM attendance ORDER BY empid").fetchall()
        db.close()
        self.assertEqual(
            [(x["empid"], x["status"]) for x in rows],
            [("E01", "Present"), ("E02", "Absent"), ("E03", "Half Day"), ("E04", "Leave")],
        )
        self.assertEqual(rows[0]["note"], "On time")
        # Marked statuses are pre-filled when the day is opened again.
        b = self.c.get("/attendance?att_date=2026-11-20").get_data(as_text=True)
        self.assertIn('name="status_E01" value="Present" checked', b)
        self.assertIn('name="status_E02" value="Absent" checked', b)
        self.assertIn('name="status_E04" value="Leave" checked', b)

    def test_remark_updates_not_duplicates(self):
        self._mark("2026-11-20", {"E01": "Present", "E02": "Absent"})
        r = self._mark("2026-11-20", {"E01": "Absent", "E02": "Present", "E03": "Leave"})
        self.assertIn("Attendance saved for 3 employee(s)", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM attendance WHERE att_date='2026-11-20'").fetchone()[0]
        rows = {x["empid"]: x["status"] for x in db.execute("SELECT empid, status FROM attendance").fetchall()}
        db.close()
        self.assertEqual(n, 3)
        self.assertEqual(rows, {"E01": "Absent", "E02": "Present", "E03": "Leave"})

    def test_invalid_status_rejected(self):
        r = self._mark("2026-11-20", {"E01": "Present", "E02": "Sleeping"})
        self.assertIn("Invalid attendance status", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_future_date_rejected(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        r = self._mark(tomorrow, {"E01": "Present"})
        self.assertIn("cannot be marked for a future date", r.get_data(as_text=True))
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_monthly_summary_counts(self):
        self._mark("2026-10-05", {"E01": "Present", "E02": "Absent"})
        self._mark("2026-10-06", {"E01": "Present", "E02": "Present"})
        self._mark("2026-10-07", {"E01": "Absent"})
        self._mark("2026-11-01", {"E01": "Present"})
        b = self.c.get("/attendance?month=2026-10").get_data(as_text=True)
        # E01: Present 2, Absent 1, Half Day 0, Leave 0, total 3.
        self.assertIn(
            "<td>E01</td><td>Amit Kumar</td><td class='num'>2</td><td class='num'>1</td>"
            "<td class='num'>0</td><td class='num'>0</td><td class='num'>3</td>",
            b,
        )
        # E02: Present 1, Absent 1, total 2.
        self.assertIn(
            "<td>E02</td><td>Rita Sharma</td><td class='num'>1</td><td class='num'>1</td>"
            "<td class='num'>0</td><td class='num'>0</td><td class='num'>2</td>",
            b,
        )
        # E03 never marked in October: all zeros, not a missing row.
        self.assertIn(
            "<td>E03</td><td>Vikram Singh</td><td class='num'>0</td><td class='num'>0</td>"
            "<td class='num'>0</td><td class='num'>0</td><td class='num'>0</td>",
            b,
        )
        # The November mark must not leak into the October summary.
        self.assertNotIn("<td>E01</td><td>Amit Kumar</td><td class='num'>3</td>", b)

    def test_customer_blocked(self):
        cust = _client("customer")
        r = cust.get("/attendance")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        r = cust.post("/attendance", data={"att_date": "2026-11-20", "status_E01": "Present"})
        self.assertEqual(r.status_code, 302)
        db = _db()
        n = db.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
        db.close()
        self.assertEqual(n, 0)

    def test_delete_employee_removes_attendance(self):
        self._mark("2026-11-20", {"E01": "Present", "E02": "Absent"})
        r = self.c.post("/employees/delete/E01", follow_redirects=True)
        self.assertEqual(r.status_code, 200)
        db = _db()
        rows = db.execute("SELECT empid FROM attendance").fetchall()
        db.close()
        self.assertEqual([x["empid"] for x in rows], ["E02"])


class AttendanceReminderTests(unittest.TestCase):
    """On-screen reminder: OFF by default; when ON, a red banner shows on
    the Dashboard and on /attendance until every employee is marked for
    today. Customers never see it."""

    def setUp(self):
        self.c = _client("admin")
        _seed_employees("Amit Kumar", "Rita Sharma", "Vikram Singh", "Sunita Devi")
        db = _db()
        db.execute("DELETE FROM settings WHERE key='attendance_reminder'")
        db.commit()
        db.close()

    def _toggle(self, on):
        data = {"form_kind": "reminder", "att_date": date.today().isoformat()}
        if on:
            data["reminder"] = "1"
        return self.c.post("/attendance", data=data, follow_redirects=True)

    def _setting(self):
        db = _db()
        row = db.execute(
            "SELECT value FROM settings WHERE key='attendance_reminder'"
        ).fetchone()
        db.close()
        return row["value"] if row else None

    def _mark_today(self, marks):
        data = {"att_date": date.today().isoformat()}
        for empid, status in marks.items():
            data["status_" + empid] = status
        return self.c.post("/attendance", data=data, follow_redirects=True)

    def test_reminder_off_by_default_no_banner(self):
        self.assertIsNone(self._setting())
        for path in ("/", "/attendance"):
            b = self.c.get(path).get_data(as_text=True)
            self.assertNotIn('<div class="att-banner" role="alert">', b)
            self.assertNotIn("Aaj ki attendance abhi nahi lagi", b)

    def test_toggle_on_shows_banner_on_both_pages(self):
        r = self._toggle(True)
        self.assertIn("Attendance reminder turned on.", r.get_data(as_text=True))
        self.assertEqual(self._setting(), "1")
        for path in ("/", "/attendance"):
            b = self.c.get(path).get_data(as_text=True)
            self.assertIn('<div class="att-banner" role="alert">', b)
            self.assertIn("Aaj ki attendance abhi nahi lagi", b)
            self.assertIn('<a href="/attendance">Attendance mark karo</a>', b)

    def test_toggle_off_hides_banner(self):
        self._toggle(True)
        r = self._toggle(False)
        self.assertIn("Attendance reminder turned off.", r.get_data(as_text=True))
        self.assertEqual(self._setting(), "0")
        b = self.c.get("/").get_data(as_text=True)
        self.assertNotIn('<div class="att-banner" role="alert">', b)

    def test_banner_gone_when_all_marked_today(self):
        self._toggle(True)
        self._mark_today(
            {"E01": "Present", "E02": "Absent", "E03": "Half Day", "E04": "Leave"}
        )
        for path in ("/", "/attendance"):
            b = self.c.get(path).get_data(as_text=True)
            self.assertNotIn('<div class="att-banner" role="alert">', b)

    def test_banner_stays_when_only_some_marked(self):
        self._toggle(True)
        self._mark_today({"E01": "Present", "E02": "Absent"})
        b = self.c.get("/").get_data(as_text=True)
        self.assertIn('<div class="att-banner" role="alert">', b)

    def test_customer_never_sees_banner(self):
        self._toggle(True)
        cust = _client("customer")
        r = cust.get("/")
        self.assertEqual(r.status_code, 200)
        b = r.get_data(as_text=True)
        self.assertNotIn('<div class="att-banner" role="alert">', b)
        self.assertNotIn("Aaj ki attendance abhi nahi lagi", b)

    def test_banner_hindi(self):
        self._toggle(True)
        self.c.get("/lang/hi")
        b = self.c.get("/attendance").get_data(as_text=True)
        self.assertIn("आज की उपस्थिति अभी नहीं लगी", b)
        self.assertIn(">उपस्थिति मार्क करो</a>", b)
        self.assertIn("<h3>उपस्थिति रिमाइंडर</h3>", b)
        self.assertNotIn("Aaj ki attendance abhi nahi lagi", b)


if __name__ == "__main__":
    unittest.main()
