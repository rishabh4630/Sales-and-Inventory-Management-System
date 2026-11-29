"""Old-DB migration check (run as a subprocess by test_regression.py).

Simulates the old live DB (29 products, 1 order, no new-feature tables)
then re-runs init_db() and asserts: products stay 29 (no reseed), the
order is intact, and the new tables (returns, expenses, customers,
audit_*) are created. Usage: python migrate_check.py <path-to-app.py>
"""
import os
import shutil
import sqlite3
import sys
import tempfile

APP_SRC = sys.argv[1]
WORK = tempfile.mkdtemp(prefix="migrate-check-")
shutil.copy(APP_SRC, os.path.join(WORK, "app.py"))
sys.path.insert(
    0, os.path.expanduser("~/workspace/sales-inventory-web-src/cross_platform_web")
)
sys.path.insert(0, WORK)  # WORK first: `import app` must pick the copy under test
os.chdir(WORK)

import app as appmod  # noqa: E402

DB = os.path.join(WORK, "inventory.db")

# 1. First import seeds the full new DB (1000 products etc.).
assert os.path.exists(DB), "seed DB was not created on import"
db = sqlite3.connect(DB)
n_full = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
assert n_full == 1000, "expected 1000 seeded products, got %d" % n_full

# 2. Downgrade to the old live DB: 29 products, 1 order, no new tables.
keep = ["P%03d" % i for i in range(1, 30)]
db.execute(
    "DELETE FROM products WHERE p_id NOT IN (%s)" % ",".join("?" * len(keep)), keep
)
db.execute("DELETE FROM customer_orders WHERE orderno != (SELECT MIN(orderno) FROM customer_orders)")
for tbl in ["returns", "expenses", "customers", "audit_sessions", "audit_counts"]:
    db.execute("DROP TABLE IF EXISTS %s" % tbl)
try:
    db.execute("ALTER TABLE products DROP COLUMN barcode")
except sqlite3.OperationalError:
    pass  # old SQLite without DROP COLUMN: column stays, assert below still holds
db.commit()
assert db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 29
assert db.execute("SELECT COUNT(*) FROM customer_orders").fetchone()[0] == 1
db.close()

# 3. Re-run init_db() as the new deploy would on an old database.
appmod.init_db()

db = sqlite3.connect(DB)
n = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
assert n == 29, "products reseeded: %d (expected 29)" % n
assert db.execute("SELECT COUNT(*) FROM products WHERE p_id='P030'").fetchone()[0] == 0
assert db.execute("SELECT COUNT(*) FROM customer_orders").fetchone()[0] == 1, "order lost"
for tbl in ["returns", "expenses", "customers", "audit_sessions", "audit_counts"]:
    row = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tbl,)
    ).fetchone()
    assert row is not None, "table %s was not created by migration" % tbl
cols = {r[1] for r in db.execute("PRAGMA table_info(products)").fetchall()}
assert "barcode" in cols, "barcode column was not added by migration"
db.close()
print("MIGRATION-OK products=29 orders=1 tables-created")
