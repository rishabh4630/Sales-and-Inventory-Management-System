"""1000-product seed suite -- phase 1 (P001-P500) must be byte-identical
to the old 500-product seed, phase 2 (P501-P1000) adds 500 more from
Random(1042) over the phase-1 leftovers + _GEN_POOLS_EXTRA.

Run: <venv python> test_products1000.py
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

WORK = tempfile.mkdtemp(prefix="prod1000-test-")
APP_SRC = os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web/app.py")
OLD_APP_SRC = os.path.expanduser(
    "~/workspace/sales-inventory-web-src/premium-preview/app-pos.py")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402


def _db():
    return sqlite3.connect(os.path.join(WORK, "inventory.db"), timeout=60)


def _dump_seed(app_path, out_json):
    helper = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "dump_seed.py")
    if not os.path.exists(helper):
        helper = os.path.expanduser("~/workspace/sales-products1000/dump_seed.py")
    proc = subprocess.run(
        [sys.executable, helper, app_path, out_json],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return json.load(open(out_json))


class Seed1000Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db = _db()
        cls.rows = db.execute(
            "SELECT * FROM products ORDER BY p_id").fetchall()
        cls.cols = [d[0] for d in db.execute(
            "SELECT * FROM products LIMIT 1").description]
        db.close()

    def test_total_1000(self):
        self.assertEqual(len(self.rows), 1000)

    def test_p1000_exists(self):
        ids = {r[0] for r in self.rows}
        self.assertIn("P001", ids)
        self.assertIn("P500", ids)
        self.assertIn("P501", ids)
        self.assertIn("P1000", ids)

    def test_phase2_per_category_counts(self):
        idx = self.cols.index("cat_id")
        phase2 = [r for r in self.rows if 501 <= int(r[0][1:]) <= 1000]
        counts = {}
        for r in phase2:
            counts[r[idx]] = counts.get(r[idx], 0) + 1
        self.assertEqual(counts, {"CT01": 84, "CT02": 84, "CT03": 83,
                                  "CT04": 83, "CT05": 83, "CT06": 83})

    def test_unique_names(self):
        idx = self.cols.index("p_name")
        names = [r[idx] for r in self.rows]
        self.assertEqual(len(set(names)), 1000)

    def test_cost_below_selling_price(self):
        price_i = self.cols.index("price")
        sprice_i = self.cols.index("sprice")
        bad = [r[0] for r in self.rows if not (r[price_i] < r[sprice_i])]
        self.assertEqual(bad, [], "cost must be below selling price")

    def test_qty_never_negative(self):
        qty_i = self.cols.index("qty")
        self.assertEqual([r[0] for r in self.rows if r[qty_i] < 0], [])

    def test_expiry_rules_generated_rows(self):
        cat_i = self.cols.index("cat_id")
        exp_i = self.cols.index("expiry_date")
        today = date.today()
        for r in self.rows:
            if int(r[0][1:]) < 30:
                continue  # hand-written rows keep their own dates
            if r[cat_i] in ("CT02", "CT06"):
                exp = date.fromisoformat(r[exp_i])
                self.assertGreaterEqual(exp, today + timedelta(days=90))
                self.assertLessEqual(exp, today + timedelta(days=365))
            else:
                self.assertEqual(r[exp_i], "2027-12-31")


class Phase1IdentityTests(unittest.TestCase):
    """P001-P500 from the new file must match the old live file's seed
    field-by-field. The old file is seeded in a subprocess (dump_seed.py)
    so the two app modules never share one process."""

    def test_phase1_identical_to_old_seed(self):
        old = _dump_seed(OLD_APP_SRC, os.path.join(WORK, "seed-old.json"))
        new = _dump_seed(APP_SRC, os.path.join(WORK, "seed-new.json"))
        self.assertEqual(len(old), 500, "old seed should be 500 rows")
        self.assertEqual(len(new), 1000, "new seed should be 1000 rows")
        cols = ["p_id", "p_name", "cat_id", "cat_name", "qty", "mesure",
                "price", "sprice", "supplier", "expiry_date"]
        by_id = {r["p_id"]: r for r in new}
        diffs = []
        for o in old:
            n = by_id.get(o["p_id"])
            self.assertIsNotNone(n, "missing %s in new seed" % o["p_id"])
            for k in cols:
                if o[k] != n[k]:
                    diffs.append((o["p_id"], k, o[k], n[k]))
        self.assertEqual(diffs, [], "phase-1 rows changed: %s" % diffs[:5])


if __name__ == "__main__":
    unittest.main(verbosity=1)
