"""
Sales and Inventory Management System - Cross-Platform Web Version
====================================================================
Original project: Visual Basic .NET WinForms (.NET 3.5) + SQL Server
                  Express (database INVENTORY) -> Windows only
                  (WinForms and SQL Server Express do not run on macOS)

Enterprise Edition (Nov 2026): premium navy/royal design, advanced
                  dashboard KPIs + charts, delivery tracking, GST
                  invoices (PDF), reports + exports, customer ledger,
                  barcode/QR, roles, activity logs, backup/restore.
                  All free libraries only (Tabler/Chart.js/JsBarcode/
                  qrcodejs/WeasyPrint). No paid service, no API key.

This version  : Python + Flask + SQLite
                  -> Runs on Windows, macOS and Linux with the same code.
                     SQLite replaces SQL Server Express, the browser
                     replaces WinForms. Login is Firebase Authentication
                     (project "My Projects Auth") -- it replaces the
                     original tbl_login table, so there is no local
                     username/password table at all. Passwords were stored
                     as plain text in tbl_login; Firebase stores them
                     securely instead.

Tables kept from the original (same names/columns where they matter):
  tbl_category, tbl_product, tbl_supplier, tbl_employee,
  tbl_customerorder, tbl_sorder, tbl_mesure (+ deliveries, purchases,
  users -- the last only links a Firebase account to a Flask session).

Run:
    Windows :  run_windows.bat        (or: py app.py)
    macOS   :  ./run_mac_linux.sh     (or: python3 app.py)
    Linux   :  ./run_mac_linux.sh     (or: python3 app.py)
Then open http://127.0.0.1:5000 in any browser.
"""

import csv
import html
import io
import json
import os
import shutil
import urllib.parse
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import Flask, flash, g, jsonify, redirect, render_template_string, request, send_file, session, url_for

import firebase_auth

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "inventory.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sales-inventory-dev-key-change-me")


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(seed=True):
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS mesures (
            mesure_name TEXT PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS categories (
            cat_id TEXT PRIMARY KEY,
            cat_name TEXT UNIQUE NOT NULL,
            mesure_name TEXT
        );
        CREATE TABLE IF NOT EXISTS products (
            p_id TEXT PRIMARY KEY,
            p_name TEXT NOT NULL,
            cat_id TEXT,
            cat_name TEXT,
            qty INTEGER NOT NULL DEFAULT 0,
            mesure TEXT,
            price REAL NOT NULL DEFAULT 0,
            sprice REAL NOT NULL DEFAULT 0,
            p_desc TEXT,
            supplier TEXT
        );
        CREATE TABLE IF NOT EXISTS suppliers (
            s_id TEXT PRIMARY KEY,
            s_name TEXT NOT NULL,
            s_add TEXT,
            s_pno TEXT,
            s_eid TEXT,
            s_cmpy TEXT
        );
        CREATE TABLE IF NOT EXISTS employees (
            empid TEXT PRIMARY KEY,
            ename TEXT NOT NULL,
            eadd TEXT,
            pno TEXT,
            doj TEXT,
            basic REAL
        );
        CREATE TABLE IF NOT EXISTS customer_orders (
            orderno TEXT PRIMARY KEY,
            c_name TEXT NOT NULL,
            address TEXT,
            phone_no TEXT,
            p_name TEXT NOT NULL,
            price REAL NOT NULL DEFAULT 0,
            qty INTEGER NOT NULL DEFAULT 1,
            order_date TEXT,
            delivery_date TEXT,
            status TEXT NOT NULL DEFAULT 'Packed'
        );
        CREATE TABLE IF NOT EXISTS supplier_orders (
            o_no TEXT PRIMARY KEY,
            s_name TEXT NOT NULL,
            p_name TEXT NOT NULL,
            qty INTEGER NOT NULL DEFAULT 1,
            odate TEXT,
            ddate TEXT,
            status TEXT NOT NULL DEFAULT 'Pending'
        );
        CREATE TABLE IF NOT EXISTS deliveries (
            id TEXT PRIMARY KEY,
            orderno TEXT,
            c_name TEXT,
            address TEXT,
            delivery_date TEXT,
            status TEXT NOT NULL DEFAULT 'Out for delivery'
        );
        CREATE TABLE IF NOT EXISTS purchases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            p_name TEXT NOT NULL,
            s_name TEXT NOT NULL,
            qty INTEGER NOT NULL,
            purchase_date TEXT
        );
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            firebase_uid TEXT,
            role TEXT NOT NULL DEFAULT 'customer',
            created_on TEXT
        );
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT,
            user_email TEXT,
            action TEXT NOT NULL,
            detail TEXT,
            created_on TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS stock_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            p_id TEXT,
            p_name TEXT NOT NULL,
            change_qty INTEGER NOT NULL,
            reason TEXT,
            user_name TEXT,
            created_on TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            c_name TEXT NOT NULL,
            orderno TEXT,
            amount REAL NOT NULL DEFAULT 0,
            method TEXT,
            pay_date TEXT,
            note TEXT
        );
        """
    )
    _migrate(db)
    if seed:
        _seed(db)
    db.commit()
    db.close()


def _migrate(db):
    """Safe, idempotent schema upgrades for databases created by older
    versions of this app. Each ALTER runs only if the column is missing,
    so fresh and old databases both end up on the same schema."""
    cols = {}
    for (tbl,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall():
        cols[tbl] = {r[1] for r in db.execute("PRAGMA table_info(%s)" % tbl).fetchall()}
    wanted = {
        "products": [("expiry_date", "TEXT")],
        "customer_orders": [("discount", "REAL NOT NULL DEFAULT 0")],
        "deliveries": [("partner", "TEXT"), ("eta", "TEXT")],
    }
    for tbl, additions in wanted.items():
        have = cols.get(tbl, set())
        for col, ddl in additions:
            if col not in have:
                db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tbl, col, ddl))


def _invoice_no(orderno, order_date):
    """Automatic bill number: INV-YYYY-#### from the order number."""
    digits = "".join(ch for ch in (orderno or "") if ch.isdigit())
    year = (order_date or _today())[:4]
    return "INV-%s-%s" % (year, digits.zfill(4) if digits else "0000")


def _invoice_math(price, qty, discount=0.0):
    """GST invoice math. Prices are exclusive of GST; GST is 18%,
    split CGST 9% + SGST 9% (intra-state). Returns rounded rupees."""
    try:
        discount = float(discount or 0)
    except (TypeError, ValueError):
        discount = 0.0
    subtotal = round(float(price) * int(qty), 2)
    taxable = round(max(subtotal - discount, 0.0), 2)
    cgst = round(taxable * 0.09, 2)
    sgst = round(taxable * 0.09, 2)
    return {
        "subtotal": subtotal,
        "discount": discount,
        "taxable": taxable,
        "cgst": cgst,
        "sgst": sgst,
        "total": round(taxable + cgst + sgst, 2),
    }


def _stock_pill(qty):
    """Green/amber/red stock-state pill (Dribbble inventory pattern)."""
    if qty <= 0:
        return '<span class="badge badge-red">Out of stock</span>'
    if qty < 10:
        return '<span class="badge badge-amber">Low stock</span>'
    return '<span class="badge badge-green">In stock</span>'


def current_role():
    u = current_user()
    return u["role"] if u else None


def _has_admin(db):
    return (
        db.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0] > 0
    )


def is_admin():
    """True for role 'admin'. Safety net: when NO admin exists at all
    (e.g. the live DB where the first Firebase user was stored as
    'customer' before roles existed), the earliest registered user
    counts as admin so the shop is never locked out of its own admin
    tools. An admin can always set explicit roles on /users."""
    u = current_user()
    if not u:
        return False
    if u["role"] == "admin":
        return True
    try:
        db = get_db()
        if not _has_admin(db):
            first = db.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()
            if first and first["id"] == u["id"]:
                return True
    except Exception:
        pass
    return False


def can_delete():
    return is_admin()


def can_see_cost():
    return is_admin()


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not is_admin():
            flash("Admin role required for that page.", "error")
            return redirect(url_for("home"))
        return view(*args, **kwargs)

    return wrapped


def log_activity(db, action, detail=""):
    """Audit log -- who changed what + when. Never breaks the route."""
    try:
        u = current_user()
        db.execute(
            "INSERT INTO activity_logs (user_name, user_email, action, detail, created_on)"
            " VALUES (?,?,?,?,?)",
            (
                u["name"] if u else "system",
                u["email"] if u else "",
                action,
                detail,
                _today(),
            ),
        )
    except Exception:
        pass


def log_stock(db, p_id, p_name, change, reason=""):
    """Stock adjustment history -- every stock change lands here."""
    try:
        u = current_user()
        db.execute(
            "INSERT INTO stock_history (p_id, p_name, change_qty, reason, user_name, created_on)"
            " VALUES (?,?,?,?,?,?)",
            (p_id, p_name, int(change), reason, u["name"] if u else "system", _today()),
        )
    except Exception:
        pass


def _seed(db):
    """Demo data -- the SAME rows as the static GitHub Pages demo
    (sales-inventory-demo/index.html), so the two demos agree, plus extra
    rows added Nov 2026 (more products, orders, suppliers, employees) --
    the Flask demo now carries a richer dataset than the static demo."""
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] > 0:
        return  # already seeded; never seed twice
    for m in ("Piece", "Kg", "Litre", "Packet", "Box"):
        db.execute("INSERT OR IGNORE INTO mesures (mesure_name) VALUES (?)", (m,))
    for cat_id, cat_name, mesure in (
        ("CT01", "Electronics", "Piece"),
        ("CT02", "Groceries", "Kg"),
        ("CT03", "Stationery", "Piece"),
        ("CT04", "Clothing", "Piece"),
        ("CT05", "Home & Kitchen", "Piece"),
        ("CT06", "Personal Care", "Piece"),
    ):
        db.execute(
            "INSERT INTO categories (cat_id, cat_name, mesure_name) VALUES (?,?,?)",
            (cat_id, cat_name, mesure),
        )
    # price = cost price (80% of the demo selling price); sprice = the
    # selling price shown in the demo.
    for p_id, p_name, cat_id, cat_name, qty, mesure, sprice, supplier, expiry_date in (
        ("P001", "LED Bulb 9W", "CT01", "Electronics", 45, "Piece", 120, "Gupta Electronics", "2027-06-30"),
        ("P002", "Mobile Charger", "CT01", "Electronics", 32, "Piece", 299, "Gupta Electronics", "2027-06-30"),
        ("P003", "Ceiling Fan", "CT01", "Electronics", 8, "Piece", 1499, "Gupta Electronics", "2027-12-31"),
        ("P004", "Basmati Rice 1kg", "CT02", "Groceries", 120, "Kg", 65, "Sharma Traders", "2026-12-20"),
        ("P005", "Sugar 1kg", "CT02", "Groceries", 80, "Kg", 45, "Sharma Traders", "2027-03-31"),
        ("P006", "Notebook 200pg", "CT03", "Stationery", 200, "Piece", 40, "Verma General Store", "2027-12-31"),
        ("P007", "Ball Pen (Pack of 10)", "CT03", "Stationery", 500, "Packet", 50, "Verma General Store", "2027-12-31"),
        ("P008", "Cotton T-Shirt", "CT04", "Clothing", 25, "Piece", 399, "Khan Garments", "2027-12-31"),
        ("P009", "School Bag", "CT04", "Clothing", 6, "Piece", 599, "Khan Garments", "2027-12-31"),
        ("P010", "Mustard Oil 1L", "CT02", "Groceries", 15, "Litre", 180, "Sharma Traders", "2026-12-10"),
        ("P011", "Extension Board 5m", "CT01", "Electronics", 18, "Piece", 349, "Singh Electronics", "2027-06-30"),
        ("P012", "Table Fan High Speed", "CT01", "Electronics", 7, "Piece", 1199, "Gupta Electronics", "2027-12-31"),
        ("P013", "LED Tube Light 20W", "CT01", "Electronics", 60, "Piece", 249, "Gupta Electronics", "2027-06-30"),
        ("P014", "Electric Kettle 1.5L", "CT01", "Electronics", 12, "Piece", 899, "Singh Electronics", "2027-06-30"),
        ("P015", "Toor Dal 1kg", "CT02", "Groceries", 95, "Kg", 145, "Sharma Traders", "2026-12-28"),
        ("P016", "Wheat Flour 5kg", "CT02", "Groceries", 70, "Kg", 265, "Sharma Traders", "2026-12-05"),
        ("P017", "Tea Powder 500g", "CT02", "Groceries", 40, "Packet", 240, "Sharma Traders", "2026-12-18"),
        ("P018", "Salt 1kg", "CT02", "Groceries", 150, "Kg", 28, "Sharma Traders", "2027-06-30"),
        ("P019", "Cooking Oil 1L", "CT02", "Groceries", 9, "Litre", 165, "Sharma Traders", "2026-12-22"),
        ("P020", "Geometry Box", "CT03", "Stationery", 85, "Piece", 149, "Verma General Store", "2027-12-31"),
        ("P021", "A4 Paper Rim 500", "CT03", "Stationery", 30, "Piece", 249, "Verma General Store", "2027-12-31"),
        ("P022", "Gel Pen Blue (Pack of 5)", "CT03", "Stationery", 320, "Packet", 75, "Verma General Store", "2027-12-31"),
        ("P023", "Kurta Cotton Men", "CT04", "Clothing", 14, "Piece", 799, "Khan Garments", "2027-12-31"),
        ("P024", "School Uniform Set", "CT04", "Clothing", 5, "Piece", 999, "Khan Garments", "2027-12-31"),
        ("P025", "Winter Shawl", "CT04", "Clothing", 22, "Piece", 549, "Khan Garments", "2027-12-31"),
        ("P026", "Steel Tiffin Box", "CT05", "Home & Kitchen", 28, "Piece", 299, "Agarwal Home Needs", "2027-12-31"),
        ("P027", "Pressure Cooker 3L", "CT05", "Home & Kitchen", 11, "Piece", 1049, "Agarwal Home Needs", "2027-12-31"),
        ("P028", "Bath Soap (Pack of 4)", "CT06", "Personal Care", 90, "Packet", 145, "Mehta Distributors", "2026-12-15"),
        ("P029", "Shampoo 650ml", "CT06", "Personal Care", 16, "Piece", 299, "Mehta Distributors", "2027-01-31"),
    ):
        db.execute(
            "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, supplier, expiry_date)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (p_id, p_name, cat_id, cat_name, qty, mesure, round(sprice * 0.8, 2), sprice, supplier, expiry_date),
        )
    for s_id, s_name, s_add, s_pno, s_eid, s_cmpy in (
        ("S01", "Gupta Electronics", "Lucknow", "98765 43210", "", "Gupta Electronics"),
        ("S02", "Sharma Traders", "Kanpur", "98765 12345", "", "Sharma Traders"),
        ("S03", "Verma General Store", "Lucknow", "98123 45678", "", "Verma General Store"),
        ("S04", "Khan Garments", "Delhi", "97987 65432", "", "Khan Garments"),
        ("S05", "Agarwal Home Needs", "Lucknow", "98390 11223", "", "Agarwal Home Needs"),
        ("S06", "Mehta Distributors", "Kanpur", "98390 44556", "", "Mehta Distributors"),
        ("S07", "Singh Electronics", "Lucknow", "98390 77889", "", "Singh Electronics"),
    ):
        db.execute(
            "INSERT INTO suppliers (s_id, s_name, s_add, s_pno, s_eid, s_cmpy) VALUES (?,?,?,?,?,?)",
            (s_id, s_name, s_add, s_pno, s_eid, s_cmpy),
        )
    for empid, ename, eadd, pno, doj, basic in (
        ("E01", "Amit Kumar", "Lucknow", "98711 22334", "2025-01-10", 18000),
        ("E02", "Priya Sharma", "Lucknow", "98711 55667", "2025-02-01", 16000),
        ("E03", "Rohit Singh", "Lucknow", "98111 77889", "2025-03-01", 15000),
        ("E04", "Sneha Verma", "Lucknow", "98711 99001", "2025-04-15", 17000),
        ("E05", "Vikram Yadav", "Kanpur", "98111 33445", "2025-05-01", 14500),
    ):
        db.execute(
            "INSERT INTO employees (empid, ename, eadd, pno, doj, basic) VALUES (?,?,?,?,?,?)",
            (empid, ename, eadd, pno, doj, basic),
        )
    for orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status in (
        ("SO-101", "Rahul Verma", "Aliganj, Lucknow", "", "LED Bulb 9W", 120, 4, "2026-11-28", "2026-11-28", "Delivered"),
        ("SO-102", "Neha Gupta", "Hazratganj, Lucknow", "", "Cotton T-Shirt", 399, 2, "2026-11-28", "2026-11-28", "Delivered"),
        ("SO-103", "Arjun Yadav", "Jankipuram, Lucknow", "", "Ceiling Fan", 1499, 1, "2026-11-27", "2026-11-29", "Packed"),
        ("SO-104", "Kavita Singh", "Gomti Nagar, Lucknow", "", "Extension Board 5m", 349, 2, "2026-11-23", "2026-11-24", "Delivered"),
        ("SO-105", "Mohd. Asif", "Chowk, Lucknow", "", "Toor Dal 1kg", 145, 3, "2026-11-24", "2026-11-25", "Delivered"),
        ("SO-106", "Sunita Devi", "Alambagh, Lucknow", "", "Steel Tiffin Box", 299, 1, "2026-11-25", "2026-11-26", "Delivered"),
        ("SO-107", "Ankit Tiwari", "Indira Nagar, Lucknow", "", "Geometry Box", 149, 2, "2026-11-25", "2026-11-27", "Delivered"),
        ("SO-108", "Pooja Mishra", "Rajajipuram, Lucknow", "", "Kurta Cotton Men", 799, 1, "2026-11-26", "2026-11-28", "Delivered"),
        ("SO-109", "Ravi Kumar", "Faizabad Road, Lucknow", "", "Wheat Flour 5kg", 265, 2, "2026-11-27", "2026-11-28", "Delivered"),
        ("SO-110", "Farhan Khan", "Aminabad, Lucknow", "", "Bath Soap (Pack of 4)", 145, 4, "2026-11-28", "2026-11-29", "Delivered"),
        ("SO-111", "Deepak Chauhan", "Sitapur Road, Lucknow", "", "LED Tube Light 20W", 249, 3, "2026-11-29", "2026-11-30", "Packed"),
        ("SO-112", "Meera Joshi", "Vikas Nagar, Lucknow", "", "Pressure Cooker 3L", 1049, 1, "2026-11-29", "2026-12-01", "Packed"),
    ):
        db.execute(
            "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status),
        )
    for o_no, s_name, p_name, qty, odate, ddate, status in (
        ("PO-201", "Gupta Electronics", "LED Bulb 9W", 50, "2026-11-26", "2026-11-28", "Received"),
        ("PO-202", "Sharma Traders", "Basmati Rice 1kg", 100, "2026-11-25", "2026-11-27", "Received"),
        ("PO-203", "Khan Garments", "School Bag", 20, "2026-11-28", "2026-11-30", "Pending"),
        ("PO-204", "Singh Electronics", "Extension Board 5m", 40, "2026-11-27", "2026-11-29", "Received"),
        ("PO-205", "Agarwal Home Needs", "Pressure Cooker 3L", 15, "2026-11-28", "2026-12-01", "Pending"),
        ("PO-206", "Mehta Distributors", "Shampoo 650ml", 30, "2026-11-26", "2026-11-28", "Received"),
        ("PO-207", "Sharma Traders", "Toor Dal 1kg", 80, "2026-11-25", "2026-11-27", "Received"),
    ):
        db.execute(
            "INSERT INTO supplier_orders (o_no, s_name, p_name, qty, odate, ddate, status) VALUES (?,?,?,?,?,?,?)",
            (o_no, s_name, p_name, qty, odate, ddate, status),
        )
    for did, orderno, c_name, address, delivery_date, status, partner, eta in (
        ("D-301", "SO-101", "Rahul Verma", "Aliganj, Lucknow", "2026-11-28", "Delivered", "Ramesh Kumar (Bike)", "2026-11-28"),
        ("D-302", "SO-102", "Neha Gupta", "Hazratganj, Lucknow", "2026-11-28", "Delivered", "Ramesh Kumar (Bike)", "2026-11-28"),
        ("D-303", "SO-103", "Arjun Yadav", "Jankipuram, Lucknow", "2026-11-29", "Out for delivery", "Amit Delivery Service", "2026-11-29"),
        ("D-304", "SO-104", "Kavita Singh", "Gomti Nagar, Lucknow", "2026-11-24", "Delivered", "Ramesh Kumar (Bike)", "2026-11-24"),
        ("D-305", "SO-106", "Sunita Devi", "Alambagh, Lucknow", "2026-11-26", "Delivered", "Amit Delivery Service", "2026-11-26"),
        ("D-306", "SO-108", "Pooja Mishra", "Rajajipuram, Lucknow", "2026-11-28", "Delivered", "Ramesh Kumar (Bike)", "2026-11-28"),
    ):
        db.execute(
            "INSERT INTO deliveries (id, orderno, c_name, address, delivery_date, status, partner, eta) VALUES (?,?,?,?,?,?,?,?)",
            (did, orderno, c_name, address, delivery_date, status, partner, eta),
        )
    for c_name, orderno, amount, method, pay_date, note in (
        ("Rahul Verma", "SO-101", 480, "UPI", "2026-11-28", "SO-101 full payment"),
        ("Neha Gupta", "SO-102", 798, "Cash", "2026-11-28", "SO-102 full payment"),
        ("Kavita Singh", "SO-104", 349, "UPI", "2026-11-24", "SO-104 partial payment"),
    ):
        db.execute(
            "INSERT INTO payments (c_name, orderno, amount, method, pay_date, note) VALUES (?,?,?,?,?,?)",
            (c_name, orderno, amount, method, pay_date, note),
        )
    for user_name, action, detail, created_on in (
        ("system", "seed", "Demo data loaded: 29 products, 12 customer orders, 7 supplier orders", "2026-11-23"),
        ("Amit Kumar", "purchase", "Purchased 50 x LED Bulb 9W from Gupta Electronics", "2026-11-26"),
        ("Priya Sharma", "order", "Order SO-101 placed for Rahul Verma (4 x LED Bulb 9W)", "2026-11-28"),
        ("Amit Kumar", "delivery", "Delivery D-301 marked Delivered", "2026-11-28"),
    ):
        db.execute(
            "INSERT INTO activity_logs (user_name, action, detail, created_on) VALUES (?,?,?,?)",
            (user_name, action, detail, created_on),
        )
    for p_id, p_name, change_qty, reason, created_on in (
        ("P001", "LED Bulb 9W", 50, "Purchase from Gupta Electronics", "2026-11-26"),
        ("P004", "Basmati Rice 1kg", 100, "Purchase from Sharma Traders", "2026-11-25"),
        ("P001", "LED Bulb 9W", -4, "Order SO-101", "2026-11-28"),
        ("P008", "Cotton T-Shirt", -2, "Order SO-102", "2026-11-28"),
        ("P011", "Extension Board 5m", -2, "Order SO-104", "2026-11-23"),
        ("P015", "Toor Dal 1kg", -3, "Order SO-105", "2026-11-24"),
        ("P026", "Steel Tiffin Box", -1, "Order SO-106", "2026-11-25"),
        ("P020", "Geometry Box", -2, "Order SO-107", "2026-11-25"),
        ("P023", "Kurta Cotton Men", -1, "Order SO-108", "2026-11-26"),
        ("P016", "Wheat Flour 5kg", -2, "Order SO-109", "2026-11-27"),
        ("P028", "Bath Soap (Pack of 4)", -4, "Order SO-110", "2026-11-28"),
    ):
        db.execute(
            "INSERT INTO stock_history (p_id, p_name, change_qty, reason, user_name, created_on)"
            " VALUES (?,?,?,?,?,?)",
            (p_id, p_name, change_qty, reason, "system", created_on),
        )
    for p_name, s_name, qty, purchase_date in (
        ("LED Bulb 9W", "Gupta Electronics", 50, "2026-11-26"),
        ("Basmati Rice 1kg", "Sharma Traders", 100, "2026-11-25"),
        ("Extension Board 5m", "Singh Electronics", 40, "2026-11-27"),
        ("Pressure Cooker 3L", "Agarwal Home Needs", 15, "2026-11-28"),
        ("Shampoo 650ml", "Mehta Distributors", 30, "2026-11-26"),
    ):
        db.execute(
            "INSERT INTO purchases (p_name, s_name, qty, purchase_date) VALUES (?,?,?,?)",
            (p_name, s_name, qty, purchase_date),
        )


def _next_id(db, table, id_col, prefix, width=3):
    """Next ID like P011 / CT05 / SO-104: max numeric suffix + 1."""
    row = db.execute(
        "SELECT MAX(CAST(SUBSTR(%s, LENGTH(?) + 1) AS INTEGER)) FROM %s" % (id_col, table),
        (prefix,),
    ).fetchone()[0]
    n = (row or 0) + 1
    if "-" in prefix:
        return "%s%d" % (prefix, n)
    return "%s%0*d" % (prefix, width, n)


def _today():
    return date.today().isoformat()


def _fmt_date(iso):
    if not iso:
        return "-"
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%d %b %Y")
    except ValueError:
        return str(iso)


def _rs(amount):
    try:
        return "₹{:,.0f}".format(float(amount))
    except (TypeError, ValueError):
        return "₹0"


def _esc(value):
    return html.escape("" if value is None else str(value))


# ---------------------------------------------------------------------------
# Login (Firebase only -- replaces tbl_login; no local password is stored)
# ---------------------------------------------------------------------------
def current_user():
    if "user_id" not in session:
        return None
    return get_db().execute(
        "SELECT id, name, email, role, created_on FROM users WHERE id=?", (session["user_id"],)
    ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in with Firebase first to continue.")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


def _firebase_find_or_create_user(db, email, name, uid):
    """Find the local user for a verified Firebase sign-in, or create one.

    Links by Firebase uid first, then by email. New users get a random,
    unusable password placeholder -- there is no password column at all,
    so they can only ever sign in through Firebase.
    """
    row = None
    if uid:
        row = db.execute("SELECT * FROM users WHERE firebase_uid=?", (uid,)).fetchone()
    if row is None:
        row = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is not None:
        if uid and not row["firebase_uid"]:
            db.execute("UPDATE users SET firebase_uid=? WHERE id=?", (uid, row["id"]))
            db.commit()
        return row
    # First user ever on this database becomes the admin; later
    # Firebase sign-ins become staff (an admin can change roles on
    # /users). 'customer' stays a valid role an admin can assign.
    n_users = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    role = "admin" if n_users == 0 else "staff"
    db.execute(
        "INSERT INTO users (name, email, firebase_uid, role, created_on) VALUES (?,?,?,?,?)",
        (name, email, uid or None, role, _today()),
    )
    db.commit()
    return db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()


@app.route("/login", methods=["GET"])
def login():
    if current_user():
        return redirect(url_for("home"))
    fb = firebase_auth.login_html()
    if not fb:
        fb = (
            "<p style='color:#b42318'>Firebase is not configured on this server yet. "
            "Set the FIREBASE_WEB_CONFIG environment variable (or add "
            "firebase-config.json next to firebase_auth.py) with the Firebase web "
            "config, then restart the app.</p>"
        )
    body = """
<div class="auth-wrap">
  <div class="auth-brand">
    <div class="brand-mark">S</div>
    <h1>Sales &amp; Inventory</h1>
    <p class="brand-tagline">Run your whole shop from one calm, beautiful place — stock, orders, suppliers and deliveries, on any device.</p>
    <ul class="auth-feats">
      <li>Products, stock levels &amp; low-stock alerts</li>
      <li>Customer &amp; supplier orders in one flow</li>
      <li>Purchase, delivery &amp; search — no paperwork</li>
    </ul>
  </div>
  <div class="auth-card">
    <h2>Sign In</h2>
    <p class="hint">Sign in with your Firebase account to manage the shop inventory.</p>
""" + fb + """
    <p class="hint" style="margin-top:16px">New here? Use the <b>Create a Firebase account</b>
form above, confirm your email from the link in your inbox, then sign in below.
Demo data is pre-loaded; anything you change is stored in the local
<code>inventory.db</code> file.</p>
    <p class="auth-secure"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg> Secured by Firebase Auth — your password never touches this server.</p>
  </div>
</div>
"""

    return page("Sign In", body)


@app.route("/logout")
def logout():
    session.clear()
    flash("Signed out.")
    return redirect(url_for("login"))


@app.route("/auth/firebase", methods=["POST"])
def auth_firebase():
    data = request.get_json(silent=True) or {}
    id_token = data.get("idToken")
    if not id_token:
        return jsonify({"ok": False, "error": "Missing idToken."}), 400
    try:
        claims = firebase_auth.verify_id_token(id_token)
    except firebase_auth.FirebaseNotConfigured as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503
    except firebase_auth.InvalidFirebaseToken as exc:
        return jsonify({"ok": False, "error": str(exc)}), 401
    if claims.get("email_verified") is not True:
        return jsonify(
            {"ok": False, "error": "Please confirm your email first. We sent a confirmation link to your email."}
        ), 403
    email = (claims.get("email") or "").strip().lower()
    if not email:
        return jsonify({"ok": False, "error": "This Firebase account has no email address."}), 400
    name = (claims.get("name") or "").strip() or email.split("@")[0]
    user = _firebase_find_or_create_user(get_db(), email, name, claims.get("uid") or "")
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    session["user_email"] = user["email"]
    return jsonify({"ok": True, "name": user["name"]})


# ---------------------------------------------------------------------------
# Templates (single-file app: layout + pages, same pattern as the Airline app)
# ---------------------------------------------------------------------------
LAYOUT = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sales and Inventory - {{ title }}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@tabler/core@1.3.2/dist/css/tabler.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.6/dist/JsBarcode.all.min.js"></script>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<script>try{var __t=localStorage.getItem('sales-theme');if(__t){document.documentElement.setAttribute('data-theme',__t);}}catch(e){}</script>
<style>
:root {
  --bg: #f1f5f9;
  --surface: #ffffff;
  --ink: #0f172a;
  --ink-soft: #334155;
  --muted: #64748b;
  --line: #e6e9f2;
  --brand-1: #1d4ed8;
  --brand-2: #16365c;
  --brand-grad: linear-gradient(135deg, #1d4ed8 0%, #16365c 100%);
  --ring: rgba(29, 78, 216, .16);
  --shadow-sm: 0 1px 2px rgba(15, 23, 42, .05);
  --shadow-md: 0 1px 2px rgba(15, 23, 42, .05), 0 8px 24px rgba(15, 23, 42, .06);
  --shadow-lg: 0 2px 4px rgba(15, 23, 42, .06), 0 20px 48px rgba(15, 23, 42, .12);
  --radius: 16px;
  --font-display: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
  color-scheme: light;
}
/* ---------- dark mode (toggled from the topbar, saved in localStorage) ---------- */
[data-theme="dark"] {
  --bg: #0b1220;
  --surface: #12233f;
  --ink: #f1f5f9;
  --ink-soft: #cbd5e1;
  --muted: #94a3b8;
  --line: #2e3d5c;
  --ring: rgba(96, 165, 250, .28);
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, .35);
  --shadow-md: 0 1px 2px rgba(0, 0, 0, .35), 0 8px 24px rgba(0, 0, 0, .4);
  --shadow-lg: 0 2px 4px rgba(0, 0, 0, .4), 0 20px 48px rgba(0, 0, 0, .5);
  color-scheme: dark;
}
[data-theme="dark"] .topbar { background: rgba(18, 35, 63, .88); }
[data-theme="dark"] th { background: #1a2c4d; }
[data-theme="dark"] tbody tr:hover td { background: #1a2c4d; }
[data-theme="dark"] input, [data-theme="dark"] select { background: #12233f; border-color: #2e3d5c; color: var(--ink); }
[data-theme="dark"] .top-search { background: #12233f; }
[data-theme="dark"] .top-search input { background: transparent; }
[data-theme="dark"] .bell, [data-theme="dark"] .theme-toggle { background: var(--surface); }
[data-theme="dark"] .signout { background: var(--surface); }
[data-theme="dark"] .btn-ghost { background: var(--surface); }
[data-theme="dark"] .btn-danger { background: #450a0a; color: #fca5a5; }
[data-theme="dark"] .btn-danger:hover { background: #7f1d1d; }
[data-theme="dark"] .badge-green { background: #14532d; color: #bbf7d0; }
[data-theme="dark"] .badge-red { background: #7f1d1d; color: #fecaca; }
[data-theme="dark"] .badge-amber { background: #78350f; color: #fde68a; }
[data-theme="dark"] .badge-blue { background: #1e3a8a; color: #bfdbfe; }
[data-theme="dark"] .flash { background: #172554; border-color: #1e3a8a; color: #bfdbfe; }
[data-theme="dark"] .flash.error { background: #450a0a; border-color: #7f1d1d; color: #fecaca; }
[data-theme="dark"] .low { color: #f87171; }
[data-theme="dark"] .firebase-auth { border-top-color: var(--line); }
[data-theme="dark"] #firebase-info { background: #052e16; border-color: #14532d; }
[data-theme="dark"] #firebase-error { background: #450a0a; border-color: #7f1d1d; }
[data-theme="dark"] #firebase-resend-btn { background: var(--surface); }
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: var(--bg); color: var(--ink); font-size: 15px; line-height: 1.55; }
a { color: var(--brand-1); text-decoration: none; }
a:hover { text-decoration: underline; }

/* ---------- shell ---------- */
.layout { display: flex; min-height: 100vh; }
.sidebar { width: 256px; flex-shrink: 0; background: linear-gradient(180deg, #0a1a33 0%, #0f2440 55%, #12294d 100%); color: #e2e8f0; padding: 22px 16px 20px; position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; overflow-y: auto; }
.sidebar::before { content: ""; position: absolute; top: -90px; left: -40px; width: 340px; height: 260px; background: radial-gradient(closest-side, rgba(37, 99, 235, .38), rgba(29, 78, 216, .14) 55%, transparent 75%); pointer-events: none; }
.sidebar > * { position: relative; z-index: 1; }
.brand { display: flex; align-items: center; gap: 12px; padding: 2px 8px 20px; border-bottom: 1px solid rgba(255, 255, 255, .08); margin-bottom: 18px; }
.brand-mark { width: 42px; height: 42px; flex-shrink: 0; border-radius: 12px; background: var(--brand-grad); display: flex; align-items: center; justify-content: center; font-size: 19px; font-weight: 800; color: #fff; box-shadow: 0 6px 16px rgba(29, 78, 216, .45); }
.brand-name { font-family: var(--font-display); font-size: 15.5px; font-weight: 700; color: #fff; line-height: 1.25; letter-spacing: -.01em; }
.brand-sub { font-size: 10.5px; font-weight: 600; letter-spacing: .14em; color: #60a5fa; text-transform: uppercase; margin-top: 2px; }
.sidebar h3 { font-size: 10.5px; font-weight: 700; letter-spacing: .14em; color: #7c8aa5; padding: 18px 12px 8px; }
.sidebar a { display: flex; align-items: center; gap: 10px; padding: 9px 12px; margin: 1px 0; color: #cbd5e1; font-size: 14px; font-weight: 500; text-decoration: none; border-radius: 10px; transition: background .18s ease, color .18s ease, box-shadow .18s ease; }
.sidebar a svg { width: 17px; height: 17px; flex-shrink: 0; color: #7c8aa5; transition: color .18s ease; }
.sidebar a:hover svg { color: #fff; }
.sidebar a:hover { background: rgba(255, 255, 255, .06); color: #fff; text-decoration: none; }
.sidebar a.active { background: var(--brand-grad); color: #fff; box-shadow: 0 4px 14px rgba(29, 78, 216, .45), 0 0 0 1px rgba(96, 165, 250, .35), 0 0 26px rgba(37, 99, 235, .35); }
.sidebar a.active svg { color: #fff; }
.sidebar .side-foot { margin-top: auto; padding: 16px 12px 0; font-size: 11.5px; line-height: 1.5; color: #64748b; border-top: 1px solid rgba(255, 255, 255, .08); }

.main { flex: 1 1 auto; width: calc(100% - 256px); min-width: 0; display: flex; flex-direction: column; }
.topbar { position: sticky; top: 0; z-index: 20; background: rgba(255, 255, 255, .88); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); border-bottom: 1px solid var(--line); height: 62px; display: flex; align-items: center; gap: 14px; padding: 0 28px; }
.topbar .crumb { font-size: 13.5px; font-weight: 600; color: var(--muted); letter-spacing: -.01em; white-space: nowrap; flex-shrink: 0; }
.topbar .crumb b { color: var(--ink); font-weight: 700; }
.topbar .spacer { flex: 1; }
.user-chip { display: block; white-space: nowrap; flex-shrink: 0; }
.user-avatar { width: 34px; height: 34px; border-radius: 50%; background: var(--brand-grad); color: #fff; display: inline-block; vertical-align: middle; text-align: center; line-height: 34px; font-size: 14px; font-weight: 700; flex-shrink: 0; margin-right: 10px; }
.topbar .user { display: inline-block; vertical-align: middle; font-size: 13px; line-height: 1.3; color: var(--ink-soft); white-space: nowrap; }
.topbar .user small { display: block; font-size: 11.5px; color: var(--muted); }
.signout { font-size: 13px; font-weight: 600; color: var(--ink-soft); background: #fff; border: 1px solid var(--line); border-radius: 999px; padding: 7px 14px; text-decoration: none; flex-shrink: 0; white-space: nowrap; }
.signout:hover { border-color: #c7cde0; color: var(--ink); text-decoration: none; }
.top-search { display: flex; align-items: center; gap: 8px; background: #f1f5f9; border: 1px solid var(--line); border-radius: 999px; padding: 6px 8px 6px 13px; width: 250px; transition: border-color .18s ease, box-shadow .18s ease, background .18s ease; }
.top-search svg { width: 15px; height: 15px; color: #94a3b8; flex-shrink: 0; }
.top-search input { border: none; background: transparent; padding: 0; font-size: 13.5px; width: 100%; min-width: 0; }
.top-search input:focus { border: none; box-shadow: none; outline: none; }
.top-search:focus-within { border-color: var(--brand-1); box-shadow: 0 0 0 3px var(--ring); background: #fff; }
.bell, .theme-toggle { position: relative; width: 38px; height: 38px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; color: var(--ink-soft); border: 1px solid var(--line); background: #fff; cursor: pointer; flex-shrink: 0; text-decoration: none; transition: border-color .18s ease, color .18s ease, box-shadow .18s ease; }
.bell:hover, .theme-toggle:hover { border-color: #c7cde0; color: var(--ink); box-shadow: var(--shadow-sm); text-decoration: none; }
.bell svg, .theme-toggle svg { width: 18px; height: 18px; }
.bell-badge { position: absolute; top: -5px; right: -5px; min-width: 18px; height: 18px; border-radius: 999px; background: #dc2626; color: #fff; font-size: 11px; font-weight: 700; line-height: 1; display: flex; align-items: center; justify-content: center; padding: 0 4px; border: 2px solid #fff; }
.theme-toggle .icon-sun { display: none; }
[data-theme="dark"] .theme-toggle .icon-sun { display: inline-flex; }
[data-theme="dark"] .theme-toggle .icon-moon { display: none; }

.content { max-width: 1160px; margin: 0 auto; padding: 28px 28px 16px; }
.main h2 { font-family: var(--font-display); font-size: 25px; font-weight: 800; letter-spacing: -.02em; margin-bottom: 4px; }
.hint { color: var(--muted); font-size: 13.5px; margin-bottom: 20px; }
.page-foot { text-align: center; margin: 28px 0 8px; }

/* ---------- stat cards ---------- */
.cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-bottom: 20px; }
.card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px 20px 18px; box-shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 10px 28px rgba(15, 23, 42, .06); position: relative; overflow: hidden; transition: transform .2s ease, box-shadow .2s ease; }
.card::before { content: ""; position: absolute; top: 0; left: 0; right: 0; height: 4px; background: var(--brand-grad); }
.card.c1::before { background: linear-gradient(90deg, #1d4ed8, #16365c); }
.card.c2::before { background: linear-gradient(90deg, #0284c7, #06b6d4); }
.card.c3::before { background: linear-gradient(90deg, #d97706, #f59e0b); }
.card.c4::before { background: linear-gradient(90deg, #e11d48, #f43f5e); }
.card-ico { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center; justify-content: center; color: #fff; margin-bottom: 14px; box-shadow: 0 6px 14px rgba(15, 23, 42, .18); }
.card-ico svg { width: 20px; height: 20px; }
.card.c1 .card-ico { background: linear-gradient(135deg, #1d4ed8, #16365c); }
.card.c2 .card-ico { background: linear-gradient(135deg, #0284c7, #06b6d4); }
.card.c3 .card-ico { background: linear-gradient(135deg, #d97706, #f59e0b); }
.card.c4 .card-ico { background: linear-gradient(135deg, #e11d48, #f43f5e); }
.card:hover { transform: translateY(-4px); box-shadow: 0 2px 6px rgba(15, 23, 42, .05), 0 18px 40px rgba(15, 23, 42, .13); }
.card .num { font-family: var(--font-display); font-size: 34px; font-weight: 800; letter-spacing: -.03em; color: var(--ink); line-height: 1.1; font-variant-numeric: tabular-nums; }
.card .lbl { font-size: 13px; font-weight: 600; color: var(--muted); margin-top: 5px; letter-spacing: .01em; }
.card .cap { font-size: 12px; color: var(--muted); margin-top: 3px; }

/* ---------- panels & tables ---------- */
.panel { background: var(--surface); border: 1px solid var(--line); border-radius: var(--radius); padding: 20px 22px; box-shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 12px 32px rgba(15, 23, 42, .06); margin-bottom: 20px; overflow-x: auto; }
.panel h3 { font-family: var(--font-display); font-size: 15.5px; font-weight: 700; letter-spacing: -.01em; margin-bottom: 14px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; min-width: 560px; font-variant-numeric: tabular-nums; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid var(--line); }
th { font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .07em; color: var(--muted); background: #f8fafc; }
th:first-child { border-radius: 8px 0 0 8px; }
th:last-child { border-radius: 0 8px 8px 0; }
tr:last-child td { border-bottom: none; }
tbody tr:hover td { background: #f5f7ff; }
.badge { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.badge::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; flex-shrink: 0; }
.badge-green { background: #dcfce7; color: #166534; }
.badge-red { background: #fee2e2; color: #991b1b; }
.badge-amber { background: #fef3c7; color: #92400e; }
.badge-blue { background: #dbeafe; color: #1e40af; }

/* ---------- charts ---------- */
.charts { display: grid; grid-template-columns: minmax(0, 1.8fr) minmax(0, 1fr); gap: 16px; margin-bottom: 20px; }
.chart-panel { margin-bottom: 0; }
.chart-wrap { position: relative; height: 250px; }
.chart-wrap canvas { font-size: 12.5px; color: var(--muted); max-width: 100%; }

/* ---------- forms & buttons ---------- */
.toolbar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 16px; }
input, select { padding: 10px 12px; border: 1px solid #d7dce6; border-radius: 10px; font-size: 14px; font-family: inherit; color: var(--ink); background: #fff; transition: border-color .18s ease, box-shadow .18s ease; }
input:focus, select:focus { outline: none; border-color: var(--brand-1); box-shadow: 0 0 0 3px var(--ring); }
button, .btn { position: relative; overflow: hidden; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 11px 20px; border: none; border-radius: 10px; font-size: 14px; font-weight: 600; line-height: 1.25; font-family: inherit; cursor: pointer; background: var(--brand-grad); color: #fff; text-decoration: none; box-shadow: 0 4px 12px rgba(29, 78, 216, .28); transition: transform .18s ease, box-shadow .18s ease, filter .18s ease; }
button::after, .btn::after { content: ""; position: absolute; top: 0; left: -80%; width: 45%; height: 100%; background: linear-gradient(100deg, transparent, rgba(255, 255, 255, .35), transparent); transform: skewX(-20deg); transition: left .5s ease; pointer-events: none; }
button:hover::after, .btn:hover::after { left: 135%; }
button:hover, .btn:hover { filter: brightness(1.06); transform: translateY(-1px); box-shadow: 0 6px 16px rgba(29, 78, 216, .34); text-decoration: none; }
.btn-small { padding: 7px 12px; font-size: 13px; box-shadow: none; }
.btn-danger { background: #fee2e2; color: #991b1b; box-shadow: none; }
.btn-danger:hover { background: #fecaca; box-shadow: none; }
.btn-ghost { background: #fff; color: var(--ink-soft); border: 1px solid var(--line); box-shadow: none; }
.btn-ghost:hover { background: #f8fafc; border-color: #c7cde0; box-shadow: none; }
.form-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 14px; }
.field label { display: block; font-size: 13px; font-weight: 600; color: var(--ink-soft); margin-bottom: 6px; }
.field input, .field select { width: 100%; }
label { display: block; font-size: 13px; font-weight: 600; color: var(--ink-soft); margin-bottom: 6px; }
label input { margin-top: 6px; width: 100%; }
.flash { padding: 12px 14px; border-radius: 12px; font-size: 14px; margin-bottom: 16px; background: #eff6ff; color: #1e40af; border: 1px solid #dbeafe; border-left: 4px solid var(--brand-1); }
.flash.error { background: #fef2f2; color: #991b1b; border-color: #fee2e2; border-left-color: #dc2626; }
.low { color: #dc2626; font-weight: 700; }
.muted { color: var(--muted); font-size: 13px; }

/* ---------- login / auth ---------- */
.auth-wrap { display: grid; grid-template-columns: 1fr 1.15fr; max-width: 1020px; margin: 26px auto 10px; background: var(--surface); border: 1px solid var(--line); border-radius: 20px; overflow: hidden; box-shadow: var(--shadow-lg); }
.auth-brand { position: relative; overflow: hidden; background: linear-gradient(150deg, #0a1a33 0%, #16365c 52%, #1d4ed8 100%); color: #fff; padding: 46px 40px; display: flex; flex-direction: column; justify-content: center; }
.auth-brand::before { content: ""; position: absolute; top: -70px; right: -70px; width: 280px; height: 280px; border-radius: 50%; background: radial-gradient(closest-side, rgba(255, 255, 255, .3), transparent 70%); pointer-events: none; }
.auth-brand::after { content: ""; position: absolute; inset: 0; background-image: radial-gradient(rgba(255, 255, 255, .13) 1px, transparent 1.4px); background-size: 22px 22px; opacity: .35; pointer-events: none; }
.auth-brand > * { position: relative; z-index: 1; }
.auth-brand .brand-mark { width: 64px; height: 64px; border-radius: 16px; font-size: 28px; background: rgba(255, 255, 255, .16); border: 1px solid rgba(255, 255, 255, .28); box-shadow: 0 8px 24px rgba(0, 0, 0, .25); margin-bottom: 26px; }
.auth-brand h1 { font-family: var(--font-display); font-size: 32px; font-weight: 800; letter-spacing: -.02em; line-height: 1.2; }
.auth-brand p.brand-tagline { margin-top: 12px; font-size: 15px; line-height: 1.65; color: #e0e7ff; }
.auth-feats { list-style: none; margin-top: 28px; display: grid; gap: 13px; }
.auth-feats li { display: flex; gap: 11px; align-items: flex-start; font-size: 14.5px; font-weight: 500; color: #ede9fe; }
.auth-feats li::before { content: "\\2713"; flex-shrink: 0; width: 24px; height: 24px; border-radius: 50%; background: rgba(255, 255, 255, .18); border: 1px solid rgba(255, 255, 255, .3); color: #fff; font-size: 13px; font-weight: 700; display: flex; align-items: center; justify-content: center; margin-top: 0; }
.auth-card { padding: 42px 44px; }
.auth-card h2 { font-family: var(--font-display); font-size: 23px; }
.auth-secure { display: flex; align-items: center; gap: 8px; margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--line); font-size: 12.5px; color: var(--muted); }
.auth-secure svg { width: 14px; height: 14px; color: #94a3b8; flex-shrink: 0; }
.firebase-auth { border-top: 1px solid var(--line); margin-top: 20px; padding-top: 10px; }
.firebase-auth form { margin-bottom: 6px; }
.firebase-auth form > p:first-child { font-size: 15px; font-weight: 700; margin: 14px 0 10px; }
.firebase-auth label { font-size: 13px; font-weight: 600; color: var(--ink-soft); }
.firebase-auth input { width: 100%; margin-top: 6px; }
.firebase-auth button[type="submit"] { width: 100%; margin-top: 6px; }
#firebase-resend-btn { width: 100%; background: #fff; color: var(--ink-soft); border: 1px solid var(--line); box-shadow: none; }
#firebase-info, #firebase-error { border-radius: 10px; padding: 10px 12px; font-size: 13.5px; }
#firebase-info { background: #f0fdf4; border: 1px solid #bbf7d0; }
#firebase-error { background: #fef2f2; border: 1px solid #fecaca; }


/* ---------- enterprise additions ---------- */
.cards-5 { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-dark { background: linear-gradient(160deg, #0f2440 0%, #16365c 100%); color: #fff; border: 1px solid #1e3a5f; }
.kpi-dark::before { background: linear-gradient(90deg, #3b82f6, #60a5fa); }
.kpi-dark .num { color: #fff; }
.kpi-dark .lbl { color: #93c5fd; }
.kpi-dark .cap { color: #7c8aa5; }
.kpi-dark .card-ico { background: rgba(255, 255, 255, .14); border: 1px solid rgba(255, 255, 255, .22); box-shadow: none; }
.kpi-dark .spark { filter: none; }
.spark { width: 100%; height: 34px; margin-top: 10px; }
.wow { display: inline-flex; align-items: center; font-size: 12px; font-weight: 700; padding: 2px 9px; border-radius: 999px; margin-top: 8px; }
.wow.up { background: #dcfce7; color: #166534; }
.wow.down { background: #fee2e2; color: #991b1b; }
.wow.flat { background: #f1f5f9; color: #64748b; }
.kpi-dark .wow.up { background: rgba(34, 197, 94, .2); color: #86efac; }
.kpi-dark .wow.down { background: rgba(239, 68, 68, .22); color: #fca5a5; }
.kpi-dark .wow.flat { background: rgba(255, 255, 255, .12); color: #cbd5e1; }
.quick-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 20px; }
.qa-btn { display: inline-flex; align-items: center; gap: 8px; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; padding: 10px 15px; font-size: 13.5px; font-weight: 600; color: var(--ink-soft); box-shadow: var(--shadow-sm); text-decoration: none; transition: border-color .18s ease, color .18s ease, transform .18s ease, box-shadow .18s ease; }
.qa-btn:hover { border-color: var(--brand-1); color: var(--brand-1); transform: translateY(-1px); box-shadow: var(--shadow-md); text-decoration: none; }
.qa-btn svg { width: 16px; height: 16px; color: var(--brand-1); flex-shrink: 0; }
.dash-grid { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
.dash-grid > *, .charts > *, .cards > *, .cards-5 > * { min-width: 0; }
.dash-grid .panel { margin-bottom: 16px; }
.rail-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 13.5px; }
.rail-row:last-child { border-bottom: none; }
.rail-row .muted { font-size: 13px; }
.insight-strip { background: linear-gradient(160deg, #0f2440 0%, #16365c 100%); color: #e2e8f0; border: 1px solid #1e3a5f; }
.insight-strip h3 { color: #fff; }
.insight-strip ul { list-style: none; display: grid; gap: 11px; margin-top: 4px; }
.insight-strip li { display: flex; gap: 10px; align-items: flex-start; font-size: 13.5px; line-height: 1.5; color: #cbd5e1; }
.insight-strip li::before { content: "\2713"; flex-shrink: 0; width: 20px; height: 20px; border-radius: 50%; background: rgba(96, 165, 250, .25); color: #bfdbfe; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; margin-top: 1px; }
.stock-bar { display: flex; height: 10px; border-radius: 999px; overflow: hidden; background: #f1f5f9; margin: 8px 0 12px; }
.stock-bar span { display: block; height: 100%; }
.seg-in { background: #22c55e; } .seg-low { background: #f59e0b; } .seg-out { background: #ef4444; }
.stock-legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12.5px; color: var(--muted); }
.stock-legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 5px; vertical-align: -1px; }
.status-bar-row { display: grid; grid-template-columns: 118px 1fr 40px; align-items: center; gap: 10px; font-size: 13px; padding: 6px 0; }
.status-bar { height: 8px; border-radius: 999px; background: #f1f5f9; overflow: hidden; }
.status-bar i { display: block; height: 100%; border-radius: 999px; }
.detail-panel { position: fixed; top: 0; right: 0; height: 100vh; width: min(420px, 92vw); background: var(--surface); border-left: 1px solid var(--line); box-shadow: -16px 0 48px rgba(15, 23, 42, .18); z-index: 60; transform: translateX(105%); transition: transform .25s ease; padding: 22px; overflow-y: auto; }
.detail-panel.open { transform: none; }
.detail-backdrop { position: fixed; inset: 0; background: rgba(15, 23, 42, .35); z-index: 55; opacity: 0; pointer-events: none; transition: opacity .25s ease; }
.detail-backdrop.open { opacity: 1; pointer-events: auto; }
.table-pager { display: flex; align-items: center; gap: 10px; justify-content: flex-end; padding: 12px 2px 0; font-size: 13px; color: var(--muted); }
.pager-btn { padding: 6px 12px; border: 1px solid var(--line); background: var(--surface); border-radius: 8px; cursor: pointer; font-size: 13px; font-weight: 600; color: var(--ink-soft); }
.pager-btn:disabled { opacity: .45; cursor: default; }
th.sortable { cursor: pointer; user-select: none; }
th.sortable:hover { color: var(--ink); }
.sort-arrow { font-size: 10px; margin-left: 4px; }
.timeline { list-style: none; margin: 0; padding: 0; }
.tl-step { position: relative; padding: 0 0 18px 32px; }
.tl-step::before { content: ""; position: absolute; left: 10px; top: 22px; bottom: 0; width: 2px; background: var(--line); }
.tl-step:last-child::before { display: none; }
.tl-dot { position: absolute; left: 0; top: 1px; width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--line); background: var(--surface); display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; color: var(--muted); }
.tl-step.done .tl-dot { background: var(--brand-1); border-color: var(--brand-1); color: #fff; }
.tl-step.current .tl-dot { border-color: var(--brand-1); box-shadow: 0 0 0 4px rgba(29, 78, 216, .15); color: var(--brand-1); }
.tl-step.todo { opacity: .55; }
.tl-title { font-weight: 700; font-size: 14px; }
.tl-date { font-size: 12.5px; color: var(--muted); }
.initial-tile { width: 40px; height: 40px; border-radius: 10px; background: linear-gradient(135deg, #1d4ed8, #16365c); color: #fff; display: inline-flex; align-items: center; justify-content: center; font-weight: 800; font-size: 14px; flex-shrink: 0; }
.filter-chips { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
.chip { padding: 6px 13px; border-radius: 999px; border: 1px solid var(--line); background: var(--surface); font-size: 13px; font-weight: 600; color: var(--ink-soft); cursor: pointer; }
.chip.active { background: var(--brand-1); border-color: var(--brand-1); color: #fff; }
.hero-num { font-size: 40px; font-weight: 800; letter-spacing: -.03em; line-height: 1.05; font-variant-numeric: tabular-nums; }
.table-filter { width: 100%; max-width: 280px; margin-bottom: 12px; }
.code-cell svg { max-width: 150px; height: auto; }
.code-cell .qr { display: inline-block; vertical-align: middle; margin-left: 12px; }
.code-cell .qr canvas, .code-cell .qr img { width: 48px !important; height: 48px !important; }
.print-only { display: none; }
.kv { display: grid; grid-template-columns: 150px 1fr; gap: 8px 14px; font-size: 14px; }
.kv dt { color: var(--muted); font-weight: 600; }
.kv dd { margin: 0; }
@media (max-width: 1100px) {
  .dash-grid { grid-template-columns: minmax(0, 1fr); }
  .cards-5 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media print {
  .sidebar, .topbar, .detail-panel, .detail-backdrop, .no-print { display: none !important; }
  .layout { display: block; }
  body { background: #fff; }
  .print-only { display: block !important; }
  .panel, .card { box-shadow: none; break-inside: avoid; }
}

/* ---------- responsive ---------- */
@media (max-width: 1100px) {
  .charts { grid-template-columns: minmax(0, 1fr); }
  .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .form-grid { grid-template-columns: 1fr; }
}
@media (max-width: 860px) {
  .layout { flex-direction: column; }
  .main { width: auto; min-width: 0; }
  .sidebar { width: 100%; height: auto; position: static; padding: 14px 14px 10px; flex-direction: row; flex-wrap: wrap; align-items: center; gap: 4px 6px; overflow: visible; }
  .brand { width: 100%; padding: 0 4px 12px; margin-bottom: 6px; }
  .sidebar h3 { display: none; }
  .sidebar a { padding: 7px 12px; white-space: nowrap; }
  .sidebar .side-foot { display: none; }
  .topbar { padding: 0 16px; }
  .top-search { display: none; }
  .topbar .crumb { display: none; }
  .topbar .user small { display: none; }
  .content { padding: 20px 16px 12px; }
  .auth-wrap { grid-template-columns: 1fr; margin-top: 8px; }
  .auth-brand { padding: 30px 26px; }
  .auth-feats { display: none; }
  .auth-card { padding: 30px 24px; }
}
@media (max-width: 480px) {
  .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
  .card { padding: 16px 14px; }
  .card .num { font-size: 25px; }
  .card .cap { font-size: 11px; }
  .panel { padding: 16px; }
  .topbar .user { display: none; }
}
</style></head>
<body>
<div class="layout">
  {% if user_name %}
  <div class="sidebar">
    <div class="brand">
      <div class="brand-mark">S</div>
      <div>
        <div class="brand-name">Sales &amp; Inventory</div>
        <div class="brand-sub">Enterprise Edition</div>
      </div>
    </div>
    <a href="/" class="{{ 'active' if active=='dashboard' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>Dashboard</a>
    <h3>SALES</h3>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v8"/><path d="M8 12h8"/></svg>New Sale</a>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/></svg>Sales History</a>
    <a href="/invoices" class="{{ 'active' if active=='invoices' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M9 13h6"/><path d="M9 17h6"/></svg>Invoices</a>
    <h3>INVENTORY</h3>
    <a href="/products" class="{{ 'active' if active=='products' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8.5v7.5a2 2 0 0 1-1 1.7l-7 4a2 2 0 0 1-2 0l-7-4a2 2 0 0 1-1-1.7V8.5a2 2 0 0 1 1-1.7l7-4a2 2 0 0 1 2 0l7 4a2 2 0 0 1 1 1.7Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>Products</a>
    <a href="/categories" class="{{ 'active' if active=='categories' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/></svg>Categories</a>
    <a href="/notifications" class="{{ 'active' if active=='notifications' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>Stock Alerts</a>
    <h3>ORDERS</h3>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h6"/></svg>All Orders</a>
    <a href="/deliveries" class="{{ 'active' if active=='deliveries' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8.5v7.5a2 2 0 0 1-1 1.7l-7 4a2 2 0 0 1-2 0l-7-4a2 2 0 0 1-1-1.7V8.5a2 2 0 0 1 1-1.7l7-4a2 2 0 0 1 2 0l7 4a2 2 0 0 1 1 1.7Z"/><path d="m9 12 2 2 4-4"/></svg>Deliveries</a>
    <h3>PEOPLE</h3>
    <a href="/customers" class="{{ 'active' if active=='customers' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9"/><path d="M15.5 3.1a4 4 0 0 1 0 7.8"/></svg>Customers</a>
    <a href="/suppliers" class="{{ 'active' if active=='suppliers' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 3h15v13H1z"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>Suppliers</a>
    <a href="/employees" class="{{ 'active' if active=='employees' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9"/><path d="M15.5 3.1a4 4 0 0 1 0 7.8"/></svg>Employees</a>
    <h3>PURCHASES</h3>
    <a href="/purchase" class="{{ 'active' if active=='purchase' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="21" r="1.6"/><circle cx="19" cy="21" r="1.6"/><path d="M2.5 3h2l2.6 12.5a2 2 0 0 0 2 1.5h8.8a2 2 0 0 0 2-1.6L21.5 7H6"/></svg>Purchase</a>
    <a href="/supplier-orders" class="{{ 'active' if active=='supplier_orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h6"/></svg>Supplier Orders</a>
    <h3>INSIGHT</h3>
    <a href="/reports" class="{{ 'active' if active=='reports' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/></svg>Reports &amp; Analytics</a>
    <a href="/notifications" class="{{ 'active' if active=='notifications' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>Notifications</a>
    <h3>SETTINGS</h3>
    <a href="/users" class="{{ 'active' if active=='users' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10Z"/></svg>User Management</a>
    <a href="/profile" class="{{ 'active' if active=='profile' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>Profile</a>
    <a href="/backup" class="{{ 'active' if active=='backup' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>Database Backup</a>
    <a href="/search" class="{{ 'active' if active=='search' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>Search</a>
    <div class="side-foot">Enterprise Edition &middot; Nov 2026<br>Flask + SQLite &middot; Firebase Auth</div>
  </div>
  {% endif %}
  <div class="main">
    {% if user_name %}
    <div class="topbar">
      <div class="crumb">Sales &amp; Inventory <b>/ {{ title }}</b></div>
      <form class="top-search" method="get" action="/search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg><input name="q" placeholder="Search products, orders…" aria-label="Search"></form>
      <div class="spacer"></div>
      <a class="bell" href="/notifications" title="Notifications" aria-label="Notifications"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>{% if low_count %}<span class="bell-badge">{{ low_count }}</span>{% endif %}</a>
      <button type="button" class="theme-toggle" id="theme-toggle" title="Toggle dark mode" aria-label="Toggle dark mode"><svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/></svg><svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.9 4.9 1.4 1.4"/><path d="m17.7 17.7 1.4 1.4"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m4.9 19.1 1.4-1.4"/><path d="m17.7 6.3 1.4-1.4"/></svg></button>
      <div class="user-chip">
        <div class="user-avatar">{{ user_name[0] | upper }}</div>
        <div class="user">{{ user_name }}<small>{{ user_email }}</small></div>
      </div>
      <a class="signout" href="/logout">Sign Out</a>
    </div>
    {% endif %}
    <div class="content">
      {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
          <div class="flash {{ 'error' if category == 'error' else '' }}">{{ message }}</div>
        {% endfor %}
      {% endwith %}
      {{ body|safe }}
      <p class="muted page-foot">Sales and Inventory Management System — Flask + SQLite cross-platform version (original: VB.NET WinForms + SQL Server Express). Login by Firebase Auth.</p>
    </div>
  </div>
</div>
<script>
var __tt = document.getElementById('theme-toggle');
if (__tt) { __tt.addEventListener('click', function () { var el = document.documentElement; var next = el.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'; el.setAttribute('data-theme', next); try { localStorage.setItem('sales-theme', next); } catch (e) {} }); }
</script>

<div class="detail-backdrop" id="detailBackdrop"></div>
<aside class="detail-panel" id="detailPanel" aria-label="Details">
  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
    <h3 id="detailTitle" style="margin:0">Details</h3>
    <button type="button" class="btn-small btn-ghost" id="detailClose">Close</button>
  </div>
  <div id="detailBody"></div>
</aside>
<script>
(function () {
  if (window.Chart) { Chart.defaults.font.family = "'Inter', sans-serif"; Chart.defaults.color = '#64748b'; }

  function tableValue(cell) {
    var t = (cell.textContent || '').replace(/[₹,\\s]/g, '').trim();
    var n = parseFloat(t);
    if (t !== '' && !isNaN(n) && /^[-+]?\\d*\\.?\\d+$/.test(t)) return { v: n, num: true };
    return { v: (cell.textContent || '').trim().toLowerCase(), num: false };
  }
  function enhanceTable(tbl) {
    if (tbl.getAttribute('data-no-enhance') !== null) return;
    var rows = Array.prototype.slice.call(tbl.querySelectorAll('tr'));
    if (rows.length < 2) return;
    var head = rows[0];
    var ths = head.querySelectorAll('th');
    if (!ths.length) return;
    var dataRows = rows.slice(1).filter(function (r) { return !r.querySelector('td.muted'); });
    if (!dataRows.length) return;
    var state = { sortCol: -1, dir: 1, page: 1, perPage: 10, filter: '' };
    var tbody = tbl.querySelector('tbody') || tbl;
    Array.prototype.forEach.call(ths, function (th, i) {
      th.classList.add('sortable');
      th.addEventListener('click', function () {
        if (state.sortCol === i) state.dir = -state.dir; else { state.sortCol = i; state.dir = 1; }
        state.page = 1;
        render();
      });
    });
    function visibleRows() {
      var list = dataRows.slice();
      if (state.filter) {
        list = list.filter(function (r) { return (r.textContent || '').toLowerCase().indexOf(state.filter) !== -1; });
      }
      if (state.sortCol >= 0) {
        var i = state.sortCol, d = state.dir;
        list.sort(function (a, b) {
          var ac = a.cells[i] || a.children[i];
          var bc = b.cells[i] || b.children[i];
          var av = ac ? tableValue(ac) : { v: '', num: false };
          var bv = bc ? tableValue(bc) : { v: '', num: false };
          if (av.num && bv.num) return (av.v - bv.v) * d;
          return (av.v < bv.v ? -1 : av.v > bv.v ? 1 : 0) * d;
        });
      }
      return list;
    }
    var pager = null;
    function render() {
      var list = visibleRows();
      var pages = Math.max(1, Math.ceil(list.length / state.perPage));
      if (state.page > pages) state.page = pages;
      var start = (state.page - 1) * state.perPage;
      var pageRows = list.slice(start, start + state.perPage);
      dataRows.forEach(function (r) { if (r.parentNode) r.parentNode.removeChild(r); });
      pageRows.forEach(function (r) { tbody.appendChild(r); });
      Array.prototype.forEach.call(ths, function (th, i) {
        var base = th.getAttribute('data-label') || th.textContent.replace(/[\u25b2\u25bc]/g, '').trim();
        th.setAttribute('data-label', base);
        th.innerHTML = base + (state.sortCol === i ? ' <span class="sort-arrow">' + (state.dir === 1 ? '\u25b2' : '\u25bc') + '</span>' : '');
      });
      if (!pager && list.length > state.perPage) {
        pager = document.createElement('div');
        pager.className = 'table-pager';
        tbl.parentNode.insertBefore(pager, tbl.nextSibling);
      }
      if (pager) {
        pager.style.display = list.length > state.perPage ? '' : 'none';
        pager.innerHTML = '';
        var prev = document.createElement('button'); prev.type = 'button'; prev.className = 'pager-btn'; prev.textContent = '\u2039 Prev'; prev.disabled = state.page <= 1;
        prev.addEventListener('click', function () { if (state.page > 1) { state.page--; render(); } });
        var info = document.createElement('span'); info.textContent = 'Page ' + state.page + ' of ' + pages + ' (' + list.length + ' rows)';
        var next = document.createElement('button'); next.type = 'button'; next.className = 'pager-btn'; next.textContent = 'Next \u203a'; next.disabled = state.page >= pages;
        next.addEventListener('click', function () { if (state.page < pages) { state.page++; render(); } });
        pager.appendChild(prev); pager.appendChild(info); pager.appendChild(next);
      }
      // Barcodes/QR codes live inside table rows, and pagination detaches
      // off-page rows -- (re)initialise codes for the rows just attached.
      if (window.__initCodes) window.__initCodes(tbl);
    }
    tbl._enhancer = { setFilter: function (q) { state.filter = (q || '').toLowerCase(); state.page = 1; render(); } };
    render();
  }
  document.querySelectorAll('.panel table').forEach(enhanceTable);

  document.querySelectorAll('input[data-table-filter]').forEach(function (inp) {
    var tbl = document.getElementById(inp.getAttribute('data-table-filter'));
    if (!tbl || !tbl._enhancer) return;
    inp.addEventListener('input', function () { tbl._enhancer.setFilter(inp.value); });
  });

  document.querySelectorAll('[data-queue-filter]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var key = btn.getAttribute('data-queue-filter');
      var tbl = document.getElementById(key);
      if (!tbl) return;
      var val = btn.getAttribute('data-status') || '';
      document.querySelectorAll('[data-queue-filter="' + key + '"]').forEach(function (b) { b.classList.toggle('active', b === btn); });
      tbl.querySelectorAll('tr').forEach(function (r) {
        if (r.querySelector('th')) return;
        if (!val) { r.style.display = ''; return; }
        r.style.display = (r.textContent || '').indexOf(val) !== -1 ? '' : 'none';
      });
    });
  });

  var panel = document.getElementById('detailPanel'), backdrop = document.getElementById('detailBackdrop');
  function closePanel() { if (panel) panel.classList.remove('open'); if (backdrop) backdrop.classList.remove('open'); }
  var closeBtn = document.getElementById('detailClose');
  if (closeBtn) closeBtn.addEventListener('click', closePanel);
  if (backdrop) backdrop.addEventListener('click', closePanel);
  document.addEventListener('click', function (e) {
    var el = e.target.closest ? e.target.closest('[data-detail]') : null;
    if (!el) return;
    if (e.target.closest('a, button, form, select, input')) return;
    try {
      var d = JSON.parse(el.getAttribute('data-detail'));
      document.getElementById('detailTitle').textContent = d.title || 'Details';
      var html = '';
      (d.rows || []).forEach(function (r) { html += '<div class="rail-row"><span class="muted">' + r[0] + '</span><b>' + r[1] + '</b></div>'; });
      if (d.note) html += '<p class="muted" style="margin-top:12px">' + d.note + '</p>';
      if (d.links) html += '<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px">' + d.links.map(function (l) { return '<a class="btn btn-small" href="' + l[0] + '">' + l[1] + '</a>'; }).join('') + '</div>';
      document.getElementById('detailBody').innerHTML = html;
      panel.classList.add('open'); backdrop.classList.add('open');
    } catch (err) {}
  });

  // Barcodes + QR codes. Exposed as window.__initCodes so the table
  // enhancer can (re)initialise codes for rows attached by pagination.
  // Each element is initialised once (data-done guard).
  window.__initCodes = function (root) {
    var scope = root || document;
    try {
      if (window.JsBarcode) {
        scope.querySelectorAll('svg.jsbarcode[data-value]:not([data-done])').forEach(function (el) {
          JsBarcode(el, el.getAttribute('data-value'), { format: 'CODE128', height: 34, displayValue: true, fontSize: 11, margin: 2 });
          el.setAttribute('data-done', '1');
        });
      }
      if (window.QRCode) {
        scope.querySelectorAll('div.qr[data-value]:not([data-done])').forEach(function (el) {
          new QRCode(el, { text: el.getAttribute('data-value'), width: 48, height: 48, correctLevel: QRCode.CorrectLevel.M });
          el.setAttribute('data-done', '1');
        });
      }
    } catch (e) {}
  };
  window.__initCodes(document);

  if (window.Chart) {
    document.querySelectorAll('canvas.spark[data-points]').forEach(function (el) {
      try {
        var pts = JSON.parse(el.getAttribute('data-points'));
        new Chart(el, { type: 'line', data: { labels: pts.map(function (_, i) { return i; }), datasets: [{ data: pts, borderColor: el.getAttribute('data-color') || '#60a5fa', backgroundColor: 'rgba(96,165,250,.12)', fill: true, tension: .4, borderWidth: 2, pointRadius: 0 }] }, options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { enabled: false } }, scales: { x: { display: false }, y: { display: false } }, animation: false } });
      } catch (e) {}
    });
  }
})();
</script>

</body></html>
"""



def page(title, body, active=""):
    user = current_user()
    low_count = 0
    if user:
        try:
            low_count = get_db().execute(
                "SELECT COUNT(*) FROM products WHERE qty < 10"
            ).fetchone()[0]
        except Exception:
            low_count = 0
    return render_template_string(
        LAYOUT,
        title=title,
        body=body,
        active=active,
        user_name=session.get("user_name") if user else None,
        user_email=session.get("user_email") if user else None,
        low_count=low_count,
    )


def _status_badge(status):
    if status in ("Delivered", "Received"):
        return '<span class="badge badge-green">%s</span>' % _esc(status)
    if status == "Pending":
        return '<span class="badge badge-amber">%s</span>' % _esc(status)
    return '<span class="badge badge-blue">%s</span>' % _esc(status)


def _options(rows, value_col, label_col, selected=None):
    out = []
    for r in rows:
        v = _esc(r[value_col])
        lab = _esc(r[label_col])
        sel = " selected" if selected is not None and str(r[value_col]) == str(selected) else ""
        out.append('<option value="%s"%s>%s</option>' % (v, sel, lab))
    return "".join(out)


# ---------------------------------------------------------------------------
# Routes - Dashboard
# ---------------------------------------------------------------------------
@app.route("/")
@login_required
def home():
    db = get_db()
    today = date.today()
    today_iso = today.isoformat()
    d7_ago = (today - timedelta(days=6)).isoformat()
    d14_ago = (today - timedelta(days=13)).isoformat()
    month_start = today.replace(day=1).isoformat()
    exp_limit = (today + timedelta(days=30)).isoformat()

    def q1(sql, params=()):
        r = db.execute(sql, params).fetchone()
        return r[0] if r and r[0] is not None else 0

    n_products = q1("SELECT COUNT(*) FROM products")
    n_categories = q1("SELECT COUNT(*) FROM categories")
    n_suppliers = q1("SELECT COUNT(*) FROM suppliers")
    n_customers = q1("SELECT COUNT(DISTINCT c_name) FROM customer_orders")
    low = db.execute(
        "SELECT p_id, p_name, cat_name, qty, supplier FROM products WHERE qty < 10 ORDER BY qty"
    ).fetchall()
    out_of_stock = q1("SELECT COUNT(*) FROM products WHERE qty = 0")
    expiring = db.execute(
        "SELECT p_id, p_name, qty, expiry_date FROM products"
        " WHERE expiry_date IS NOT NULL AND expiry_date <= ? ORDER BY expiry_date",
        (exp_limit,),
    ).fetchall()
    # KPI numbers ---------------------------------------------------------
    total_sales = q1("SELECT COUNT(*) FROM customer_orders")
    today_sales = q1("SELECT COUNT(*) FROM customer_orders WHERE order_date = ?", (today_iso,))
    today_revenue = q1(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders WHERE order_date = ?",
        (today_iso,),
    )
    revenue = q1(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders WHERE status='Delivered'"
    )
    cost_delivered = q1(
        "SELECT COALESCE(SUM(o.qty * p.price),0) FROM customer_orders o"
        " JOIN products p ON p.p_name = o.p_name WHERE o.status='Delivered'"
    )
    profit = revenue - cost_delivered
    expenses = q1(
        "SELECT COALESCE(SUM(pu.qty * pr.price),0) FROM purchases pu"
        " JOIN products pr ON pr.p_name = pu.p_name"
    )
    pending = q1("SELECT COUNT(*) FROM customer_orders WHERE status != 'Delivered'")
    rev_7d = q1(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders WHERE order_date >= ?",
        (d7_ago,),
    )
    rev_prev_7d = q1(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders"
        " WHERE order_date >= ? AND order_date < ?",
        (d14_ago, d7_ago),
    )
    orders_7d = q1("SELECT COUNT(*) FROM customer_orders WHERE order_date >= ?", (d7_ago,))
    orders_prev_7d = q1(
        "SELECT COUNT(*) FROM customer_orders WHERE order_date >= ? AND order_date < ?",
        (d14_ago, d7_ago),
    )
    exp_7d = q1(
        "SELECT COALESCE(SUM(pu.qty * pr.price),0) FROM purchases pu"
        " JOIN products pr ON pr.p_name = pu.p_name WHERE pu.purchase_date >= ?",
        (d7_ago,),
    )
    exp_prev_7d = q1(
        "SELECT COALESCE(SUM(pu.qty * pr.price),0) FROM purchases pu"
        " JOIN products pr ON pr.p_name = pu.p_name WHERE pu.purchase_date >= ? AND pu.purchase_date < ?",
        (d14_ago, d7_ago),
    )

    def wow(cur, prev):
        """Week-over-week % chip; None when there is no previous period."""
        if prev == 0:
            return None
        return (cur - prev) * 100.0 / prev

    def wow_chip(cur, prev, suffix="vs prev 7 days"):
        g = wow(cur, prev)
        if g is None:
            return '<span class="wow flat">New this week</span>'
        cls = "up" if g >= 0 else "down"
        arrow = "\u25b2" if g >= 0 else "\u25bc"
        return '<span class="wow %s">%s %.1f%% %s</span>' % (cls, arrow, abs(g), suffix)

    growth = wow(rev_7d, rev_prev_7d)
    growth_txt = ("%.1f%%" % growth) if growth is not None else "\u2014"
    growth_cap = "Revenue vs previous 7 days" if growth is not None else "No sales in the previous 7 days"

    # daily / weekly / monthly series (Python bucketing, all orders) ------
    all_orders = db.execute(
        "SELECT order_date, price, qty, COALESCE(discount,0) AS discount FROM customer_orders"
    ).fetchall()
    all_purchases = db.execute(
        "SELECT pu.purchase_date AS d, pu.qty AS qty, pr.price AS cost FROM purchases pu"
        " JOIN products pr ON pr.p_name = pu.p_name"
    ).fetchall()

    def bucket(rows, date_key, val_key, n, fmt):
        labels, vals, counts = [], [], []
        for i in range(n - 1, -1, -1):
            lab, lo, hi = fmt(i)
            labels.append(lab)
            vals.append(sum(r[val_key] for r in rows if lo <= r[date_key] < hi))
            counts.append(sum(1 for r in rows if lo <= r[date_key] < hi))
        return labels, vals, counts

    def _day_fmt(i):
        d = today - timedelta(days=i)
        return d.strftime("%d %b"), d.isoformat(), (d + timedelta(days=1)).isoformat()

    def _week_fmt(i):
        # ISO week starting Monday, i weeks back
        monday = today - timedelta(days=today.weekday() + 7 * i)
        nxt = monday + timedelta(days=7)
        return "Wk " + monday.strftime("%d %b"), monday.isoformat(), nxt.isoformat()

    def _month_fmt(i):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        lo = date(y, m, 1)
        hi = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        return lo.strftime("%b %Y"), lo.isoformat(), hi.isoformat()

    o_rows = [
        {"d": r["order_date"], "v": r["price"] * r["qty"] - r["discount"]}
        for r in all_orders if r["order_date"]
    ]
    p_rows = [
        {"d": r["d"], "v": r["qty"] * r["cost"]}
        for r in all_purchases if r["d"]
    ]
    d_labels, d_rev, d_cnt = bucket(o_rows, "d", "v", 7, _day_fmt)
    w_labels, w_rev, w_cnt = bucket(o_rows, "d", "v", 6, _week_fmt)
    m_labels, m_rev, m_cnt = bucket(o_rows, "d", "v", 6, _month_fmt)
    _, m_exp, _ = bucket(p_rows, "d", "v", 6, _month_fmt)
    # delivered-only monthly revenue for the Rev-vs-Exp chart
    del_rows = [
        {"d": r["order_date"], "v": r["price"] * r["qty"] - r["discount"]}
        for r in db.execute(
            "SELECT order_date, price, qty, COALESCE(discount,0) AS discount FROM customer_orders WHERE status='Delivered'"
        ).fetchall() if r["order_date"]
    ]
    _, m_rev_del, _ = bucket(del_rows, "d", "v", 6, _month_fmt)

    # category / stock / sellers ------------------------------------------
    cat_stock = db.execute(
        "SELECT cat_name, COALESCE(SUM(qty),0) AS total FROM products GROUP BY cat_name ORDER BY total DESC"
    ).fetchall()
    stock_level = [
        ("In stock", q1("SELECT COUNT(*) FROM products WHERE qty >= 10")),
        ("Low stock", q1("SELECT COUNT(*) FROM products WHERE qty > 0 AND qty < 10")),
        ("Out of stock", out_of_stock),
    ]
    sold_units = q1("SELECT COALESCE(SUM(qty),0) FROM customer_orders")
    stock_units = q1("SELECT COALESCE(SUM(qty),0) FROM products")
    sell_through = (sold_units * 100.0 / (sold_units + stock_units)) if (sold_units + stock_units) else 0.0
    top = db.execute(
        "SELECT customer_orders.p_name AS p_name, SUM(customer_orders.qty) AS units,"
        " SUM(customer_orders.price*customer_orders.qty - COALESCE(customer_orders.discount,0)) AS rev,"
        " MAX(products.sprice) AS sprice FROM customer_orders"
        " JOIN products ON products.p_name = customer_orders.p_name"
        " GROUP BY customer_orders.p_name ORDER BY units DESC, rev DESC LIMIT 5"
    ).fetchall()
    # (stock above is the per-order qty max, not on-hand -- fetch on-hand separately)
    on_hand = {r["p_name"]: r["qty"] for r in db.execute("SELECT p_name, qty FROM products").fetchall()}
    cust_bal = db.execute(
        "SELECT c_name, COUNT(*) AS n, SUM(price*qty - COALESCE(discount,0)) AS total"
        " FROM customer_orders WHERE order_date >= ? GROUP BY c_name ORDER BY total DESC",
        (month_start,),
    ).fetchall()
    paid_map = {
        r["c_name"]: r[1]
        for r in db.execute("SELECT c_name, COALESCE(SUM(amount),0) FROM payments GROUP BY c_name").fetchall()
    }
    status_counts = {
        r["status"]: r[1]
        for r in db.execute("SELECT status, COUNT(*) FROM customer_orders GROUP BY status").fetchall()
    }
    rev_split = db.execute(
        "SELECT p.cat_name AS cat, SUM(o.price*o.qty - COALESCE(o.discount,0)) AS rev"
        " FROM customer_orders o JOIN products p ON p.p_name = o.p_name"
        " GROUP BY p.cat_name ORDER BY rev DESC"
    ).fetchall()
    queue = db.execute(
        "SELECT * FROM customer_orders WHERE status != 'Delivered' ORDER BY order_date, orderno"
    ).fetchall()
    recent = db.execute(
        "SELECT orderno, c_name, p_name, qty, price, COALESCE(discount,0) AS discount, status"
        " FROM customer_orders ORDER BY order_date DESC, orderno DESC LIMIT 5"
    ).fetchall()
    activities = db.execute(
        "SELECT user_name, action, detail, created_on FROM activity_logs ORDER BY id DESC LIMIT 8"
    ).fetchall()

    # track shipment -------------------------------------------------------
    track_id = request.args.get("track", "").strip()
    track = None
    if track_id:
        track = db.execute("SELECT * FROM deliveries WHERE id=?", (track_id,)).fetchone()
    if track is None:
        track = db.execute(
            "SELECT * FROM deliveries WHERE status != 'Delivered' ORDER BY delivery_date DESC, id DESC LIMIT 1"
        ).fetchone()
    deliveries_all = db.execute("SELECT id, orderno, c_name, status FROM deliveries ORDER BY delivery_date DESC").fetchall()

    # insight strip ---------------------------------------------------------
    lowest = db.execute("SELECT p_name, qty, supplier FROM products ORDER BY qty LIMIT 1").fetchone()
    earliest_exp = expiring[0] if expiring else None
    best = top[0] if top else None
    insights = []
    if lowest:
        insights.append("%s is at %d units — reorder from %s." % (_esc(lowest["p_name"]), lowest["qty"], _esc(lowest["supplier"] or "your supplier")))
    if earliest_exp:
        insights.append("%d product(s) expire within 30 days — %s goes first (%s)." % (len(expiring), _esc(earliest_exp["p_name"]), _fmt_date(earliest_exp["expiry_date"])))
    if pending:
        due = db.execute(
            "SELECT MIN(delivery_date) FROM customer_orders WHERE status != 'Delivered'"
        ).fetchone()[0]
        insights.append("%d order(s) still pending delivery%s." % (pending, (" — earliest due " + _fmt_date(due)) if due else ""))
    if best:
        insights.append("Best seller: %s — %d sold, %s revenue." % (_esc(best["p_name"]), best["units"], _rs(best["rev"])))

    # ---- HTML builders ----------------------------------------------------
    def spark(points, color="#60a5fa"):
        return '<canvas class="spark" data-points="%s" data-color="%s"></canvas>' % (
            _esc(json.dumps([int(x) for x in points])), color)

    def initials(name):
        words = [w for w in name.replace("(", " ").replace(")", " ").split() if w and w[0].isalpha()]
        return "".join(w[0] for w in words[:2]).upper() or "?"

    kpi1 = """
<div class="cards-5">
  <div class="card kpi-dark"><div class="card-ico">__ICO_SALE__</div><div class="num">%d</div><div class="lbl">Today Sales</div>%s%s</div>
  <div class="card kpi-dark"><div class="card-ico">__ICO_RUPEE__</div><div class="num">%s</div><div class="lbl">Today&apos;s Revenue</div>%s%s</div>
  <div class="card kpi-dark"><div class="card-ico">__ICO_EXP__</div><div class="num">%s</div><div class="lbl">Total Expenses</div>%s%s</div>
  <div class="card kpi-dark"><div class="card-ico">__ICO_GROWTH__</div><div class="num">%s</div><div class="lbl">Sales Growth</div><div class="cap">%s</div></div>
  <div class="card kpi-dark"><div class="card-ico">__ICO_OUT__</div><div class="num">%d</div><div class="lbl">Items Out of Stock</div><div class="cap">%d low stock (&lt; 10)</div></div>
</div>""" % (
        today_sales, spark(d_cnt, "#60a5fa"), wow_chip(orders_7d, orders_prev_7d),
        _rs(today_revenue), spark(d_rev, "#60a5fa"), wow_chip(rev_7d, rev_prev_7d),
        _rs(expenses), spark(m_exp, "#fbbf24"), wow_chip(exp_7d, exp_prev_7d),
        growth_txt, growth_cap,
        out_of_stock, len(low),
    )
    kpi2 = """
<div class="cards">
  <div class="card c1"><div class="card-ico">__ICO_RUPEE__</div><div class="num">%s</div><div class="lbl">Total Revenue (Delivered)</div><div class="cap">%d delivered orders</div></div>
  <div class="card c2"><div class="card-ico">__ICO_GROWTH__</div><div class="num">%s</div><div class="lbl">Profit</div><div class="cap">Revenue minus cost price</div></div>
  <div class="card c3"><div class="card-ico">__ICO_CLOCK__</div><div class="num">%d</div><div class="lbl">Pending Orders</div><div class="cap">Awaiting delivery</div></div>
  <div class="card c4"><div class="card-ico">__ICO_ALERT__</div><div class="num">%d</div><div class="lbl">Low Stock Alerts</div><div class="cap">%d expiring within 30 days</div></div>
</div>""" % (
        _rs(revenue), status_counts.get("Delivered", 0),
        _rs(profit),
        pending,
        len(low), len(expiring),
    )

    # Order Analysis + insight strip
    analysis_json = json.dumps({
        "daily": {"labels": d_labels, "revenue": [int(x) for x in d_rev], "counts": d_cnt},
        "weekly": {"labels": w_labels, "revenue": [int(x) for x in w_rev], "counts": w_cnt},
        "monthly": {"labels": m_labels, "revenue": [int(x) for x in m_rev], "counts": m_cnt},
    })
    analysis_fb = " · ".join("%s: %s (%d orders)" % (l, _rs(v), c) for l, v, c in zip(d_labels, d_rev, d_cnt))
    insight_html = "".join("<li>%s</li>" % s for s in insights) or "<li>No alerts right now.</li>"

    # Rev vs Exp + Stock by Category
    revexp_json = json.dumps({
        "labels": m_labels,
        "revenue": [int(x) for x in m_rev_del],
        "expenses": [int(x) for x in m_exp],
    })
    revexp_fb = " · ".join("%s: revenue %s, expenses %s" % (l, _rs(r), _rs(e)) for l, r, e in zip(m_labels, m_rev_del, m_exp))
    cat_json = json.dumps({"labels": [r[0] for r in cat_stock], "values": [int(r[1]) for r in cat_stock]})
    cat_fb = " · ".join("%s %d" % (r[0], r[1]) for r in cat_stock)

    # Product Performance + Stock Level
    top_json = json.dumps({"labels": [r["p_name"] for r in top], "revenue": [int(r["rev"]) for r in top]})
    top_fb = " · ".join("%s %s" % (r["p_name"], _rs(r["rev"])) for r in top)
    stocklevel_json = json.dumps({"labels": [s[0] for s in stock_level], "values": [s[1] for s in stock_level]})
    stocklevel_fb = " · ".join("%s %d" % s for s in stock_level)

    # Order queue
    def _detail_json(order):
        return _esc(json.dumps({
            "title": "%s — %s" % (order["orderno"], order["c_name"]),
            "rows": [
                ["Customer", order["c_name"]],
                ["Product", order["p_name"]],
                ["Quantity", str(order["qty"])],
                ["Unit price", _rs(order["price"])],
                ["Discount", _rs(order["discount"])],
                ["Total", _rs(order["price"] * order["qty"] - order["discount"])],
                ["Ordered", _fmt_date(order["order_date"])],
                ["Delivery due", _fmt_date(order["delivery_date"])],
                ["Status", order["status"]],
            ],
            "links": [["/invoice/%s" % order["orderno"], "View Invoice"], ["/deliveries", "Track Delivery"]],
        }))
    queue_rows = "".join(
        "<tr data-detail='%s'><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td>%s</td><td>%s</td></tr>"
        % (
            _detail_json(r),
            _esc(r["orderno"]), _esc(r["c_name"]), _esc(r["p_name"]), r["qty"],
            _rs(r["price"] * r["qty"] - r["discount"]),
            _fmt_date(r["delivery_date"]), _status_badge(r["status"]),
        )
        for r in queue
    )
    queue_html = (
        "<div class='filter-chips'>"
        "<button type='button' class='chip active' data-queue-filter='queueTable' data-status=''>All</button>"
        "<button type='button' class='chip' data-queue-filter='queueTable' data-status='Packed'>Packed</button>"
        "<button type='button' class='chip' data-queue-filter='queueTable' data-status='Out for delivery'>Out for delivery</button>"
        "</div>"
        "<table id='queueTable'><tr><th>Order</th><th>Customer</th><th>Product</th><th class='num'>Qty</th><th class='num'>Total</th><th>Delivery</th><th>Status</th></tr>%s</table>"
        % (queue_rows if queue_rows else "<tr><td colspan='7' class='muted'>No pending orders — everything is delivered.</td></tr>")
    )

    # Recent activities
    act_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (_fmt_date(r["created_on"]), _esc(r["user_name"] or "system"), _esc(r["action"]), _esc(r["detail"] or "-"))
        for r in activities
    )

    # Track shipment
    track_html = ""
    if track:
        odate = None
        try:
            orow = db.execute("SELECT order_date FROM customer_orders WHERE orderno=?", (track["orderno"],)).fetchone()
            odate = orow["order_date"] if orow else None
        except Exception:
            odate = None
        confirmed = _fmt_date(odate) if odate else "-"
        st = track["status"]
        steps = [
            ("Order Confirmed", confirmed, "done"),
            ("In Sorting Centre", confirmed, "done"),
            ("In Transit", None, "todo"),
            ("Delivered", None, "todo"),
        ]
        if st == "Packed":
            steps[2] = ("In Transit", "Expected " + _fmt_date(track["eta"] or track["delivery_date"]), "todo")
            steps[3] = ("Delivered", "Expected " + _fmt_date(track["eta"] or track["delivery_date"]), "todo")
            steps[1] = ("In Sorting Centre", confirmed, "current")
        elif st == "Out for delivery":
            steps[2] = ("In Transit", _fmt_date(track["delivery_date"]), "done")
            steps[3] = ("Delivered", "Expected " + _fmt_date(track["eta"] or track["delivery_date"]), "current")
        elif st == "Delivered":
            steps[2] = ("In Transit", _fmt_date(track["delivery_date"]), "done")
            steps[3] = ("Delivered", _fmt_date(track["delivery_date"]), "done")
        tl = "".join(
            '<li class="tl-step %s"><span class="tl-dot">%s</span><div class="tl-title">%s</div><div class="tl-date">%s</div></li>'
            % (cls, ("\u2713" if cls == "done" else ""), title, dtxt)
            for title, dtxt, cls in steps
        )
        opts = "".join(
            '<option value="%s"%s>%s — %s (%s)</option>'
            % (_esc(d["id"]), " selected" if track and d["id"] == track["id"] else "",
               _esc(d["id"]), _esc(d["c_name"]), _esc(d["status"]))
            for d in deliveries_all
        )
        track_html = """
<div class="panel"><h3>Track New Shipment</h3>
  <form method="get" action="/" style="margin-bottom:14px"><div class="toolbar">
    <select name="track" onchange="this.form.submit()">%s</select>
    <span class="muted">Shipment %s &middot; %s</span>
  </div></form>
  <ul class="timeline">%s</ul>
  <p class="muted">Delivery partner: %s &middot; Expected: %s &middot; <a href="/deliveries">All deliveries</a></p>
</div>""" % (opts, _esc(track["id"]), _status_badge(st), tl,
             _esc(track["partner"] or "—"), _fmt_date(track["eta"] or track["delivery_date"]))
    else:
        track_html = '<div class="panel"><h3>Track New Shipment</h3><p class="muted">No deliveries yet.</p></div>'

    # Right rail
    top_rows = "".join(
        '<div class="rail-row"><span style="display:flex;align-items:center;gap:10px"><span class="initial-tile">%s</span>%s</span><span style="text-align:right"><b>%s</b><br><span class="muted">%d sold</span></span></div>'
        % (initials(r["p_name"]), _esc(r["p_name"]), _rs(r["rev"]), r["units"])
        for r in top
    )
    total_orders = max(total_sales, 1)
    status_bars = "".join(
        '<div class="status-bar-row"><span>%s</span><span class="status-bar"><i style="width:%d%%;background:%s"></i></span><b>%d</b></div>'
        % (s, int(round(c * 100.0 / total_orders)), col, c)
        for s, c, col in (
            ("Delivered", status_counts.get("Delivered", 0), "#22c55e"),
            ("Out for delivery", status_counts.get("Out for delivery", 0), "#f59e0b"),
            ("Packed", status_counts.get("Packed", 0), "#1d4ed8"),
        )
    )
    rev_total = max(sum(r["rev"] for r in rev_split), 1)
    rev_bars = "".join(
        '<div class="status-bar-row"><span>%s</span><span class="status-bar"><i style="width:%d%%;background:#1d4ed8"></i></span><b>%s</b></div>'
        % (_esc(r["cat"]), int(round(r["rev"] * 100.0 / rev_total)), _rs(r["rev"]))
        for r in rev_split
    )
    alert_rows = "".join(
        '<div class="rail-row"><span>%s</span><span class="low">%d left</span></div>'
        % (_esc(r["p_name"]), r["qty"])
        for r in low
    ) or '<p class="muted">No low-stock items.</p>'
    if expiring:
        alert_rows += '<div class="rail-row"><span>%d product(s) expiring soon</span><span class="low">within 30 days</span></div>' % len(expiring)

    # Customers balance + Top selling (full-width pair)
    cust_rows = "".join(
        "<tr><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
        % (
            _esc(r["c_name"]), r["n"], _rs(r["total"]),
            _rs(paid_map.get(r["c_name"], 0)),
            _rs(r["total"] - paid_map.get(r["c_name"], 0)),
        )
        for r in cust_bal
    )
    top_rows_full = "".join(
        "<tr><td><span style='display:flex;align-items:center;gap:10px'><span class='initial-tile'>%s</span>%s</span></td>"
        "<td class='num'>%d</td><td class='num'>%s</td><td>%s</td><td class='num'>%d</td></tr>"
        % (
            initials(r["p_name"]), _esc(r["p_name"]), r["units"], _rs(r["rev"]),
            _stock_pill(on_hand.get(r["p_name"], 0)), on_hand.get(r["p_name"], 0),
        )
        for r in top
    )
    recent_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td>%s</td></tr>"
        % (
            _esc(r["orderno"]), _esc(r["c_name"]), _esc(r["p_name"]), r["qty"],
            _rs(r["price"] * r["qty"] - r["discount"]), _status_badge(r["status"]),
        )
        for r in recent
    )
    low_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td class='low num'>%d</td><td>%s</td></tr>"
        % (_esc(r["p_name"]), _esc(r["cat_name"]), r["qty"], _esc(r["supplier"] or "-"))
        for r in low
    )

    body = """
<h2>Dashboard</h2>
<p class="hint">Overview of your shop — %d products &middot; %d customers &middot; %d categories &middot; %d suppliers.</p>
<div class="quick-actions">
  <a class="qa-btn" href="/customers">__ICO_USER__ New Customer</a>
  <a class="qa-btn" href="/orders">__ICO_PLUS__ Make Sale</a>
  <a class="qa-btn" href="/orders">__ICO_RECEIPT__ Sales History</a>
  <a class="qa-btn" href="/customers">__ICO_RUPEE__ Post Payments</a>
  <a class="qa-btn" href="/suppliers">__ICO_TRUCK__ Vendors Ledger</a>
  <a class="qa-btn" href="/purchase">__ICO_CART__ Purchase History</a>
  <a class="qa-btn" href="/reports">__ICO_CHART__ Cash Book</a>
</div>
__KPI1__
__KPI2__
<div class="charts">
  <div class="panel chart-panel"><h3>Order Analysis</h3>
    <div class="toolbar" style="margin-bottom:10px">
      <select id="analysisInterval" aria-label="Interval"><option value="daily">Daily</option><option value="weekly">Weekly</option><option value="monthly">Monthly</option></select>
      <button type="button" class="btn-small btn-ghost" data-chart-type="bar">Bar</button>
      <button type="button" class="btn-small btn-ghost" data-chart-type="line">Line</button>
    </div>
    <div class="chart-wrap"><canvas id="chartAnalysis" width="640" height="250">__ANALYSIS_FB__</canvas></div>
  </div>
  <div class="panel chart-panel insight-strip"><h3>Next Best Actions</h3><ul>__INSIGHTS__</ul></div>
</div>
<div class="charts">
  <div class="panel chart-panel"><h3>Total Revenue vs Expenses</h3><div class="chart-wrap"><canvas id="chartRevExp" width="520" height="250">__REVEXP_FB__</canvas></div></div>
  <div class="panel chart-panel"><h3>Stock by Category</h3><div class="chart-wrap"><canvas id="chartCategory" width="520" height="250">__CAT_FB__</canvas></div></div>
</div>
<div class="charts">
  <div class="panel chart-panel"><h3>Product Performance</h3><div class="chart-wrap"><canvas id="chartTopProducts" width="520" height="250">__TOP_FB__</canvas></div></div>
  <div class="panel chart-panel"><h3>Stock Level</h3><div class="chart-wrap" style="height:190px"><canvas id="chartStockLevel" width="520" height="180">__STOCKLEVEL_FB__</canvas></div>
  <div style="text-align:center;margin-top:8px"><div class="hero-num">%.1f%%</div><div class="muted">Sell-through — %d units sold of %d (sold + on hand)</div></div></div>
</div>
<div class="dash-grid">
  <div>
    <div class="panel"><h3>Order Queue — Fulfilment Follow-up</h3><p class="hint">Click a row for order details. Filter by status.</p>__QUEUE__</div>
    __TRACK__
    <div class="panel"><h3>Recent Activities</h3>%s</div>
  </div>
  <div>
    <div class="panel"><h3>Top Sellers</h3>%s</div>
    <div class="panel"><h3>Order Status</h3>%s</div>
    <div class="panel"><h3>Revenue Split</h3>%s</div>
    <div class="panel"><h3>Stock Alerts</h3>%s</div>
  </div>
</div>
<div class="charts">
  <div class="panel chart-panel"><h3>Customers Balance — This Month</h3>%s</div>
  <div class="panel chart-panel"><h3>Top Selling Products — This Year</h3>%s</div>
</div>
<div class="panel"><h3>Recent Customer Orders</h3>%s</div>
<div class="panel" id="low-stock"><h3>Low Stock Alerts</h3>%s</div>
""" % (
        n_products, n_customers, n_categories, n_suppliers,
        sell_through, sold_units, sold_units + stock_units,
        ("<table><tr><th>Date</th><th>User</th><th>Action</th><th>Detail</th></tr>" + act_rows + "</table>")
        if act_rows else "<p class='muted'>No activity logged yet.</p>",
        top_rows or "<p class='muted'>No sales yet.</p>",
        status_bars,
        rev_bars or "<p class='muted'>No revenue yet.</p>",
        alert_rows,
        ("<table><tr><th>Customer</th><th class='num'>Orders</th><th class='num'>Total</th><th class='num'>Paid</th><th class='num'>Balance Due</th></tr>" + cust_rows + "</table>")
        if cust_rows else "<p class='muted'>No orders this month.</p>",
        ("<table><tr><th>Product</th><th class='num'>Sold</th><th class='num'>Revenue</th><th>Status</th><th class='num'>On Hand</th></tr>" + top_rows_full + "</table>")
        if top_rows_full else "<p class='muted'>No sales yet.</p>",
        ("<table><tr><th>Order</th><th>Customer</th><th>Product</th><th class='num'>Qty</th><th class='num'>Total</th><th>Status</th></tr>" + recent_rows + "</table>")
        if recent_rows else "<p class='muted'>No orders yet.</p>",
        ("<table><tr><th>Product</th><th>Category</th><th class='num'>Stock</th><th>Supplier</th></tr>" + low_rows + "</table>")
        if low_rows else "<p class='muted'>No low-stock items. All good.</p>",
    )
    body = body.replace("__KPI1__", kpi1).replace("__KPI2__", kpi2)
    body = body.replace("__ANALYSIS_FB__", _esc(analysis_fb)).replace("__INSIGHTS__", insight_html)
    body = body.replace("__REVEXP_FB__", _esc(revexp_fb)).replace("__CAT_FB__", _esc(cat_fb))
    body = body.replace("__TOP_FB__", _esc(top_fb)).replace("__STOCKLEVEL_FB__", _esc(stocklevel_fb))
    body = body.replace("__QUEUE__", queue_html).replace("__TRACK__", track_html)

    charts_js = """
<script>
document.addEventListener('DOMContentLoaded', function () {
  if (!window.Chart) return;
  var analysisData = __ANALYSIS_JSON__;
  var analysisEl = document.getElementById('chartAnalysis');
  var analysisChart = null;
  var curInterval = 'daily';
  var curType = 'bar';
  function buildAnalysis() {
    var d = analysisData[curInterval];
    var cfg = { type: curType, data: { labels: d.labels, datasets: [
      { label: 'Revenue', data: d.revenue, backgroundColor: '#1d4ed8', borderColor: '#1d4ed8', borderWidth: 2, borderRadius: 6, maxBarThickness: 42, fill: false, tension: .35, pointRadius: 3 },
      { label: 'Orders', data: d.counts, backgroundColor: '#94a3b8', borderColor: '#94a3b8', borderWidth: 2, borderRadius: 6, maxBarThickness: 42, fill: false, tension: .35, pointRadius: 3, yAxisID: 'y1' }
    ] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14 } }, tooltip: { callbacks: { label: function (c) { return ' ' + c.dataset.label + ': ' + (c.datasetIndex === 0 ? '\u20b9' + c.parsed.y.toLocaleString('en-IN') : c.parsed.y + ' orders'); } } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, y1: { beginAtZero: true, position: 'right', grid: { drawOnChartArea: false }, ticks: { precision: 0 } }, x: { grid: { display: false } } } } };
    if (analysisChart) { analysisChart.destroy(); }
    analysisChart = new Chart(analysisEl, cfg);
  }
  if (analysisEl) {
    buildAnalysis();
    var sel = document.getElementById('analysisInterval');
    if (sel) sel.addEventListener('change', function () { curInterval = sel.value; buildAnalysis(); });
    document.querySelectorAll('[data-chart-type]').forEach(function (b) {
      b.addEventListener('click', function () { curType = b.getAttribute('data-chart-type'); buildAnalysis(); });
    });
  }
  var revExpEl = document.getElementById('chartRevExp');
  if (revExpEl) {
    var re = __REVEXP_JSON__;
    new Chart(revExpEl, { type: 'bar', data: { labels: re.labels, datasets: [
      { label: 'Income', data: re.revenue, backgroundColor: '#1d4ed8', borderRadius: 6, maxBarThickness: 40 },
      { label: 'Outcome', data: re.expenses, backgroundColor: '#94a3b8', borderRadius: 6, maxBarThickness: 40 }
    ] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14 } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, x: { grid: { display: false } } } } });
  }
  var catEl = document.getElementById('chartCategory');
  if (catEl) {
    var catData = __CAT_JSON__;
    new Chart(catEl, { type: 'doughnut', data: { labels: catData.labels, datasets: [{ data: catData.values, backgroundColor: ['#1d4ed8', '#3b82f6', '#0ea5e9', '#f59e0b', '#10b981', '#8b5cf6'], borderWidth: 2, borderColor: '#ffffff' }] }, options: { maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14, font: { size: 12 } } } } } });
  }
  var topEl = document.getElementById('chartTopProducts');
  if (topEl) {
    var tp = __TOP_JSON__;
    new Chart(topEl, { type: 'bar', data: { labels: tp.labels, datasets: [{ label: 'Revenue', data: tp.revenue, backgroundColor: '#16365c', hoverBackgroundColor: '#1d4ed8', borderRadius: 6, maxBarThickness: 40 }] }, options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return ' \u20b9' + c.parsed.x.toLocaleString('en-IN'); } } } }, scales: { x: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, y: { grid: { display: false } } } } });
  }
  var slEl = document.getElementById('chartStockLevel');
  if (slEl) {
    var sl = __STOCKLEVEL_JSON__;
    new Chart(slEl, { type: 'doughnut', data: { labels: sl.labels, datasets: [{ data: sl.values, backgroundColor: ['#22c55e', '#f59e0b', '#ef4444'], borderWidth: 2, borderColor: '#ffffff' }] }, options: { maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14, font: { size: 12 } } } } } });
  }
});
</script>
"""
    body += (charts_js.replace("__ANALYSIS_JSON__", analysis_json)
             .replace("__REVEXP_JSON__", revexp_json)
             .replace("__CAT_JSON__", cat_json)
             .replace("__TOP_JSON__", top_json)
             .replace("__STOCKLEVEL_JSON__", stocklevel_json))

    # Lucide-style inline SVG icons (reused in KPI cards + quick actions)
    def _svg(inner):
        return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
                'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>' % inner)
    icons = {
        "__ICO_SALE__": _svg('<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/>'),
        "__ICO_RUPEE__": _svg('<path d="M6 3h12"/><path d="M6 8h12"/><path d="m6 13 8.5 8"/><path d="M6 13h3"/><path d="m9 13c6.7 0 6.7-10 0-10"/>'),
        "__ICO_EXP__": _svg('<circle cx="9" cy="21" r="1.6"/><circle cx="19" cy="21" r="1.6"/><path d="M2.5 3h2l2.6 12.5a2 2 0 0 0 2 1.5h8.8a2 2 0 0 0 2-1.6L21.5 7H6"/>'),
        "__ICO_GROWTH__": _svg('<path d="M3 3v18h18"/><path d="m7 14 4-4 4 3 5-6"/><path d="M21 8v5"/><path d="M16 8h5"/>'),
        "__ICO_OUT__": _svg('<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>'),
        "__ICO_CLOCK__": _svg('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
        "__ICO_ALERT__": _svg('<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>'),
        "__ICO_USER__": _svg('<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>'),
        "__ICO_PLUS__": _svg('<circle cx="12" cy="12" r="9"/><path d="M12 8v8"/><path d="M8 12h8"/>'),
        "__ICO_RECEIPT__": _svg('<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/>'),
        "__ICO_TRUCK__": _svg('<path d="M1 3h15v13H1z"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>'),
        "__ICO_CART__": _svg('<circle cx="9" cy="21" r="1.6"/><circle cx="19" cy="21" r="1.6"/><path d="M2.5 3h2l2.6 12.5a2 2 0 0 0 2 1.5h8.8a2 2 0 0 0 2-1.6L21.5 7H6"/>'),
        "__ICO_CHART__": _svg('<path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>'),
    }
    for token, icon in icons.items():
        body = body.replace(token, icon)
    return page("Dashboard", body, active="dashboard")


# ---------------------------------------------------------------------------
# Routes - Categories (tbl_category)
# ---------------------------------------------------------------------------
@app.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("cat_name", "").strip()
        mesure = request.form.get("mesure_name", "").strip() or None
        if not name:
            flash("Enter a category name.", "error")
        elif db.execute("SELECT 1 FROM categories WHERE cat_name=?", (name,)).fetchone():
            flash("Category '%s' already exists." % name, "error")
        else:
            cat_id = _next_id(db, "categories", "cat_id", "CT", 2)
            db.execute(
                "INSERT INTO categories (cat_id, cat_name, mesure_name) VALUES (?,?,?)",
                (cat_id, name, mesure),
            )
            db.commit()
            log_activity(db, "category", "Added category %s (%s)" % (name, cat_id))
            db.commit()
            flash("Category %s added." % name)
        return redirect(url_for("categories"))
    rows = db.execute("SELECT * FROM categories ORDER BY cat_id").fetchall()
    mesures = db.execute("SELECT mesure_name FROM mesures ORDER BY mesure_name").fetchall()
    body_rows = ""
    for r in rows:
        n = db.execute("SELECT COUNT(*) FROM products WHERE cat_id=?", (r["cat_id"],)).fetchone()[0]
        body_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td>"
            "<td><form method='post' action='/categories/delete/%s' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this category?')\">Delete</button>"
            "</form></td></tr>"
            % (_esc(r["cat_id"]), _esc(r["cat_name"]), _esc(r["mesure_name"] or "-"), n, _esc(r["cat_id"]))
        )
    body = """
<h2>Category Details</h2>
<p class="hint">All product categories.</p>
<div class="panel">
  <form method="post" action="/categories"><div class="toolbar">
    <input name="cat_name" placeholder="New category name, e.g. Footwear" required>
    <select name="mesure_name">%s</select>
    <button type="submit" class="btn-small">Add Category</button>
  </div></form>
  <table><tr><th>ID</th><th>Category</th><th>Unit</th><th>Products</th><th></th></tr>%s</table>
</div>
""" % (_options(mesures, "mesure_name", "mesure_name"), body_rows)
    return page("Categories", body, active="categories")


@app.route("/categories/delete/<cat_id>", methods=["POST"])
@login_required
def delete_category(cat_id):
    if not can_delete():
        flash("Only an admin can delete records.", "error")
        return redirect(url_for("categories"))
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM products WHERE cat_id=?", (cat_id,)).fetchone()[0] > 0:
        flash("Cannot delete — products exist in this category.", "error")
    else:
        db.execute("DELETE FROM categories WHERE cat_id=?", (cat_id,))
        db.commit()
        log_activity(db, "delete", "Deleted category %s" % cat_id)
        db.commit()
        flash("Category deleted.")
    return redirect(url_for("categories"))


# ---------------------------------------------------------------------------
# Routes - Products (tbl_product)
# ---------------------------------------------------------------------------
@app.route("/products", methods=["GET", "POST"])
@login_required
def products():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("p_name", "").strip()
        cat_id = request.form.get("cat_id", "").strip()
        try:
            qty = int(request.form.get("qty", "0"))
            price = float(request.form.get("price", "0"))
            sprice = float(request.form.get("sprice", "0"))
        except ValueError:
            flash("Quantity and prices must be numbers.", "error")
            return redirect(url_for("products"))
        mesure = request.form.get("mesure", "").strip()
        supplier = request.form.get("supplier", "").strip() or None
        p_desc = request.form.get("p_desc", "").strip() or None
        expiry_date = request.form.get("expiry_date", "").strip() or None
        if not can_see_cost():
            # Staff cannot set a cost price -- cost defaults to the
            # selling price (zero margin) instead of leaking the field.
            price = sprice
        if not name or qty < 0 or price < 0 or sprice < 0:
            flash("Fill the product name and valid numbers.", "error")
            return redirect(url_for("products"))
        cat = db.execute("SELECT cat_name FROM categories WHERE cat_id=?", (cat_id,)).fetchone()
        if cat is None:
            flash("Choose a valid category.", "error")
            return redirect(url_for("products"))
        p_id = _next_id(db, "products", "p_id", "P", 3)
        db.execute(
            "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, p_desc, supplier, expiry_date)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (p_id, name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier, expiry_date),
        )
        db.commit()
        log_activity(db, "product", "Added product %s (%s), stock %d" % (name, p_id, qty))
        log_stock(db, p_id, name, qty, "New product")
        db.commit()
        flash("Product %s added (%s)." % (name, p_id))
        return redirect(url_for("products"))
    q = request.args.get("q", "").strip()
    cat_filter = request.args.get("cat", "").strip()
    sql = "SELECT * FROM products WHERE 1=1"
    params = []
    if q:
        sql += " AND (p_name LIKE ? OR p_id LIKE ?)"
        params += ["%" + q + "%", "%" + q + "%"]
    if cat_filter:
        sql += " AND cat_id=?"
        params.append(cat_filter)
    sql += " ORDER BY p_id"
    rows = db.execute(sql, params).fetchall()
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    mesures = db.execute("SELECT mesure_name FROM mesures ORDER BY mesure_name").fetchall()
    suppliers = db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()
    admin = can_see_cost()
    can_del = can_delete()
    n_in = sum(1 for r in rows if r["qty"] >= 10)
    n_low = sum(1 for r in rows if 0 < r["qty"] < 10)
    n_out = sum(1 for r in rows if r["qty"] <= 0)
    n_tot = max(len(rows), 1)
    bar = (
        '<div class="stock-bar"><span class="seg-in" style="width:%.1f%%"></span>'
        '<span class="seg-low" style="width:%.1f%%"></span>'
        '<span class="seg-out" style="width:%.1f%%"></span></div>'
        '<div class="stock-legend"><span><i class="seg-in"></i>In stock %d</span>'
        '<span><i class="seg-low"></i>Low stock %d</span>'
        '<span><i class="seg-out"></i>Out of stock %d</span></div>'
        % (n_in * 100.0 / n_tot, n_low * 100.0 / n_tot, n_out * 100.0 / n_tot, n_in, n_low, n_out)
    )
    body_rows = ""
    for r in rows:
        cost_cell = "<td class='num'>%s</td>" % _rs(r["price"]) if admin else ""
        del_btn = (
            "<form method='post' action='/products/delete/%s' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this product?')\">Delete</button>"
            "</form>" % _esc(r["p_id"])
        ) if can_del else ""
        detail = _esc(json.dumps({
            "title": "%s — %s" % (r["p_id"], r["p_name"]),
            "rows": [
                ["Category", r["cat_name"] or "-"],
                ["Selling price", _rs(r["sprice"])],
                ["Cost price", _rs(r["price"]) if admin else "Hidden (admin only)"],
                ["Stock", "%d %s" % (r["qty"], r["mesure"] or "")],
                ["Supplier", r["supplier"] or "-"],
                ["Expiry", _fmt_date(r["expiry_date"]) if r["expiry_date"] else "-"],
            ],
            "links": [["/products/edit/%s" % r["p_id"], "Edit Product"]],
        }))
        body_rows += (
            "<tr data-detail='%s'><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td>"
            "<td>%s <b>%d</b></td><td>%s</td>%s<td>%s</td><td>%s</td>"
            "<td class='code-cell'><svg class='jsbarcode' data-value='%s'></svg><div class='qr' data-value='%s'></div></td>"
            "<td><a class='btn btn-small btn-ghost' href='/products/edit/%s'>Edit</a> %s</td></tr>"
            % (
                detail,
                _esc(r["p_id"]),
                _esc(r["p_name"]),
                _esc(r["cat_name"] or "-"),
                _rs(r["sprice"]),
                _stock_pill(r["qty"]),
                r["qty"],
                _esc(r["mesure"] or "-"),
                cost_cell,
                _esc(r["supplier"] or "-"),
                _fmt_date(r["expiry_date"]) if r["expiry_date"] else "-",
                _esc(r["p_id"]),
                _esc("product:%s %s" % (r["p_id"], r["p_name"])),
                _esc(r["p_id"]),
                del_btn,
            )
        )
    cost_th = "<th class='num'>Cost Price</th>" if admin else ""
    cost_field = (
        '<div class="field"><label>Cost Price (&#8377;)</label><input name="price" type="number" step="0.01" min="0" placeholder="1199"></div>'
        if admin else ""
    )
    body = """
<h2>Product Details</h2>
<p class="hint">Products, price and stock. Click a row for details. Add a product, or update stock from Purchase.</p>
<div class="panel">
  <form method="get" action="/products"><div class="toolbar">
    <input name="q" placeholder="Search products..." value="%s">
    <select name="cat"><option value="">All categories</option>%s</select>
    <button type="submit" class="btn-small btn-ghost">Filter</button>
    <a class="btn btn-small btn-ghost" href="/products/import">CSV Import</a>
  </div></form>
  <input class="table-filter" data-table-filter="productsTable" placeholder="Filter this table..." aria-label="Filter products table">
  %s
  <table id="productsTable"><tr><th>Code</th><th>Product</th><th>Category</th><th class='num'>Selling Price</th><th>Stock</th><th>Unit</th>%s<th>Supplier</th><th>Expiry</th><th>Barcode / QR</th><th></th></tr>%s</table>
</div>
<div class="panel"><h3>Add Product</h3>
  <form method="post" action="/products"><div class="form-grid">
    <div class="field"><label>Product Name</label><input name="p_name" placeholder="e.g. Ceiling Fan" required></div>
    <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
    %s
    <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" placeholder="1499" required></div>
    <div class="field"><label>Opening Stock</label><input name="qty" type="number" min="0" value="0"></div>
    <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
    <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
    <div class="field"><label>Expiry Date</label><input name="expiry_date" type="date"></div>
    <div class="field"><label>Description</label><input name="p_desc" placeholder="Optional"></div>
  </div><button type="submit">Add Product</button></form>
</div>
""" % (
        _esc(q),
        _options(cats, "cat_id", "cat_name", cat_filter or None),
        bar,
        cost_th,
        body_rows if body_rows else "<tr><td colspan='11' class='muted'>No products match.</td></tr>",
        _options(cats, "cat_id", "cat_name"),
        cost_field,
        _options(mesures, "mesure_name", "mesure_name"),
        _options(suppliers, "s_name", "s_name"),
    )
    return page("Products", body, active="products")


@app.route("/products/edit/<p_id>", methods=["GET", "POST"])
@login_required
def edit_product(p_id):
    db = get_db()
    row = db.execute("SELECT * FROM products WHERE p_id=?", (p_id,)).fetchone()
    if row is None:
        flash("Product not found.", "error")
        return redirect(url_for("products"))
    if request.method == "POST":
        name = request.form.get("p_name", "").strip()
        cat_id = request.form.get("cat_id", "").strip()
        try:
            qty = int(request.form.get("qty", "0"))
            price = float(request.form.get("price", "0"))
            sprice = float(request.form.get("sprice", "0"))
        except ValueError:
            flash("Quantity and prices must be numbers.", "error")
            return redirect(url_for("edit_product", p_id=p_id))
        mesure = request.form.get("mesure", "").strip()
        supplier = request.form.get("supplier", "").strip() or None
        p_desc = request.form.get("p_desc", "").strip() or None
        expiry_date = request.form.get("expiry_date", "").strip() or None
        if not can_see_cost():
            # Staff cannot change the cost price -- keep the stored value.
            price = row["price"]
        if not name or qty < 0 or price < 0 or sprice < 0:
            flash("Fill the product name and valid numbers.", "error")
            return redirect(url_for("edit_product", p_id=p_id))
        cat = db.execute("SELECT cat_name FROM categories WHERE cat_id=?", (cat_id,)).fetchone()
        if cat is None:
            flash("Choose a valid category.", "error")
            return redirect(url_for("edit_product", p_id=p_id))
        db.execute(
            "UPDATE products SET p_name=?, cat_id=?, cat_name=?, qty=?, mesure=?, price=?, sprice=?, p_desc=?, supplier=?, expiry_date=? WHERE p_id=?",
            (name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier, expiry_date, p_id),
        )
        db.commit()
        log_activity(db, "product", "Updated product %s (%s)" % (p_id, name))
        if qty != row["qty"]:
            log_stock(db, p_id, name, qty - row["qty"], "Product edit")
        db.commit()
        flash("Product %s updated." % p_id)
        return redirect(url_for("products"))
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    mesures = db.execute("SELECT mesure_name FROM mesures ORDER BY mesure_name").fetchall()
    suppliers = db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()
    admin = can_see_cost()
    cost_field = (
        '<div class="field"><label>Cost Price (&#8377;)</label><input name="price" type="number" step="0.01" min="0" value="%s"></div>' % _esc(row["price"])
        if admin else '<div class="field"><label>Cost Price</label><input value="Hidden — admin only" disabled></div>'
    )
    body = """
<h2>Edit Product %s</h2>
<p class="hint">Update the product details.</p>
<div class="panel"><form method="post"><div class="form-grid">
  <div class="field"><label>Product Name</label><input name="p_name" value="%s" required></div>
  <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
  %s
  <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" value="%s" required></div>
  <div class="field"><label>Stock</label><input name="qty" type="number" min="0" value="%d"></div>
  <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
  <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
  <div class="field"><label>Expiry Date</label><input name="expiry_date" type="date" value="%s"></div>
  <div class="field"><label>Description</label><input name="p_desc" value="%s"></div>
</div><button type="submit">Save Changes</button>
<a class="btn btn-ghost" href="/products">Cancel</a></form></div>
""" % (
        _esc(p_id),
        _esc(row["p_name"]),
        _options(cats, "cat_id", "cat_name", row["cat_id"]),
        cost_field,
        _esc(row["sprice"]),
        row["qty"],
        _options(mesures, "mesure_name", "mesure_name", row["mesure"]),
        _options(suppliers, "s_name", "s_name", row["supplier"]),
        _esc(row["expiry_date"] or ""),
        _esc(row["p_desc"] or ""),
    )
    return page("Edit Product", body, active="products")


@app.route("/products/delete/<p_id>", methods=["POST"])
@login_required
def delete_product(p_id):
    if not can_delete():
        flash("Only an admin can delete records.", "error")
        return redirect(url_for("products"))
    db = get_db()
    row = db.execute("SELECT p_name FROM products WHERE p_id=?", (p_id,)).fetchone()
    db.execute("DELETE FROM products WHERE p_id=?", (p_id,))
    db.commit()
    log_activity(db, "delete", "Deleted product %s (%s)" % (p_id, row["p_name"] if row else "?"))
    db.commit()
    flash("Product %s deleted." % p_id)
    return redirect(url_for("products"))


# ---------------------------------------------------------------------------
# Routes - Suppliers (tbl_supplier)
# ---------------------------------------------------------------------------
@app.route("/suppliers", methods=["GET", "POST"])
@login_required
def suppliers():
    db = get_db()
    if request.method == "POST":
        s_name = request.form.get("s_name", "").strip()
        if not s_name:
            flash("Enter a supplier name.", "error")
            return redirect(url_for("suppliers"))
        s_id = _next_id(db, "suppliers", "s_id", "S", 2)
        db.execute(
            "INSERT INTO suppliers (s_id, s_name, s_add, s_pno, s_eid, s_cmpy) VALUES (?,?,?,?,?,?)",
            (
                s_id,
                s_name,
                request.form.get("s_add", "").strip() or None,
                request.form.get("s_pno", "").strip() or None,
                request.form.get("s_eid", "").strip() or None,
                request.form.get("s_cmpy", "").strip() or s_name,
            ),
        )
        db.commit()
        log_activity(db, "supplier", "Added supplier %s" % s_name)
        db.commit()
        flash("Supplier %s added." % s_name)
        return redirect(url_for("suppliers"))
    rows = db.execute("SELECT * FROM suppliers ORDER BY s_id").fetchall()
    body_rows = ""
    for r in rows:
        n = db.execute("SELECT COUNT(*) FROM products WHERE supplier=?", (r["s_name"],)).fetchone()[0]
        body_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td>"
            "<td><form method='post' action='/suppliers/delete/%s' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this supplier?')\">Delete</button>"
            "</form></td></tr>"
            % (
                _esc(r["s_id"]),
                _esc(r["s_name"]),
                _esc(r["s_add"] or "-"),
                _esc(r["s_pno"] or "-"),
                _esc(r["s_eid"] or "-"),
                _esc(r["s_cmpy"] or "-"),
                n,
                _esc(r["s_id"]),
            )
        )
    body = """
<h2>Supplier Details</h2>
<p class="hint">Suppliers who deliver stock to the shop.</p>
<div class="panel">
  <form method="post" action="/suppliers"><div class="form-grid">
    <div class="field"><label>Supplier Name</label><input name="s_name" placeholder="e.g. Sharma Traders" required></div>
    <div class="field"><label>Address / City</label><input name="s_add" placeholder="e.g. Kanpur"></div>
    <div class="field"><label>Phone</label><input name="s_pno" placeholder="98765 43210"></div>
    <div class="field"><label>Email</label><input name="s_eid" type="email" placeholder="you@example.com"></div>
    <div class="field"><label>Company</label><input name="s_cmpy" placeholder="Defaults to supplier name"></div>
  </div><button type="submit">Add Supplier</button></form>
</div>
<div class="panel"><table><tr><th>ID</th><th>Supplier</th><th>Address</th><th>Phone</th><th>Email</th><th>Company</th><th>Products</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='8' class='muted'>No suppliers yet.</td></tr>")
    return page("Suppliers", body, active="suppliers")


@app.route("/suppliers/delete/<s_id>", methods=["POST"])
@login_required
def delete_supplier(s_id):
    if not can_delete():
        flash("Only an admin can delete records.", "error")
        return redirect(url_for("suppliers"))
    db = get_db()
    row = db.execute("SELECT s_name FROM suppliers WHERE s_id=?", (s_id,)).fetchone()
    db.execute("DELETE FROM suppliers WHERE s_id=?", (s_id,))
    db.commit()
    log_activity(db, "delete", "Deleted supplier %s (%s)" % (s_id, row["s_name"] if row else "?"))
    db.commit()
    flash("Supplier deleted.")
    return redirect(url_for("suppliers"))


# ---------------------------------------------------------------------------
# Routes - Employees (tbl_employee)
# ---------------------------------------------------------------------------
@app.route("/employees", methods=["GET", "POST"])
@login_required
def employees():
    db = get_db()
    if request.method == "POST":
        ename = request.form.get("ename", "").strip()
        if not ename:
            flash("Enter the employee name.", "error")
            return redirect(url_for("employees"))
        try:
            basic = float(request.form.get("basic", "") or 0)
        except ValueError:
            flash("Basic salary must be a number.", "error")
            return redirect(url_for("employees"))
        empid = _next_id(db, "employees", "empid", "E", 2)
        db.execute(
            "INSERT INTO employees (empid, ename, eadd, pno, doj, basic) VALUES (?,?,?,?,?,?)",
            (
                empid,
                ename,
                request.form.get("eadd", "").strip() or None,
                request.form.get("pno", "").strip() or None,
                request.form.get("doj", "").strip() or None,
                basic,
            ),
        )
        db.commit()
        log_activity(db, "employee", "Added employee %s (%s)" % (ename, empid))
        db.commit()
        flash("Employee %s added." % ename)
        return redirect(url_for("employees"))
    rows = db.execute("SELECT * FROM employees ORDER BY empid").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/employees/delete/%s' style='display:inline'>"
        "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this employee?')\">Delete</button>"
        "</form></td></tr>"
        % (
            _esc(r["empid"]),
            _esc(r["ename"]),
            _esc(r["eadd"] or "-"),
            _esc(r["pno"] or "-"),
            _fmt_date(r["doj"]),
            _rs(r["basic"]) if r["basic"] else "-",
            _esc(r["empid"]),
        )
        for r in rows
    )
    body = """
<h2>Employee Details</h2>
<p class="hint">Staff working at the shop.</p>
<div class="panel">
  <form method="post" action="/employees"><div class="form-grid">
    <div class="field"><label>Name</label><input name="ename" placeholder="e.g. Amit Kumar" required></div>
    <div class="field"><label>Address</label><input name="eadd" placeholder="e.g. Lucknow"></div>
    <div class="field"><label>Phone</label><input name="pno" placeholder="98765 43210"></div>
    <div class="field"><label>Date of Joining</label><input name="doj" type="date"></div>
    <div class="field"><label>Basic Salary (&#8377;)</label><input name="basic" type="number" step="0.01" min="0" placeholder="18000"></div>
  </div><button type="submit">Add Employee</button></form>
</div>
<div class="panel"><table><tr><th>ID</th><th>Name</th><th>Address</th><th>Phone</th><th>Joined</th><th>Basic</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='7' class='muted'>No employees yet.</td></tr>")
    return page("Employees", body, active="employees")


@app.route("/employees/delete/<empid>", methods=["POST"])
@login_required
def delete_employee(empid):
    if not can_delete():
        flash("Only an admin can delete records.", "error")
        return redirect(url_for("employees"))
    db = get_db()
    row = db.execute("SELECT ename FROM employees WHERE empid=?", (empid,)).fetchone()
    db.execute("DELETE FROM employees WHERE empid=?", (empid,))
    db.commit()
    log_activity(db, "delete", "Deleted employee %s (%s)" % (empid, row["ename"] if row else "?"))
    db.commit()
    flash("Employee deleted.")
    return redirect(url_for("employees"))


# ---------------------------------------------------------------------------
# Routes - Customer Orders (tbl_customerorder) + Delivery Details
# ---------------------------------------------------------------------------
@app.route("/orders", methods=["GET", "POST"])
@login_required
def orders():
    db = get_db()
    if request.method == "POST":
        c_name = request.form.get("c_name", "").strip()
        p_id = request.form.get("p_id", "").strip()
        try:
            qty = int(request.form.get("qty", "0"))
        except ValueError:
            flash("Quantity must be a whole number.", "error")
            return redirect(url_for("orders"))
        try:
            discount = float(request.form.get("discount", "0") or 0)
        except ValueError:
            discount = 0.0
        if not c_name or qty <= 0:
            flash("Fill the customer name and a valid quantity.", "error")
            return redirect(url_for("orders"))
        product = db.execute("SELECT * FROM products WHERE p_id=?", (p_id,)).fetchone()
        if product is None:
            flash("Choose a valid product.", "error")
            return redirect(url_for("orders"))
        if qty > product["qty"]:
            flash("Not enough stock. Available: %d." % product["qty"], "error")
            return redirect(url_for("orders"))
        if discount < 0 or discount > product["sprice"] * qty:
            flash("Discount must be between 0 and the order total.", "error")
            return redirect(url_for("orders"))
        orderno = _next_id(db, "customer_orders", "orderno", "SO-", 3)
        order_date = _today()
        delivery_date = (date.today() + timedelta(days=2)).isoformat()
        db.execute("UPDATE products SET qty = qty - ? WHERE p_id=?", (qty, p_id))
        db.execute(
            "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status, discount)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                orderno,
                c_name,
                request.form.get("address", "").strip() or None,
                request.form.get("phone_no", "").strip() or None,
                product["p_name"],
                product["sprice"],
                qty,
                order_date,
                delivery_date,
                "Packed",
                discount,
            ),
        )
        db.execute(
            "INSERT INTO deliveries (id, orderno, c_name, address, delivery_date, status) VALUES (?,?,?,?,?,?)",
            (
                _next_id(db, "deliveries", "id", "D-", 3),
                orderno,
                c_name,
                request.form.get("address", "").strip() or None,
                delivery_date,
                "Out for delivery",
            ),
        )
        db.commit()
        log_activity(db, "order", "Order %s placed for %s (%d x %s, %s)" % (orderno, c_name, qty, product["p_name"], _rs(product["sprice"] * qty - discount)))
        log_stock(db, p_id, product["p_name"], -qty, "Order %s" % orderno)
        db.commit()
        flash("Order %s placed. Total %s." % (orderno, _rs(product["sprice"] * qty - discount)))
        return redirect(url_for("orders"))
    rows = db.execute("SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC").fetchall()
    products = db.execute("SELECT p_id, p_name, qty FROM products ORDER BY p_name").fetchall()
    body_rows = ""
    for r in rows:
        detail = _esc(json.dumps({
            "title": "%s — %s" % (r["orderno"], r["c_name"]),
            "rows": [
                ["Customer", r["c_name"]],
                ["Product", r["p_name"]],
                ["Quantity", str(r["qty"])],
                ["Unit price", _rs(r["price"])],
                ["Discount", _rs(r["discount"] or 0)],
                ["Total", _rs(r["price"] * r["qty"] - (r["discount"] or 0))],
                ["Ordered", _fmt_date(r["order_date"])],
                ["Delivery due", _fmt_date(r["delivery_date"])],
                ["Status", r["status"]],
            ],
            "links": [["/invoice/%s" % r["orderno"], "View Invoice"], ["/deliveries", "Track Delivery"]],
        }))
        body_rows += (
            "<tr data-detail='%s'><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d</td>"
            "<td class='num'>%s</td><td class='num'>%s</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td><a class='btn btn-small btn-ghost' href='/invoice/%s'>Invoice</a></td></tr>"
            % (
                detail,
                _esc(r["orderno"]),
                _esc(r["c_name"]),
                _esc(r["p_name"]),
                _rs(r["price"]),
                r["qty"],
                _rs(r["discount"] or 0),
                _rs(r["price"] * r["qty"] - (r["discount"] or 0)),
                _fmt_date(r["order_date"]),
                _fmt_date(r["delivery_date"]),
                _status_badge(r["status"]),
                _esc(r["orderno"]),
            )
        )
    prod_opts = "".join(
        '<option value="%s">%s (stock %d)</option>' % (_esc(p["p_id"]), _esc(p["p_name"]), p["qty"])
        for p in products
    )
    body = """
<h2>Customer Orders</h2>
<p class="hint">Sales orders — placing one reduces stock automatically and creates a delivery. Click a row for details.</p>
<div class="panel"><h3>New Customer Order</h3>
  <form method="post" action="/orders"><div class="form-grid">
    <div class="field"><label>Customer Name</label><input name="c_name" placeholder="e.g. Rahul Verma" required></div>
    <div class="field"><label>Address</label><input name="address" placeholder="e.g. Aliganj, Lucknow"></div>
    <div class="field"><label>Phone</label><input name="phone_no" placeholder="98765 43210"></div>
    <div class="field"><label>Product</label><select name="p_id">%s</select></div>
    <div class="field"><label>Quantity</label><input name="qty" type="number" min="1" value="1"></div>
    <div class="field"><label>Discount (&#8377;)</label><input name="discount" type="number" step="0.01" min="0" value="0"></div>
  </div><button type="submit">Place Order</button></form>
</div>
<div class="panel"><div class="toolbar" style="justify-content:space-between">
  <h3 style="margin:0">Order List</h3>
  <span><a class="btn btn-small btn-ghost" href="/orders/export.csv">Export as CSV</a>
  <a class="btn btn-small" href="/products">+ New Product</a></span>
</div><table><tr><th>Order</th><th>Customer</th><th>Product</th><th>Price</th><th class='num'>Qty</th><th class='num'>Discount</th><th class='num'>Total</th><th>Ordered</th><th>Delivery</th><th>Status</th><th></th></tr>%s</table></div>
""" % (prod_opts, body_rows if body_rows else "<tr><td colspan='11' class='muted'>No orders yet.</td></tr>")
    return page("Customer Orders", body, active="orders")


# ---------------------------------------------------------------------------
# Routes - Supplier Orders (tbl_sorder)
# ---------------------------------------------------------------------------
@app.route("/supplier-orders")
@login_required
def supplier_orders():
    db = get_db()
    rows = db.execute("SELECT * FROM supplier_orders ORDER BY odate DESC, o_no DESC").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td>%s</td></tr>"
        % (
            _esc(r["o_no"]),
            _esc(r["s_name"]),
            _esc(r["p_name"]),
            r["qty"],
            _fmt_date(r["odate"]),
            _fmt_date(r["ddate"]),
            _status_badge(r["status"]),
            ("<form method='post' action='/supplier-orders/receive/%s' style='display:inline'>"
             "<button type='submit' class='btn-small'>Mark Received</button></form>" % _esc(r["o_no"]))
            if r["status"] == "Pending"
            else "<span class='muted'>—</span>",
        )
        for r in rows
    )
    body = """
<h2>Supplier Order</h2>
<p class="hint">Orders placed with suppliers to restock. Marking one Received adds the quantity to stock.</p>
<div class="panel"><table><tr><th>Order</th><th>Supplier</th><th>Product</th><th>Qty</th><th>Ordered</th><th>Delivery</th><th>Status</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='8' class='muted'>No supplier orders yet.</td></tr>")
    return page("Supplier Orders", body, active="supplier_orders")


@app.route("/supplier-orders/receive/<o_no>", methods=["POST"])
@login_required
def receive_supplier_order(o_no):
    db = get_db()
    row = db.execute("SELECT * FROM supplier_orders WHERE o_no=?", (o_no,)).fetchone()
    if row is None:
        flash("Supplier order not found.", "error")
    elif row["status"] != "Pending":
        flash("Order %s is already %s." % (o_no, row["status"]), "error")
    else:
        db.execute(
            "UPDATE products SET qty = qty + ? WHERE p_name=?", (row["qty"], row["p_name"])
        )
        db.execute(
            "UPDATE supplier_orders SET status='Received', ddate=? WHERE o_no=?",
            (_today(), o_no),
        )
        db.commit()
        log_activity(db, "receive", "Supplier order %s received — %d x %s added to stock" % (o_no, row["qty"], row["p_name"]))
        prod = db.execute("SELECT p_id FROM products WHERE p_name=?", (row["p_name"],)).fetchone()
        if prod:
            log_stock(db, prod["p_id"], row["p_name"], row["qty"], "Received %s" % o_no)
        db.commit()
        flash("Order %s received — %d x %s added to stock." % (o_no, row["qty"], row["p_name"]))
    return redirect(url_for("supplier_orders"))


# ---------------------------------------------------------------------------
# Routes - Purchase (adds stock + a supplier order)
# ---------------------------------------------------------------------------
@app.route("/purchase", methods=["GET", "POST"])
@login_required
def purchase():
    db = get_db()
    if request.method == "POST":
        p_id = request.form.get("p_id", "").strip()
        s_name = request.form.get("s_name", "").strip()
        try:
            qty = int(request.form.get("qty", "0"))
        except ValueError:
            flash("Quantity must be a whole number.", "error")
            return redirect(url_for("purchase"))
        if qty <= 0:
            flash("Enter a valid quantity.", "error")
            return redirect(url_for("purchase"))
        product = db.execute("SELECT * FROM products WHERE p_id=?", (p_id,)).fetchone()
        if product is None:
            flash("Choose a valid product.", "error")
            return redirect(url_for("purchase"))
        supplier = db.execute("SELECT * FROM suppliers WHERE s_name=?", (s_name,)).fetchone()
        if supplier is None:
            flash("Choose a valid supplier.", "error")
            return redirect(url_for("purchase"))
        db.execute("UPDATE products SET qty = qty + ? WHERE p_id=?", (qty, p_id))
        db.execute(
            "INSERT INTO purchases (p_name, s_name, qty, purchase_date) VALUES (?,?,?,?)",
            (product["p_name"], s_name, qty, _today()),
        )
        db.execute(
            "INSERT INTO supplier_orders (o_no, s_name, p_name, qty, odate, ddate, status) VALUES (?,?,?,?,?,?,?)",
            (_next_id(db, "supplier_orders", "o_no", "PO-", 3), s_name, product["p_name"], qty, _today(), _today(), "Received"),
        )
        db.commit()
        log_activity(db, "purchase", "Purchased %d x %s from %s" % (qty, product["p_name"], s_name))
        log_stock(db, p_id, product["p_name"], qty, "Purchase from %s" % s_name)
        db.commit()
        flash("%d x %s purchased from %s. New stock: %d." % (qty, product["p_name"], s_name, product["qty"] + qty))
        return redirect(url_for("purchase"))
    history = db.execute("SELECT * FROM purchases ORDER BY id DESC").fetchall()
    products = db.execute("SELECT p_id, p_name, qty FROM products ORDER BY p_name").fetchall()
    suppliers = db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()
    hist_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>"
        % (_esc(r["p_name"]), _esc(r["s_name"]), r["qty"], _fmt_date(r["purchase_date"]))
        for r in history
    )
    body = """
<h2>Purchase</h2>
<p class="hint">Record a purchase — stock increases and a supplier order is added.</p>
<div class="panel"><form method="post" action="/purchase"><div class="form-grid">
  <div class="field"><label>Product</label><select name="p_id">%s</select></div>
  <div class="field"><label>Supplier</label><select name="s_name">%s</select></div>
  <div class="field"><label>Quantity</label><input name="qty" type="number" min="1" value="10"></div>
</div><button type="submit">Record Purchase</button></form></div>
<div class="panel"><h3>Purchase History</h3><table><tr><th>Product</th><th>Supplier</th><th>Qty</th><th>Date</th></tr>%s</table></div>
""" % (
        "".join('<option value="%s">%s (stock %d)</option>' % (_esc(p["p_id"]), _esc(p["p_name"]), p["qty"]) for p in products),
        _options(suppliers, "s_name", "s_name"),
        hist_rows if hist_rows else "<tr><td colspan='4' class='muted'>No purchases yet.</td></tr>",
    )
    return page("Purchase", body, active="purchase")


# ---------------------------------------------------------------------------
# Routes - Delivery Details
# ---------------------------------------------------------------------------
@app.route("/deliveries", methods=["GET", "POST"])
@login_required
def deliveries():
    db = get_db()
    if request.method == "POST":
        did = request.form.get("id", "").strip()
        status = request.form.get("status", "").strip()
        partner = request.form.get("partner", "").strip() or None
        eta = request.form.get("eta", "").strip() or None
        if status not in ("Packed", "Out for delivery", "Delivered"):
            flash("Invalid status.", "error")
            return redirect(url_for("deliveries"))
        db.execute(
            "UPDATE deliveries SET status=?, partner=?, eta=? WHERE id=?",
            (status, partner, eta, did),
        )
        if status == "Delivered":
            db.execute(
                "UPDATE customer_orders SET status='Delivered' WHERE orderno="
                "(SELECT orderno FROM deliveries WHERE id=?)",
                (did,),
            )
        db.commit()
        log_activity(db, "delivery", "Delivery %s updated to %s%s" % (did, status, (" (partner %s)" % partner) if partner else ""))
        db.commit()
        flash("Delivery %s updated to %s." % (did, status))
        return redirect(url_for("deliveries"))
    rows = db.execute("SELECT * FROM deliveries ORDER BY delivery_date DESC, id DESC").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/deliveries' style='display:inline'>"
        "<input type='hidden' name='id' value='%s'>"
        "<select name='status'>%s</select> "
        "<input name='partner' placeholder='Partner' value='%s' style='width:130px'> "
        "<input name='eta' type='date' value='%s' style='width:140px'> "
        "<button type='submit' class='btn-small'>Update</button></form> "
        "<a class='btn btn-small btn-ghost' href='/delivery/%s/receipt'>Receipt</a></td></tr>"
        % (
            _esc(r["id"]),
            _esc(r["orderno"] or "-"),
            _esc(r["c_name"]),
            _esc(r["address"] or "-"),
            _fmt_date(r["delivery_date"]),
            _status_badge(r["status"]),
            _esc(r["partner"] or "-"),
            _fmt_date(r["eta"]) if r["eta"] else "-",
            _esc(r["id"]),
            "".join(
                '<option value="%s"%s>%s</option>' % (s, " selected" if s == r["status"] else "", s)
                for s in ("Packed", "Out for delivery", "Delivered")
            ),
            _esc(r["partner"] or ""),
            _esc(r["eta"] or ""),
            _esc(r["id"]),
        )
        for r in rows
    )
    body = """
<h2>Delivery Details</h2>
<p class="hint">Deliveries against customer orders. Marking one Delivered also marks its order Delivered. Partner and expected date are stored per delivery; the receipt prints the status timeline.</p>
<div class="panel"><table><tr><th>Delivery</th><th>Order</th><th>Customer</th><th>Address</th><th>Date</th><th>Status</th><th>Partner</th><th>ETA</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='9' class='muted'>No deliveries yet.</td></tr>")
    return page("Deliveries", body, active="deliveries")


# ---------------------------------------------------------------------------
# Routes - Search (products, customer orders, suppliers)
# ---------------------------------------------------------------------------
@app.route("/search")
@login_required
def search():
    q = request.args.get("q", "").strip()
    body = """
<h2>Search</h2>
<p class="hint">Search products, orders, suppliers and employees together.</p>
<div class="panel">
  <form method="get" action="/search"><div class="toolbar">
    <input name="q" placeholder="Type to search..." style="flex:1" value="%s">
    <button type="submit" class="btn-small">Search</button>
  </div></form>
""" % _esc(q)
    if q:
        db = get_db()
        like = "%" + q + "%"
        p_hits = db.execute(
            "SELECT p_id, p_name, cat_name, sprice, qty FROM products"
            " WHERE p_name LIKE ? OR p_id LIKE ? OR cat_name LIKE ? ORDER BY p_id",
            (like, like, like),
        ).fetchall()
        o_hits = db.execute(
            "SELECT orderno, c_name, p_name, price, qty, status FROM customer_orders"
            " WHERE c_name LIKE ? OR orderno LIKE ? OR p_name LIKE ? ORDER BY orderno DESC",
            (like, like, like),
        ).fetchall()
        s_hits = db.execute(
            "SELECT s_name, s_pno, s_add FROM suppliers WHERE s_name LIKE ? OR s_add LIKE ? ORDER BY s_name",
            (like, like),
        ).fetchall()
        e_hits = db.execute(
            "SELECT empid, ename, eadd, pno FROM employees WHERE ename LIKE ? OR empid LIKE ? ORDER BY empid",
            (like, like),
        ).fetchall()
        if not p_hits and not o_hits and not s_hits and not e_hits:
            body += '<p class="muted">Nothing found for "%s".</p>' % _esc(q)
        if p_hits:
            body += "<h3>Products (%d)</h3><table><tr><th>Code</th><th>Product</th><th>Category</th><th>Price</th><th>Stock</th></tr>" % len(p_hits)
            body += "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td></tr>"
                % (_esc(r["p_id"]), _esc(r["p_name"]), _esc(r["cat_name"] or "-"), _rs(r["sprice"]), r["qty"])
                for r in p_hits
            )
            body += "</table><br>"
        if o_hits:
            body += "<h3>Customer Orders (%d)</h3><table><tr><th>Order</th><th>Customer</th><th>Product</th><th>Total</th><th>Status</th></tr>" % len(o_hits)
            body += "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (_esc(r["orderno"]), _esc(r["c_name"]), _esc(r["p_name"]), _rs(r["price"] * r["qty"]), _status_badge(r["status"]))
                for r in o_hits
            )
            body += "</table><br>"
        if s_hits:
            body += "<h3>Suppliers (%d)</h3><table><tr><th>Supplier</th><th>Phone</th><th>City</th></tr>" % len(s_hits)
            body += "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (_esc(r["s_name"]), _esc(r["s_pno"] or "-"), _esc(r["s_add"] or "-"))
                for r in s_hits
            )
            body += "</table><br>"
        if e_hits:
            body += "<h3>Employees (%d)</h3><table><tr><th>ID</th><th>Name</th><th>Address</th><th>Phone</th></tr>" % len(e_hits)
            body += "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (_esc(r["empid"]), _esc(r["ename"]), _esc(r["eadd"] or "-"), _esc(r["pno"] or "-"))
                for r in e_hits
            )
            body += "</table>"
    else:
        body += '<p class="muted">Type something to search the inventory.</p>'
    body += "</div>"
    return page("Search", body, active="search")


# ---------------------------------------------------------------------------
# Enterprise routes - Invoices (GST billing)
# ---------------------------------------------------------------------------
def _invoice_data(db, orderno):
    order = db.execute("SELECT * FROM customer_orders WHERE orderno=?", (orderno,)).fetchone()
    if order is None:
        return None
    math = _invoice_math(order["price"], order["qty"], order["discount"] or 0)
    return {"order": order, "math": math, "inv_no": _invoice_no(orderno, order["order_date"])}


def _invoice_html(data):
    o = data["order"]
    m = data["math"]
    wa_text = urllib.parse.quote(
        "Invoice %s | %s | %s x %d = %s (incl. GST). Thank you for shopping with us!"
        % (data["inv_no"], o["c_name"], o["p_name"], o["qty"], _rs(m["total"]))
    )
    tpl = """
<div class="panel">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">
    <div><h2 style="margin:0">Tax Invoice</h2><p class="muted">__INV_NO__ &middot; __DATE__</p></div>
    <div style="text-align:right"><b>Sales &amp; Inventory</b><br><span class="muted">Demo Shop, Lucknow, Uttar Pradesh<br>GSTIN: &mdash; (demo — no real GSTIN)</span></div>
  </div>
  <hr style="border:none;border-top:1px solid var(--line);margin:16px 0">
  <dl class="kv">
    <dt>Bill To</dt><dd>__C_NAME__<br><span class="muted">__ADDRESS__ &middot; __PHONE__</span></dd>
    <dt>Order</dt><dd>__ORDERNO__ &middot; ordered __ORDER_DATE__ &middot; delivery __DELIVERY_DATE__ &middot; __STATUS__</dd>
  </dl>
  <table style="margin-top:16px"><tr><th>Item</th><th class='num'>Unit Price</th><th class='num'>Qty</th><th class='num'>Amount</th></tr>
  <tr><td>__P_NAME__</td><td class='num'>__PRICE__</td><td class='num'>__QTY__</td><td class='num'>__SUBTOTAL__</td></tr></table>
  <dl class="kv" style="margin-top:16px">
    <dt>Subtotal</dt><dd>__SUBTOTAL__</dd>
    <dt>Discount</dt><dd>&minus; __DISCOUNT__</dd>
    <dt>Taxable value</dt><dd>__TAXABLE__</dd>
    <dt>CGST @ 9%</dt><dd>__CGST__</dd>
    <dt>SGST @ 9%</dt><dd>__SGST__</dd>
    <dt><b>Total (incl. GST)</b></dt><dd><b>__TOTAL__</b></dd>
  </dl>
  <p class="muted">GST 18% (CGST 9% + SGST 9%, intra-state). Prices are exclusive of GST. This is a demo invoice generated from the shop's own order data.</p>
  <div class="toolbar no-print">
    <button type="button" onclick="window.print()">Print Invoice</button>
    <a class="btn" href="/invoice/__ORDERNO__/pdf">Download PDF</a>
    <a class="btn btn-ghost" href="https://wa.me/?text=__WA__" target="_blank" rel="noopener">Share on WhatsApp</a>
    <a class="btn btn-ghost" href="/invoices">All Invoices</a>
  </div>
</div>
"""
    return (tpl.replace("__INV_NO__", _esc(data["inv_no"]))
            .replace("__DATE__", _fmt_date(o["order_date"]))
            .replace("__C_NAME__", _esc(o["c_name"]))
            .replace("__ADDRESS__", _esc(o["address"] or "-"))
            .replace("__PHONE__", _esc(o["phone_no"] or "-"))
            .replace("__ORDERNO__", _esc(o["orderno"]))
            .replace("__ORDER_DATE__", _fmt_date(o["order_date"]))
            .replace("__DELIVERY_DATE__", _fmt_date(o["delivery_date"]))
            .replace("__STATUS__", _esc(o["status"]))
            .replace("__P_NAME__", _esc(o["p_name"]))
            .replace("__PRICE__", _rs(o["price"]))
            .replace("__QTY__", str(o["qty"]))
            .replace("__SUBTOTAL__", _rs(m["subtotal"]))
            .replace("__DISCOUNT__", _rs(m["discount"]))
            .replace("__TAXABLE__", _rs(m["taxable"]))
            .replace("__CGST__", _rs(m["cgst"]))
            .replace("__SGST__", _rs(m["sgst"]))
            .replace("__TOTAL__", _rs(m["total"]))
            .replace("__WA__", wa_text))


@app.route("/invoices")
@login_required
def invoices():
    db = get_db()
    rows = db.execute("SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td><td>%s</td>"
        "<td><a class='btn btn-small' href='/invoice/%s'>View</a> "
        "<a class='btn btn-small btn-ghost' href='/invoice/%s/pdf'>PDF</a></td></tr>"
        % (
            _esc(_invoice_no(r["orderno"], r["order_date"])),
            _esc(r["orderno"]), _esc(r["c_name"]), _esc(r["p_name"]),
            _rs(_invoice_math(r["price"], r["qty"], r["discount"] or 0)["total"]),
            _status_badge(r["status"]),
            _esc(r["orderno"]), _esc(r["orderno"]),
        )
        for r in rows
    )
    body = """
<h2>Invoices</h2>
<p class="hint">GST invoices (CGST 9%% + SGST 9%%) for every customer order. Bill numbers are automatic: INV-YYYY-####.</p>
<div class="panel"><table><tr><th>Invoice</th><th>Order</th><th>Customer</th><th>Product</th><th class='num'>Total (incl. GST)</th><th>Status</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='7' class='muted'>No orders yet.</td></tr>")
    return page("Invoices", body, active="invoices")


@app.route("/invoice/<orderno>")
@login_required
def invoice_view(orderno):
    data = _invoice_data(get_db(), orderno)
    if data is None:
        flash("Order not found.", "error")
        return redirect(url_for("invoices"))
    return page("Invoice " + data["inv_no"], _invoice_html(data), active="invoices")


@app.route("/invoice/<orderno>/pdf")
@login_required
def invoice_pdf(orderno):
    data = _invoice_data(get_db(), orderno)
    if data is None:
        flash("Order not found.", "error")
        return redirect(url_for("invoices"))
    try:
        from weasyprint import HTML
    except Exception:
        flash("PDF engine (WeasyPrint) is not installed on this server — use Print, then Save as PDF.", "error")
        return redirect(url_for("invoice_view", orderno=orderno))
    pdf = HTML(string=_invoice_html(data)).write_pdf()
    return app.response_class(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="%s.pdf"' % data["inv_no"]},
    )


# ---------------------------------------------------------------------------
# Enterprise routes - Reports & Analytics
# ---------------------------------------------------------------------------
def _monthly_pnl(db):
    """Last 6 months: revenue (delivered), cost, profit, purchase expenses, orders."""
    today = date.today()
    months = []
    for i in range(5, -1, -1):
        y, m = today.year, today.month - i
        while m <= 0:
            m += 12
            y -= 1
        lo = date(y, m, 1)
        hi = date(y + 1, 1, 1) if m == 12 else date(y, m + 1, 1)
        rev = db.execute(
            "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders"
            " WHERE status='Delivered' AND order_date >= ? AND order_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        cost = db.execute(
            "SELECT COALESCE(SUM(o.qty * p.price),0) FROM customer_orders o"
            " JOIN products p ON p.p_name = o.p_name"
            " WHERE o.status='Delivered' AND o.order_date >= ? AND o.order_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        exp = db.execute(
            "SELECT COALESCE(SUM(pu.qty * pr.price),0) FROM purchases pu"
            " JOIN products pr ON pr.p_name = pu.p_name"
            " WHERE pu.purchase_date >= ? AND pu.purchase_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        n = db.execute(
            "SELECT COUNT(*) FROM customer_orders WHERE order_date >= ? AND order_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        months.append({"label": lo.strftime("%b %Y"), "revenue": rev, "cost": cost,
                       "profit": rev - cost, "expenses": exp, "orders": n})
    return months


@app.route("/reports")
@login_required
def reports():
    db = get_db()
    months = _monthly_pnl(db)
    revenue = sum(m["revenue"] for m in months)
    cost = sum(m["cost"] for m in months)
    profit = revenue - cost
    expenses = sum(m["expenses"] for m in months)
    best = db.execute(
        "SELECT p_name, SUM(qty) AS units, SUM(price*qty - COALESCE(discount,0)) AS rev"
        " FROM customer_orders GROUP BY p_name ORDER BY units DESC, rev DESC LIMIT 5"
    ).fetchall()
    pnl_rows = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%d</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["cost"]), _rs(m["profit"]), _rs(m["expenses"]), m["orders"])
        for m in months
    )
    best_rows = "".join(
        "<tr><td>%s</td><td class='num'>%d</td><td class='num'>%s</td></tr>"
        % (_esc(r["p_name"]), r["units"], _rs(r["rev"]))
        for r in best
    )
    body = """
<h2>Reports &amp; Analytics</h2>
<p class="hint">Profit &amp; loss, best sellers, monthly sales and purchase-vs-sales — all from live shop data.</p>
<div class="cards">
  <div class="card c1"><div class="num">__REVENUE__</div><div class="lbl">Revenue (Delivered)</div><div class="cap">Last 6 months</div></div>
  <div class="card c2"><div class="num">__PROFIT__</div><div class="lbl">Gross Profit</div><div class="cap">Revenue minus cost price</div></div>
  <div class="card c3"><div class="num">__EXPENSES__</div><div class="lbl">Purchase Expenses</div><div class="cap">Stock bought, last 6 months</div></div>
  <div class="card c4"><div class="num">__CASH__</div><div class="lbl">Cash Position</div><div class="cap">Revenue minus purchases</div></div>
</div>
<div class="panel"><h3>Profit &amp; Loss — Monthly</h3>
<table><tr><th>Month</th><th class='num'>Revenue</th><th class='num'>Cost</th><th class='num'>Profit</th><th class='num'>Purchases</th><th class='num'>Orders</th></tr>__PNL__</table></div>
<div class="charts">
  <div class="panel chart-panel"><h3>Monthly Sales Comparison</h3><div class="chart-wrap"><canvas id="chartMonthly" width="520" height="250">__MONTHLY_FB__</canvas></div></div>
  <div class="panel chart-panel"><h3>Purchase vs Sales</h3><div class="chart-wrap"><canvas id="chartPvS" width="520" height="250">__PVS_FB__</canvas></div></div>
</div>
<div class="panel"><h3>Best-Selling Products</h3><table><tr><th>Product</th><th class='num'>Units Sold</th><th class='num'>Revenue</th></tr>__BEST__</table></div>
<div class="panel"><h3>Cash Book</h3><p class="hint">Cash in from delivered orders and recorded payments; cash out from purchases. Net is revenue minus purchases for the period.</p>
<table><tr><th>Month</th><th class='num'>Cash In (Revenue)</th><th class='num'>Cash Out (Purchases)</th><th class='num'>Net</th></tr>__CASHROWS__</table></div>
<div class="toolbar no-print">
  <a class="btn" href="/reports/export/csv">Export P&amp;L as CSV (Excel)</a>
  <a class="btn btn-ghost" href="/reports/export/pdf">Export Report as PDF</a>
  <button type="button" class="btn btn-ghost" onclick="window.print()">Print</button>
</div>
<script>
document.addEventListener('DOMContentLoaded', function () {
  if (!window.Chart) return;
  var m = __MONTHS_JSON__;
  var mEl = document.getElementById('chartMonthly');
  if (mEl) {
    new Chart(mEl, { type: 'bar', data: { labels: m.labels, datasets: [{ label: 'Revenue', data: m.revenue, backgroundColor: '#1d4ed8', borderRadius: 6, maxBarThickness: 40 }] }, options: { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return ' \u20b9' + c.parsed.y.toLocaleString('en-IN'); } } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, x: { grid: { display: false } } } } });
  }
  var pEl = document.getElementById('chartPvS');
  if (pEl) {
    new Chart(pEl, { type: 'bar', data: { labels: m.labels, datasets: [
      { label: 'Sales', data: m.revenue, backgroundColor: '#16365c', borderRadius: 6, maxBarThickness: 36 },
      { label: 'Purchases', data: m.expenses, backgroundColor: '#94a3b8', borderRadius: 6, maxBarThickness: 36 }
    ] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14 } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, x: { grid: { display: false } } } } });
  }
});
</script>
"""
    months_json = json.dumps({
        "labels": [m["label"] for m in months],
        "revenue": [int(m["revenue"]) for m in months],
        "expenses": [int(m["expenses"]) for m in months],
    })
    monthly_fb = " · ".join("%s: %s" % (m["label"], _rs(m["revenue"])) for m in months)
    pvs_fb = " · ".join("%s: sales %s, purchases %s" % (m["label"], _rs(m["revenue"]), _rs(m["expenses"])) for m in months)
    cash_rows = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["expenses"]), _rs(m["revenue"] - m["expenses"]))
        for m in months
    )
    body = (body.replace("__REVENUE__", _rs(revenue)).replace("__PROFIT__", _rs(profit))
            .replace("__EXPENSES__", _rs(expenses)).replace("__CASH__", _rs(revenue - expenses))
            .replace("__PNL__", pnl_rows).replace("__BEST__", best_rows)
            .replace("__MONTHLY_FB__", _esc(monthly_fb)).replace("__PVS_FB__", _esc(pvs_fb))
            .replace("__CASHROWS__", cash_rows).replace("__MONTHS_JSON__", months_json))
    return page("Reports & Analytics", body, active="reports")


@app.route("/reports/export/csv")
@login_required
def reports_csv():
    months = _monthly_pnl(get_db())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Revenue", "Cost", "Profit", "Purchase Expenses", "Orders"])
    for m in months:
        w.writerow([m["label"], m["revenue"], m["cost"], m["profit"], m["expenses"], m["orders"]])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="profit-loss-report.csv"'},
    )


@app.route("/reports/export/pdf")
@login_required
def reports_pdf():
    try:
        from weasyprint import HTML
    except Exception:
        flash("PDF engine (WeasyPrint) is not installed on this server — use Print, then Save as PDF.", "error")
        return redirect(url_for("reports"))
    months = _monthly_pnl(get_db())
    rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["cost"]), _rs(m["profit"]), _rs(m["expenses"]), m["orders"])
        for m in months
    )
    html_doc = (
        "<html><head><meta charset='utf-8'><style>"
        "body{font-family:Inter,Arial,sans-serif;font-size:13px;color:#0f172a}"
        "h1{font-size:20px}table{width:100%%;border-collapse:collapse}"
        "th,td{border-bottom:1px solid #ddd;padding:7px 8px;text-align:left}"
        "th{font-size:11px;text-transform:uppercase;color:#64748b}"
        "td.num,th.num{text-align:right}</style></head><body>"
        "<h1>Profit &amp; Loss Report</h1><p>Sales &amp; Inventory — generated %s</p>"
        "<table><tr><th>Month</th><th class='num'>Revenue</th><th class='num'>Cost</th>"
        "<th class='num'>Profit</th><th class='num'>Purchases</th><th class='num'>Orders</th></tr>%s</table>"
        "</body></html>"
        % (_fmt_date(_today()), rows)
    )
    pdf = HTML(string=html_doc).write_pdf()
    return app.response_class(
        pdf, mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="profit-loss-report.pdf"'},
    )


@app.route("/orders/export.csv")
@login_required
def orders_csv():
    rows = get_db().execute("SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Order", "Customer", "Product", "Unit Price", "Qty", "Discount", "Total", "Ordered", "Delivery", "Status"])
    for r in rows:
        w.writerow([r["orderno"], r["c_name"], r["p_name"], r["price"], r["qty"],
                    r["discount"] or 0, r["price"] * r["qty"] - (r["discount"] or 0),
                    r["order_date"], r["delivery_date"], r["status"]])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="orders.csv"'},
    )


# ---------------------------------------------------------------------------
# Enterprise routes - Customers (ledger + payments)
# ---------------------------------------------------------------------------
@app.route("/customers", methods=["GET", "POST"])
@login_required
def customers():
    db = get_db()
    if request.method == "POST":
        c_name = request.form.get("c_name", "").strip()
        try:
            amount = float(request.form.get("amount", "0"))
        except ValueError:
            amount = 0
        method = request.form.get("method", "Cash").strip() or "Cash"
        pay_date = request.form.get("pay_date", "").strip() or _today()
        note = request.form.get("note", "").strip() or None
        orderno = request.form.get("orderno", "").strip() or None
        if not c_name or amount <= 0:
            flash("Enter a customer and an amount above zero.", "error")
            return redirect(url_for("customers"))
        db.execute(
            "INSERT INTO payments (c_name, orderno, amount, method, pay_date, note) VALUES (?,?,?,?,?,?)",
            (c_name, orderno, amount, method, pay_date, note),
        )
        db.commit()
        log_activity(db, "payment", "Recorded %s payment of %s from %s" % (method, _rs(amount), c_name))
        db.commit()
        flash("Payment of %s recorded for %s." % (_rs(amount), c_name))
        return redirect(url_for("customers"))
    names = db.execute("SELECT DISTINCT c_name FROM customer_orders ORDER BY c_name").fetchall()
    ledger = []
    for (c_name,) in names:
        orders = db.execute(
            "SELECT * FROM customer_orders WHERE c_name=? ORDER BY order_date DESC, orderno DESC",
            (c_name,),
        ).fetchall()
        total = sum(r["price"] * r["qty"] - (r["discount"] or 0) for r in orders)
        paid = db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM payments WHERE c_name=?", (c_name,)
        ).fetchone()[0]
        pays = db.execute(
            "SELECT * FROM payments WHERE c_name=? ORDER BY pay_date DESC, id DESC", (c_name,)
        ).fetchall()
        ledger.append({"name": c_name, "orders": orders, "total": total, "paid": paid, "pays": pays})
    sections = ""
    for led in ledger:
        o_rows = "".join(
            "<tr><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td>%s</td><td>%s</td></tr>"
            % (
                _esc(o["orderno"]), _esc(o["p_name"]), o["qty"],
                _rs(o["price"] * o["qty"] - (o["discount"] or 0)),
                _fmt_date(o["order_date"]), _status_badge(o["status"]),
            )
            for o in led["orders"]
        )
        p_rows = "".join(
            "<tr><td>%s</td><td>%s</td><td class='num'>%s</td><td>%s</td><td>%s</td></tr>"
            % (_fmt_date(p["pay_date"]), _esc(p["method"] or "-"), _rs(p["amount"]),
               _esc(p["orderno"] or "-"), _esc(p["note"] or "-"))
            for p in led["pays"]
        )
        sections += """
<div class="panel"><h3>__NAME__</h3>
<p class="hint">__N__ order(s) &middot; Total __TOTAL__ &middot; Paid __PAID__ &middot; Balance due __DUE__</p>
<table><tr><th>Order</th><th>Product</th><th class='num'>Qty</th><th class='num'>Total</th><th>Date</th><th>Status</th></tr>__ORDERS__</table>
<h3 style="margin-top:18px">Payment History</h3>
__PAYS__
</div>""".replace("__NAME__", _esc(led["name"])).replace("__N__", str(len(led["orders"]))) \
            .replace("__TOTAL__", _rs(led["total"])).replace("__PAID__", _rs(led["paid"])) \
            .replace("__DUE__", _rs(led["total"] - led["paid"])).replace("__ORDERS__", o_rows) \
            .replace("__PAYS__", ("<table><tr><th>Date</th><th>Method</th><th class='num'>Amount</th><th>Order</th><th>Note</th></tr>" + p_rows + "</table>") if p_rows else "<p class='muted'>No payments recorded yet.</p>")
    body = """
<h2>Customer Management</h2>
<p class="hint">Customer ledger — every customer's orders, totals, paid amount and balance due, plus payment history.</p>
<div class="panel"><h3>Record a Payment</h3>
  <form method="post" action="/customers"><div class="form-grid">
    <div class="field"><label>Customer</label><select name="c_name">__OPTS__</select></div>
    <div class="field"><label>Amount (&#8377;)</label><input name="amount" type="number" step="0.01" min="0" required></div>
    <div class="field"><label>Method</label><select name="method"><option>Cash</option><option>UPI</option><option>Card</option><option>Bank Transfer</option></select></div>
    <div class="field"><label>Date</label><input name="pay_date" type="date" value="__TODAY__"></div>
    <div class="field"><label>Order (optional)</label><input name="orderno" placeholder="e.g. SO-101"></div>
    <div class="field"><label>Note</label><input name="note" placeholder="e.g. Partial payment"></div>
  </div><button type="submit">Record Payment</button></form>
</div>
__SECTIONS__
""" .replace("__OPTS__", "".join('<option>%s</option>' % _esc(n[0]) for n in names)) \
        .replace("__TODAY__", _today()).replace("__SECTIONS__", sections if sections else "<p class='muted'>No customers yet.</p>")
    return page("Customers", body, active="customers")


# ---------------------------------------------------------------------------
# Enterprise routes - Notifications center, Activity, Stock history
# ---------------------------------------------------------------------------
@app.route("/notifications")
@login_required
def notifications():
    db = get_db()
    today = date.today()
    exp_limit = (today + timedelta(days=30)).isoformat()
    low = db.execute("SELECT p_id, p_name, cat_name, qty, supplier FROM products WHERE qty < 10 ORDER BY qty").fetchall()
    expiring = db.execute(
        "SELECT p_id, p_name, qty, expiry_date FROM products WHERE expiry_date IS NOT NULL AND expiry_date <= ? ORDER BY expiry_date",
        (exp_limit,),
    ).fetchall()
    pending = db.execute(
        "SELECT id, orderno, c_name, delivery_date, status, partner, eta FROM deliveries WHERE status != 'Delivered' ORDER BY delivery_date"
    ).fetchall()
    low_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td class='low num'>%d</td><td>%s</td></tr>"
        % (_esc(r["p_name"]), _esc(r["cat_name"]), r["qty"], _esc(r["supplier"] or "-"))
        for r in low
    )
    exp_rows = "".join(
        "<tr><td>%s</td><td class='num'>%d</td><td>%s</td><td>%s</td></tr>"
        % (_esc(r["p_name"]), r["qty"], _fmt_date(r["expiry_date"]),
           '<span class="badge badge-red">Expired</span>' if r["expiry_date"] < today.isoformat() else '<span class="badge badge-amber">Expiring soon</span>')
        for r in expiring
    )
    pend_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (_esc(r["id"]), _esc(r["orderno"] or "-"), _esc(r["c_name"]),
           _fmt_date(r["delivery_date"]), _status_badge(r["status"]), _esc(r["partner"] or "-"))
        for r in pending
    )
    body = """
<h2>Notifications</h2>
<p class="hint">Everything that needs attention — low stock, expiring products and pending deliveries.</p>
<div class="panel"><h3>Low Stock (%d)</h3>%s</div>
<div class="panel"><h3>Expiring Soon (%d)</h3>%s</div>
<div class="panel"><h3>Pending Deliveries (%d)</h3>%s</div>
""" % (
        len(low),
        ("<table><tr><th>Product</th><th>Category</th><th class='num'>Stock</th><th>Supplier</th></tr>" + low_rows + "</table>") if low_rows else "<p class='muted'>No low-stock items.</p>",
        len(expiring),
        ("<table><tr><th>Product</th><th class='num'>Stock</th><th>Expiry</th><th>Status</th></tr>" + exp_rows + "</table>") if exp_rows else "<p class='muted'>Nothing expiring within 30 days.</p>",
        len(pending),
        ("<table><tr><th>Delivery</th><th>Order</th><th>Customer</th><th>Date</th><th>Status</th><th>Partner</th></tr>" + pend_rows + "</table>") if pend_rows else "<p class='muted'>No pending deliveries.</p>",
    )
    return page("Notifications", body, active="notifications")


@app.route("/activity")
@login_required
def activity():
    rows = get_db().execute(
        "SELECT user_name, user_email, action, detail, created_on FROM activity_logs ORDER BY id DESC LIMIT 200"
    ).fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (_fmt_date(r["created_on"]), _esc(r["user_name"] or "system"), _esc(r["user_email"] or "-"),
           _esc(r["action"]), _esc(r["detail"] or "-"))
        for r in rows
    )
    body = """
<h2>Activity Logs</h2>
<p class="hint">Who changed what, and when — creates, updates, deletes, orders, receives, purchases, payments and restores.</p>
<div class="panel"><table><tr><th>Date</th><th>User</th><th>Email</th><th>Action</th><th>Detail</th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='5' class='muted'>No activity logged yet.</td></tr>")
    return page("Activity Logs", body, active="activity")


@app.route("/stock-history")
@login_required
def stock_history():
    rows = get_db().execute(
        "SELECT p_id, p_name, change_qty, reason, user_name, created_on FROM stock_history ORDER BY id DESC LIMIT 200"
    ).fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td class='num'>%s%d</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (_esc(r["p_id"] or "-"), _esc(r["p_name"]), "+" if r["change_qty"] > 0 else "",
           r["change_qty"], _esc(r["reason"] or "-"), _esc(r["user_name"] or "system"), _fmt_date(r["created_on"]))
        for r in rows
    )
    body = """
<h2>Stock Adjustment History</h2>
<p class="hint">Every stock change — purchases, receives, orders and edits — with the reason and who did it.</p>
<div class="panel"><table><tr><th>Code</th><th>Product</th><th class='num'>Change</th><th>Reason</th><th>By</th><th>Date</th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='6' class='muted'>No stock changes logged yet.</td></tr>")
    return page("Stock History", body, active="activity")


# ---------------------------------------------------------------------------
# Enterprise routes - Users & roles, Profile
# ---------------------------------------------------------------------------
@app.route("/users")
@login_required
@admin_required
def users():
    rows = get_db().execute("SELECT id, name, email, role, created_on FROM users ORDER BY id").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/users/role/%d' style='display:inline'>"
        "<select name='role'>%s</select> <button type='submit' class='btn-small'>Set Role</button></form></td></tr>"
        % (
            _esc(r["name"]), _esc(r["email"]), _esc(r["role"]), _fmt_date(r["created_on"] or ""),
            r["id"],
            "".join('<option value="%s"%s>%s</option>' % (role, " selected" if role == r["role"] else "", role)
                    for role in ("admin", "staff", "customer")),
        )
        for r in rows
    )
    body = """
<h2>User Management</h2>
<p class="hint">Firebase accounts linked to this shop. Admin sees everything including cost prices and deletes; staff cannot delete and cannot see cost prices; customer is view-only for management actions. Roles are enforced on the server, not just by hiding buttons.</p>
<div class="panel"><table><tr><th>Name</th><th>Email</th><th>Role</th><th>Joined</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='5' class='muted'>No users yet.</td></tr>")
    return page("User Management", body, active="users")


@app.route("/users/role/<int:uid>", methods=["POST"])
@login_required
@admin_required
def set_user_role(uid):
    db = get_db()
    role = request.form.get("role", "").strip()
    if role not in ("admin", "staff", "customer"):
        flash("Invalid role.", "error")
        return redirect(url_for("users"))
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if target is None:
        flash("User not found.", "error")
        return redirect(url_for("users"))
    if target["role"] == "admin" and role != "admin":
        n_admin = db.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        if n_admin <= 1:
            flash("Cannot demote the only admin.", "error")
            return redirect(url_for("users"))
    db.execute("UPDATE users SET role=? WHERE id=?", (role, uid))
    db.commit()
    log_activity(db, "role", "Changed role of %s to %s" % (target["email"], role))
    db.commit()
    flash("Role of %s set to %s." % (target["email"], role))
    return redirect(url_for("users"))


@app.route("/profile")
@login_required
def profile():
    u = current_user()
    role_desc = {
        "admin": "Full access — cost prices, deletes, user management, backup and restore.",
        "staff": "Can add/edit and record sales — cannot delete records or see cost prices.",
        "customer": "Linked Firebase account — management actions are limited.",
    }.get(u["role"], "")
    body = """
<h2>Profile</h2>
<p class="hint">Your signed-in account.</p>
<div class="panel"><dl class="kv">
  <dt>Name</dt><dd>__NAME__</dd>
  <dt>Email</dt><dd>__EMAIL__</dd>
  <dt>Role</dt><dd>__ROLE__</dd>
  <dt>Access</dt><dd>__DESC__</dd>
  <dt>Theme</dt><dd>Use the sun/moon toggle in the topbar — saved on this device.</dd>
  <dt>Joined</dt><dd>__JOINED__</dd>
</dl></div>
""" .replace("__NAME__", _esc(u["name"])).replace("__EMAIL__", _esc(u["email"])) \
        .replace("__ROLE__", _esc(u["role"])).replace("__DESC__", role_desc) \
        .replace("__JOINED__", _fmt_date(u["created_on"] or ""))
    return page("Profile", body, active="profile")


# ---------------------------------------------------------------------------
# Enterprise routes - Backup & Restore
# ---------------------------------------------------------------------------
@app.route("/backup")
@login_required
@admin_required
def backup():
    size = os.path.getsize(DATABASE) if os.path.exists(DATABASE) else 0
    body = """
<h2>Database Backup</h2>
<p class="hint">Download a copy of the shop database (SQLite file, currently __SIZE__). Restoring replaces the live database — a safety copy of the current file is kept first.</p>
<div class="panel"><h3>Download Backup</h3>
<p><a class="btn" href="/backup/download">Download inventory.db</a></p></div>
<div class="panel"><h3>Restore from Backup</h3>
<form method="post" action="/backup/restore" enctype="multipart/form-data"><div class="toolbar">
<input type="file" name="dbfile" accept=".db,.sqlite,.sqlite3" required>
<button type="submit" onclick="return confirm('Restore will replace the live database. A safety copy is kept first. Continue?')">Restore Database</button>
</div></form></div>
""" .replace("__SIZE__", "%.1f KB" % (size / 1024.0))
    return page("Database Backup", body, active="backup")


@app.route("/backup/download")
@login_required
@admin_required
def backup_download():
    if not os.path.exists(DATABASE):
        flash("No database file yet.", "error")
        return redirect(url_for("backup"))
    return send_file(
        DATABASE, as_attachment=True,
        download_name="inventory-backup-%s.db" % _today(),
    )


@app.route("/backup/restore", methods=["POST"])
@login_required
@admin_required
def backup_restore():
    f = request.files.get("dbfile")
    if f is None or not f.filename:
        flash("Choose a database file to restore.", "error")
        return redirect(url_for("backup"))
    data = f.read()
    if not data.startswith(b"SQLite format 3\x00"):
        flash("That file is not a SQLite database.", "error")
        return redirect(url_for("backup"))
    tmp = DATABASE + ".restore-check"
    with open(tmp, "wb") as fh:
        fh.write(data)
    try:
        chk = sqlite3.connect(tmp)
        tables = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        chk.close()
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    if "products" not in tables or "customer_orders" not in tables:
        flash("That database does not look like a shop database (missing products/orders tables).", "error")
        return redirect(url_for("backup"))
    close_db()
    bak = DATABASE + ".bak-" + _today()
    if os.path.exists(DATABASE):
        shutil.copyfile(DATABASE, bak)
    with open(DATABASE, "wb") as fh:
        fh.write(data)
    init_db(seed=False)
    db = get_db()
    log_activity(db, "restore", "Database restored from uploaded backup; safety copy kept at %s" % os.path.basename(bak))
    db.commit()
    flash("Database restored. Safety copy kept as %s." % os.path.basename(bak))
    return redirect(url_for("backup"))


# ---------------------------------------------------------------------------
# Enterprise routes - Products CSV Import
# ---------------------------------------------------------------------------
@app.route("/products/import", methods=["GET", "POST"])
@login_required
def products_import():
    db = get_db()
    if request.method == "POST":
        f = request.files.get("csvfile")
        if f is None or not f.filename:
            flash("Choose a CSV file.", "error")
            return redirect(url_for("products_import"))
        try:
            text = f.read().decode("utf-8-sig")
        except Exception:
            flash("Could not read the file as UTF-8 CSV.", "error")
            return redirect(url_for("products_import"))
        reader = csv.DictReader(io.StringIO(text))
        inserted, skipped = 0, []
        for i, row in enumerate(reader, start=2):
            name = (row.get("p_name") or "").strip()
            try:
                sprice = float(row.get("sprice") or 0)
            except ValueError:
                sprice = -1
            try:
                qty = int(float(row.get("qty") or 0))
            except ValueError:
                qty = -1
            if not name:
                skipped.append("Row %d: missing product name" % i)
                continue
            if sprice < 0:
                skipped.append("Row %d (%s): invalid selling price" % (i, name))
                continue
            if qty < 0:
                skipped.append("Row %d (%s): invalid quantity" % (i, name))
                continue
            try:
                price = float(row.get("price") or (sprice * 0.8))
            except ValueError:
                price = round(sprice * 0.8, 2)
            if not can_see_cost():
                price = sprice
            cat_name = (row.get("cat_name") or "").strip() or "General"
            cat = db.execute("SELECT cat_id FROM categories WHERE cat_name=?", (cat_name,)).fetchone()
            if cat is None:
                cat_id = _next_id(db, "categories", "cat_id", "CT", 2)
                db.execute(
                    "INSERT INTO categories (cat_id, cat_name, mesure_name) VALUES (?,?,?)",
                    (cat_id, cat_name, (row.get("mesure") or "Piece").strip() or "Piece"),
                )
                cat_id = cat_id
            else:
                cat_id = cat["cat_id"]
            p_id = _next_id(db, "products", "p_id", "P", 3)
            db.execute(
                "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, p_desc, supplier, expiry_date)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    p_id, name, cat_id, cat_name, qty,
                    (row.get("mesure") or "Piece").strip() or "Piece",
                    price, sprice,
                    (row.get("p_desc") or "").strip() or None,
                    (row.get("supplier") or "").strip() or None,
                    (row.get("expiry_date") or "").strip() or None,
                ),
            )
            log_stock(db, p_id, name, qty, "CSV import")
            inserted += 1
        db.commit()
        log_activity(db, "import", "CSV import: %d products added, %d rows skipped" % (inserted, len(skipped)))
        db.commit()
        flash("Imported %d products. %d rows skipped." % (inserted, len(skipped)))
        if skipped:
            flash("Skipped: " + "; ".join(skipped[:10]), "error")
        return redirect(url_for("products"))
    body = """
<h2>Import Products (CSV)</h2>
<p class="hint">Bulk-add products from a CSV file. Columns: <b>p_name</b> and <b>sprice</b> are required; optional: cat_name, qty, mesure, price, supplier, expiry_date (YYYY-MM-DD), p_desc. Unknown categories are created automatically. Invalid rows are skipped and reported.</p>
<div class="panel"><form method="post" action="/products/import" enctype="multipart/form-data"><div class="toolbar">
<input type="file" name="csvfile" accept=".csv" required>
<button type="submit">Import CSV</button>
</div></form>
<p class="muted">Example header: p_name,cat_name,qty,mesure,price,sprice,supplier,expiry_date</p></div>
"""
    return page("Import Products", body, active="products")


# ---------------------------------------------------------------------------
# Enterprise routes - Delivery receipt (printable)
# ---------------------------------------------------------------------------
@app.route("/delivery/<did>/receipt")
@login_required
def delivery_receipt(did):
    db = get_db()
    d = db.execute("SELECT * FROM deliveries WHERE id=?", (did,)).fetchone()
    if d is None:
        flash("Delivery not found.", "error")
        return redirect(url_for("deliveries"))
    o = db.execute("SELECT * FROM customer_orders WHERE orderno=?", (d["orderno"],)).fetchone()
    odate = o["order_date"] if o else None
    st = d["status"]
    steps = [
        ("Order Confirmed", _fmt_date(odate) if odate else "-", "done"),
        ("In Sorting Centre", _fmt_date(odate) if odate else "-", "done" if st != "Packed" else "current"),
        ("In Transit", _fmt_date(d["delivery_date"]) if st in ("Out for delivery", "Delivered") else "Expected " + _fmt_date(d["eta"] or d["delivery_date"]), "done" if st == "Delivered" else ("current" if st == "Out for delivery" else "todo")),
        ("Delivered", _fmt_date(d["delivery_date"]) if st == "Delivered" else "Expected " + _fmt_date(d["eta"] or d["delivery_date"]), "done" if st == "Delivered" else "todo"),
    ]
    tl = "".join(
        '<li class="tl-step %s"><span class="tl-dot">%s</span><div class="tl-title">%s</div><div class="tl-date">%s</div></li>'
        % (cls, ("\u2713" if cls == "done" else ""), title, dtxt)
        for title, dtxt, cls in steps
    )
    total = _rs(o["price"] * o["qty"] - (o["discount"] or 0)) if o else "-"
    body = """
<h2>Delivery Receipt — __ID__</h2>
<p class="hint">Shipment __ID__ for order __ORDERNO__.</p>
<div class="panel">
  <dl class="kv">
    <dt>Delivery</dt><dd>__ID__</dd>
    <dt>Order</dt><dd>__ORDERNO__ &middot; __PRODUCT__ &middot; Qty __QTY__ &middot; Total __TOTAL__</dd>
    <dt>Customer</dt><dd>__C_NAME__<br><span class="muted">__ADDRESS__</span></dd>
    <dt>Delivery date</dt><dd>__DATE__</dd>
    <dt>Partner</dt><dd>__PARTNER__</dd>
    <dt>Expected</dt><dd>__ETA__</dd>
    <dt>Status</dt><dd>__STATUS__</dd>
  </dl>
  <h3 style="margin-top:18px">Status Timeline</h3>
  <ul class="timeline">__TL__</ul>
  <p class="muted">No live map — status is updated by the shop when the partner confirms each step.</p>
  <div class="toolbar no-print"><button type="button" onclick="window.print()">Print Receipt</button>
  <a class="btn btn-ghost" href="/deliveries">All Deliveries</a></div>
</div>
""" .replace("__ID__", _esc(d["id"])).replace("__ORDERNO__", _esc(d["orderno"] or "-")) \
        .replace("__PRODUCT__", _esc(o["p_name"]) if o else "-").replace("__QTY__", str(o["qty"]) if o else "-") \
        .replace("__TOTAL__", total).replace("__C_NAME__", _esc(d["c_name"])) \
        .replace("__ADDRESS__", _esc(d["address"] or "-")).replace("__DATE__", _fmt_date(d["delivery_date"])) \
        .replace("__PARTNER__", _esc(d["partner"] or "-")).replace("__ETA__", _fmt_date(d["eta"]) if d["eta"] else "-") \
        .replace("__STATUS__", _esc(st)).replace("__TL__", tl)
    return page("Delivery Receipt " + d["id"], body, active="deliveries")




if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
else:
    # Under gunicorn (Render) __name__ is "app", not "__main__" -- without
    # this the tables are never created and every DB route returns 500.
    init_db()
