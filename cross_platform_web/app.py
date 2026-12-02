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
                     replaces WinForms. There is NO login at all --
                     the app is open to anyone with the link (owner's
                     decision, 1 Dec 2026: the old login system was removed
                     and no password login replaces it). The original
                     tbl_login table is gone.

Tables kept from the original (same names/columns where they matter):
  tbl_category, tbl_product, tbl_supplier, tbl_employee,
  tbl_customerorder, tbl_sorder, tbl_mesure (+ deliveries, purchases,
  users -- the last holds the single local admin row the app runs as).

Run:
    Windows :  run_windows.bat        (or: py app.py)
    macOS   :  ./run_mac_linux.sh     (or: python3 app.py)
    Linux   :  ./run_mac_linux.sh     (or: python3 app.py)
Then open http://127.0.0.1:5000 in any browser.
"""

import base64
import csv
import html
import io
import json
import os
import re
import random
import shutil
import struct
import smtplib
import urllib.parse
import urllib.request
import urllib.error
import secrets
import sqlite3
import zlib
from datetime import date, timedelta
from email.headerregistry import Address
from email.message import EmailMessage
from functools import wraps

from flask import Flask, flash, g, has_request_context, jsonify, redirect, render_template_string, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "inventory.db")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "sales-inventory-dev-key-change-me")
# Login sessions last 12 hours (set permanent at sign-in). The session
# cookie is HttpOnly by Flask's default; the secret key signs it.
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)

# Free AI keys -- read ONLY from the environment, never from code, chat
# or memory. GEMINI_API_KEY: free key from Google AI Studio (no card);
# GROQ_API_KEY: free key from console.groq.com (no card). Either one
# enables the AI assistant + description writer; with neither set those
# features stay dormant and the app works exactly as before.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()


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
            supplier TEXT,
            image_url TEXT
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
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            empid TEXT NOT NULL,
            att_date TEXT NOT NULL,
            status TEXT NOT NULL,
            note TEXT,
            UNIQUE(empid, att_date)
        );
        CREATE TABLE IF NOT EXISTS customer_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orderno TEXT NOT NULL,
            c_name TEXT NOT NULL,
            address TEXT,
            phone_no TEXT,
            p_name TEXT NOT NULL,
            price REAL NOT NULL DEFAULT 0,
            qty INTEGER NOT NULL DEFAULT 1,
            order_date TEXT,
            delivery_date TEXT,
            status TEXT NOT NULL DEFAULT 'Packed',
            discount REAL NOT NULL DEFAULT 0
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
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS returns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            orderno TEXT NOT NULL,
            p_name TEXT NOT NULL,
            qty INTEGER NOT NULL,
            reason TEXT,
            refund REAL NOT NULL DEFAULT 0,
            return_date TEXT NOT NULL,
            by_name TEXT
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exp_date TEXT NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL DEFAULT 0,
            note TEXT,
            by_name TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            started_on TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'open',
            by_name TEXT,
            note TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_counts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            p_id TEXT NOT NULL,
            p_name TEXT NOT NULL,
            system_qty INTEGER NOT NULL DEFAULT 0,
            counted_qty INTEGER,
            counted_on TEXT
        );
        CREATE TABLE IF NOT EXISTS customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            phone TEXT,
            address TEXT,
            email TEXT,
            created_on TEXT
        );
        CREATE TABLE IF NOT EXISTS email_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            to_email TEXT NOT NULL,
            subject TEXT,
            orderno TEXT,
            sent_by TEXT,
            status TEXT NOT NULL DEFAULT 'sent',
            detail TEXT,
            created_on TEXT NOT NULL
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
        # barcode: the real-world EAN/GTIN printed on the product. The
        # scanner used to store a scanned barcode as p_id; a barcode
        # column lets an existing product (P001...) keep its code AND be
        # found by its real barcode -- no duplicate product needed.
        # Saving a barcode remembers the price + expiry with it, so the
        # next scan of the same barcode fills name + price + expiry.
        # image_url: an AI-generated (Pollinations) or pasted product
        # photo link, shown on the product row and the printable labels.
        "products": [("expiry_date", "TEXT"), ("barcode", "TEXT"), ("image_url", "TEXT")],
        "customer_orders": [("discount", "REAL NOT NULL DEFAULT 0")],
        "deliveries": [("partner", "TEXT"), ("eta", "TEXT")],
        # Login (Dec 2026): password_hash for every account; phone for
        # customer accounts (their login id + the key that links them to
        # their orders, matched on the last 10 digits).
        "users": [("password_hash", "TEXT"), ("phone", "TEXT")],
        # Email (Dec 2026): customers.email is where invoices and offer
        # mails go, looked up by the order's phone number.
        "customers": [("email", "TEXT")],
        # Employee fields (Dec 2026): email + shift timing + profile
        # photo (photo stores the /static/emp_photos/<empid>.<ext> URL)
        # + Aadhar card (aadhar stores the /static/emp_aadhar/<empid>.<ext>
        # URL). The Aadhar image is an ID document: it is NOT served from
        # the public static route -- see _require_login (which excludes
        # /static/emp_aadhar/) and the /employees/aadhar/<empid> route.
        "employees": [("email", "TEXT"), ("shift", "TEXT"), ("photo", "TEXT"), ("aadhar", "TEXT")],
    }
    for tbl, additions in wanted.items():
        have = cols.get(tbl, set())
        for col, ddl in additions:
            if col not in have:
                db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (tbl, col, ddl))
    # Attendance (Dec 2026): one row per employee per day. CREATE TABLE
    # IF NOT EXISTS is idempotent, so old databases gain the table here
    # (init_db's script above does the same for fresh ones).
    db.execute(
        "CREATE TABLE IF NOT EXISTS attendance ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, empid TEXT NOT NULL, "
        "att_date TEXT NOT NULL, status TEXT NOT NULL, note TEXT, "
        "UNIQUE(empid, att_date))"
    )
    # Billing (POS): one bill = one orderno shared by one row per product,
    # so orderno can no longer be the PRIMARY KEY. Old databases have
    # orderno TEXT PRIMARY KEY and no id column -- rebuild the table once
    # (SQLite cannot ALTER a PK): new table, copy every row, swap.
    # Idempotent: skipped once the id column exists.
    info = db.execute("PRAGMA table_info(customer_orders)").fetchall()
    names = [r[1] for r in info]
    pk = [r[1] for r in info if r[5]]
    if "id" not in names and pk == ["orderno"]:
        db.execute("DROP TABLE IF EXISTS customer_orders_new")
        db.execute(
            "CREATE TABLE customer_orders_new ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, orderno TEXT NOT NULL, "
            "c_name TEXT NOT NULL, address TEXT, phone_no TEXT, "
            "p_name TEXT NOT NULL, price REAL NOT NULL DEFAULT 0, "
            "qty INTEGER NOT NULL DEFAULT 1, order_date TEXT, "
            "delivery_date TEXT, status TEXT NOT NULL DEFAULT 'Packed', "
            "discount REAL NOT NULL DEFAULT 0)"
        )
        db.execute(
            "INSERT INTO customer_orders_new "
            "(orderno, c_name, address, phone_no, p_name, price, qty, "
            "order_date, delivery_date, status, discount) "
            "SELECT orderno, c_name, address, phone_no, p_name, price, qty, "
            "order_date, delivery_date, status, discount FROM customer_orders"
        )
        db.execute("DROP TABLE customer_orders")
        db.execute("ALTER TABLE customer_orders_new RENAME TO customer_orders")


def _invoice_no(orderno, order_date):
    """Automatic bill number: INV-YYYY-#### from the order number."""
    digits = "".join(ch for ch in (orderno or "") if ch.isdigit())
    year = (order_date or _today())[:4]
    return "INV-%s-%s" % (year, digits.zfill(4) if digits else "0000")


def _invoice_math_lines(lines):
    """GST invoice math over (price, qty, discount) lines. Prices are
    exclusive of GST; GST is 18%, split CGST 9% + SGST 9% (intra-state).
    A bill's discount lives on its first line, so summing the discounts
    gives the bill discount. Returns rounded rupees."""
    subtotal = round(sum(float(p) * int(q) for p, q, _d in lines), 2)
    try:
        discount = sum(float(d or 0) for _p, _q, d in lines)
    except (TypeError, ValueError):
        discount = 0.0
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


def _invoice_math(price, qty, discount=0.0):
    """GST invoice math for a single line. Prices are exclusive of GST;
    GST is 18%, split CGST 9% + SGST 9% (intra-state)."""
    try:
        discount = float(discount or 0)
    except (TypeError, ValueError):
        discount = 0.0
    return _invoice_math_lines([(price, qty, discount)])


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
    (e.g. an old DB where the earliest user was stored as 'customer'
    before roles existed), the earliest registered NON-customer user
    counts as admin so the shop is never locked out of its own admin
    tools. A customer must NEVER be promoted by this fallback: on a
    fresh DB the first account can be a customer who registered before
    anyone visited /login, and promoting them would hand them deletes,
    cost prices and /users. An admin can always set explicit roles on
    /users."""
    u = current_user()
    if not u:
        return False
    if u["role"] == "admin":
        return True
    if u["role"] == "customer":
        return False
    try:
        db = get_db()
        if not _has_admin(db):
            first = db.execute(
                "SELECT id FROM users WHERE role != 'customer' ORDER BY id LIMIT 1"
            ).fetchone()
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


def get_setting(db, key, default=""):
    """Shop settings (key/value) -- e.g. UPI ID for the payment QR."""
    try:
        row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row and row["value"] is not None else default
    except Exception:
        return default


def set_setting(db, key, value):
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?,?)"
        " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


_PRICE_LADDER = [9, 15, 19, 25, 29, 39, 49, 59, 69, 79, 89, 99, 119, 129, 149,
                 179, 199, 229, 249, 279, 299, 349, 399, 449, 499, 549, 599, 649,
                 699, 799, 899, 999, 1099, 1199, 1299, 1499, 1699, 1799, 1999,
                 2199, 2499, 2799, 2999, 3499, 3999, 4499, 4999]

# Generated seed catalogue: realistic Indian shop products per category.
# Each entry is (base name, [variant suffixes]). A variant becomes
# "Base suffix", except "Pack of N" which becomes "Base (Pack of N)".
_GEN_POOLS = (
    {"cat_id": "CT01", "cat_name": "Electronics", "suppliers": ("Gupta Electronics", "Singh Electronics"),
     "mesure": "Piece", "lo": 49, "hi": 4999, "expiry": None,
     "bases": [
        ("LED Bulb", ["5W", "9W", "12W", "15W", "20W"]),
        ("LED Tube Light", ["18W", "20W", "36W"]),
        ("Ceiling Fan", ["1200mm", "1400mm", "3-Blade", "4-Blade"]),
        ("Table Fan", ["High Speed", "400mm", "Oscillating"]),
        ("Pedestal Fan", ["400mm", "High Speed"]),
        ("Exhaust Fan", ["150mm", "200mm"]),
        ("Mobile Charger", ["18W Fast", "25W Fast", "33W Turbo", "65W"]),
        ("Power Bank", ["10000mAh", "20000mAh", "30000mAh"]),
        ("Extension Board", ["2m", "3m", "5m", "8m"]),
        ("Electric Kettle", ["1L", "1.5L", "1.8L"]),
        ("Mixer Grinder", ["500W 3-Jar", "750W 4-Jar", "1000W"]),
        ("Iron", ["Dry 1000W", "Steam 2000W"]),
        ("LED Panel", ["12W Square", "18W Round"]),
        ("Emergency Light", ["Solar", "Rechargeable"]),
        ("Torch", ["Rechargeable", "LED 3-Mode"]),
        ("USB Cable", ["Type-C 1m", "Type-C 2m", "Micro USB 1m"]),
        ("Earphones", ["Wired", "Bluetooth"]),
        ("Bluetooth Speaker", ["10W", "16W", "Portable"]),
        ("Trimmer", ["Men", "Beard"]),
        ("Hair Dryer", ["1000W", "1800W"]),
        ("Room Heater", ["Halogen", "Oil-Filled", "Fan"]),
        ("Water Heater", ["15L", "25L", "Instant 3L"]),
        ("Induction Cooktop", ["1600W", "2000W"]),
        ("Wall Clock", ["Analog", "Digital"]),
        ("Mosquito Bat", ["Rechargeable"]),
        ("Voltage Stabilizer", ["For AC", "For Fridge"]),
        ("CFL Bulb", ["15W", "20W"]),
        ("Door Bell", ["Wireless", "Wired"]),
        ("Switch Board", ["6A", "16A"]),
        ("MCB", ["16A", "32A"]),
        ("Wire Roll", ["1mm 90m", "1.5mm 90m"]),
        ("Battery", ["AA Pack of 4", "AAA Pack of 4"]),
        ("LED Strip", ["5m RGB", "10m White"]),
        ("Table Lamp", ["Study", "Bedside"]),
        ("Sandwich Maker", ["2-Slice", "4-Slice"]),
        ("Rice Cooker", ["1L", "1.8L"]),
        ("UPS", ["600VA", "1100VA"]),
        ("CCTV Camera", ["Dome", "Bullet"]),
        ("LED Downlight", ["6W", "9W"]),
        ("Immersion Rod", ["1000W", "1500W"]),
        ("Hand Blender", ["450W", "600W"]),
        ("Juicer", ["400W", "700W"]),
        ("Water Purifier", ["RO", "UV"]),
        ("Desert Cooler", ["Standard", "Large"]),
        ("LED Flood Light", ["50W", "100W"]),
        ("Solar Lantern", ["Standard"]),
        ("Rechargeable Fan", ["Standard"]),
    ]},
    {"cat_id": "CT02", "cat_name": "Groceries", "suppliers": ("Sharma Traders",),
     "mesure": "Kg", "lo": 19, "hi": 999, "expiry": (90, 365),
     "bases": [
        ("Basmati Rice", ["1kg", "5kg", "10kg"]),
        ("Sugar", ["1kg", "5kg"]),
        ("Toor Dal", ["1kg", "2kg", "5kg"]),
        ("Moong Dal", ["1kg", "2kg"]),
        ("Chana Dal", ["1kg", "2kg"]),
        ("Urad Dal", ["1kg", "2kg"]),
        ("Masoor Dal", ["1kg", "2kg"]),
        ("Wheat Flour", ["5kg", "10kg"]),
        ("Maida", ["1kg", "5kg"]),
        ("Besan", ["1kg", "2kg"]),
        ("Sona Masoori Rice", ["5kg", "10kg", "25kg"]),
        ("Mustard Oil", ["1L", "2L", "5L"]),
        ("Sunflower Oil", ["1L", "5L"]),
        ("Groundnut Oil", ["1L", "5L"]),
        ("Ghee", ["500ml", "1L"]),
        ("Tea Powder", ["250g", "500g", "1kg"]),
        ("Coffee Powder", ["100g", "200g"]),
        ("Salt", ["1kg", "2kg"]),
        ("Rock Salt", ["1kg"]),
        ("Turmeric Powder", ["100g", "200g", "500g"]),
        ("Red Chilli Powder", ["100g", "200g"]),
        ("Coriander Powder", ["100g", "200g"]),
        ("Garam Masala", ["50g", "100g"]),
        ("Cumin Seeds", ["100g", "250g"]),
        ("Mustard Seeds", ["100g"]),
        ("Black Pepper", ["50g", "100g"]),
        ("Cardamom", ["50g"]),
        ("Cloves", ["50g"]),
        ("Bay Leaf", ["50g"]),
        ("Poha", ["500g", "1kg"]),
        ("Suji", ["500g", "1kg"]),
        ("Sabudana", ["500g", "1kg"]),
        ("Jaggery", ["500g", "1kg"]),
        ("Peanuts", ["500g", "1kg"]),
        ("Almonds", ["250g", "500g"]),
        ("Cashews", ["250g", "500g"]),
        ("Raisins", ["250g", "500g"]),
        ("Dates", ["250g", "500g"]),
        ("Biscuits", ["150g", "300g"]),
        ("Namkeen Mixture", ["200g", "400g"]),
        ("Pickle Mango", ["500g", "1kg"]),
        ("Papad", ["200g", "400g"]),
        ("Honey", ["250g", "500g"]),
        ("Milk Powder", ["500g", "1kg"]),
        ("Instant Noodles", ["280g", "560g"]),
        ("Pasta", ["500g", "1kg"]),
        ("Oats", ["500g", "1kg"]),
        ("Cornflakes", ["475g", "875g"]),
        ("Green Tea", ["25 Bags", "100g"]),
        ("Soya Sauce", ["200g", "500g"]),
        ("Tomato Sauce", ["500g", "1kg"]),
        ("Mixed Jam", ["500g", "1kg"]),
        ("Butter", ["100g", "500g"]),
        ("Cheese Cubes", ["200g", "400g"]),
        ("Fox Nuts Makhana", ["100g", "250g"]),
        ("Chana Whole", ["500g", "1kg"]),
        ("Rajma", ["500g", "1kg"]),
        ("Soybean", ["500g", "1kg"]),
        ("Vinegar", ["500ml", "1L"]),
        ("Dry Coconut", ["1 Pc", "500g"]),
    ]},
    {"cat_id": "CT03", "cat_name": "Stationery", "suppliers": ("Verma General Store",),
     "mesure": "Piece", "lo": 9, "hi": 999, "expiry": None,
     "bases": [
        ("Notebook", ["100pg", "200pg", "300pg"]),
        ("Ball Pen", ["Pack of 5", "Pack of 10", "Pack of 20"]),
        ("Gel Pen", ["Pack of 5", "Pack of 10"]),
        ("Pencil", ["Pack of 10", "Pack of 20"]),
        ("Eraser", ["Pack of 5", "Pack of 10"]),
        ("Sharpener", ["Single", "Pack of 5"]),
        ("Scale", ["15cm", "30cm"]),
        ("Geometry Box", ["Standard", "Deluxe"]),
        ("A4 Paper Rim", ["250 Sheets", "500 Sheets"]),
        ("Colour Pencils", ["12 Shades", "24 Shades"]),
        ("Sketch Pens", ["12 Shades", "24 Shades"]),
        ("Wax Crayons", ["12 Shades", "24 Shades"]),
        ("Water Colours", ["12 Shades"]),
        ("Glue Stick", ["8g", "25g"]),
        ("Fevicol", ["100g", "500g"]),
        ("Stapler", ["Small", "Big"]),
        ("Stapler Pins", ["Pack of 10", "Pack of 20"]),
        ("Paper Clips", ["Box of 100"]),
        ("File Folder", ["Plastic", "Cardboard"]),
        ("Binder Clips", ["Pack of 12"]),
        ("Highlighter", ["Pack of 4", "Pack of 6"]),
        ("Marker Pen", ["Pack of 4"]),
        ("Chart Paper", ["Pack of 10"]),
        ("Drawing Book", ["A4", "A3"]),
        ("Chalk Box", ["White", "Colour"]),
        ("Correction Pen", ["Single", "Pack of 3"]),
        ("Cello Tape", ["1 inch", "2 inch"]),
        ("Scissors", ["Small", "Big"]),
        ("Exam Pad", ["A4"]),
        ("Clip Board", ["A4"]),
        ("Diary", ["200pg", "400pg"]),
        ("Sticky Notes", ["Pack of 6", "Pack of 12"]),
        ("Envelope", ["Pack of 10", "Pack of 50"]),
        ("Stamp Pad", ["Blue", "Black"]),
        ("Calculator", ["Basic", "Scientific"]),
        ("Compass", ["Standard"]),
        ("Protractor Set", ["Standard"]),
        ("Paper Cutter", ["Small", "Big"]),
        ("Punching Machine", ["Single", "Double"]),
        ("Register", ["200pg", "400pg"]),
        ("Graph Book", ["100pg"]),
        ("Practical File", ["A4"]),
        ("Index Cards", ["Pack of 50"]),
        ("Rubber Bands", ["Pack of 100g"]),
        ("Thumb Pins", ["Box of 50"]),
        ("White Board", ["2x3 ft", "3x4 ft"]),
        ("White Board Duster", ["Standard"]),
        ("Book Cover Roll", ["5m", "10m"]),
        ("Label Stickers", ["Pack of 100"]),
        ("Attendance Register", ["200pg"]),
        ("Cash Book", ["200pg"]),
        ("Bill Book", ["100 Bills", "200 Bills"]),
    ]},
    {"cat_id": "CT04", "cat_name": "Clothing", "suppliers": ("Khan Garments",),
     "mesure": "Piece", "lo": 49, "hi": 2499, "expiry": None,
     "bases": [
        ("Cotton T-Shirt", ["S", "M", "L", "XL"]),
        ("Kurta Men", ["M", "L", "XL"]),
        ("Kurta Women", ["M", "L", "XL"]),
        ("School Bag", ["Small", "Medium", "Large"]),
        ("School Uniform Set", ["Boys", "Girls"]),
        ("Winter Shawl", ["Wool", "Cotton"]),
        ("Socks", ["Pack of 3", "Pack of 5"]),
        ("Handkerchief", ["Pack of 6", "Pack of 12"]),
        ("Bath Towel", ["Single", "Large"]),
        ("Hand Towel", ["Pack of 2"]),
        ("Bed Sheet Single", ["Cotton", "Flannel"]),
        ("Bed Sheet Double", ["Cotton", "Flannel"]),
        ("Pillow Cover", ["Pair", "Pack of 4"]),
        ("Blanket Single", ["Light", "Heavy"]),
        ("Blanket Double", ["Light", "Heavy"]),
        ("Raincoat", ["Men", "Women", "Kids"]),
        ("Umbrella", ["Foldable", "Auto Open"]),
        ("Cap", ["Sports", "Casual"]),
        ("Scarf", ["Wool", "Cotton"]),
        ("Sweater Men", ["M", "L", "XL"]),
        ("Sweater Women", ["M", "L", "XL"]),
        ("Sweater Kids", ["2-4Y", "5-8Y"]),
        ("Jacket", ["Men", "Women"]),
        ("Jeans Men", ["30", "32", "34"]),
        ("Jeans Women", ["28", "30", "32"]),
        ("Formal Shirt", ["M", "L", "XL"]),
        ("Casual Shirt", ["M", "L", "XL"]),
        ("Trousers", ["30", "32", "34"]),
        ("Shorts", ["Men", "Boys"]),
        ("Salwar Suit", ["M", "L", "XL"]),
        ("Cotton Saree", ["Plain", "Printed"]),
        ("Silk Saree", ["Plain", "Zari"]),
        ("Dupatta", ["Cotton", "Chiffon"]),
        ("Night Suit", ["Men", "Women"]),
        ("Vest", ["Pack of 3", "Pack of 5"]),
        ("Lunghi", ["Cotton"]),
        ("Gamchha", ["Cotton"]),
        ("School Shoes", ["UK 4", "UK 5", "UK 6"]),
        ("Slippers", ["Men", "Women"]),
        ("Sandals", ["Men", "Women"]),
        ("Belt", ["Leather", "Canvas"]),
        ("Tie", ["School", "Formal"]),
        ("Baby Clothes", ["0-6M", "6-12M"]),
        ("Frock", ["2-4Y", "5-8Y"]),
        ("Leggings", ["M", "L"]),
        ("Track Pants", ["M", "L", "XL"]),
        ("Hoodie", ["M", "L", "XL"]),
        ("Gloves", ["Wool", "Leather"]),
    ]},
    {"cat_id": "CT05", "cat_name": "Home & Kitchen", "suppliers": ("Agarwal Home Needs",),
     "mesure": "Piece", "lo": 29, "hi": 2999, "expiry": None,
     "bases": [
        ("Steel Tiffin Box", ["2-Tier", "3-Tier"]),
        ("Pressure Cooker", ["2L", "3L", "5L"]),
        ("Steel Plate", ["Set of 6"]),
        ("Steel Glass", ["Set of 6"]),
        ("Steel Bowl", ["Set of 6"]),
        ("Steel Spoon", ["Set of 6", "Set of 12"]),
        ("Steel Kadhai", ["Small", "Large"]),
        ("Steel Tawa", ["Small", "Large"]),
        ("Non-Stick Tawa", ["Small", "Large"]),
        ("Water Bottle Steel", ["1L"]),
        ("Water Bottle Copper", ["1L"]),
        ("Lunch Box", ["2-Tier", "3-Tier"]),
        ("Storage Container", ["Set of 3", "Set of 6"]),
        ("Kitchen Knife", ["Single", "Set of 3"]),
        ("Cutting Board", ["Wood", "Plastic"]),
        ("Rolling Pin Belan", ["Wood"]),
        ("Gas Lighter", ["Single", "Pack of 2"]),
        ("Matchbox", ["Pack of 10"]),
        ("Bucket", ["10L", "15L", "20L"]),
        ("Mug", ["1L"]),
        ("Dustbin", ["Small", "Medium"]),
        ("Broom Phool Jhadu", ["Standard"]),
        ("Floor Mop", ["Standard", "Spin"]),
        ("Floor Wiper", ["Standard"]),
        ("Scrub Pad", ["Pack of 3", "Pack of 6"]),
        ("Cloth Clip", ["Pack of 12", "Pack of 24"]),
        ("Hanger", ["Pack of 6", "Pack of 12"]),
        ("Door Mat", ["Small", "Large"]),
        ("Curtain", ["Set of 2"]),
        ("Table Cloth", ["4-Seater", "6-Seater"]),
        ("Mosquito Net", ["Single", "Double"]),
        ("Thermos Flask", ["1L", "2L"]),
        ("Casserole", ["1L", "2L"]),
        ("Idli Maker", ["4-Plate", "6-Plate"]),
        ("Dosa Tawa", ["Non-Stick", "Cast Iron"]),
        ("Roti Box", ["Steel"]),
        ("Spice Box Masala Dabba", ["7-Box", "9-Box"]),
        ("Tea Strainer", ["Steel"]),
        ("Serving Tray", ["Steel", "Wood"]),
        ("Glass Set", ["Set of 6"]),
        ("Cup Set", ["Set of 6"]),
        ("Dinner Set", ["18pc", "32pc"]),
        ("Tea Set", ["6 Cups", "12 Cups"]),
        ("Water Filter Candle", ["Standard"]),
        ("Bucket with Lid", ["15L", "20L"]),
        ("Washing Tub", ["Small", "Large"]),
        ("Detergent Powder", ["1kg", "2kg"]),
        ("Phenyl", ["1L", "5L"]),
        ("Air Freshener", ["Spray", "Block"]),
        ("Agarbatti", ["Pack of 12", "Pack of 24"]),
        ("Camphor", ["100g"]),
        ("Cloth Drying Rope", ["10m", "20m"]),
        ("Drying Rack", ["Foldable"]),
        ("Shoe Rack", ["3-Tier", "5-Tier"]),
        ("Wall Hook", ["Pack of 4"]),
        ("Dish Wash Bar", ["Pack of 3"]),
        ("Breakfast Set", ["4pc"]),
        ("Insulated Casserole", ["1.5L"]),
    ]},
    {"cat_id": "CT06", "cat_name": "Personal Care", "suppliers": ("Mehta Distributors",),
     "mesure": "Piece", "lo": 19, "hi": 999, "expiry": (90, 365),
     "bases": [
        ("Bath Soap", ["Pack of 4", "Pack of 6"]),
        ("Shampoo", ["350ml", "650ml", "1L"]),
        ("Toothpaste", ["100g", "200g"]),
        ("Toothbrush", ["Soft", "Medium", "Pack of 4"]),
        ("Face Wash", ["50ml", "100ml"]),
        ("Face Cream", ["50g", "100g"]),
        ("Moisturizer", ["100ml", "200ml"]),
        ("Sunscreen", ["50ml", "100ml"]),
        ("Hair Oil", ["100ml", "200ml", "500ml"]),
        ("Coconut Oil", ["100ml", "500ml", "1L"]),
        ("Talcum Powder", ["100g", "400g"]),
        ("Deodorant", ["Men", "Women"]),
        ("Perfume", ["50ml", "100ml"]),
        ("Body Lotion", ["100ml", "200ml"]),
        ("Hand Wash", ["250ml", "500ml"]),
        ("Sanitizer", ["100ml", "500ml"]),
        ("Shaving Cream", ["70g", "140g"]),
        ("Razor", ["Pack of 5", "Pack of 10"]),
        ("After Shave", ["50ml", "100ml"]),
        ("Lip Balm", ["Single", "Pack of 3"]),
        ("Kajal", ["Single", "Pack of 2"]),
        ("Nail Polish", ["Single", "Pack of 3"]),
        ("Nail Cutter", ["Single", "Set of 3"]),
        ("Comb", ["Wide", "Fine"]),
        ("Hair Brush", ["Round", "Flat"]),
        ("Cotton Balls", ["Pack of 50", "Pack of 100"]),
        ("Earbuds", ["Pack of 100"]),
        ("Band Aid", ["Pack of 10", "Pack of 50"]),
        ("Antiseptic Liquid", ["100ml", "500ml"]),
        ("Pain Balm", ["10g", "25g"]),
        ("Mosquito Coil", ["Pack of 10"]),
        ("Mosquito Liquid", ["Refill", "Machine"]),
        ("Baby Soap", ["Pack of 2", "Pack of 3"]),
        ("Baby Shampoo", ["200ml", "400ml"]),
        ("Baby Powder", ["100g", "200g"]),
        ("Baby Oil", ["100ml", "200ml"]),
        ("Diapers", ["Pack of 10", "Pack of 20", "Pack of 40"]),
        ("Sanitary Pads", ["Pack of 8", "Pack of 16"]),
        ("Tissue Paper", ["Pack of 2", "Pack of 6"]),
        ("Wet Wipes", ["Pack of 20", "Pack of 80"]),
        ("Face Mask", ["Pack of 5", "Pack of 10"]),
        ("Hair Colour", ["Black", "Brown"]),
        ("Henna Mehndi", ["100g", "250g"]),
        ("Rose Water", ["100ml", "200ml"]),
        ("Glycerine", ["100ml", "200ml"]),
        ("Vaseline", ["50g", "100g"]),
        ("Cold Cream", ["50g", "100g"]),
        ("Aloe Vera Gel", ["100ml", "150ml"]),
        ("Shaving Brush", ["Standard"]),
        ("Fairness Cream", ["50g", "100g"]),
    ]},
)




# Phase-2 seed pools (P501-P1000). Kept SEPARATE from _GEN_POOLS on
# purpose: phase 1 shuffles _GEN_POOLS with Random(42), so adding
# bases there would change the shuffle and break byte-identity of
# P030-P500. Phase 2 reads these pools plus the phase-1 leftovers
# (combos from _GEN_POOLS whose names are not in the DB yet).
_GEN_POOLS_EXTRA = (
    {"cat_id": "CT01", "cat_name": "Electronics", "suppliers": ('Gupta Electronics', 'Singh Electronics'),
     "mesure": "Piece", "lo": 49, "hi": 4999, "expiry": None,
     "bases": [
        ("Air Cooler", ['Desert', 'Tower', 'Personal']),
        ("Refrigerator", ['Single Door 180L', 'Double Door 260L']),
        ("Washing Machine", ['Semi Auto 7kg', 'Top Load 8kg']),
        ("Microwave Oven", ['20L Solo', '28L Convection']),
        ("Television", ['32 inch', '43 inch Smart']),
        ("Air Conditioner", ['1 Ton Split', '1.5 Ton Split']),
        ("Electric Chimney", ['60cm', '90cm']),
        ("Food Processor", ['750W']),
        ("Vacuum Cleaner", ['Dry', 'Wet & Dry']),
        ("Sewing Machine", ['Manual', 'Electric']),
        ("Air Fryer", ['4L', '5.5L']),
        ("Coffee Maker", ['Drip', 'Espresso']),
        ("Water Dispenser", ['Hot & Cold']),
        ("Inverter", ['1000VA', '2000VA']),
        ("Solar Panel", ['100W', '200W']),
        ("CCTV DVR", ['4-Channel', '8-Channel']),
        ("Set Top Box", ['HD', '4K']),
        ("DVD Player", ['Standard']),
        ("Bluetooth Headphones", ['Over-Ear', 'Neckband']),
        ("Smart Watch", ['Basic', 'AMOLED']),
        ("Wireless Mouse", ['Standard', 'Gaming']),
        ("Keyboard", ['Wired', 'Wireless']),
        ("Webcam", ['HD', 'Full HD']),
        ("Pen Drive", ['32GB', '64GB', '128GB']),
        ("Memory Card", ['32GB', '64GB']),
        ("Power Strip", ['4-Socket', '6-Socket']),
        ("Night Lamp", ['Sensor', 'Plug-in']),
        ("Emergency Torch", ['LED', 'Solar']),
        ("Rechargeable Battery", ['AA Pack of 2', 'AAA Pack of 2']),
        ("Soldering Iron", ['25W', '60W']),
        ("Multimeter", ['Digital']),
        ("Electric Screwdriver", ['Cordless']),
        ("Door Lock", ['Smart', 'Deadbolt']),
        ("Electric Grill", ['Sandwich', 'BBQ']),
    ]},
    {"cat_id": "CT02", "cat_name": "Groceries", "suppliers": ('Sharma Traders',),
     "mesure": "Kg", "lo": 19, "hi": 999, "expiry": (90, 365),
     "bases": [
        ("Arhar Dal", ['1kg', '5kg']),
        ("Kabuli Chana", ['500g', '1kg']),
        ("Black Chana", ['500g', '1kg']),
        ("Green Moong Whole", ['500g', '1kg']),
        ("Matar White", ['500g', '1kg']),
        ("Cowpea Lobia", ['500g', '1kg']),
        ("Kulthi Horse Gram", ['500g', '1kg']),
        ("Rice Flour", ['500g', '1kg']),
        ("Rava Upma", ['500g', '1kg']),
        ("Maize Flour", ['500g', '1kg']),
        ("Jowar Flour", ['500g', '1kg']),
        ("Bajra Flour", ['500g', '1kg']),
        ("Ragi Flour", ['500g', '1kg']),
        ("Kuttu Atta", ['500g', '1kg']),
        ("Chilli Flakes", ['50g', '100g']),
        ("Amchur Powder", ['50g', '100g']),
        ("Anardana", ['50g', '100g']),
        ("Ajwain", ['50g', '100g']),
        ("Methi Seeds", ['100g', '250g']),
        ("Saunf", ['100g', '250g']),
        ("Elaichi Green", ['50g']),
        ("Elaichi Black", ['50g']),
        ("Jaiphal Nutmeg", ['50g']),
        ("Javantri Mace", ['50g']),
        ("Dalchini Cinnamon", ['50g', '100g']),
        ("Hing Asafoetida", ['50g']),
        ("Kesar Saffron", ['1g', '2g']),
        ("Brown Sugar", ['500g', '1kg']),
        ("Mishri", ['500g', '1kg']),
        ("Gud Powder", ['500g', '1kg']),
    ]},
    {"cat_id": "CT03", "cat_name": "Stationery", "suppliers": ('Verma General Store',),
     "mesure": "Piece", "lo": 9, "hi": 999, "expiry": None,
     "bases": [
        ("Ruled Notebook", ['150pg', '250pg']),
        ("Unruled Notebook", ['100pg', '200pg']),
        ("Spiral Notebook", ['150pg', '300pg']),
        ("Hard Bound Notebook", ['200pg']),
        ("Long Book", ['200pg', '400pg']),
        ("Short Book", ['100pg', '200pg']),
        ("Maths Copy", ['100pg', '200pg']),
        ("Hindi Copy", ['100pg']),
        ("English Copy", ['100pg']),
        ("Drawing Copy", ['A4', 'A3']),
        ("Ball Pen Blue", ['Pack of 5', 'Pack of 10']),
        ("Ball Pen Black", ['Pack of 5', 'Pack of 10']),
        ("Ball Pen Red", ['Pack of 5']),
        ("Gel Pen Blue", ['Pack of 10', 'Pack of 20']),
        ("Gel Pen Black", ['Pack of 5']),
        ("Gel Pen Red", ['Pack of 5']),
        ("Fountain Pen", ['Standard', 'Premium']),
        ("Ink Bottle", ['Blue', 'Black']),
        ("Lead Pencil", ['Pack of 10']),
        ("Mechanical Pencil", ['0.5mm', '0.7mm']),
        ("Pencil Leads", ['Pack of 10']),
        ("Eraser Dust Free", ['Pack of 5']),
        ("Scale Plastic", ['15cm', '30cm']),
        ("Scale Steel", ['15cm', '30cm']),
        ("Set Square", ['45deg', '30-60deg']),
        ("Divider", ['Standard']),
        ("Protractor", ['180deg']),
        ("Instrument Box", ['Standard']),
        ("Crayon Oil Pastels", ['12 Shades', '24 Shades']),
        ("Poster Colours", ['6 Shades', '12 Shades']),
        ("Acrylic Colours", ['6 Shades', '12 Shades']),
        ("Paint Brush Set", ['Pack of 6', 'Pack of 12']),
        ("Palette", ['Plastic', 'Wood']),
        ("Canvas Board", ['8x10', '12x16']),
        ("Sketch Book", ['A4', 'A3']),
        ("Origami Paper", ['Pack of 50', 'Pack of 100']),
        ("Glitter Paper", ['Pack of 10']),
        ("Foam Sheets", ['Pack of 10']),
        ("Fevicol MR", ['50g', '200g']),
        ("Glue Gun", ['Standard']),
        ("Glue Gun Sticks", ['Pack of 10']),
        ("Double Side Tape", ['Standard']),
        ("Masking Tape", ['1 inch', '2 inch']),
        ("Brown Tape", ['2 inch']),
        ("Packing Tape", ['2 inch']),
        ("Washi Tape", ['Pack of 3']),
        ("Document Folder", ['Plastic', 'Leather']),
        ("Expanding File", ['A4']),
        ("L Folder", ['Pack of 10']),
        ("Clear Bag", ['Pack of 10']),
        ("Button Folder", ['Pack of 5']),
        ("Spring File", ['Pack of 5']),
        ("Box File", ['A4']),
        ("Clip File", ['A4']),
        ("Report Cover", ['Pack of 10']),
        ("Laminating Pouch", ['Pack of 50']),
        ("A3 Paper Rim", ['500 Sheets']),
        ("Colour Paper", ['Pack of 50']),
        ("Tracing Paper", ['Pack of 20']),
        ("Butter Paper", ['Pack of 20']),
        ("Carbon Paper", ['Pack of 10']),
        ("Sticker Paper", ['Pack of 10']),
        ("Photo Paper", ['Pack of 20']),
        ("White Board Marker", ['Pack of 4']),
        ("Permanent Marker", ['Pack of 4']),
        ("CD Marker", ['Single']),
        ("Correction Fluid", ['Single']),
        ("Correction Tape", ['Single']),
        ("Rubber Stamp", ['Custom']),
        ("Date Stamp", ['Standard']),
        ("Numbering Machine", ['Standard']),
        ("Paper Shredder", ['Manual']),
        ("Laminator", ['A4']),
        ("Binding Machine", ['Standard']),
        ("Spiral Binding Rings", ['Pack of 50']),
        ("Binding Covers", ['Pack of 50']),
        ("Scientific Calculator", ['Standard']),
        ("Financial Calculator", ['Standard']),
        ("Stopwatch", ['Digital']),
        ("Magnifying Glass", ['Standard']),
        ("Desk Organizer", ['Plastic', 'Wood']),
        ("Pen Stand", ['Plastic', 'Metal']),
        ("Book Stand", ['Metal']),
        ("Reading Lamp", ['LED', 'Clip-on']),
        ("Study Table", ['Foldable']),
        ("School Desk", ['Standard']),
        ("Notice Board", ['2x3 ft']),
        ("Pin Board", ['2x3 ft']),
        ("Marker Duster", ['Standard']),
        ("Leave Application Pad", ['100 Sheets']),
        ("Cash Memo Book", ['100 Bills']),
        ("Receipt Book", ['100 Receipts', '200 Receipts']),
        ("Challan Book", ['100 Challans']),
        ("Voucher Book", ['100 Vouchers']),
        ("Ledger Book", ['200pg', '400pg']),
        ("Stock Register", ['200pg']),
        ("Visitor Book", ['200pg']),
        ("Planner", ['2026', '2027']),
        ("Calendar", ['Wall', 'Desk']),
        ("Notebook Cover", ['Pack of 10']),
        ("Brown Paper Roll", ['5m']),
        ("Gift Wrap", ['Pack of 5']),
        ("Ribbon Roll", ['Standard']),
        ("Gift Tags", ['Pack of 20']),
        ("Postcard", ['Pack of 10']),
        ("Inland Letter", ['Pack of 10']),
        ("Stamp Album", ['Standard']),
        ("Pencil Box", ['Single', 'Double Deck']),
    ]},
    {"cat_id": "CT04", "cat_name": "Clothing", "suppliers": ('Khan Garments',),
     "mesure": "Piece", "lo": 49, "hi": 2499, "expiry": None,
     "bases": [
        ("Cotton Shirt", ['M', 'L', 'XL']),
        ("Linen Shirt", ['M', 'L']),
        ("Denim Shirt", ['M', 'L']),
        ("Check Shirt", ['M', 'L', 'XL']),
        ("Polo T-Shirt", ['M', 'L', 'XL']),
        ("Round Neck T-Shirt", ['S', 'M', 'L', 'XL']),
        ("V-Neck T-Shirt", ['M', 'L']),
        ("Printed T-Shirt", ['M', 'L']),
        ("Full Sleeve T-Shirt", ['M', 'L']),
        ("Kurta Cotton Women", ['M', 'L']),
        ("Kurti", ['M', 'L', 'XL']),
        ("Anarkali Kurti", ['M', 'L']),
        ("Palazzo", ['M', 'L']),
        ("Patiala Salwar", ['M', 'L']),
        ("Churidar", ['M', 'L']),
        ("Blouse", ['M', 'L']),
        ("Petticoat", ['M', 'L']),
        ("Georgette Saree", ['Printed', 'Plain']),
        ("Chiffon Saree", ['Printed']),
        ("Banarasi Saree", ['Zari']),
        ("Lehenga Choli", ['M', 'L']),
        ("Gown", ['M', 'L']),
        ("Maxi Dress", ['M', 'L']),
        ("Midi Dress", ['M', 'L']),
        ("Skirt", ['M', 'L']),
        ("Top Women", ['M', 'L']),
        ("Shrugs", ['M', 'L']),
        ("Cardigan", ['M', 'L', 'XL']),
        ("Sweatshirt", ['M', 'L']),
        ("Blazer Men", ['M', 'L']),
        ("Blazer Women", ['M', 'L']),
    ]},
    {"cat_id": "CT05", "cat_name": "Home & Kitchen", "suppliers": ('Agarwal Home Needs',),
     "mesure": "Piece", "lo": 29, "hi": 2999, "expiry": None,
     "bases": [
        ("Steel Jug", ['1L', '2L']),
        ("Steel Dabba", ['Small', 'Large']),
        ("Steel Container", ['Set of 3']),
        ("Steel Thali", ['Standard']),
        ("Steel Tumbler", ['Set of 4']),
        ("Brass Lota", ['Standard']),
        ("Copper Jug", ['1L']),
        ("Copper Glass", ['Set of 2']),
        ("Aluminium Kadhai", ['Small', 'Large']),
        ("Aluminium Cooker", ['3L', '5L']),
        ("Non-Stick Kadhai", ['Small', 'Large']),
        ("Non-Stick Fry Pan", ['Small', 'Large']),
        ("Iron Tawa", ['Small', 'Large']),
        ("Cast Iron Skillet", ['Standard']),
        ("Appam Pan", ['Standard']),
        ("Kuzhi Paniyaram Pan", ['Standard']),
        ("Puttu Maker", ['Steel']),
        ("Steamer", ['2-Tier', '3-Tier']),
        ("Dhokla Maker", ['Standard']),
        ("Momo Steamer", ['Standard']),
        ("Sandwich Griller", ['2-Slice']),
        ("Roti Maker", ['Electric']),
        ("Flour Sieve", ['Steel', 'Plastic']),
        ("Grater", ['Steel']),
        ("Peeler", ['Standard', 'Y-Shape']),
        ("Garlic Press", ['Steel']),
        ("Lemon Squeezer", ['Steel', 'Plastic']),
        ("Coconut Scraper", ['Manual']),
        ("Mortar Pestle", ['Stone', 'Steel']),
        ("Spice Grinder", ['Manual']),
        ("Knife Sharpener", ['Standard']),
        ("Scissors Kitchen", ['Standard']),
        ("Tongs", ['Steel']),
        ("Ladle", ['Steel', 'Wood']),
        ("Spatula", ['Steel', 'Wood', 'Silicone']),
        ("Whisk", ['Steel']),
        ("Masher", ['Steel']),
        ("Strainer", ['Steel', 'Plastic']),
        ("Colander", ['Steel', 'Plastic']),
        ("Funnel", ['Steel', 'Plastic']),
        ("Measuring Cups", ['Set of 4']),
        ("Measuring Spoons", ['Set of 5']),
        ("Mixing Bowl", ['Steel Set', 'Plastic Set']),
        ("Serving Bowl", ['Steel', 'Ceramic']),
        ("Soup Bowl", ['Set of 6']),
        ("Dinner Plate", ['Ceramic Set of 6']),
        ("Quarter Plate", ['Set of 6']),
        ("Tea Cup", ['Ceramic Set of 6']),
        ("Coffee Mug", ['Ceramic', 'Steel']),
        ("Beer Mug", ['Glass']),
        ("Wine Glass", ['Set of 2']),
        ("Juice Glass", ['Set of 6']),
        ("Water Jug Glass", ['1.5L']),
        ("Vacuum Flask", ['500ml', '1L']),
        ("Hot Pot", ['1L', '2L']),
        ("Ice Box", ['Small', 'Large']),
        ("Cooler Box", ['20L']),
        ("Lunch Bag", ['Insulated']),
        ("Snack Box", ['2-Compartment']),
        ("Fridge Storage Box", ['Set of 3']),
        ("Spice Jar", ['Set of 6']),
        ("Pickle Jar", ['Glass', 'Ceramic']),
        ("Cookie Jar", ['Glass']),
        ("Bread Box", ['Steel', 'Plastic']),
        ("Egg Tray", ['12 Eggs']),
        ("Butter Dish", ['Ceramic']),
        ("Salt Pepper Set", ['Standard']),
        ("Oil Dispenser", ['500ml', '1L']),
        ("Vinegar Bottle", ['Glass']),
        ("Soap Dispenser", ['Plastic', 'Steel']),
        ("Toothbrush Holder", ['Plastic']),
        ("Soap Case", ['Plastic', 'Steel']),
    ]},
    {"cat_id": "CT06", "cat_name": "Personal Care", "suppliers": ('Mehta Distributors',),
     "mesure": "Piece", "lo": 19, "hi": 999, "expiry": (90, 365),
     "bases": [
        ("Handmade Soap", ['Neem', 'Sandal']),
        ("Liquid Soap", ['250ml', '500ml']),
        ("Baby Wash", ['200ml']),
        ("Face Scrub", ['50g', '100g']),
        ("Face Pack", ['50g', '100g']),
        ("Face Toner", ['100ml', '200ml']),
        ("Face Serum", ['30ml']),
        ("Night Cream", ['50g']),
        ("Day Cream", ['50g']),
        ("Under Eye Cream", ['15g']),
        ("Lip Scrub", ['Single']),
        ("Lipstick", ['Matte', 'Glossy']),
        ("Lip Liner", ['Single']),
        ("Foundation", ['30ml']),
        ("Compact Powder", ['Single']),
        ("Blush", ['Single']),
        ("Eyeliner", ['Liquid', 'Pencil']),
        ("Mascara", ['Single']),
        ("Eyeshadow Palette", ['12 Shades']),
        ("Makeup Brush Set", ['Pack of 8']),
        ("Makeup Remover", ['100ml']),
        ("Cotton Pads", ['Pack of 50']),
        ("Nail Polish Remover", ['100ml']),
        ("Nail File", ['Single', 'Pack of 3']),
        ("Cuticle Oil", ['10ml']),
        ("Hair Serum", ['100ml']),
        ("Hair Spa Cream", ['200g']),
        ("Hair Mask", ['200g']),
        ("Conditioner", ['180ml', '340ml']),
        ("Hair Spray", ['200ml']),
        ("Hair Gel", ['100g', '250g']),
        ("Hair Wax", ['100g']),
        ("Beard Oil", ['30ml']),
        ("Beard Wash", ['100ml']),
        ("Beard Balm", ['50g']),
        ("Mustache Wax", ['Single']),
        ("Shaving Gel", ['100ml', '200ml']),
        ("Shaving Foam", ['200ml']),
        ("Pre-Shave Oil", ['30ml']),
        ("Razor Blade", ['Pack of 5', 'Pack of 10']),
        ("Disposable Razor", ['Pack of 5']),
        ("Electric Shaver", ['Standard']),
        ("Body Wash", ['250ml', '500ml']),
        ("Shower Gel", ['250ml']),
        ("Loofah", ['Standard']),
        ("Bath Sponge", ['Standard']),
        ("Pumice Stone", ['Standard']),
        ("Foot Cream", ['50g']),
        ("Foot Scrub", ['100g']),
        ("Hand Cream", ['50g', '100g']),
        ("Body Butter", ['200g']),
        ("Massage Oil", ['100ml', '200ml']),
        ("Baby Massage Oil", ['100ml']),
        ("Baby Lotion", ['100ml', '200ml']),
        ("Baby Cream", ['50g', '100g']),
        ("Baby Rash Cream", ['50g']),
        ("Diaper Rash Cream", ['50g']),
        ("Kids Toothpaste", ['50g', '100g']),
        ("Kids Toothbrush", ['Soft']),
        ("Mouthwash", ['250ml', '500ml']),
        ("Dental Floss", ['50m']),
        ("Tongue Cleaner", ['Steel', 'Plastic']),
        ("Tooth Powder", ['50g']),
        ("Herbal Toothpaste", ['100g', '200g']),
        ("Neem Toothpaste", ['100g']),
        ("Charcoal Toothpaste", ['100g']),
        ("Sensitive Toothpaste", ['100g']),
        ("Whitening Toothpaste", ['100g']),
        ("Neem Face Wash", ['50ml', '100ml']),
        ("Charcoal Face Wash", ['50ml', '100ml']),
        ("Aloe Face Wash", ['100ml']),
        ("Saffron Face Wash", ['100ml']),
        ("Turmeric Cream", ['50g']),
        ("Kumkumadi Oil", ['12ml']),
        ("Chandan Powder", ['50g', '100g']),
        ("Multani Mitti", ['100g', '200g']),
        ("Besan Face Pack", ['100g']),
        ("Ubtan Powder", ['100g']),
        ("Attar", ['6ml', '12ml']),
        ("Body Spray", ['150ml']),
        ("Prickly Heat Powder", ['100g', '150g']),
        ("Antiseptic Cream", ['25g', '50g']),
        ("Burn Cream", ['25g']),
        ("Itch Cream", ['25g']),
        ("Corn Caps", ['Pack of 6']),
        ("Cotton Roll", ['100g']),
        ("Gauze Bandage", ['Pack of 2']),
        ("Crepe Bandage", ['Standard']),
        ("Adhesive Tape", ['Standard']),
        ("Hydrogen Peroxide", ['100ml']),
        ("Panty Liners", ['Pack of 20']),
        ("Maternity Pads", ['Pack of 10']),
        ("Adult Diapers", ['Pack of 10']),
        ("Underpads", ['Pack of 5']),
        ("Hot Water Bag", ['Standard']),
        ("Ice Pack", ['Standard']),
        ("Thermometer", ['Digital']),
        ("BP Monitor", ['Digital']),
        ("Glucometer", ['Standard']),
        ("Pulse Oximeter", ['Standard']),
        ("Weighing Scale", ['Digital']),
        ("First Aid Kit", ['Standard']),
        ("ORS Powder", ['Pack of 10']),
        ("Glucose Powder", ['500g']),
        ("Protein Powder", ['500g']),
        ("Chyawanprash", ['500g', '1kg']),
        ("Amla Juice", ['500ml', '1L']),
        ("Aloe Juice", ['500ml', '1L']),
        ("Triphala Powder", ['100g']),
        ("Ashwagandha Powder", ['100g']),
        ("Giloy Juice", ['500ml']),
        ("Tulsi Drops", ['30ml']),
        ("Vitamin C Tablets", ['Pack of 20']),
        ("Multivitamin Tablets", ['Pack of 30']),
        ("Calcium Tablets", ['Pack of 30']),
        ("Iron Tablets", ['Pack of 30']),
        ("Zinc Tablets", ['Pack of 20']),
        ("Fish Oil Capsules", ['Pack of 30']),
    ]},
)


# Price tiers per category: (lo, hi) selling-price band. Most bases use
# the default tier (M, or S for Stationery); _GEN_TIERS lists the rest.
# This keeps small items cheap (a correction pen is never Rs. 449) and
# big items fairly priced (a ceiling fan is never Rs. 99).
_TIER_RANGES = {
    "CT01": {"S": (29, 199), "M": (149, 999), "L": (799, 4999)},
    "CT02": {"S": (19, 149), "M": (99, 499), "L": (399, 999)},
    "CT03": {"S": (9, 99), "M": (49, 299), "L": (199, 999)},
    "CT04": {"S": (49, 299), "M": (199, 999), "L": (499, 2499)},
    "CT05": {"S": (29, 199), "M": (99, 999), "L": (499, 2999)},
    "CT06": {"S": (19, 149), "M": (99, 499), "L": (299, 999)},
}
_GEN_TIERS = {
    # Electronics
    "LED Bulb": "S", "CFL Bulb": "S", "Battery": "S", "Switch Board": "S",
    "MCB": "S", "Door Bell": "S", "USB Cable": "S", "Earphones": "S",
    "Torch": "S", "Mosquito Bat": "S", "LED Downlight": "S", "LED Strip": "S",
    "Solar Lantern": "S", "Immersion Rod": "S",
    "Ceiling Fan": "L", "Mixer Grinder": "L", "Water Heater": "L",
    "Induction Cooktop": "L", "Voltage Stabilizer": "L", "UPS": "L",
    "CCTV Camera": "L", "Water Purifier": "L", "Desert Cooler": "L",
    # Groceries
    "Salt": "S", "Rock Salt": "S", "Turmeric Powder": "S", "Red Chilli Powder": "S",
    "Coriander Powder": "S", "Garam Masala": "S", "Cumin Seeds": "S",
    "Mustard Seeds": "S", "Black Pepper": "S", "Cardamom": "S", "Cloves": "S",
    "Bay Leaf": "S", "Poha": "S", "Suji": "S", "Sabudana": "S", "Jaggery": "S",
    "Biscuits": "S", "Namkeen Mixture": "S", "Papad": "S", "Vinegar": "S",
    "Soya Sauce": "S", "Instant Noodles": "S",
    "Basmati Rice": "L", "Sona Masoori Rice": "L", "Ghee": "L", "Almonds": "L",
    "Cashews": "L", "Milk Powder": "L",
    # Stationery (default S)
    "Geometry Box": "M", "A4 Paper Rim": "M", "Diary": "M", "Punching Machine": "M",
    "Register": "M", "Attendance Register": "M", "Cash Book": "M", "Bill Book": "M",
    "Calculator": "L", "White Board": "L",
    # Clothing
    "Socks": "S", "Handkerchief": "S", "Hand Towel": "S", "Pillow Cover": "S",
    "Cap": "S", "Scarf": "S", "Shorts": "S", "Dupatta": "S", "Lunghi": "S",
    "Gamchha": "S", "Slippers": "S", "Belt": "S", "Tie": "S", "Gloves": "S",
    "Bed Sheet Double": "L", "Blanket Double": "L", "Jacket": "L",
    "Jeans Men": "L", "Jeans Women": "L", "Silk Saree": "L",
    # Home & Kitchen
    "Steel Plate": "S", "Steel Glass": "S", "Steel Bowl": "S", "Steel Spoon": "S",
    "Cutting Board": "S", "Rolling Pin Belan": "S", "Gas Lighter": "S",
    "Matchbox": "S", "Mug": "S", "Broom Phool Jhadu": "S", "Floor Wiper": "S",
    "Scrub Pad": "S", "Cloth Clip": "S", "Hanger": "S", "Roti Box": "S",
    "Tea Strainer": "S", "Water Filter Candle": "S", "Detergent Powder": "S",
    "Phenyl": "S", "Air Freshener": "S", "Agarbatti": "S", "Camphor": "S",
    "Cloth Drying Rope": "S", "Wall Hook": "S", "Dish Wash Bar": "S",
    "Dinner Set": "L", "Tea Set": "L", "Shoe Rack": "L",
    # Personal Care
    "Bath Soap": "S", "Toothpaste": "S", "Toothbrush": "S", "Talcum Powder": "S",
    "Sanitizer": "S", "Shaving Cream": "S", "Lip Balm": "S", "Kajal": "S",
    "Nail Polish": "S", "Nail Cutter": "S", "Comb": "S", "Hair Brush": "S",
    "Cotton Balls": "S", "Earbuds": "S", "Band Aid": "S", "Pain Balm": "S",
    "Mosquito Coil": "S", "Baby Soap": "S", "Baby Powder": "S", "Tissue Paper": "S",
    "Face Mask": "S", "Henna Mehndi": "S", "Rose Water": "S", "Glycerine": "S",
    "Vaseline": "S", "Cold Cream": "S", "Aloe Vera Gel": "S", "Shaving Brush": "S",
    "Perfume": "L",
    # Electronics (phase 2)
    "Air Cooler": "L", "Refrigerator": "L", "Washing Machine": "L",
    "Microwave Oven": "L", "Television": "L", "Air Conditioner": "L",
    "Electric Chimney": "L", "Food Processor": "L", "Vacuum Cleaner": "L",
    "Sewing Machine": "L", "Air Fryer": "L", "Coffee Maker": "L",
    "Water Dispenser": "L", "Inverter": "L", "Solar Panel": "L",
    "CCTV DVR": "L", "Smart Watch": "L", "Night Lamp": "S",
    "Emergency Torch": "S", "Rechargeable Battery": "S",
    "Soldering Iron": "S",
    # Groceries (phase 2)
    "Kabuli Chana": "S", "Black Chana": "S", "Green Moong Whole": "S",
    "Matar White": "S", "Cowpea Lobia": "S", "Kulthi Horse Gram": "S",
    "Rice Flour": "S", "Rava Upma": "S", "Maize Flour": "S",
    "Jowar Flour": "S", "Bajra Flour": "S", "Ragi Flour": "S",
    "Kuttu Atta": "S", "Chilli Flakes": "S", "Amchur Powder": "S",
    "Anardana": "S", "Ajwain": "S", "Methi Seeds": "S", "Saunf": "S",
    "Dalchini Cinnamon": "S", "Brown Sugar": "S", "Mishri": "S",
    "Gud Powder": "S",
    # Stationery (phase 2)
    "Fountain Pen": "M", "Scale Steel": "M", "Instrument Box": "M",
    "Canvas Board": "M", "Glue Gun": "M", "Expanding File": "M",
    "Box File": "M", "Laminating Pouch": "M", "A3 Paper Rim": "M",
    "Photo Paper": "M", "Rubber Stamp": "M", "Date Stamp": "M",
    "Numbering Machine": "L", "Paper Shredder": "L", "Laminator": "L",
    "Binding Machine": "L", "Scientific Calculator": "L",
    "Financial Calculator": "L", "Stopwatch": "M", "Desk Organizer": "M",
    "Pen Stand": "M", "Book Stand": "M", "Reading Lamp": "M",
    "Study Table": "L", "School Desk": "L", "Notice Board": "L",
    "Pin Board": "M", "Ledger Book": "M", "Stock Register": "M",
    "Visitor Book": "M", "Planner": "M", "Stamp Album": "M",
    "Pencil Box": "M",
    # Clothing (phase 2)
    "Anarkali Kurti": "L", "Petticoat": "S", "Georgette Saree": "L",
    "Chiffon Saree": "L", "Banarasi Saree": "L", "Lehenga Choli": "L",
    "Gown": "L", "Blazer Men": "L", "Blazer Women": "L",
    # Home & Kitchen (phase 2)
    "Steel Dabba": "S", "Iron Tawa": "S", "Roti Maker": "L",
    "Flour Sieve": "S", "Grater": "S", "Peeler": "S", "Garlic Press": "S",
    "Lemon Squeezer": "S", "Coconut Scraper": "S", "Knife Sharpener": "S",
    "Scissors Kitchen": "S", "Tongs": "S", "Ladle": "S", "Spatula": "S",
    "Whisk": "S", "Masher": "S", "Strainer": "S", "Colander": "S",
    "Funnel": "S", "Measuring Cups": "S", "Measuring Spoons": "S",
    "Coffee Mug": "S", "Beer Mug": "S", "Snack Box": "S", "Egg Tray": "S",
    "Butter Dish": "S", "Salt Pepper Set": "S", "Oil Dispenser": "S",
    "Vinegar Bottle": "S", "Soap Dispenser": "S", "Toothbrush Holder": "S",
    "Soap Case": "S",
    # Personal Care (phase 2)
    "Handmade Soap": "S", "Liquid Soap": "S", "Baby Wash": "S",
    "Face Scrub": "S", "Face Pack": "S", "Lip Scrub": "S", "Lip Liner": "S",
    "Cotton Pads": "S", "Nail Polish Remover": "S", "Nail File": "S",
    "Cuticle Oil": "S", "Hair Gel": "S", "Mustache Wax": "S",
    "Shaving Gel": "S", "Shaving Foam": "S", "Razor Blade": "S",
    "Disposable Razor": "S", "Electric Shaver": "L", "Body Wash": "S",
    "Shower Gel": "S", "Loofah": "S", "Bath Sponge": "S",
    "Pumice Stone": "S", "Foot Cream": "S", "Foot Scrub": "S",
    "Hand Cream": "S", "Baby Massage Oil": "S", "Baby Lotion": "S",
    "Baby Cream": "S", "Baby Rash Cream": "S", "Diaper Rash Cream": "S",
    "Kids Toothpaste": "S", "Kids Toothbrush": "S", "Mouthwash": "S",
    "Dental Floss": "S", "Tongue Cleaner": "S", "Tooth Powder": "S",
    "Herbal Toothpaste": "S", "Neem Toothpaste": "S",
    "Charcoal Toothpaste": "S", "Sensitive Toothpaste": "S",
    "Whitening Toothpaste": "S", "Neem Face Wash": "S",
    "Charcoal Face Wash": "S", "Aloe Face Wash": "S", "Turmeric Cream": "S",
    "Kumkumadi Oil": "L", "Chandan Powder": "S", "Multani Mitti": "S",
    "Besan Face Pack": "S", "Ubtan Powder": "S", "Body Spray": "S",
    "Prickly Heat Powder": "S", "Antiseptic Cream": "S", "Burn Cream": "S",
    "Itch Cream": "S", "Corn Caps": "S", "Cotton Roll": "S",
    "Gauze Bandage": "S", "Crepe Bandage": "S", "Adhesive Tape": "S",
    "Hydrogen Peroxide": "S", "Panty Liners": "S", "Maternity Pads": "S",
    "Hot Water Bag": "S", "Ice Pack": "S", "BP Monitor": "L",
    "Glucometer": "L", "Pulse Oximeter": "L", "ORS Powder": "S",
    "Glucose Powder": "S", "Protein Powder": "L", "Triphala Powder": "S",
    "Iron Tablets": "S", "Zinc Tablets": "S",
}


def _gen_mesure(cat_id, suffix, default):
    """Unit for a generated variant. Pack sizes are always Packet; for
    groceries the size suffix decides (kg -> Kg, L/ml -> Litre, g -> Packet)."""
    if suffix.startswith("Pack of"):
        return "Packet"
    if cat_id == "CT02":
        if suffix.endswith("kg"):
            return "Kg"
        if suffix.endswith("L") or suffix.endswith("ml"):
            return "Litre"
        if suffix.endswith("g"):
            return "Packet"
    return default


def _seed_generated_products(db):
    """471 extra seed products (P030-P500), deterministic: seeded
    random.Random(42), so every fresh database gets the same catalogue.
    The first 29 products (P001-P029) are NOT touched here. Cost is
    always below the selling price; stock is mostly 5-200 with ~5% low
    stock and ~2% out of stock; groceries/personal-care expiry lands
    3-12 months ahead, other categories keep 2027-12-31 like the
    hand-written seed rows."""
    rng = random.Random(42)
    existing = {r[0] for r in db.execute("SELECT p_name FROM products").fetchall()}
    counts = [79, 79, 79, 78, 78, 78]  # 471 across the 6 categories
    today = date.today()
    rows = []
    next_no = 30
    for pool, want in zip(_GEN_POOLS, counts):
        combos = []
        for base, variants in pool["bases"]:
            for suffix in variants:
                if suffix.startswith("Pack of"):
                    name = "%s (%s)" % (base, suffix)
                else:
                    name = "%s %s" % (base, suffix)
                combos.append((name, _gen_mesure(pool["cat_id"], suffix, pool["mesure"]), base))
        combos = [c for c in combos if c[0] not in existing]
        if len(combos) < want:
            raise RuntimeError(
                "seed pool too small for %s: %d combos, need %d"
                % (pool["cat_name"], len(combos), want)
            )
        rng.shuffle(combos)
        for name, mesure, base in combos[:want]:
            tier = _GEN_TIERS.get(base, "S" if pool["cat_id"] == "CT03" else "M")
            tlo, thi = _TIER_RANGES[pool["cat_id"]][tier]
            ladder = [p for p in _PRICE_LADDER if tlo <= p <= thi]
            sprice = rng.choice(ladder)
            cost = round(sprice * rng.uniform(0.65, 0.85), 2)
            roll = rng.random()
            if roll < 0.05:
                qty = rng.randint(1, 9)
            elif roll < 0.07:
                qty = 0
            else:
                qty = rng.randint(5, 200)
            if pool["expiry"]:
                expiry = (today + timedelta(days=rng.randint(*pool["expiry"]))).isoformat()
            else:
                expiry = "2027-12-31"
            rows.append((
                "P%03d" % next_no, name, pool["cat_id"], pool["cat_name"], qty,
                mesure, cost, sprice, rng.choice(pool["suppliers"]), expiry,
            ))
            existing.add(name)
            next_no += 1
    db.executemany(
        "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, supplier, expiry_date)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        rows,
    )


def _seed_generated_products_phase2(db):
    """500 more seed products (P501-P1000), deterministic: seeded
    random.Random(1042) -- a SEPARATE rng from phase 1, so phase 1
    (Random(42)) is untouched. The pool per category is the phase-1
    leftovers (combos from _GEN_POOLS whose names are not in the DB
    yet) plus every combo from _GEN_POOLS_EXTRA. Same rules as phase 1:
    cost 65-85% of the selling price; stock mostly 5-200 with ~5% low
    and ~2% out of stock; groceries/personal-care expiry 3-12 months
    ahead, other categories keep 2027-12-31 like the hand-written
    seed rows."""
    rng = random.Random(1042)
    existing = {r[0] for r in db.execute("SELECT p_name FROM products").fetchall()}
    counts = [84, 84, 83, 83, 83, 83]  # 500 across the 6 categories
    today = date.today()
    rows = []
    next_no = 501
    for pool, extra, want in zip(_GEN_POOLS, _GEN_POOLS_EXTRA, counts):
        combos = []
        for src in (pool, extra):
            for base, variants in src["bases"]:
                for suffix in variants:
                    if suffix.startswith("Pack of"):
                        name = "%s (%s)" % (base, suffix)
                    else:
                        name = "%s %s" % (base, suffix)
                    combos.append((name, _gen_mesure(src["cat_id"], suffix, src["mesure"]), base))
        combos = [c for c in combos if c[0] not in existing]
        if len(combos) < want:
            raise RuntimeError(
                "seed pool too small for %s (phase 2): %d combos, need %d"
                % (pool["cat_name"], len(combos), want)
            )
        rng.shuffle(combos)
        for name, mesure, base in combos[:want]:
            tier = _GEN_TIERS.get(base, "S" if pool["cat_id"] == "CT03" else "M")
            tlo, thi = _TIER_RANGES[pool["cat_id"]][tier]
            ladder = [p for p in _PRICE_LADDER if tlo <= p <= thi]
            sprice = rng.choice(ladder)
            cost = round(sprice * rng.uniform(0.65, 0.85), 2)
            roll = rng.random()
            if roll < 0.05:
                qty = rng.randint(1, 9)
            elif roll < 0.07:
                qty = 0
            else:
                qty = rng.randint(5, 200)
            if pool["expiry"]:
                expiry = (today + timedelta(days=rng.randint(*pool["expiry"]))).isoformat()
            else:
                expiry = "2027-12-31"
            rows.append((
                "P%03d" % next_no, name, pool["cat_id"], pool["cat_name"], qty,
                mesure, cost, sprice, rng.choice(pool["suppliers"]), expiry,
            ))
            existing.add(name)
            next_no += 1
    db.executemany(
        "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, supplier, expiry_date)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        rows,
    )


def _seed(db):
    """Demo data -- the SAME rows as the static GitHub Pages demo
    (sales-inventory-demo/index.html), so the two demos agree, plus extra
    rows added Nov 2026 (more products, orders, suppliers, employees) --
    the Flask demo now carries a richer dataset than the static demo.
    Products: the first 29 are hand-written (P001-P029); _seed_generated_products
    then adds P030-P500 deterministically (seeded Random(42)), and
    _seed_generated_products_phase2 adds P501-P1000 deterministically
    (seeded Random(1042), phase-2 pools + phase-1 leftovers), for 1000 total."""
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
    _seed_generated_products(db)
    _seed_generated_products_phase2(db)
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
# No login -- the app is open (owner's decision, 1 Dec 2026)
# ---------------------------------------------------------------------------
# The old login system was removed on 1 Dec 2026 at the owner's request, and no
# password login replaces it: every page is open to anyone with the link.
# current_user() keeps working for the rest of the app (roles, activity
# logs, cost-price gating): with no session user it returns the single
# local admin row, so the app behaves as if always signed in as admin.
# Tests still set session["user_id"] to exercise staff/customer views.
def _local_admin_user(db):
    """The single local admin row; created on first use."""
    row = db.execute("SELECT * FROM users WHERE email=?", ("admin@local",)).fetchone()
    if row is not None:
        return row
    db.execute(
        "INSERT INTO users (name, email, role, created_on) VALUES (?,?,?,?)",
        ("Admin", "admin@local", "admin", _today()),
    )
    db.commit()
    return db.execute("SELECT * FROM users WHERE email=?", ("admin@local",)).fetchone()


def current_user():
    """The signed-in user, or None when nobody is signed in. Since Dec
    2026 the app requires a login: there is no silent fallback to the
    admin row any more (the old fallback made everyone an admin)."""
    if "user_id" in session:
        return get_db().execute(
            "SELECT id, name, email, phone, role, created_on FROM users WHERE id=?", (session["user_id"],)
        ).fetchone()
    return None


def _norm_phone(raw):
    """Last 10 digits of a phone number, or "" when it is not a valid
    10-digit Indian mobile. Normalising both sides lets an order stored
    as "+91 98765 43210" match a login of "9876543210"."""
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) > 10:
        digits = digits[-10:]
    return digits if len(digits) == 10 else ""


def _valid_emp_phone(raw):
    """Cleaned 10-digit Indian mobile, or "" when invalid.

    Accepts spaces/dashes and an optional leading +91, 91 or 0, then
    requires exactly 10 digits starting with 6-9. Used by the Employee
    Details form: an employee is only added with a real mobile number.
    """
    digits = "".join(ch for ch in (raw or "") if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10:
        return ""
    return digits if digits[0] in "6789" else ""


def _customer_phone():
    """Normalised phone of the signed-in customer, else None."""
    u = current_user()
    if not u or u["role"] != "customer":
        return None
    return _norm_phone(u["phone"] or "")


def _order_is_mine(order_phone):
    """True when a customer_orders phone_no belongs to the signed-in
    customer. Never True for staff/admin (they see all orders)."""
    ph = _customer_phone()
    return bool(ph) and _norm_phone(order_phone) == ph


def _customer_orders(db):
    """customer_orders rows visible to the signed-in user: a customer
    sees only their own phone's orders; staff/admin see all."""
    rows = db.execute(
        "SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC"
    ).fetchall()
    ph = _customer_phone()
    if ph is None:
        return rows
    return [r for r in rows if _norm_phone(r["phone_no"]) == ph]


@app.before_request
def _require_login():
    """Login enforcement (Dec 2026). Anonymous users may reach only the
    login / register / logout pages, the language toggle and static
    files; everything else redirects to /login. A signed-in customer
    may reach only their own pages (home, orders, invoices, their
    bills, products browse, profile); every other page flashes and
    sends them home. Staff and admin are unrestricted here — their
    limits (no deletes, no cost prices, admin-only pages) are enforced
    by can_delete/can_see_cost/@admin_required as before."""
    path = request.path
    if (
        path in ("/login", "/register", "/logout")
        # Static files are public -- EXCEPT the Aadhar folder: Aadhar
        # cards are ID documents and must only reach logged-in
        # admin/shopkeeper users, via /employees/aadhar/<empid>.
        or (path.startswith("/static/") and not path.startswith("/static/emp_aadhar/"))
        or path in ("/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png")
        or path.startswith("/lang/")
    ):
        return None
    user = current_user()
    if user is None:
        return redirect(url_for("login"))
    if user["role"] == "customer":
        if path in ("/", "/orders", "/invoices", "/products", "/profile") or path.startswith("/invoice/"):
            if request.method == "POST" and path != "/profile" and not (
                path.startswith("/invoice/") and path.endswith("/email")
            ):
                # Customers never place orders or add products. (Emailing
                # their own invoice is allowed -- ownership is checked
                # again inside the route.)
                flash("That action is not allowed for your account.", "error")
                return redirect(url_for("home"))
            return None
        flash("That page is not available for your account.", "error")
        return redirect(url_for("home"))
    return None


# ---------------------------------------------------------------------------
# Templates (single-file app: layout + pages, same pattern as the Airline app)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Interface language (Hindi / English toggle) -- feature 6
# ---------------------------------------------------------------------------
# Sidebar / topbar / page-foot strings go through t() inside the LAYOUT
# template. Longer page content goes through _i18n_body(): exact-fragment
# replacement applied in page() when the session language is Hindi.
# Fragments are written with their surrounding HTML context (<th>, <h3>,
# <div class="lbl">, ...) so they can never match a URL, an element id,
# a CSS class or a JS variable. Long-form content (invoice text,
# descriptions, flash messages, product names) stays English.
I18N = {
    "en": {
        "dashboard": "Dashboard", "new_sale": "New Sale", "billing": "Billing", "sales_history": "Sales History",
        "invoices": "Invoices", "returns": "Returns & Refunds", "products": "Products",
        "categories": "Categories", "stock_alerts": "Stock Alerts", "stock_audit": "Stock Audit", "reorder": "Reorder List", "scan_add": "Scan & Add", "all_orders": "All Orders", "my_orders": "My Orders",
        "deliveries": "Deliveries", "customers": "Customers", "suppliers": "Suppliers",
        "employees": "Employees", "attendance": "Attendance", "purchase": "Purchase", "supplier_orders": "Supplier Orders",
        "shop_expenses": "Shop Expenses", "reports": "Reports & Analytics",
        "notifications": "Notifications", "user_management": "User Management",
        "profile": "Profile", "database_backup": "Database Backup", "settings": "Settings",
        "search": "Search", "search_ph": "Search products, orders\u2026",
        "assistant": "AI Assistant",
        "send_offers": "Send Offers", "email_log": "Email Log",
        "toggle_theme": "Toggle dark mode",
        "lang_toggle": "Switch language",
        "sec_sales": "SALES", "sec_inventory": "INVENTORY", "sec_orders": "ORDERS",
        "sec_people": "PEOPLE", "sec_purchases": "PURCHASES", "sec_insight": "INSIGHT",
        "sec_settings": "SETTINGS",
        "page_foot": "Sales and Inventory Management System \u2014 Flask + SQLite cross-platform version (original: VB.NET WinForms + SQL Server Express).",
    },
    "hi": {
        "dashboard": "\u0921\u0948\u0936\u092c\u094b\u0930\u094d\u0921", "new_sale": "\u0928\u0908 \u092c\u093f\u0915\u094d\u0930\u0940", "billing": "\u092c\u093f\u0932\u093f\u0902\u0917", "sales_history": "\u092c\u093f\u0915\u094d\u0930\u0940 \u0907\u0924\u093f\u0939\u093e\u0938",
        "invoices": "\u092c\u093f\u0932", "returns": "\u0935\u093e\u092a\u0938\u0940 \u0914\u0930 \u0930\u093f\u092b\u0902\u0921", "products": "\u0909\u0924\u094d\u092a\u093e\u0926",
        "categories": "\u0936\u094d\u0930\u0947\u0923\u093f\u092f\u093e\u0901", "stock_alerts": "\u0938\u094d\u091f\u0949\u0915 \u091a\u0947\u0924\u093e\u0935\u0928\u0940", "stock_audit": "\u0938\u094d\u091f\u0949\u0915 \u0911\u0921\u093f\u091f", "reorder": "\u092b\u093f\u0930 \u0938\u0947 \u092e\u0901\u0917\u093e\u090f\u0901", "scan_add": "\u0938\u094d\u0915\u0948\u0928 \u0914\u0930 \u091c\u094b\u0921\u093c\u0947\u0902", "all_orders": "\u0938\u092d\u0940 \u0911\u0930\u094d\u0921\u0930", "my_orders": "मेरे ऑर्डर",
        "deliveries": "\u0921\u093f\u0932\u0940\u0935\u0930\u0940", "customers": "\u0917\u094d\u0930\u093e\u0939\u0915", "suppliers": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e",
        "employees": "\u0915\u0930\u094d\u092e\u091a\u093e\u0930\u0940", "attendance": "\u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f", "purchase": "\u0916\u0930\u0940\u0926", "supplier_orders": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e \u0911\u0930\u094d\u0921\u0930",
        "shop_expenses": "\u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a", "reports": "\u0930\u093f\u092a\u094b\u0930\u094d\u091f \u0914\u0930 \u0935\u093f\u0936\u094d\u0932\u0947\u0937\u0923",
        "notifications": "\u0938\u0942\u091a\u0928\u093e\u090f\u0901", "user_management": "\u0909\u092a\u092f\u094b\u0917\u0915\u0930\u094d\u0924\u093e \u092a\u094d\u0930\u092c\u0902\u0927\u0928",
        "profile": "\u092a\u094d\u0930\u094b\u092b\u093c\u093e\u0907\u0932", "database_backup": "\u0921\u0947\u091f\u093e\u092c\u0947\u0938 \u092c\u0948\u0915\u0905\u092a", "settings": "\u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938",
        "search": "\u0916\u094b\u091c", "search_ph": "\u0909\u0924\u094d\u092a\u093e\u0926, \u0911\u0930\u094d\u0921\u0930 \u0916\u094b\u091c\u0947\u0902\u2026",
        "assistant": "\u090f\u0906\u0908 \u0938\u0939\u093e\u092f\u0915",
        "send_offers": "ऑफर भेजें", "email_log": "ईमेल लॉग",
        "toggle_theme": "\u0921\u093e\u0930\u094d\u0915 \u092e\u094b\u0921 \u092c\u0926\u0932\u0947\u0902",
        "lang_toggle": "\u092d\u093e\u0937\u093e \u092c\u0926\u0932\u0947\u0902",
        "sec_sales": "\u092c\u093f\u0915\u094d\u0930\u0940", "sec_inventory": "\u0938\u094d\u091f\u0949\u0915", "sec_orders": "\u0911\u0930\u094d\u0921\u0930",
        "sec_people": "\u0932\u094b\u0917", "sec_purchases": "\u0916\u0930\u0940\u0926", "sec_insight": "\u091c\u093e\u0928\u0915\u093e\u0930\u0940",
        "sec_settings": "\u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938",
        "page_foot": "\u0938\u0947\u0932\u094d\u0938 \u0914\u0930 \u0907\u0928\u0935\u0947\u0902\u091f\u0930\u0940 \u092a\u094d\u0930\u092c\u0902\u0927\u0928 \u092a\u094d\u0930\u0923\u093e\u0932\u0940 \u2014 Flask + SQLite \u0915\u094d\u0930\u0949\u0938-\u092a\u094d\u0932\u0947\u091f\u092b\u0949\u0930\u094d\u092e \u0938\u0902\u0938\u094d\u0915\u0930\u0923 (\u092e\u0942\u0932: VB.NET WinForms + SQL Server Express)\u0964",
    },
}


def t(key):
    """Interface translation for the current session language (en/hi)."""
    lang = session.get("lang", "en")
    table = I18N.get(lang, I18N["en"])
    return table.get(key, I18N["en"].get(key, key))


_TITLE_HI = {
    "Dashboard": "\u0921\u0948\u0936\u092c\u094b\u0930\u094d\u0921",
    "Log in": "लॉग इन",
    "Create a Customer Account": "ग्राहक खाता बनाएं",
    "AI Assistant": "\u090f\u0906\u0908 \u0938\u0939\u093e\u092f\u0915",
    "Category Details": "\u0936\u094d\u0930\u0947\u0923\u0940 \u0935\u093f\u0935\u0930\u0923",
    "Categories": "\u0936\u094d\u0930\u0947\u0923\u093f\u092f\u093e\u0901",
    "Products": "\u0909\u0924\u094d\u092a\u093e\u0926",
    "Product Labels": "\u0909\u0924\u094d\u092a\u093e\u0926 \u0932\u0947\u092c\u0932",
    "Low-Stock Labels": "\u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u0932\u0947\u092c\u0932",
    "Edit Product": "\u0909\u0924\u094d\u092a\u093e\u0926 \u092c\u0926\u0932\u0947\u0902",
    "Suppliers": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e",
    "Supplier Details": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e \u0935\u093f\u0935\u0930\u0923",
    "Employees": "\u0915\u0930\u094d\u092e\u091a\u093e\u0930\u0940",
    "Orders": "\u0911\u0930\u094d\u0921\u0930",
    "All Orders": "\u0938\u092d\u0940 \u0911\u0930\u094d\u0921\u0930",
    "Supplier Orders": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e \u0911\u0930\u094d\u0921\u0930",
    "Deliveries": "\u0921\u093f\u0932\u0940\u0935\u0930\u0940",
    "Purchase": "\u0916\u0930\u0940\u0926",
    "Search": "\u0916\u094b\u091c",
    "Invoices": "\u092c\u093f\u0932",
    "Invoice": "\u092c\u093f\u0932",
    "Returns & Refunds": "\u0935\u093e\u092a\u0938\u0940 \u0914\u0930 \u0930\u093f\u092b\u0902\u0921",
    "Reports": "\u0930\u093f\u092a\u094b\u0930\u094d\u091f",
    "Reports & Analytics": "\u0930\u093f\u092a\u094b\u0930\u094d\u091f \u0914\u0930 \u0935\u093f\u0936\u094d\u0932\u0947\u0937\u0923",
    "GST Summary": "\u091c\u0940\u090f\u0938\u091f\u0940 \u0938\u093e\u0930\u093e\u0902\u0936",
    "Shop Expenses": "\u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a",
    "Customers": "\u0917\u094d\u0930\u093e\u0939\u0915",
    "Customer Details": "\u0917\u094d\u0930\u093e\u0939\u0915 \u0935\u093f\u0935\u0930\u0923",
    "Notifications": "\u0938\u0942\u091a\u0928\u093e\u090f\u0901",
    "Stock Alerts": "\u0938\u094d\u091f\u0949\u0915 \u091a\u0947\u0924\u093e\u0935\u0928\u0940",
    "Activity": "\u0917\u0924\u093f\u0935\u093f\u0927\u093f",
    "Stock History": "\u0938\u094d\u091f\u0949\u0915 \u0907\u0924\u093f\u0939\u093e\u0938",
    "User Management": "\u0909\u092a\u092f\u094b\u0917\u0915\u0930\u094d\u0924\u093e \u092a\u094d\u0930\u092c\u0902\u0927\u0928",
    "Users": "\u0909\u092a\u092f\u094b\u0917\u0915\u0930\u094d\u0924\u093e",
    "Profile": "\u092a\u094d\u0930\u094b\u092b\u093c\u093e\u0907\u0932",
    "Backup": "\u092c\u0948\u0915\u0905\u092a",
    "Settings": "\u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938",
    "Stock Audit": "\u0938\u094d\u091f\u0949\u0915 \u0911\u0921\u093f\u091f",
    "New Sale": "\u0928\u0908 \u092c\u093f\u0915\u094d\u0930\u0940",
    "Billing": "\u092c\u093f\u0932\u093f\u0902\u0917",
}

_BODY_HI = {
    "<h2>Dashboard</h2>": "<h2>\u0921\u0948\u0936\u092c\u094b\u0930\u094d\u0921</h2>",
    "<h2>Billing</h2>": "<h2>\u092c\u093f\u0932\u093f\u0902\u0917</h2>",
    "<h3>1. Customer</h3>": "<h3>1. \u0917\u094d\u0930\u093e\u0939\u0915</h3>",
    "<h3>2. Add Products</h3>": "<h3>2. \u0909\u0924\u094d\u092a\u093e\u0926 \u091c\u094b\u0921\u093c\u0947\u0902</h3>",
    "<h3>3. Bill Summary</h3>": "<h3>3. \u092c\u093f\u0932 \u0938\u093e\u0930\u093e\u0902\u0936</h3>",
    "UPI ID Settings mein daalein \u2014 QR dikhane ke liye.": "QR \u0926\u093f\u0916\u093e\u0928\u0947 \u0915\u0947 \u0932\u093f\u090f Settings \u092e\u0947\u0902 UPI ID \u0921\u093e\u0932\u0947\u0902\u0964",
    ">Generate Bill</button>": ">\u092c\u093f\u0932 \u092c\u0928\u093e\u090f\u0902</button>",
    "<h3>Next 7 days estimate</h3>": "<h3>\u0905\u0917\u0932\u0947 7 \u0926\u093f\u0928 \u0915\u093e \u0905\u0928\u0941\u092e\u093e\u0928</h3>",
    "Based on the last 30 days\u2019 average daily revenue of": "\u092a\u093f\u091b\u0932\u0947 30 \u0926\u093f\u0928 \u0915\u0940 \u0914\u0938\u0924 \u0926\u0948\u0928\u093f\u0915 \u0915\u092e\u093e\u0908",
    "An estimate from past sales \u2014 not a guarantee.": "\u092a\u093f\u091b\u0932\u0940 \u092c\u093f\u0915\u094d\u0930\u0940 \u0915\u0947 \u0906\u0927\u093e\u0930 \u092a\u0930 \u090f\u0915 \u0905\u0928\u0941\u092e\u093e\u0928, \u0917\u093e\u0930\u0902\u091f\u0940 \u0928\u0939\u0940\u0902\u0964",
    "No delivered sales in the last 30 days \u2014 nothing to estimate from yet.": "पिछले 30 दिन में कोई डिलीवर बिक्री नहीं — अभी अनुमान के लिए कुछ नहीं।",
    # --- dashboard KPI labels ---
    '<div class="lbl">Today Sales</div>': '<div class="lbl">\u0906\u091c \u0915\u0940 \u092c\u093f\u0915\u094d\u0930\u0940</div>',
    "Today&apos;s Revenue": "\u0906\u091c \u0915\u0940 \u0915\u092e\u093e\u0908",
    '<div class="lbl">Total Expenses</div>': '<div class="lbl">\u0915\u0941\u0932 \u0916\u0930\u094d\u091a</div>',
    '<div class="lbl">Sales Growth</div>': '<div class="lbl">\u092c\u093f\u0915\u094d\u0930\u0940 \u0935\u0943\u0926\u094d\u0927\u093f</div>',
    '<div class="lbl">Items Out of Stock</div>': '<div class="lbl">\u0938\u094d\u091f\u0949\u0915 \u0916\u0924\u094d\u092e</div>',
    "low stock (&lt; 10)": "\u0915\u092e \u0938\u094d\u091f\u0949\u0915 (&lt; 10)",
    '<div class="lbl">Total Revenue (Delivered)</div>': '<div class="lbl">\u0915\u0941\u0932 \u0915\u092e\u093e\u0908 (\u0921\u093f\u0932\u0940\u0935\u0930)</div>',
    '<div class="lbl">Revenue (Delivered)</div>': '<div class="lbl">\u0915\u092e\u093e\u0908 (\u0921\u093f\u0932\u0940\u0935\u0930)</div>',
    "delivered orders": "\u0921\u093f\u0932\u0940\u0935\u0930 \u0911\u0930\u094d\u0921\u0930",
    '<div class="lbl">Profit</div>': '<div class="lbl">\u0932\u093e\u092d</div>',
    "Revenue minus cost price": "\u0915\u092e\u093e\u0908 \u0918\u091f\u093e \u0932\u093e\u0917\u0924",
    "Revenue minus cost and shop expenses": "\u0915\u092e\u093e\u0908 \u0918\u091f\u093e \u0932\u093e\u0917\u0924 \u0914\u0930 \u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a",
    '<div class="lbl">Pending Orders</div>': '<div class="lbl">\u092c\u093e\u0915\u0940 \u0911\u0930\u094d\u0921\u0930</div>',
    "Awaiting delivery": "\u0921\u093f\u0932\u0940\u0935\u0930\u0940 \u092c\u093e\u0915\u0940",
    '<div class="lbl">Low Stock Alerts</div>': '<div class="lbl">\u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u091a\u0947\u0924\u093e\u0935\u0928\u0940</div>',
    "expiring within 30 days": "30 \u0926\u093f\u0928 \u092e\u0947\u0902 \u090f\u0915\u094d\u0938\u092a\u093e\u092f\u0930",
    "Overview of your shop": "\u0906\u092a\u0915\u0940 \u0926\u0941\u0915\u093e\u0928 \u0915\u093e \u0938\u093e\u0930\u093e\u0902\u0936",
    "products &middot;": "\u0909\u0924\u094d\u092a\u093e\u0926 &middot;",
    "customers &middot;": "\u0917\u094d\u0930\u093e\u0939\u0915 &middot;",
    "categories &middot;": "\u0936\u094d\u0930\u0947\u0923\u093f\u092f\u093e\u0901 &middot;",
    "suppliers.": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e\u0964",
    # --- dashboard quick actions ---
    "New Customer": "\u0928\u092f\u093e \u0917\u094d\u0930\u093e\u0939\u0915",
    "Make Sale": "\u092c\u093f\u0915\u094d\u0930\u0940 \u0915\u0930\u0947\u0902",
    "Sales History": "\u092c\u093f\u0915\u094d\u0930\u0940 \u0907\u0924\u093f\u0939\u093e\u0938",
    "Post Payments": "\u092d\u0941\u0917\u0924\u093e\u0928 \u0926\u0930\u094d\u091c \u0915\u0930\u0947\u0902",
    "Vendors Ledger": "\u0935\u093f\u0915\u094d\u0930\u0947\u0924\u093e \u0916\u093e\u0924\u093e",
    "Purchase History": "\u0916\u0930\u0940\u0926 \u0907\u0924\u093f\u0939\u093e\u0938",
    "Cash Book": "\u0930\u094b\u0915\u0921 \u092c\u0939\u0940",
    # --- dashboard sections ---
    "<h3>Order Analysis</h3>": "<h3>\u0911\u0930\u094d\u0921\u0930 \u0935\u093f\u0936\u094d\u0932\u0947\u0937\u0923</h3>",
    "<h3>Next Best Actions</h3>": "<h3>\u0905\u0917\u0932\u0947 \u0938\u092c\u0938\u0947 \u0905\u091a\u094d\u091b\u0947 \u0915\u0926\u092e</h3>",
    "<h3>Total Revenue vs Expenses</h3>": "<h3>\u0915\u0941\u0932 \u0915\u092e\u093e\u0908 \u092c\u0928\u093e\u092e \u0916\u0930\u094d\u091a</h3>",
    "<h3>Stock by Category</h3>": "<h3>\u0936\u094d\u0930\u0947\u0923\u0940 \u0915\u0947 \u0939\u093f\u0938\u093e\u092c \u0938\u0947 \u0938\u094d\u091f\u0949\u0915</h3>",
    "<h3>Product Performance</h3>": "<h3>\u0909\u0924\u094d\u092a\u093e\u0926 \u092a\u094d\u0930\u0926\u0930\u094d\u0936\u0928</h3>",
    "<h3>Stock Level</h3>": "<h3>\u0938\u094d\u091f\u0949\u0915 \u0938\u094d\u0924\u0930</h3>",
    "Sell-through": "\u092c\u093f\u0915\u094d\u0930\u0940 \u0926\u0930",
    "units sold of": "\u0907\u0915\u093e\u0907\u092f\u093e\u0901 \u092c\u093f\u0915\u0940\u0902, \u0915\u0941\u0932",
    "(sold + on hand)": "(\u092c\u093f\u0915\u0940\u0902 + \u0939\u093e\u0925 \u092e\u0947\u0902)",
    "<h3>Order Queue \u2014 Fulfilment Follow-up</h3>": "<h3>\u0911\u0930\u094d\u0921\u0930 \u0915\u0924\u093e\u0930 \u2014 \u0921\u093f\u0932\u0940\u0935\u0930\u0940 \u092b\u0949\u0932\u094b-\u0905\u092a</h3>",
    "Click a row for order details. Filter by status.": "\u0935\u093f\u0935\u0930\u0923 \u0915\u0947 \u0932\u093f\u090f \u092a\u0902\u0915\u094d\u0924\u093f \u092a\u0930 \u0915\u094d\u0932\u093f\u0915 \u0915\u0930\u0947\u0902\u0964 \u0938\u094d\u0925\u093f\u0924\u093f \u0938\u0947 \u091b\u093e\u0901\u091f\u0947\u0902\u0964",
    "<h3>Track New Shipment</h3>": "<h3>\u0928\u0908 \u0916\u0947\u092a \u091f\u094d\u0930\u0948\u0915 \u0915\u0930\u0947\u0902</h3>",
    "No deliveries yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0921\u093f\u0932\u0940\u0935\u0930\u0940 \u0928\u0939\u0940\u0902\u0964",
    "<h3>Recent Activities</h3>": "<h3>\u0939\u093e\u0932 \u0915\u0940 \u0917\u0924\u093f\u0935\u093f\u0927\u093f\u092f\u093e\u0901</h3>",
    "No activity logged yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0917\u0924\u093f\u0935\u093f\u0927\u093f \u0928\u0939\u0940\u0902\u0964",
    "<h3>Top Sellers</h3>": "<h3>\u0938\u092c\u0938\u0947 \u091c\u094d\u092f\u093e\u0926\u093e \u092c\u093f\u0915\u0928\u0947 \u0935\u093e\u0932\u0947</h3>",
    "<h3>Order Status</h3>": "<h3>\u0911\u0930\u094d\u0921\u0930 \u0938\u094d\u0925\u093f\u0924\u093f</h3>",
    "<h3>Revenue Split</h3>": "<h3>\u0915\u092e\u093e\u0908 \u0915\u093e \u092c\u0901\u091f\u0935\u093e\u0930\u093e</h3>",
    "<h3>Stock Alerts</h3>": "<h3>\u0938\u094d\u091f\u0949\u0915 \u091a\u0947\u0924\u093e\u0935\u0928\u0940</h3>",
    "No low-stock items.": "\u0915\u094b\u0908 \u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u0928\u0939\u0940\u0902\u0964",
    "No sales yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u092c\u093f\u0915\u094d\u0930\u0940 \u0928\u0939\u0940\u0902\u0964",
    "No revenue yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0915\u092e\u093e\u0908 \u0928\u0939\u0940\u0902\u0964",
    "No orders this month.": "\u0907\u0938 \u092e\u0939\u0940\u0928\u0947 \u0915\u094b\u0908 \u0911\u0930\u094d\u0921\u0930 \u0928\u0939\u0940\u0902\u0964",
    "No orders yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0911\u0930\u094d\u0921\u0930 \u0928\u0939\u0940\u0902\u0964",
    "<h3>Customers Balance \u2014 This Month</h3>": "<h3>\u0917\u094d\u0930\u093e\u0939\u0915 \u092c\u0915\u093e\u092f\u093e \u2014 \u0907\u0938 \u092e\u0939\u0940\u0928\u0947</h3>",
    "<h3>Top Selling Products \u2014 This Year</h3>": "<h3>\u0938\u092c\u0938\u0947 \u091c\u094d\u092f\u093e\u0926\u093e \u092c\u093f\u0915\u0928\u0947 \u0935\u093e\u0932\u0947 \u0909\u0924\u094d\u092a\u093e\u0926 \u2014 \u0907\u0938 \u0938\u093e\u0932</h3>",
    "<h3>Recent Customer Orders</h3>": "<h3>\u0939\u093e\u0932 \u0915\u0947 \u0917\u094d\u0930\u093e\u0939\u0915 \u0911\u0930\u094d\u0921\u0930</h3>",
    "<h3>Low Stock Alerts</h3>": "<h3>\u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u091a\u0947\u0924\u093e\u0935\u0928\u0940</h3>",
    "No low-stock items. All good.": "\u0915\u094b\u0908 \u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u0928\u0939\u0940\u0902\u0964 \u0938\u092c \u0920\u0940\u0915 \u0939\u0948\u0964",
    "No pending orders \u2014 everything is delivered.": "\u0915\u094b\u0908 \u092c\u093e\u0915\u0940 \u0911\u0930\u094d\u0921\u0930 \u0928\u0939\u0940\u0902 \u2014 \u0938\u092c \u0921\u093f\u0932\u0940\u0935\u0930 \u0939\u094b \u0917\u092f\u093e\u0964",
    # --- dashboard insights / chips ---
    "product(s) expire within 30 days": "\u0909\u0924\u094d\u092a\u093e\u0926 30 \u0926\u093f\u0928 \u092e\u0947\u0902 \u090f\u0915\u094d\u0938\u092a\u093e\u092f\u0930 \u0939\u094b\u0902\u0917\u0947",
    "goes first": "\u092a\u0939\u0932\u0947 \u090f\u0915\u094d\u0938\u092a\u093e\u092f\u0930 \u0939\u094b\u0917\u093e",
    "\u2014 reorder from": "\u2014 \u092b\u093f\u0930 \u0938\u0947 \u092e\u0901\u0917\u0935\u093e\u090f\u0902",
    "order(s) still pending delivery": "\u0911\u0930\u094d\u0921\u0930 \u0921\u093f\u0932\u0940\u0935\u0930\u0940 \u0915\u0947 \u0932\u093f\u090f \u092c\u093e\u0915\u0940",
    "earliest due": "\u0938\u092c\u0938\u0947 \u092a\u0939\u0932\u0947 \u0926\u0947\u092f",
    "Best seller:": "\u0938\u092c\u0938\u0947 \u091c\u094d\u092f\u093e\u0926\u093e \u092c\u093f\u0915\u0928\u0947 \u0935\u093e\u0932\u093e:",
    " sold</span>": " \u092c\u093f\u0915\u0947</span>",
    "sold, ": "\u092c\u093f\u0915\u0947, ",
    " revenue.": " \u0915\u092e\u093e\u0908\u0964",
    "No alerts right now.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u091a\u0947\u0924\u093e\u0935\u0928\u0940 \u0928\u0939\u0940\u0902\u0964",
    "New this week": "\u0907\u0938 \u0939\u092b\u094d\u0924\u0947 \u0928\u092f\u093e",
    "vs prev 7 days": "\u092a\u093f\u091b\u0932\u0947 7 \u0926\u093f\u0928 \u0938\u0947",
    "Revenue vs previous 7 days": "\u092a\u093f\u091b\u0932\u0947 7 \u0926\u093f\u0928 \u0915\u0940 \u0915\u092e\u093e\u0908 \u0938\u0947",
    "No sales in the previous 7 days": "\u092a\u093f\u091b\u0932\u0947 7 \u0926\u093f\u0928 \u092e\u0947\u0902 \u0915\u094b\u0908 \u092c\u093f\u0915\u094d\u0930\u0940 \u0928\u0939\u0940\u0902",
    # --- stock pills / status badges ---
    "In stock</span>": "\u0938\u094d\u091f\u0949\u0915 \u092e\u0947\u0902</span>",
    "In stock ": "\u0938\u094d\u091f\u0949\u0915 \u092e\u0947\u0902 ",
    "Low stock</span>": "\u0915\u092e \u0938\u094d\u091f\u0949\u0915</span>",
    "Low stock ": "\u0915\u092e \u0938\u094d\u091f\u0949\u0915 ",
    "Out of stock</span>": "\u0938\u094d\u091f\u0949\u0915 \u0916\u0924\u094d\u092e</span>",
    "Out of stock ": "\u0938\u094d\u091f\u0949\u0915 \u0916\u0924\u094d\u092e ",
    "Delivered": "\u0921\u093f\u0932\u0940\u0935\u0930",
    "Packed": "\u092a\u0948\u0915\u094d\u0921",
    "Out for delivery": "\u0921\u093f\u0932\u0940\u0935\u0930\u0940 \u0915\u0947 \u0932\u093f\u090f \u0928\u093f\u0915\u0932\u093e",
    "Received": "\u092a\u094d\u0930\u093e\u092a\u094d\u0924",
    "Pending": "\u092c\u093e\u0915\u0940",
    # --- table headers (context-wrapped) ---
    "<th>Order</th>": "<th>\u0911\u0930\u094d\u0921\u0930</th>",
    "<th>Customer</th>": "<th>\u0917\u094d\u0930\u093e\u0939\u0915</th>",
    "<th>Product</th>": "<th>\u0909\u0924\u094d\u092a\u093e\u0926</th>",
    "<th class='num'>Qty</th>": "<th class='num'>\u092e\u093e\u0924\u094d\u0930\u093e</th>",
    "<th>Qty</th>": "<th>\u092e\u093e\u0924\u094d\u0930\u093e</th>",
    "<th class='num'>Total</th>": "<th class='num'>\u0915\u0941\u0932</th>",
    "<th>Total</th>": "<th>\u0915\u0941\u0932</th>",
    "<th>Delivery</th>": "<th>\u0921\u093f\u0932\u0940\u0935\u0930\u0940</th>",
    "<th>Status</th>": "<th>\u0938\u094d\u0925\u093f\u0924\u093f</th>",
    "<th>Date</th>": "<th>\u0924\u093e\u0930\u0940\u0916</th>",
    "<th>User</th>": "<th>\u0909\u092a\u092f\u094b\u0917\u0915\u0930\u094d\u0924\u093e</th>",
    "<th>Action</th>": "<th>\u0915\u093e\u0930\u094d\u0930\u0935\u093e\u0908</th>",
    "<th>Detail</th>": "<th>\u0935\u093f\u0935\u0930\u0923</th>",
    "<th class='num'>Orders</th>": "<th class='num'>\u0911\u0930\u094d\u0921\u0930</th>",
    "<th class='num'>Paid</th>": "<th class='num'>\u092d\u0941\u0917\u0924\u093e\u0928</th>",
    "<th class='num'>Balance Due</th>": "<th class='num'>\u092c\u0915\u093e\u092f\u093e</th>",
    "<th class='num'>Sold</th>": "<th class='num'>\u092c\u093f\u0915\u0947</th>",
    "<th class='num'>Revenue</th>": "<th class='num'>\u0915\u092e\u093e\u0908</th>",
    "<th class='num'>On Hand</th>": "<th class='num'>\u0939\u093e\u0925 \u092e\u0947\u0902</th>",
    "<th>Category</th>": "<th>\u0936\u094d\u0930\u0947\u0923\u0940</th>",
    "<th class='num'>Stock</th>": "<th class='num'>\u0938\u094d\u091f\u0949\u0915</th>",
    "<th>Stock</th>": "<th>\u0938\u094d\u091f\u0949\u0915</th>",
    "<th>Supplier</th>": "<th>\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e</th>",
    "<th>Expiry</th>": "<th>\u090f\u0915\u094d\u0938\u092a\u093e\u092f\u0930\u0940</th>",
    "<th>Price</th>": "<th>\u0915\u0940\u092e\u0924</th>",
    "<th>Unit</th>": "<th>\u0907\u0915\u093e\u0908</th>",
    "<th>ID</th>": "<th>\u0906\u0908\u0921\u0940</th>",
    "<th>Products</th>": "<th>\u0909\u0924\u094d\u092a\u093e\u0926</th>",
    "<th>Reason</th>": "<th>\u0915\u093e\u0930\u0923</th>",
    "<th>Refund</th>": "<th>\u0930\u093f\u092b\u0902\u0921</th>",
    "<th>By</th>": "<th>\u0915\u093f\u0938\u0928\u0947</th>",
    "<th class='num'>Amount</th>": "<th class='num'>\u0930\u093e\u0936\u093f</th>",
    "<th>Amount</th>": "<th>\u0930\u093e\u0936\u093f</th>",
    "<th>Month</th>": "<th>\u092e\u0939\u0940\u0928\u093e</th>",
    "<th class='num'>Cash In (Revenue)</th>": "<th class='num'>\u0928\u0915\u0926 \u0906\u092f\u093e (\u0915\u092e\u093e\u0908)</th>",
    "<th class='num'>Cash Out (Purchases)</th>": "<th class='num'>\u0928\u0915\u0926 \u0917\u092f\u093e (\u0916\u0930\u0940\u0926)</th>",
    "<th class='num'>Shop Expenses</th>": "<th class='num'>\u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a</th>",
    "<th class='num'>Net</th>": "<th class='num'>\u0936\u0941\u0926\u094d\u0927</th>",
    "<th class='num'>Taxable Value</th>": "<th class='num'>\u0915\u0930 \u092f\u094b\u0917\u094d\u092f \u092e\u0942\u0932\u094d\u092f</th>",
    "<th class='num'>Total GST</th>": "<th class='num'>\u0915\u0941\u0932 GST</th>",
    "<th>Code</th>": "<th>\u0915\u094b\u0921</th>",
    "<th class='num'>Selling Price</th>": "<th class='num'>\u092c\u093f\u0915\u094d\u0930\u0940 \u092e\u0942\u0932\u094d\u092f</th>",
    "<th class='num'>Cost Price</th>": "<th class='num'>\u0932\u093e\u0917\u0924 \u092e\u0942\u0932\u094d\u092f</th>",
    "<th>Barcode / QR</th>": "<th>\u092c\u093e\u0930\u0915\u094b\u0921 / QR</th>",
    "<th class='num'>Units Sold</th>": "<th class='num'>\u092c\u093f\u0915\u0940 \u0907\u0915\u093e\u0907\u092f\u093e\u0901</th>",
    "<th class='num'>Cost</th>": "<th class='num'>\u0932\u093e\u0917\u0924</th>",
    "<th class='num'>Gross Profit</th>": "<th class='num'>\u0938\u0915\u0932 \u0932\u093e\u092d</th>",
    "<th class='num'>Purchases</th>": "<th class='num'>\u0916\u0930\u0940\u0926</th>",
    "<th class='num'>Shop Exp.</th>": "<th class='num'>\u0926\u0941\u0915\u093e\u0928 \u0916\u0930\u094d\u091a</th>",
    "<th class='num'>Net Profit</th>": "<th class='num'>\u0936\u0941\u0926\u094d\u0927 \u0932\u093e\u092d</th>",
    "<b>Total</b>": "<b>\u0915\u0941\u0932</b>",
    "<th>Note</th>": "<th>\u091f\u093f\u092a\u094d\u092a\u0923\u0940</th>",
    # --- products page ---
    "<h2>Product Details</h2>": "<h2>\u0909\u0924\u094d\u092a\u093e\u0926 \u0935\u093f\u0935\u0930\u0923</h2>",
    "Products, price and stock. Click a row for details. Add a product, or update stock from Purchase.": "\u0909\u0924\u094d\u092a\u093e\u0926, \u0915\u0940\u092e\u0924 \u0914\u0930 \u0938\u094d\u091f\u0949\u0915\u0964 \u0935\u093f\u0935\u0930\u0923 \u0915\u0947 \u0932\u093f\u090f \u092a\u0902\u0915\u094d\u0924\u093f \u092a\u0930 \u0915\u094d\u0932\u093f\u0915 \u0915\u0930\u0947\u0902\u0964 \u0909\u0924\u094d\u092a\u093e\u0926 \u091c\u094b\u0921\u093c\u0947\u0902, \u092f\u093e \u0916\u0930\u0940\u0926 \u0938\u0947 \u0938\u094d\u091f\u0949\u0915 \u0905\u092a\u0921\u0947\u091f \u0915\u0930\u0947\u0902\u0964",
    "Search products...": "\u0909\u0924\u094d\u092a\u093e\u0926 \u0916\u094b\u091c\u0947\u0902...",
    "All categories": "\u0938\u092d\u0940 \u0936\u094d\u0930\u0947\u0923\u093f\u092f\u093e\u0901",
    ">Filter</button>": ">\u091b\u093e\u0901\u091f\u0947\u0902</button>",
    "Filter this table...": "\u0907\u0938 \u0924\u093e\u0932\u093f\u0915\u093e \u0915\u094b \u091b\u093e\u0901\u091f\u0947\u0902...",
    "CSV Import": "CSV \u0906\u092f\u093e\u0924",
    "Print Labels": "\u0932\u0947\u092c\u0932 \u092a\u094d\u0930\u093f\u0902\u091f \u0915\u0930\u0947\u0902",
    "Low-Stock Labels": "\u0915\u092e \u0938\u094d\u091f\u0949\u0915 \u0932\u0947\u092c\u0932",
    "Low Stock Only": "\u0938\u093f\u0930\u094d\u092b \u0915\u092e \u0938\u094d\u091f\u0949\u0915",
    "Back to Products": "\u0909\u0924\u094d\u092a\u093e\u0926\u094b\u0902 \u092a\u0930 \u0935\u093e\u092a\u0938",
    "No products match.": "\u0915\u094b\u0908 \u0909\u0924\u094d\u092a\u093e\u0926 \u0928\u0939\u0940\u0902 \u092e\u093f\u0932\u093e\u0964",
    "No products to label.": "\u0932\u0947\u092c\u0932 \u0915\u0947 \u0932\u093f\u090f \u0915\u094b\u0908 \u0909\u0924\u094d\u092a\u093e\u0926 \u0928\u0939\u0940\u0902\u0964",
    "<h3>Add Product</h3>": "<h3>\u0909\u0924\u094d\u092a\u093e\u0926 \u091c\u094b\u0921\u093c\u0947\u0902</h3>",
    "Add Product": "\u0909\u0924\u094d\u092a\u093e\u0926 \u091c\u094b\u0921\u093c\u0947\u0902",
    "Product Name": "\u0909\u0924\u094d\u092a\u093e\u0926 \u0915\u093e \u0928\u093e\u092e",
    "Selling Price (&#8377;)": "\u092c\u093f\u0915\u094d\u0930\u0940 \u092e\u0942\u0932\u094d\u092f (&#8377;)",
    "Cost Price (&#8377;)": "\u0932\u093e\u0917\u0924 \u092e\u0942\u0932\u094d\u092f (&#8377;)",
    "Opening Stock": "\u0936\u0941\u0930\u0941\u0906\u0924\u0940 \u0938\u094d\u091f\u0949\u0915",
    "Expiry Date": "\u090f\u0915\u094d\u0938\u092a\u093e\u092f\u0930\u0940 \u0924\u093e\u0930\u0940\u0916",
    "Description": "\u0935\u093f\u0935\u0930\u0923",
    "Save Changes": "\u092c\u0926\u0932\u093e\u0935 \u0938\u0939\u0947\u091c\u0947\u0902",
    ">Cancel</a>": ">\u0930\u0926\u094d\u0926 \u0915\u0930\u0947\u0902</a>",
    "Edit Product": "\u0909\u0924\u094d\u092a\u093e\u0926 \u092c\u0926\u0932\u0947\u0902",
    ">Edit</a>": ">\u092c\u0926\u0932\u0947\u0902</a>",
    ">Delete</button>": ">\u0939\u091f\u093e\u090f\u0902</button>",
    # --- reports page ---
    "<h2>Reports &amp; Analytics</h2>": "<h2>\u0930\u093f\u092a\u094b\u0930\u094d\u091f \u0914\u0930 \u0935\u093f\u0936\u094d\u0932\u0947\u0937\u0923</h2>",
    "Profit &amp; loss, best sellers, monthly sales and purchase-vs-sales \u2014 all from live shop data.": "\u0932\u093e\u092d-\u0939\u093e\u0928\u093f, \u0938\u092c\u0938\u0947 \u091c\u094d\u092f\u093e\u0926\u093e \u092c\u093f\u0915\u0928\u0947 \u0935\u093e\u0932\u0947, \u092e\u093e\u0938\u093f\u0915 \u092c\u093f\u0915\u094d\u0930\u0940 \u0914\u0930 \u0916\u0930\u0940\u0926-\u092c\u0928\u093e\u092e-\u092c\u093f\u0915\u094d\u0930\u0940 \u2014 \u0938\u092c \u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0932\u093e\u0907\u0935 \u0921\u0947\u091f\u093e \u0938\u0947\u0964",
    '<div class="lbl">Gross Profit</div>': '<div class="lbl">\u0938\u0915\u0932 \u0932\u093e\u092d</div>',
    '<div class="lbl">Shop Expenses</div>': '<div class="lbl">\u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a</div>',
    '<div class="lbl">Net Profit</div>': '<div class="lbl">\u0936\u0941\u0926\u094d\u0927 \u0932\u093e\u092d</div>',
    "Last 6 months": "\u092a\u093f\u091b\u0932\u0947 6 \u092e\u0939\u0940\u0928\u0947",
    "Rent, bills, salary \u2014 recorded, last 6 months": "\u0915\u093f\u0930\u093e\u092f\u093e, \u092c\u093f\u091c\u0932\u0940, \u0935\u0947\u0924\u0928 \u2014 \u0926\u0930\u094d\u091c, \u092a\u093f\u091b\u0932\u0947 6 \u092e\u0939\u0940\u0928\u0947",
    "<h3>Profit &amp; Loss \u2014 Monthly</h3>": "<h3>\u0932\u093e\u092d-\u0939\u093e\u0928\u093f \u2014 \u092e\u093e\u0938\u093f\u0915</h3>",
    "Gross profit is revenue minus cost price. Net profit also subtracts recorded shop expenses. Purchases (stock bought) are shown separately.": "\u0938\u0915\u0932 \u0932\u093e\u092d = \u0915\u092e\u093e\u0908 \u0918\u091f\u093e \u0932\u093e\u0917\u0924\u0964 \u0936\u0941\u0926\u094d\u0927 \u0932\u093e\u092d \u092e\u0947\u0902 \u0926\u0930\u094d\u091c \u0926\u0941\u0915\u093e\u0928 \u0916\u0930\u094d\u091a \u092d\u0940 \u0918\u091f\u0924\u0947 \u0939\u0948\u0902\u0964 \u0916\u0930\u0940\u0926 (\u0916\u0930\u0940\u0926\u093e \u0938\u094d\u091f\u0949\u0915) \u0905\u0932\u0917 \u0926\u093f\u0916\u093e\u092f\u093e \u091c\u093e\u0924\u093e \u0939\u0948\u0964",
    "<h3>Monthly Sales Comparison</h3>": "<h3>\u092e\u093e\u0938\u093f\u0915 \u092c\u093f\u0915\u094d\u0930\u0940 \u0924\u0941\u0932\u0928\u093e</h3>",
    "<h3>Purchase vs Sales</h3>": "<h3>\u0916\u0930\u0940\u0926 \u092c\u0928\u093e\u092e \u092c\u093f\u0915\u094d\u0930\u0940</h3>",
    "<h3>Best-Selling Products</h3>": "<h3>\u0938\u092c\u0938\u0947 \u091c\u094d\u092f\u093e\u0926\u093e \u092c\u093f\u0915\u0928\u0947 \u0935\u093e\u0932\u0947 \u0909\u0924\u094d\u092a\u093e\u0926</h3>",
    "<h3>Cash Book</h3>": "<h3>\u0930\u094b\u0915\u0921 \u092c\u0939\u0940</h3>",
    "Cash in from delivered orders and recorded payments; cash out from purchases and recorded shop expenses. Net is revenue minus purchases and shop expenses for the period.": "\u0921\u093f\u0932\u0940\u0935\u0930 \u0911\u0930\u094d\u0921\u0930\u094b\u0902 \u0914\u0930 \u0926\u0930\u094d\u091c \u092d\u0941\u0917\u0924\u093e\u0928\u094b\u0902 \u0938\u0947 \u0928\u0915\u0926 \u0906\u092f\u093e; \u0916\u0930\u0940\u0926 \u0914\u0930 \u0926\u0930\u094d\u091c \u0926\u0941\u0915\u093e\u0928 \u0916\u0930\u094d\u091a\u094b\u0902 \u0938\u0947 \u0928\u0915\u0926 \u0917\u092f\u093e\u0964 \u0936\u0941\u0926\u094d\u0927 = \u0915\u092e\u093e\u0908 \u0918\u091f\u093e \u0916\u0930\u0940\u0926 \u0914\u0930 \u0926\u0941\u0915\u093e\u0928 \u0916\u0930\u094d\u091a\u0964",
    "Export P&amp;L as CSV (Excel)": "P&amp;L CSV \u0928\u093f\u0930\u094d\u092f\u093e\u0924 \u0915\u0930\u0947\u0902 (Excel)",
    "Export Report as PDF": "\u0930\u093f\u092a\u094b\u0930\u094d\u091f PDF \u0928\u093f\u0930\u094d\u092f\u093e\u0924 \u0915\u0930\u0947\u0902",
    ">Print</button>": ">\u092a\u094d\u0930\u093f\u0902\u091f \u0915\u0930\u0947\u0902</button>",
    # --- returns ---
    "<h2>Returns &amp; Refunds</h2>": "<h2>\u0935\u093e\u092a\u0938\u0940 \u0914\u0930 \u0930\u093f\u092b\u0902\u0921</h2>",
    "Returned items go back into stock and the refund is recorded. Staff can record returns; only an admin can delete a return record.": "\u0935\u093e\u092a\u0938\u0940 \u0935\u093e\u0932\u0947 \u0938\u093e\u092e\u093e\u0928 \u0938\u094d\u091f\u0949\u0915 \u092e\u0947\u0902 \u0935\u093e\u092a\u0938 \u091c\u093e\u0924\u0947 \u0939\u0948\u0902 \u0914\u0930 \u0930\u093f\u092b\u0902\u0921 \u0926\u0930\u094d\u091c \u0939\u094b\u0924\u093e \u0939\u0948\u0964 \u0915\u0930\u094d\u092e\u091a\u093e\u0930\u0940 \u0935\u093e\u092a\u0938\u0940 \u0926\u0930\u094d\u091c \u0915\u0930 \u0938\u0915\u0924\u0947 \u0939\u0948\u0902; \u0938\u093f\u0930\u094d\u092b \u090f\u0921\u092e\u093f\u0928 \u0935\u093e\u092a\u0938\u0940 \u0930\u093f\u0915\u0949\u0930\u094d\u0921 \u0939\u091f\u093e \u0938\u0915\u0924\u093e \u0939\u0948\u0964",
    "<h3>Record a Return</h3>": "<h3>\u0935\u093e\u092a\u0938\u0940 \u0926\u0930\u094d\u091c \u0915\u0930\u0947\u0902</h3>",
    "Quantity to Return": "\u0935\u093e\u092a\u0938\u0940 \u0915\u0940 \u092e\u093e\u0924\u094d\u0930\u093e",
    "Refund is calculated automatically: unit price x qty, less the proportional share of the order discount.": "\u0930\u093f\u092b\u0902\u0921 \u0905\u092a\u0928\u0947 \u0906\u092a \u0928\u093f\u0915\u0932\u0924\u093e \u0939\u0948: \u0907\u0915\u093e\u0908 \u0915\u0940\u092e\u0924 \u00d7 \u092e\u093e\u0924\u094d\u0930\u093e, \u0911\u0930\u094d\u0921\u0930 \u091b\u0942\u091f \u0915\u093e \u0906\u0928\u0941\u092a\u093e\u0924\u093f\u0915 \u0939\u093f\u0938\u094d\u0938\u093e \u0918\u091f\u093e\u0915\u0930\u0964",
    "Record Return": "\u0935\u093e\u092a\u0938\u0940 \u0926\u0930\u094d\u091c \u0915\u0930\u0947\u0902",
    "No returns recorded yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0935\u093e\u092a\u0938\u0940 \u0926\u0930\u094d\u091c \u0928\u0939\u0940\u0902\u0964",
    # --- email ---
    "<h2>Email Log</h2>": "<h2>ईमेल लॉग</h2>",
    "<h2>Send Offers</h2>": "<h2>ऑफर भेजें</h2>",
    "<h3>Email Invoice</h3>": "<h3>बिल ईमेल करें</h3>",
    "<h3>Send a Test Email</h3>": "<h3>टेस्ट ईमेल भेजें</h3>",
    "<h3>Email</h3>": "<h3>ईमेल</h3>",
    ">Email Invoice</button>": ">बिल ईमेल करें</button>",
    ">Send Test Email</button>": ">टेस्ट ईमेल भेजें</button>",
    ">Send Offers</a>": ">ऑफर भेजें</a>",
    ">Email Log</a>": ">ईमेल लॉग</a>",
    "Set up email in Settings first — add the Brevo API key or the SMTP details, then invoices can be emailed from here.": "पहले Settings में ईमेल सेट करें — Brevo API key या SMTP जानकारी भरें, फिर बिल ईमेल किए जा सकेंगे।",
    "<label>Reason</label>": "<label>कारण</label>",
    "<th>Reason</th>": "<th>कारण</th>",
    ">Damaged product<": ">क्षतिग्रस्त उत्पाद<",
    ">Wrong item delivered<": ">गलत सामान मिला<",
    ">Defective / not working<": ">खराब / काम नहीं कर रहा<",
    ">Changed mind<": ">मन बदल गया<",
    ">Size / fit issue<": ">साइज़ / फिट की समस्या<",
    ">Quality not as expected<": ">उम्मीद जैसी गुणवत्ता नहीं<",
    ">Not as described<": ">जैसा बताया था वैसा नहीं<",
    ">Late delivery<": ">देर से डिलीवरी<",
    ">Missing parts / accessories<": ">पुर्ज़े / सामान गायब<",
    ">Expired / near expiry<": ">एक्सपायरी / एक्सपायरी के पास<",
    ">Duplicate order<": ">दोहरा ऑर्डर<",
    ">Other</label>": ">अन्य</label>",
    ">Other</td>": ">अन्य</td>",
    ">Show more</button>": ">और दिखाएं</button>",
    'data-more="Show more"': 'data-more="और दिखाएं"',
    'data-less="Show less"': 'data-less="कम दिखाएं"',
    'placeholder="Specify reason"': 'placeholder="कारण लिखें"',
    # --- login / register / profile / users ---
    "<h2>Log in</h2>": "<h2>लॉग इन करें</h2>",
    "Sign in to your account. Customers see only their own orders; shopkeepers run the shop; the admin is the shop owner.": "अपने खाते में लॉग इन करें। ग्राहक सिर्फ अपने ऑर्डर देखते हैं; दुकानदार दुकान चलाते हैं; एडमिन दुकान के मालिक हैं।",
    "<h3>Admin setup</h3>": "<h3>एडमिन सेटअप</h3>",
    "First run: set the shop admin password (at least 8 characters). Do this right after deploy — until it is set, anyone with this link could set it first.": "पहली बार: दुकान के एडमिन का पासवर्ड सेट करें (कम से कम 8 अक्षर)। डिप्लॉय के तुरंत बाद करें — जब तक सेट नहीं होता, इस लिंक वाला कोई भी इसे पहले सेट कर सकता है।",
    "<h3>Shopkeeper</h3>": "<h3>दुकानदार</h3>",
    "Log in with your mobile number.": "अपने मोबाइल नंबर से लॉग इन करें।",
    "Shop staff and the admin log in here.": "दुकान के कर्मचारी और एडमिन यहाँ लॉग इन करें।",
    ">Log in as Customer</button>": ">ग्राहक के रूप में लॉग इन करें</button>",
    ">Log in as Shopkeeper</button>": ">दुकानदार के रूप में लॉग इन करें</button>",
    '>New customer? <a href="/register">': '>नए ग्राहक हैं? <a href="/register">',
    ">Create an account</a>": ">खाता बनाएं</a>",
    ">Set Admin Password</button>": ">एडमिन पासवर्ड सेट करें</button>",
    "<label>Email or name</label>": "<label>ईमेल या नाम</label>",
    "<label>Phone</label>": "<label>फ़ोन</label>",
    "<label>Password</label>": "<label>पासवर्ड</label>",
    "<label>New admin password</label>": "<label>नया एडमिन पासवर्ड</label>",
    "<label>Confirm password</label>": "<label>पासवर्ड दोबारा लिखें</label>",
    'placeholder="10-digit mobile number"': 'placeholder="10 अंकों का मोबाइल नंबर"',
    'placeholder="e.g. Admin or staff@shop.com"': 'placeholder="जैसे Admin या staff@shop.com"',
    "<h2>Create a Customer Account</h2>": "<h2>ग्राहक खाता बनाएं</h2>",
    "Register with your mobile number to see your orders and bills. Your details stay private to your account.": "अपने मोबाइल नंबर से रजिस्टर करें — अपने ऑर्डर और बिल देखें। आपकी जानकारी सिर्फ आपके खाते तक रहती है।",
    "<h3>Customer Registration</h3>": "<h3>ग्राहक पंजीकरण</h3>",
    "<label>Name</label>": "<label>नाम</label>",
    "<label>Name <span class=\"req\">*</span></label>": "<label>नाम <span class=\"req\">*</span></label>",
    "<label>Phone <span class=\"req\">*</span></label>": "<label>फ़ोन <span class=\"req\">*</span></label>",
    "<label>Date of Joining <span class=\"req\">*</span></label>": "<label>शामिल होने की तारीख <span class=\"req\">*</span></label>",
    "<label>Basic Salary (&#8377;) <span class=\"req\">*</span></label>": "<label>मूल वेतन (&#8377;) <span class=\"req\">*</span></label>",
    "<label>Aadhar Card <span class=\"req\">*</span></label>": "<label>आधार कार्ड <span class=\"req\">*</span></label>",
    ">Create Account</button>": ">खाता बनाएं</button>",
    '>Already have an account? <a href="/login">': '>पहले से खाता है? <a href="/login">',
    ">Log in</a>": ">लॉग इन करें</a>",
    "<h3>Change Password</h3>": "<h3>पासवर्ड बदलें</h3>",
    "<label>Current password</label>": "<label>मौजूदा पासवर्ड</label>",
    "<label>New password</label>": "<label>नया पासवर्ड</label>",
    "<label>Confirm new password</label>": "<label>नया पासवर्ड दोबारा लिखें</label>",
    ">Change Password</button>": ">पासवर्ड बदलें</button>",
    "<dt>Phone</dt>": "<dt>फ़ोन</dt>",
    "<h3>Add User</h3>": "<h3>उपयोगकर्ता जोड़ें</h3>",
    "Customer accounts log in with their mobile number; the email is made from it automatically. Staff and admin log in with email (or name) + password. Passwords are stored hashed, never shown.": "ग्राहक खाते मोबाइल नंबर से लॉग इन करते हैं; ईमेल उससे अपने आप बन जाता है। स्टाफ और एडमिन ईमेल (या नाम) + पासवर्ड से लॉग इन करते हैं। पासवर्ड हैश करके रखे जाते हैं, कभी दिखाए नहीं जाते।",
    ">Add User</button>": ">उपयोगकर्ता जोड़ें</button>",
    "<label>Email</label>": "<label>ईमेल</label>",
    "<label>Role</label>": "<label>भूमिका</label>",
    ">Set Role</button>": ">भूमिका सेट करें</button>",
    ">Set Password</button>": ">पासवर्ड सेट करें</button>",
    "<th>Set Password</th>": "<th>पासवर्ड सेट करें</th>",
    'placeholder="New password"': 'placeholder="नया पासवर्ड"',
    'placeholder="10-digit mobile (customer)"': 'placeholder="10 अंकों का मोबाइल (ग्राहक)"',
    "Your orders with this shop.": "इस दुकान से आपके ऑर्डर।",
    "<dt>Total orders</dt>": "<dt>कुल ऑर्डर</dt>",
    "<dt>Total spent</dt>": "<dt>कुल खर्च</dt>",
    "<dt>Delivered</dt>": "<dt>डिलीवर हुए</dt>",
    "<dt>Pending</dt>": "<dt>बाकी</dt>",
    "<h3>Latest orders</h3>": "<h3>हाल के ऑर्डर</h3>",
    "No orders yet.": "अभी कोई ऑर्डर नहीं।",
    ">View Bill</a>": ">बिल देखें</a>",
    ">My Orders</a>": ">मेरे ऑर्डर</a>",
    ">My Bills</a>": ">मेरे बिल</a>",
    ">Browse Products</a>": ">उत्पाद देखें</a>",
    # --- expenses ---
    "<h2>Shop Expenses</h2>": "<h2>\u0926\u0941\u0915\u093e\u0928 \u0915\u0947 \u0916\u0930\u094d\u091a</h2>",
    "Rent, electricity, salary and other running costs. Recorded expenses flow into the P&amp;L report \u2014 net profit is revenue minus cost price and these expenses. Only an admin can delete an expense.": "\u0915\u093f\u0930\u093e\u092f\u093e, \u092c\u093f\u091c\u0932\u0940, \u0935\u0947\u0924\u0928 \u0914\u0930 \u0905\u0928\u094d\u092f \u091a\u0932 \u0930\u0939\u0947 \u0916\u0930\u094d\u091a\u0964 \u0926\u0930\u094d\u091c \u0916\u0930\u094d\u091a P&amp;L \u0930\u093f\u092a\u094b\u0930\u094d\u091f \u092e\u0947\u0902 \u091c\u093e\u0924\u0947 \u0939\u0948\u0902 \u2014 \u0936\u0941\u0926\u094d\u0927 \u0932\u093e\u092d = \u0915\u092e\u093e\u0908 \u0918\u091f\u093e \u0932\u093e\u0917\u0924 \u0914\u0930 \u092f\u0947 \u0916\u0930\u094d\u091a\u0964 \u0938\u093f\u0930\u094d\u092b \u090f\u0921\u092e\u093f\u0928 \u0916\u0930\u094d\u091a \u0939\u091f\u093e \u0938\u0915\u0924\u093e \u0939\u0948\u0964",
    '<div class="lbl">All Recorded Expenses</div>': '<div class="lbl">\u0938\u092d\u0940 \u0926\u0930\u094d\u091c \u0916\u0930\u094d\u091a</div>',
    '<div class="lbl">This Month</div>': '<div class="lbl">\u0907\u0938 \u092e\u0939\u0940\u0928\u0947</div>',
    "All time": "\u0938\u092d\u0940 \u0938\u092e\u092f",
    "Recorded expenses": "\u0926\u0930\u094d\u091c \u0916\u0930\u094d\u091a",
    "<h3>Record an Expense</h3>": "<h3>\u0916\u0930\u094d\u091a \u0926\u0930\u094d\u091c \u0915\u0930\u0947\u0902</h3>",
    "Record Expense": "\u0916\u0930\u094d\u091a \u0926\u0930\u094d\u091c \u0915\u0930\u0947\u0902",
    "No expenses recorded yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0916\u0930\u094d\u091a \u0926\u0930\u094d\u091c \u0928\u0939\u0940\u0902\u0964",
    "Amount (&#8377;)": "\u0930\u093e\u0936\u093f (&#8377;)",
    # --- GST report ---
    "CGST 9% + SGST 9% collected on delivered orders, month by month. Matches the per-invoice GST math exactly.": "\u0921\u093f\u0932\u0940\u0935\u0930 \u0911\u0930\u094d\u0921\u0930\u094b\u0902 \u092a\u0930 CGST 9% + SGST 9% \u0935\u0938\u0942\u0932\u093e \u0917\u092f\u093e, \u092e\u0939\u0940\u0928\u0947 \u0915\u0947 \u0939\u093f\u0938\u093e\u092c \u0938\u0947\u0964 \u092a\u094d\u0930\u0924\u093f-\u092c\u093f\u0932 GST \u0917\u0923\u0928\u093e \u0938\u0947 \u092c\u093f\u0932\u0915\u0941\u0932 \u092e\u0947\u0932 \u0916\u093e\u0924\u093e \u0939\u0948\u0964",
    '<div class="lbl">Taxable Value</div>': '<div class="lbl">\u0915\u0930 \u092f\u094b\u0917\u094d\u092f \u092e\u0942\u0932\u094d\u092f</div>',
    '<div class="lbl">CGST Collected (9%)</div>': '<div class="lbl">CGST \u0935\u0938\u0942\u0932\u093e (9%)</div>',
    '<div class="lbl">SGST Collected (9%)</div>': '<div class="lbl">SGST \u0935\u0938\u0942\u0932\u093e (9%)</div>',
    '<div class="lbl">Total GST (18%)</div>': '<div class="lbl">\u0915\u0941\u0932 GST (18%)</div>',
    "Delivered sales": "\u0921\u093f\u0932\u0940\u0935\u0930 \u092c\u093f\u0915\u094d\u0930\u0940",
    "All months": "\u0938\u092d\u0940 \u092e\u0939\u0940\u0928\u0947",
    "Export GST as CSV (Excel)": "GST CSV \u0928\u093f\u0930\u094d\u092f\u093e\u0924 \u0915\u0930\u0947\u0902 (Excel)",
    "Back to Reports": "\u0930\u093f\u092a\u094b\u0930\u094d\u091f \u092a\u0930 \u0935\u093e\u092a\u0938",
    "No delivered orders yet \u2014 no GST collected.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0921\u093f\u0932\u0940\u0935\u0930 \u0911\u0930\u094d\u0921\u0930 \u0928\u0939\u0940\u0902 \u2014 \u0915\u094b\u0908 GST \u0928\u0939\u0940\u0902\u0964",
    "GST Summary": "GST \u0938\u093e\u0930\u093e\u0902\u0936",
    # --- labels page ---
    "Cut-out shelf labels with barcode. Use the browser Print button \u2014 sidebar and buttons are hidden on paper.": "\u092c\u093e\u0930\u0915\u094b\u0921 \u0935\u093e\u0932\u0947 \u0915\u093e\u091f\u0928\u0947 \u092f\u094b\u0917\u094d\u092f \u0936\u0947\u0932\u094d\u092b \u0932\u0947\u092c\u0932\u0964 \u092c\u094d\u0930\u093e\u0909\u091c\u093c\u0930 \u0915\u093e Print \u092c\u091f\u0928 \u0907\u0938\u094d\u0924\u0947\u092e\u093e\u0932 \u0915\u0930\u0947\u0902 \u2014 \u0938\u093e\u0907\u0921\u092c\u093e\u0930 \u0914\u0930 \u092c\u091f\u0928 \u0915\u093e\u0917\u091c\u093c \u092a\u0930 \u091b\u093f\u092a \u091c\u093e\u0924\u0947 \u0939\u0948\u0902\u0964",
    # --- settings page ---
    "<h2>Settings</h2>": "<h2>\u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938</h2>",
    "Shop details used across the app \u2014 the name on invoices and the UPI ID for payment QR codes.": "\u092a\u0942\u0930\u0947 \u0910\u092a \u092e\u0947\u0902 \u0907\u0938\u094d\u0924\u0947\u092e\u093e\u0932 \u0939\u094b\u0928\u0947 \u0935\u093e\u0932\u0940 \u0926\u0941\u0915\u093e\u0928 \u0915\u0940 \u091c\u093e\u0928\u0915\u093e\u0930\u0940 \u2014 \u092c\u093f\u0932\u094b\u0902 \u092a\u0930 \u0928\u093e\u092e \u0914\u0930 \u092d\u0941\u0917\u0924\u093e\u0928 QR \u0915\u0947 \u0932\u093f\u090f UPI ID\u0964",
    "UPI QR status": "UPI QR \u0938\u094d\u0925\u093f\u0924\u093f",
    "Shop Name": "\u0926\u0941\u0915\u093e\u0928 \u0915\u093e \u0928\u093e\u092e",
    "The UPI ID is shown on every invoice as a scannable QR code with the invoice total. Leave it blank to hide the QR.": "UPI ID \u0939\u0930 \u092c\u093f\u0932 \u092a\u0930 \u092c\u093f\u0932 \u0915\u0940 \u0915\u0941\u0932 \u0930\u093e\u0936\u093f \u0915\u0947 \u0938\u093e\u0925 \u0938\u094d\u0915\u0948\u0928 \u0915\u0930\u0928\u0947 \u092f\u094b\u0917\u094d\u092f QR \u0915\u094b\u0921 \u0915\u0947 \u0930\u0942\u092a \u092e\u0947\u0902 \u0926\u093f\u0916\u0924\u093e \u0939\u0948\u0964 QR \u091b\u093f\u092a\u093e\u0928\u0947 \u0915\u0947 \u0932\u093f\u090f \u0916\u093e\u0932\u0940 \u091b\u094b\u0921\u093c \u0926\u0947\u0902\u0964",
    "Only an admin can change settings.": "\u0938\u093f\u0930\u094d\u092b \u090f\u0921\u092e\u093f\u0928 \u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938 \u092c\u0926\u0932 \u0938\u0915\u0924\u093e \u0939\u0948\u0964",
    "Save Settings": "\u0938\u0947\u091f\u093f\u0902\u0917\u094d\u0938 \u0938\u0939\u0947\u091c\u0947\u0902",
    "Payment QR is ON \u2014 invoices show a scannable UPI QR for ": "\u092d\u0941\u0917\u0924\u093e\u0928 QR \u091a\u093e\u0932\u0942 \u0939\u0948 \u2014 \u092c\u093f\u0932\u094b\u0902 \u092a\u0930 \u0938\u094d\u0915\u0948\u0928 \u0915\u0930\u0928\u0947 \u092f\u094b\u0917\u094d\u092f UPI QR \u0926\u093f\u0916\u0924\u093e \u0939\u0948: ",
    "No UPI ID saved yet \u2014 invoices show a hint instead of a payment QR.": "\u0905\u092d\u0940 \u0915\u094b\u0908 UPI ID \u0928\u0939\u0940\u0902 \u2014 \u092c\u093f\u0932\u094b\u0902 \u092a\u0930 \u092d\u0941\u0917\u0924\u093e\u0928 QR \u0915\u0940 \u091c\u0917\u0939 \u0938\u0902\u0915\u0947\u0924 \u0926\u093f\u0916\u0924\u093e \u0939\u0948\u0964",
    # --- categories page ---
    "<h2>Category Details</h2>": "<h2>\u0936\u094d\u0930\u0947\u0923\u0940 \u0935\u093f\u0935\u0930\u0923</h2>",
    "All product categories.": "\u0938\u092d\u0940 \u0909\u0924\u094d\u092a\u093e\u0926 \u0936\u094d\u0930\u0947\u0923\u093f\u092f\u093e\u0901\u0964",
    "New category name, e.g. Footwear": "\u0928\u0908 \u0936\u094d\u0930\u0947\u0923\u0940 \u0915\u093e \u0928\u093e\u092e, \u091c\u0948\u0938\u0947 \u091c\u0942\u0924\u0947",
    "Add Category": "\u0936\u094d\u0930\u0947\u0923\u0940 \u091c\u094b\u0921\u093c\u0947\u0902",
    # --- generic bare words (applied last: longest fragments first) ---
    "Suppliers": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e",
    "Supplier": "\u0906\u092a\u0942\u0930\u094d\u0924\u093f\u0915\u0930\u094d\u0924\u093e",
    "Customers": "\u0917\u094d\u0930\u093e\u0939\u0915",
    "Customer": "\u0917\u094d\u0930\u093e\u0939\u0915",
    "Category": "\u0936\u094d\u0930\u0947\u0923\u0940",
    "Orders": "\u0911\u0930\u094d\u0921\u0930",
    "Order": "\u0911\u0930\u094d\u0921\u0930",
    "Revenue": "\u0915\u092e\u093e\u0908",
    "Stock": "\u0938\u094d\u091f\u0949\u0915",
    # --- stock audit ---
    "<h2>Stock Audit</h2>": "<h2>\u0938\u094d\u091f\u0949\u0915 \u0911\u0921\u093f\u091f</h2>",
    "Count the physical stock, compare it with the system stock, and apply the differences. Applying writes stock-history and activity-log entries.": "\u092d\u094c\u0924\u093f\u0915 \u0938\u094d\u091f\u0949\u0915 \u0917\u093f\u0928\u0947\u0902, \u0938\u093f\u0938\u094d\u091f\u092e \u0938\u094d\u091f\u0949\u0915 \u0938\u0947 \u092e\u093f\u0932\u093e\u090f\u0902, \u0914\u0930 \u0905\u0902\u0924\u0930 \u0932\u093e\u0917\u0942 \u0915\u0930\u0947\u0902\u0964 \u0932\u093e\u0917\u0942 \u0915\u0930\u0928\u0947 \u092a\u0930 \u0938\u094d\u091f\u0949\u0915 \u0907\u0924\u093f\u0939\u093e\u0938 \u0914\u0930 \u0917\u0924\u093f\u0935\u093f\u0927\u093f \u0932\u0949\u0917 \u092e\u0947\u0902 \u0926\u0930\u094d\u091c \u0939\u094b\u0924\u093e \u0939\u0948\u0964",
    "<h3>Start a New Audit</h3>": "<h3>\u0928\u092f\u093e \u0911\u0921\u093f\u091f \u0936\u0941\u0930\u0942 \u0915\u0930\u0947\u0902</h3>",
    "Start Audit": "\u0911\u0921\u093f\u091f \u0936\u0941\u0930\u0942 \u0915\u0930\u0947\u0902",
    "No audit sessions yet.": "\u0905\u092d\u0940 \u0915\u094b\u0908 \u0911\u0921\u093f\u091f \u0938\u0924\u094d\u0930 \u0928\u0939\u0940\u0902\u0964",
    "Continue": "\u091c\u093e\u0930\u0940 \u0930\u0916\u0947\u0902",
    "<th>Started</th>": "<th>\u0936\u0941\u0930\u0942</th>",
    "<th class='num'>Counted</th>": "<th class='num'>\u0917\u093f\u0928\u0947 \u0917\u090f</th>",
    "<th class='num'>Differ</th>": "<th class='num'>\u0905\u0902\u0924\u0930 \u0935\u093e\u0932\u0947</th>",
    " counted": " \u0917\u093f\u0928\u0947 \u0917\u090f",
    " differ": " \u0905\u0902\u0924\u0930 \u0935\u093e\u0932\u0947",
    "<h3>Find Product by Code</h3>": "<h3>\u0915\u094b\u0921 \u0938\u0947 \u0909\u0924\u094d\u092a\u093e\u0926 \u0916\u094b\u091c\u0947\u0902</h3>",
    "Find": "\u0916\u094b\u091c\u0947\u0902",
    "Save Counts": "\u0917\u093f\u0928\u0924\u0940 \u0938\u0939\u0947\u091c\u0947\u0902",
    "Apply Adjustments &amp; Close": "\u0938\u092e\u093e\u092f\u094b\u091c\u0928 \u0932\u093e\u0917\u0942 \u0915\u0930\u0947\u0902 \u0914\u0930 \u092c\u0902\u0926 \u0915\u0930\u0947\u0902",
    "Back to Audits": "\u0911\u0921\u093f\u091f \u092a\u0930 \u0935\u093e\u092a\u0938",
    "<th class='num'>System</th>": "<th class='num'>\u0938\u093f\u0938\u094d\u091f\u092e</th>",
    "<th class='num'>Difference</th>": "<th class='num'>\u0905\u0902\u0924\u0930</th>",
    "Counts are compared with the system stock shown; differences are applied only when you press Apply.": "\u0917\u093f\u0928\u0924\u0940 \u0915\u0940 \u0924\u0941\u0932\u0928\u093e \u0926\u093f\u0916\u093e\u090f \u0917\u090f \u0938\u093f\u0938\u094d\u091f\u092e \u0938\u094d\u091f\u0949\u0915 \u0938\u0947 \u0939\u094b\u0924\u0940 \u0939\u0948; \u0905\u0902\u0924\u0930 \u0938\u093f\u0930\u094d\u092b \u0924\u092d\u0940 \u0932\u093e\u0917\u0942 \u0939\u094b\u0924\u093e \u0939\u0948 \u091c\u092c \u0906\u092a Apply \u0926\u092c\u093e\u0924\u0947 \u0939\u0948\u0902\u0964",
    # --- attendance reminder ---
    "Aaj ki attendance abhi nahi lagi &mdash; abhi mark karo": "\u0906\u091c \u0915\u0940 \u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f \u0905\u092d\u0940 \u0928\u0939\u0940\u0902 \u0932\u0917\u0940 &mdash; \u0905\u092d\u0940 \u092e\u093e\u0930\u094d\u0915 \u0915\u0930\u094b",
    ">Attendance mark karo</a>": ">\u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f \u092e\u093e\u0930\u094d\u0915 \u0915\u0930\u094b</a>",
    "<h3>Attendance Reminder</h3>": "<h3>\u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f \u0930\u093f\u092e\u093e\u0907\u0902\u0921\u0930</h3>",
    "Show an alert until today's attendance is marked": "\u0906\u091c \u0915\u0940 \u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f \u092e\u093e\u0930\u094d\u0915 \u0939\u094b\u0928\u0947 \u0924\u0915 \u0905\u0932\u0930\u094d\u091f \u0926\u093f\u0916\u093e\u0913",
    "When ON, a red alert shows on the Dashboard and on this page until every employee is marked for today.": "\u091a\u093e\u0932\u0942 \u0939\u094b\u0928\u0947 \u092a\u0930, \u091c\u092c \u0924\u0915 \u0906\u091c \u0938\u092d\u0940 \u0915\u0930\u094d\u092e\u091a\u093e\u0930\u093f\u092f\u094b\u0902 \u0915\u0940 \u0909\u092a\u0938\u094d\u0925\u093f\u0924\u093f \u0928\u0939\u0940\u0902 \u0932\u0917 \u091c\u093e\u0924\u0940, Dashboard \u0914\u0930 \u0907\u0938 \u092a\u0947\u091c \u092a\u0930 \u0932\u093e\u0932 \u0905\u0932\u0930\u094d\u091f \u0926\u093f\u0916\u0947\u0917\u093e\u0964",
    ">Save Reminder</button>": ">\u0930\u093f\u092e\u093e\u0907\u0902\u0921\u0930 \u0938\u0947\u0935 \u0915\u0930\u094b</button>",
}


def _i18n_body(text, table):
    """Exact-fragment replacement, longest fragments first, so a short
    word can never clobber a longer phrase that contains it."""
    for en in sorted(table, key=len, reverse=True):
        if en in text:
            text = text.replace(en, table[en])
    return text


LAYOUT = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0b1020">
<link rel="manifest" href="/manifest.json">
<link rel="apple-touch-icon" href="/icon-192.png">
<title>Sales and Inventory - {{ title }}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap" rel="stylesheet">
<script defer src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/jsbarcode@3.11.6/dist/JsBarcode.all.min.js"></script>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js"></script>
<script>try{var __t=localStorage.getItem('sales-theme');if(__t){document.documentElement.setAttribute('data-theme',__t);}}catch(e){}</script>
<style>
:root {
  --bg: #f1f5f9;
  --surface: #ffffff;
  --ink: #0f172a;
  --ink-soft: #334155;
  --muted: #64748b;
  --line: #e6e9f2;
  --brand-1: #4f46e5;
  --brand-2: #312e81;
  --brand-grad: linear-gradient(135deg, #4f46e5 0%, #312e81 100%);
  --ring: rgba(79, 70, 229, .16);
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
  --ring: rgba(165, 180, 252, .28);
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
[data-theme="dark"] .lang-toggle { background: var(--surface); }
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
* { box-sizing: border-box; margin: 0; padding: 0; }
html { -webkit-text-size-adjust: 100%; }
body { font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: var(--bg); color: var(--ink); font-size: 15px; line-height: 1.55; }
a { color: var(--brand-1); text-decoration: none; }
a:hover { text-decoration: underline; }

/* ---------- shell ---------- */
.layout { display: flex; min-height: 100vh; }
.sidebar { width: 256px; flex-shrink: 0; background: linear-gradient(180deg, #0a1a33 0%, #0f2440 55%, #12294d 100%); color: #e2e8f0; padding: 22px 16px 20px; position: sticky; top: 0; height: 100vh; display: flex; flex-direction: column; overflow-y: auto; }
.sidebar::before { content: ""; position: absolute; top: -90px; left: -40px; width: 340px; height: 260px; background: radial-gradient(closest-side, rgba(99, 102, 241, .38), rgba(79, 70, 229, .14) 55%, transparent 75%); pointer-events: none; }
.sidebar > * { position: relative; z-index: 1; }
.brand { display: flex; align-items: center; gap: 12px; padding: 2px 8px 20px; border-bottom: 1px solid rgba(255, 255, 255, .08); margin-bottom: 18px; }
.brand-mark { width: 42px; height: 42px; flex-shrink: 0; border-radius: 12px; background: var(--brand-grad); display: flex; align-items: center; justify-content: center; font-size: 19px; font-weight: 800; color: #fff; box-shadow: 0 6px 16px rgba(79, 70, 229, .45); }
.brand-name { font-family: var(--font-display); font-size: 15.5px; font-weight: 700; color: #fff; line-height: 1.25; letter-spacing: -.01em; }
.brand-sub { font-size: 10.5px; font-weight: 600; letter-spacing: .14em; color: #a5b4fc; text-transform: uppercase; margin-top: 2px; }
.sidebar h3 { font-size: 10.5px; font-weight: 700; letter-spacing: .14em; color: #7c8aa5; padding: 18px 12px 8px; }
.sidebar a { display: flex; align-items: center; gap: 10px; padding: 9px 12px; margin: 1px 0; color: #cbd5e1; font-size: 14px; font-weight: 500; text-decoration: none; border-radius: 10px; transition: background .18s ease, color .18s ease, box-shadow .18s ease; }
.sidebar a svg { width: 17px; height: 17px; flex-shrink: 0; color: #7c8aa5; transition: color .18s ease; }
.sidebar a:hover svg { color: #fff; }
.sidebar a:hover { background: rgba(255, 255, 255, .06); color: #fff; text-decoration: none; }
.sidebar a.active { background: var(--brand-grad); color: #fff; box-shadow: 0 4px 14px rgba(79, 70, 229, .45), 0 0 0 1px rgba(165, 180, 252, .35), 0 0 26px rgba(99, 102, 241, .35); }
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
.lang-toggle { font-size: 13px; font-weight: 600; color: var(--ink-soft); background: #fff; border: 1px solid var(--line); border-radius: 999px; padding: 7px 12px; text-decoration: none; flex-shrink: 0; white-space: nowrap; }
.lang-toggle:hover { border-color: #c7cde0; color: var(--ink); text-decoration: none; }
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
.card.c1::before { background: linear-gradient(90deg, #4f46e5, #312e81); }
.card.c2::before { background: linear-gradient(90deg, #0284c7, #06b6d4); }
.card.c3::before { background: linear-gradient(90deg, #d97706, #f59e0b); }
.card.c4::before { background: linear-gradient(90deg, #e11d48, #f43f5e); }
.card-ico { width: 42px; height: 42px; border-radius: 12px; display: flex; align-items: center; justify-content: center; color: #fff; margin-bottom: 14px; box-shadow: 0 6px 14px rgba(15, 23, 42, .18); }
.card-ico svg { width: 20px; height: 20px; }
.card.c1 .card-ico { background: linear-gradient(135deg, #4f46e5, #312e81); }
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
input[type=hidden] { display: none !important; }
input:focus, select:focus { outline: none; border-color: var(--brand-1); box-shadow: 0 0 0 3px var(--ring); }
button, .btn { position: relative; overflow: hidden; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 11px 20px; border: none; border-radius: 10px; font-size: 14px; font-weight: 600; line-height: 1.25; font-family: inherit; cursor: pointer; background: var(--brand-grad); color: #fff; text-decoration: none; box-shadow: 0 4px 12px rgba(79, 70, 229, .28); transition: transform .18s ease, box-shadow .18s ease, filter .18s ease; }
button::after, .btn::after { content: ""; position: absolute; top: 0; left: -80%; width: 45%; height: 100%; background: linear-gradient(100deg, transparent, rgba(255, 255, 255, .35), transparent); transform: skewX(-20deg); transition: left .5s ease; pointer-events: none; }
button:hover::after, .btn:hover::after { left: 135%; }
button:hover, .btn:hover { filter: brightness(1.06); transform: translateY(-1px); box-shadow: 0 6px 16px rgba(79, 70, 229, .34); text-decoration: none; }
.btn-small { padding: 7px 12px; font-size: 13px; box-shadow: none; }
.btn-danger { background: #fee2e2; color: #991b1b; box-shadow: none; }
.btn-danger:hover { background: #fecaca; box-shadow: none; }
.btn-ghost { background: #fff; color: var(--ink-soft); border: 1px solid var(--line); box-shadow: none; }
.btn-ghost:hover { background: #f8fafc; border-color: #c7cde0; box-shadow: none; }
.form-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin-bottom: 14px; }
.field label { display: block; font-size: 13px; font-weight: 600; color: var(--ink-soft); margin-bottom: 6px; }
.field input, .field select { width: 100%; }
.reason-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px 16px; margin: 4px 0 10px; }
.reason-grid[hidden] { display: none; }
.reason-grid label { margin-bottom: 0; }
@media (max-width: 640px) {
  .reason-grid { grid-template-columns: 1fr; }
}
label { display: block; font-size: 13px; font-weight: 600; color: var(--ink-soft); margin-bottom: 6px; }
label input { margin-top: 6px; width: 100%; }
.req { color: #dc2626; }
.flash { padding: 12px 14px; border-radius: 12px; font-size: 14px; margin-bottom: 16px; background: #eff6ff; color: #1e40af; border: 1px solid #dbeafe; border-left: 4px solid var(--brand-1); }
.flash.error { background: #fef2f2; color: #991b1b; border-color: #fee2e2; border-left-color: #dc2626; }
.att-banner { padding: 12px 14px; border-radius: 12px; font-size: 15px; font-weight: 600; margin-bottom: 16px; background: #fef2f2; color: #991b1b; border: 1px solid #fee2e2; border-left: 4px solid #dc2626; }
.att-banner a { color: #991b1b; text-decoration: underline; }
[data-theme="dark"] .att-banner { background: #450a0a; border-color: #7f1d1d; color: #fecaca; }
[data-theme="dark"] .att-banner a { color: #fecaca; }
.low { color: #dc2626; font-weight: 700; }
.audit-hit td { background: #fef9c3; }
.muted { color: var(--muted); font-size: 13px; }

/* ---------- login / auth ---------- */
.auth-wrap { display: grid; grid-template-columns: 1fr 1.15fr; max-width: 1020px; margin: 26px auto 10px; background: var(--surface); border: 1px solid var(--line); border-radius: 20px; overflow: hidden; box-shadow: var(--shadow-lg); }
.auth-brand { position: relative; overflow: hidden; background: linear-gradient(150deg, #0a1a33 0%, #312e81 52%, #4f46e5 100%); color: #fff; padding: 46px 40px; display: flex; flex-direction: column; justify-content: center; }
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


/* ---------- enterprise additions ---------- */
.cards-5 { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 16px; margin-bottom: 20px; }
.kpi-dark { background: linear-gradient(160deg, #0f2440 0%, #312e81 100%); color: #fff; border: 1px solid #1e3a5f; }
.kpi-dark::before { background: linear-gradient(90deg, #6366f1, #a5b4fc); }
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
.insight-strip { background: linear-gradient(160deg, #0f2440 0%, #312e81 100%); color: #e2e8f0; border: 1px solid #1e3a5f; }
.insight-strip h3 { color: #fff; }
.insight-strip ul { list-style: none; display: grid; gap: 11px; margin-top: 4px; }
.insight-strip li { display: flex; gap: 10px; align-items: flex-start; font-size: 13.5px; line-height: 1.5; color: #cbd5e1; }
.insight-strip li::before { content: "\2713"; flex-shrink: 0; width: 20px; height: 20px; border-radius: 50%; background: rgba(165, 180, 252, .25); color: #bfdbfe; font-size: 11px; font-weight: 700; display: flex; align-items: center; justify-content: center; margin-top: 1px; }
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
.tl-step.current .tl-dot { border-color: var(--brand-1); box-shadow: 0 0 0 4px rgba(79, 70, 229, .15); color: var(--brand-1); }
.tl-step.todo { opacity: .55; }
.tl-title { font-weight: 700; font-size: 14px; }
.tl-date { font-size: 12.5px; color: var(--muted); }
.initial-tile { width: 40px; height: 40px; border-radius: 10px; background: linear-gradient(135deg, #4f46e5, #312e81); color: #fff; display: inline-flex; align-items: center; justify-content: center; font-weight: 800; font-size: 14px; flex-shrink: 0; }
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
.labels { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; }
.label-card { border: 1px dashed #94a3b8; border-radius: 10px; padding: 14px 10px; text-align: center; break-inside: avoid; }
.label-card .label-name { font-weight: 700; font-size: 14px; }
.label-card .label-price { font-size: 17px; font-weight: 800; margin-top: 4px; }
.label-card .label-code { font-size: 12px; color: var(--muted); margin-top: 2px; }
.label-card svg { max-width: 190px; width: 100%; height: auto; }
@media print {
  .sidebar, .topbar, .detail-panel, .detail-backdrop, .no-print { display: none !important; }
  .layout { display: block; }
  body { background: #fff; }
  .print-only { display: block !important; }
  .panel, .card { box-shadow: none; break-inside: avoid; }
  .labels { grid-template-columns: repeat(3, 1fr); }
  .label-card { border: 1px solid #334155; }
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
/* Barcode scanner modal (camera). Markup + JS live only on the Products,
   New Sale and Billing pages; these styles are inert elsewhere. */
.scan-modal { position: fixed; inset: 0; z-index: 90; display: none; align-items: flex-start; justify-content: center; padding: 18px; background: rgba(15,23,42,.55); }
.scan-modal.open { display: flex; }
.scan-card { background: var(--surface); color: var(--ink); border-radius: 16px; box-shadow: 0 18px 50px rgba(2,6,23,.28); width: min(480px, 100%); max-height: calc(100vh - 36px); overflow: auto; padding: 18px; }
.scan-card h3 { margin: 0; }
#scan-reader { width: 100%; min-height: 220px; border-radius: 12px; overflow: hidden; background: #0f172a; }
#scan-reader video { width: 100% !important; }
.scan-error { color: #b42318; font-weight: 600; }
.scan-manual { margin-top: 12px; }
.scan-manual label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 6px; }
.scan-manual input { flex: 1; min-width: 0; }
.scan-found, .scan-notfound { margin-top: 14px; padding: 12px; border: 1px solid #e2e8f0; border-radius: 12px; background: var(--bg); }
.prod-field { position: relative; }
.prod-suggest { position: absolute; z-index: 30; left: 0; right: 0; top: 100%; margin-top: 4px; background: var(--surface); border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 10px 30px rgba(2,6,23,.18); max-height: 260px; overflow: auto; }
.prod-suggest button { display: block; width: 100%; text-align: left; background: none; border: 0; padding: 8px 10px; cursor: pointer; font: inherit; color: var(--ink); }
.prod-suggest button:hover { background: var(--bg); }
.prod-suggest .no-match { padding: 8px 10px; color: var(--ink-soft); }
/* Billing (POS) cart -- qty steppers inside the cart table. */
.bill-qty { display: inline-flex; align-items: center; gap: 4px; }
.bill-qty button { min-width: 28px; height: 28px; padding: 0 8px; margin: 0; }
.bill-qty .qty-val { min-width: 22px; text-align: center; font-weight: 600; }
.scan-stock-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: end; margin-top: 10px; }
.scan-stock-form .field { flex: 1; min-width: 120px; }
.scan-stock-form button { margin: 0; }
@media (max-width: 480px) { .scan-modal { padding: 10px; } .scan-card { padding: 14px; } }
/* =====================================================================
   PREMIUM THEME  (v3) -- layered over the base styles above.
   Midnight sidebar, indigo accent, glass topbar, soft depth.
   ===================================================================== */
:root {
  --bg: #f4f5fa;
  --surface: #ffffff;
  --surface-2: #f8f9fd;
  --ink: #0b1020;
  --ink-soft: #343b52;
  --muted: #6b7390;
  --line: #e6e8f2;
  --brand-1: #4f46e5;
  --brand-2: #312e81;
  --brand-grad: linear-gradient(135deg, #6366f1 0%, #4f46e5 48%, #3730a3 100%);
  --gold: #f2b84b;
  --ring: rgba(79, 70, 229, .18);
  --radius: 18px;
  --shadow-sm: 0 1px 2px rgba(16, 24, 64, .05);
  --shadow-md: 0 1px 2px rgba(16, 24, 64, .04), 0 10px 30px rgba(16, 24, 64, .07);
  --shadow-lg: 0 4px 8px rgba(16, 24, 64, .06), 0 24px 56px rgba(16, 24, 64, .14);
  --font-display: "Plus Jakarta Sans", "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
}
[data-theme="dark"] {
  --bg: #080c18;
  --surface: #101731;
  --surface-2: #151d3b;
  --ink: #eef1fb;
  --ink-soft: #c9cfe6;
  --muted: #8f98b8;
  --line: #222c4d;
  --ring: rgba(129, 140, 248, .32);
  --shadow-sm: 0 1px 2px rgba(0, 0, 0, .4);
  --shadow-md: 0 1px 2px rgba(0, 0, 0, .4), 0 10px 30px rgba(0, 0, 0, .45);
  --shadow-lg: 0 4px 8px rgba(0, 0, 0, .45), 0 24px 56px rgba(0, 0, 0, .6);
}
html { scroll-behavior: smooth; }
body {
  background:
    radial-gradient(900px 480px at 85% -8%, rgba(99, 102, 241, .10), transparent 60%),
    radial-gradient(700px 420px at 10% 0%, rgba(242, 184, 75, .06), transparent 60%),
    var(--bg);
  background-attachment: fixed;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}
[data-theme="dark"] body {
  background:
    radial-gradient(900px 480px at 85% -8%, rgba(99, 102, 241, .16), transparent 60%),
    radial-gradient(700px 420px at 10% 0%, rgba(242, 184, 75, .04), transparent 60%),
    var(--bg);
}
::selection { background: rgba(99, 102, 241, .28); }
* { scrollbar-width: thin; scrollbar-color: rgba(120, 128, 170, .45) transparent; }
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-thumb { background: rgba(120, 128, 170, .4); border-radius: 999px; border: 2px solid transparent; background-clip: padding-box; }
:focus-visible { outline: 2px solid var(--brand-1); outline-offset: 2px; }

/* ---------- sidebar ---------- */
.sidebar {
  width: 268px;
  background:
    radial-gradient(420px 260px at 0% 0%, rgba(99, 102, 241, .30), transparent 70%),
    radial-gradient(360px 240px at 100% 100%, rgba(242, 184, 75, .10), transparent 70%),
    linear-gradient(180deg, #0a0f24 0%, #0b1130 60%, #0d1438 100%);
  border-right: 1px solid rgba(255, 255, 255, .05);
  padding: 20px 14px 16px;
  transition: transform .28s cubic-bezier(.2, .8, .2, 1), margin .28s cubic-bezier(.2, .8, .2, 1);
}
.sidebar::before { display: none; }
.main { width: calc(100% - 268px); }
.brand { padding: 4px 8px 20px; }
.brand-mark {
  background: linear-gradient(135deg, #818cf8, #4f46e5 55%, #3730a3);
  box-shadow: 0 8px 22px rgba(79, 70, 229, .5), inset 0 1px 0 rgba(255, 255, 255, .35);
  font-family: var(--font-display);
}
.brand-name { font-family: var(--font-display); letter-spacing: -.02em; }
.brand-sub { color: var(--gold); letter-spacing: .2em; font-size: 9.5px; }
.sidebar h3 { color: #6b76a0; font-size: 10px; letter-spacing: .18em; padding: 20px 12px 7px; }
.sidebar a { color: #b6bedb; border-radius: 11px; padding: 8.5px 12px; position: relative; }
.sidebar a svg { color: #6b76a0; }
.sidebar a:hover { background: rgba(255, 255, 255, .06); color: #fff; }
.sidebar a:hover svg { color: #c7d0ff; }
.sidebar a.active {
  background: linear-gradient(90deg, rgba(99, 102, 241, .34), rgba(99, 102, 241, .12));
  color: #fff;
  box-shadow: inset 0 0 0 1px rgba(165, 180, 252, .22);
}
.sidebar a.active::before { content: ""; position: absolute; left: -14px; top: 9px; bottom: 9px; width: 4px; border-radius: 0 4px 4px 0; background: var(--gold); box-shadow: 0 0 12px rgba(242, 184, 75, .7); }
.sidebar a.active svg { color: #c7d0ff; }
.sidebar .side-foot { color: #6b76a0; border-top-color: rgba(255, 255, 255, .07); }
.nav-overlay { display: none; }

/* ---------- topbar ---------- */
.topbar { height: 66px; background: rgba(255, 255, 255, .72); backdrop-filter: saturate(160%) blur(16px); -webkit-backdrop-filter: saturate(160%) blur(16px); border-bottom: 1px solid rgba(16, 24, 64, .06); gap: 12px; }
[data-theme="dark"] .topbar { background: rgba(10, 15, 36, .72); border-bottom-color: rgba(255, 255, 255, .06); }
.icon-btn { width: 38px; height: 38px; padding: 0; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: var(--surface); color: var(--ink-soft); border: 1px solid var(--line); box-shadow: none; flex-shrink: 0; cursor: pointer; }
.icon-btn:hover { transform: none; filter: none; border-color: var(--brand-1); color: var(--brand-1); box-shadow: 0 0 0 3px var(--ring); }
.icon-btn::after { display: none; }
.icon-btn svg { width: 18px; height: 18px; flex-shrink: 0; }
.bell, .theme-toggle { width: 38px; height: 38px; padding: 0; border-radius: 12px; background: var(--surface); border: 1px solid var(--line); color: var(--ink-soft); box-shadow: none; }
.bell:hover, .theme-toggle:hover { transform: none; filter: none; border-color: var(--brand-1); color: var(--brand-1); box-shadow: 0 0 0 3px var(--ring); }
.theme-toggle::after { display: none; }
.bell svg, .theme-toggle svg { width: 18px; height: 18px; flex-shrink: 0; }
.bell-badge { border-color: var(--surface); background: linear-gradient(135deg, #f43f5e, #e11d48); }
.top-search { background: var(--surface); border-radius: 12px; width: 300px; padding: 7px 8px 7px 13px; }
.top-search input { color: var(--ink); }
.kbd { font: 600 11px/1 var(--font-display); color: var(--muted); border: 1px solid var(--line); border-bottom-width: 2px; border-radius: 6px; padding: 4px 6px; background: var(--surface-2); white-space: nowrap; flex-shrink: 0; }
.topbar .crumb { font-weight: 500; }
.topbar .crumb b { font-family: var(--font-display); }
.lang-toggle { border-radius: 12px; background: var(--surface); padding: 8px 13px; }
.user-chip { display: flex; align-items: center; gap: 10px; padding: 4px 12px 4px 4px; border: 1px solid var(--line); border-radius: 999px; background: var(--surface); }
.user-avatar { margin: 0; width: 32px; height: 32px; line-height: 32px; background: linear-gradient(135deg, #f2b84b, #e08a1e); color: #3b2300; font-family: var(--font-display); box-shadow: 0 4px 10px rgba(224, 138, 30, .35); }
.topbar .user { font-weight: 600; color: var(--ink); line-height: 1.2; }
.topbar .user small { font-weight: 500; font-size: 11px; }

/* ---------- content ---------- */
.content { width: 100%; min-width: 0; max-width: 1240px; padding: 30px 32px 20px; animation: pageIn .45s cubic-bezier(.2, .8, .2, 1) both; }
@keyframes pageIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
.main h2 { font-size: 28px; letter-spacing: -.03em; margin-bottom: 6px; }
.hint { font-size: 14px; }
.page-foot { opacity: .7; font-size: 12px; }

/* ---------- cards / panels ---------- */
.card, .panel { border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow-md); }
.panel { padding: 22px 24px; }
.panel h3 { font-size: 16px; }
.card::before { height: 3px; }
.card.c1::before { background: linear-gradient(90deg, #6366f1, #4338ca); }
.card.c2::before { background: linear-gradient(90deg, #0ea5e9, #22d3ee); }
.card.c3::before { background: linear-gradient(90deg, #f59e0b, #fbbf24); }
.card.c4::before { background: linear-gradient(90deg, #f43f5e, #fb7185); }
.card.c1 .card-ico { background: linear-gradient(135deg, #6366f1, #4338ca); }
.card .num { letter-spacing: -.035em; }
.card:hover { transform: translateY(-3px); box-shadow: var(--shadow-lg); }
.card-ico { border-radius: 13px; }
.kpi-dark {
  background:
    radial-gradient(240px 160px at 100% 0%, rgba(99, 102, 241, .45), transparent 70%),
    linear-gradient(160deg, #11183d 0%, #1b1f5c 100%);
  border: 1px solid rgba(165, 180, 252, .16);
  box-shadow: 0 14px 34px rgba(30, 27, 90, .30);
}
.kpi-dark::before { background: linear-gradient(90deg, var(--gold), #fde68a); }
.kpi-dark .lbl { color: #c7d0ff; }
.kpi-dark .cap { color: #98a2d4; }
.insight-strip { background: radial-gradient(260px 160px at 100% 0%, rgba(99, 102, 241, .4), transparent 70%), linear-gradient(160deg, #11183d 0%, #1b1f5c 100%); border-color: rgba(165, 180, 252, .16); }
[data-theme="dark"] .card, [data-theme="dark"] .panel { background: var(--surface); }
[data-theme="dark"] .kpi-dark { background: radial-gradient(240px 160px at 100% 0%, rgba(99, 102, 241, .4), transparent 70%), linear-gradient(160deg, #141c47 0%, #1d2166 100%); }
[data-theme="dark"] .wow.flat { background: rgba(255, 255, 255, .1); color: #c9cfe6; }
[data-theme="dark"] .stock-bar, [data-theme="dark"] .status-bar { background: #1b2447; }
.qa-btn { border-radius: 13px; padding: 10px 15px; }
.qa-btn:hover { border-color: var(--brand-1); color: var(--brand-1); }

/* ---------- tables ---------- */
table { font-size: 14px; }
th { background: var(--surface-2); color: var(--muted); font-size: 10.5px; letter-spacing: .09em; padding: 11px 12px; border-bottom: 1px solid var(--line); }
td { padding: 12px; }
tbody tr, tr { transition: background .15s ease; }
tbody tr:hover td { background: rgba(99, 102, 241, .055); }
[data-theme="dark"] th { background: var(--surface-2); }
[data-theme="dark"] tbody tr:hover td { background: rgba(129, 140, 248, .09); }
tr[data-detail] { cursor: pointer; }
.badge { padding: 4px 11px; font-size: 11.5px; letter-spacing: .01em; }
.badge-green { background: #e3f8ec; color: #11743b; }
.badge-amber { background: #fff1d6; color: #9a5b00; }
.badge-red { background: #ffe3e6; color: #b4172f; }
.badge-blue { background: #e4e8ff; color: #3a3fc4; }
[data-theme="dark"] .badge-green { background: rgba(34, 197, 94, .16); color: #86efac; }
[data-theme="dark"] .badge-amber { background: rgba(245, 158, 11, .18); color: #fcd34d; }
[data-theme="dark"] .badge-red { background: rgba(244, 63, 94, .2); color: #fda4af; }
[data-theme="dark"] .badge-blue { background: rgba(99, 102, 241, .24); color: #c7d0ff; }
.code-cell { white-space: nowrap; }
.code-cell svg { max-width: 120px; max-height: 44px; vertical-align: middle; }
.code-cell .qr { width: 44px; height: 44px; vertical-align: middle; margin-left: 8px; }
.code-cell .qr canvas, .code-cell .qr img { width: 44px !important; height: 44px !important; }
td img { vertical-align: middle; }

/* ---------- forms & buttons ---------- */
input, select, textarea { border-radius: 12px; border: 1px solid #d9dcea; background: var(--surface); padding: 10px 13px; }
textarea { font-family: inherit; font-size: 14px; color: var(--ink); }
input::placeholder { color: #9aa1bb; }
[data-theme="dark"] input, [data-theme="dark"] select, [data-theme="dark"] textarea { background: #0c1228; border-color: #252f55; color: var(--ink); }
[data-theme="dark"] .top-search, [data-theme="dark"] .lang-toggle, [data-theme="dark"] .bell, [data-theme="dark"] .theme-toggle, [data-theme="dark"] .user-chip, [data-theme="dark"] .icon-btn { background: var(--surface); }
[data-theme="dark"] .top-search input { background: transparent; }
input[type=checkbox], input[type=radio] { width: auto; accent-color: var(--brand-1); }
button, .btn { border-radius: 12px; background: var(--brand-grad); box-shadow: 0 6px 16px rgba(79, 70, 229, .32), inset 0 1px 0 rgba(255, 255, 255, .22); letter-spacing: .005em; }
button:hover, .btn:hover { box-shadow: 0 10px 22px rgba(79, 70, 229, .38), inset 0 1px 0 rgba(255, 255, 255, .25); }
button:active, .btn:active { transform: translateY(0); filter: brightness(.97); }
.btn-small { padding: 8px 14px; border-radius: 10px; }
.btn-ghost { background: var(--surface); color: var(--ink-soft); border: 1px solid var(--line); box-shadow: none; }
.btn-ghost:hover { background: var(--surface-2); border-color: var(--brand-1); color: var(--brand-1); box-shadow: none; }
.btn-danger { background: #ffe9ec; color: #b4172f; }
.btn-danger:hover { background: #ffd5db; }
[data-theme="dark"] .btn-danger { background: rgba(244, 63, 94, .18); color: #fda4af; }
[data-theme="dark"] .btn-danger:hover { background: rgba(244, 63, 94, .3); }
.btn-ghost::after, .btn-danger::after { display: none; }
.pager-btn { border-radius: 10px; }

/* ---------- chips / pager ---------- */
.filter-chips { gap: 8px; margin: 4px 0 12px; }
.chip { display: inline-flex; align-items: center; gap: 7px; padding: 7px 14px; border-radius: 999px; font-size: 13px; color: var(--ink-soft); text-decoration: none; transition: all .16s ease; }
.chip b { font-size: 11.5px; background: var(--surface-2); border: 1px solid var(--line); border-radius: 999px; padding: 1px 8px; }
.chip:hover { border-color: var(--brand-1); color: var(--brand-1); text-decoration: none; }
.chip.active { background: var(--brand-grad); border-color: transparent; color: #fff; box-shadow: 0 6px 14px rgba(79, 70, 229, .3); }
.chip.active b { background: rgba(255, 255, 255, .2); border-color: transparent; color: #fff; }
.srv-pager { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; padding: 14px 2px 0; font-size: 13px; }
.pg-links { display: inline-flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.pg { min-width: 34px; height: 34px; padding: 0 11px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--line); border-radius: 10px; background: var(--surface); color: var(--ink-soft); font-weight: 600; text-decoration: none; transition: all .16s ease; }
.pg:hover { border-color: var(--brand-1); color: var(--brand-1); text-decoration: none; }
.pg.on { background: var(--brand-grad); color: #fff; border-color: transparent; box-shadow: 0 6px 14px rgba(79, 70, 229, .3); }
.pg-gap { color: var(--muted); padding: 0 2px; }
.stock-bar { height: 8px; }

/* ---------- toasts (flash messages) ---------- */
.flash { display: none; }
.toasts { position: fixed; top: 78px; right: 22px; z-index: 120; display: flex; flex-direction: column; gap: 10px; width: min(380px, calc(100vw - 32px)); pointer-events: none; }
.toast { pointer-events: auto; display: flex; gap: 12px; align-items: flex-start; background: var(--surface); color: var(--ink); border: 1px solid var(--line); border-left: 4px solid var(--brand-1); border-radius: 14px; padding: 13px 14px; box-shadow: var(--shadow-lg); font-size: 14px; line-height: 1.45; animation: toastIn .4s cubic-bezier(.2, .8, .2, 1) both; }
.toast.error { border-left-color: #e11d48; }
.toast.out { animation: toastOut .3s ease both; }
.toast .t-ico { width: 22px; height: 22px; border-radius: 50%; flex-shrink: 0; display: flex; align-items: center; justify-content: center; background: rgba(79, 70, 229, .14); color: var(--brand-1); font-size: 13px; font-weight: 800; margin-top: 1px; }
.toast.error .t-ico { background: rgba(225, 29, 72, .14); color: #e11d48; }
.toast .t-msg { flex: 1; min-width: 0; }
.toast .t-x { background: none; box-shadow: none; padding: 0 2px; color: var(--muted); font-size: 18px; line-height: 1; border-radius: 6px; }
.toast .t-x:hover { background: none; box-shadow: none; transform: none; filter: none; color: var(--ink); }
.toast .t-x::after { display: none; }
@keyframes toastIn { from { opacity: 0; transform: translateX(24px) scale(.97); } to { opacity: 1; transform: none; } }
@keyframes toastOut { to { opacity: 0; transform: translateX(24px); } }

/* ---------- command palette ---------- */
.cmdk { position: fixed; inset: 0; z-index: 140; display: none; align-items: flex-start; justify-content: center; padding: 11vh 16px 16px; background: rgba(8, 12, 30, .55); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); }
.cmdk.open { display: flex; animation: fadeIn .18s ease both; }
@keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
.cmdk-card { width: min(640px, 100%); background: var(--surface); border: 1px solid var(--line); border-radius: 20px; box-shadow: 0 30px 80px rgba(8, 12, 30, .5); overflow: hidden; animation: pop .22s cubic-bezier(.2, .8, .2, 1) both; }
@keyframes pop { from { opacity: 0; transform: translateY(10px) scale(.98); } to { opacity: 1; transform: none; } }
.cmdk-in { display: flex; align-items: center; gap: 12px; padding: 16px 18px; border-bottom: 1px solid var(--line); }
.cmdk-in svg { width: 20px; height: 20px; color: var(--muted); flex-shrink: 0; }
.cmdk-in input { flex: 1; border: none; background: transparent; padding: 0; font-size: 16px; box-shadow: none; border-radius: 0; color: var(--ink); }
.cmdk-in input:focus { box-shadow: none; border: none; }
.cmdk-list { max-height: min(56vh, 420px); overflow-y: auto; padding: 8px; }
.cmdk-sec { font-size: 10.5px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: var(--muted); padding: 10px 12px 6px; }
.cmdk-item { display: flex; align-items: center; gap: 12px; padding: 10px 12px; border-radius: 12px; color: var(--ink); text-decoration: none; cursor: pointer; font-size: 14.5px; }
.cmdk-item:hover { text-decoration: none; }
.cmdk-item.sel { background: rgba(99, 102, 241, .12); }
.cmdk-item .ci { width: 32px; height: 32px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--line); display: flex; align-items: center; justify-content: center; color: var(--brand-1); flex-shrink: 0; }
.cmdk-item .ci svg { width: 16px; height: 16px; }
.cmdk-item .ct { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.cmdk-item .cs { color: var(--muted); font-size: 12.5px; white-space: nowrap; }
.cmdk-empty { padding: 28px 12px; text-align: center; color: var(--muted); font-size: 14px; }
.cmdk-foot { display: flex; gap: 16px; padding: 10px 16px; border-top: 1px solid var(--line); background: var(--surface-2); font-size: 12px; color: var(--muted); }
.cmdk-foot .kbd { margin-right: 5px; }

/* ---------- page progress bar ---------- */
.nprog { position: fixed; top: 0; left: 0; height: 3px; width: 0; z-index: 200; background: linear-gradient(90deg, var(--gold), #818cf8, #4f46e5); box-shadow: 0 0 10px rgba(99, 102, 241, .7); transition: width .4s ease, opacity .3s ease; opacity: 0; pointer-events: none; }
.nprog.on { opacity: 1; }


/* ---------- layout fixes ---------- */
.toolbar > div[style*="flex:1"] { flex: 1 1 280px !important; min-width: 220px !important; }
.toolbar select { min-width: 150px; }
#productsTable td, #productsTable th { white-space: nowrap; }
#productsTable td:nth-child(2) { white-space: normal; min-width: 170px; }
#productsTable td:last-child { white-space: nowrap; }
#productsTable td:last-child form { display: inline-block; margin-left: 4px; }
#productsTable .code-cell svg { max-width: 100px; }
.ai-mic { padding: 8px 11px; flex-shrink: 0; }
.ai-mic svg { flex-shrink: 0; }

.greet { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; font-size: 13.5px; color: var(--muted); }
.greet b { color: var(--brand-1); font-family: var(--font-display); font-size: 14px; }
.greet:empty { display: none; }

/* ---------- premium pass 2 ---------- */
.hero { position: relative; overflow: hidden; display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap; padding: 26px 30px; margin-bottom: 22px; border-radius: 22px; color: #fff;
  background: radial-gradient(420px 220px at 95% 0%, rgba(242, 184, 75, .35), transparent 65%), radial-gradient(520px 300px at 0% 100%, rgba(129, 140, 248, .55), transparent 65%), linear-gradient(135deg, #1c1f63 0%, #2d2a8f 55%, #4338ca 100%);
  box-shadow: 0 22px 50px rgba(49, 46, 129, .32), inset 0 1px 0 rgba(255, 255, 255, .15); }
.hero::after { content: ""; position: absolute; inset: 0; background-image: radial-gradient(rgba(255, 255, 255, .14) 1px, transparent 1.4px); background-size: 22px 22px; opacity: .35; pointer-events: none; mask-image: linear-gradient(90deg, transparent, #000 70%); -webkit-mask-image: linear-gradient(90deg, transparent, #000 70%); }
.hero > * { position: relative; z-index: 1; }
.hero-eyebrow { display: inline-block; font-size: 11.5px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: #f6d28b; }
.hero-title { font-family: var(--font-display); font-size: 28px; font-weight: 800; letter-spacing: -.025em; line-height: 1.2; margin-top: 6px; }
.hero-sub { margin-top: 4px; color: #c7d0ff; font-size: 14px; }
.hero-cta { display: flex; gap: 10px; flex-wrap: wrap; }
.hero-btn { background: linear-gradient(135deg, #f7c967, #e9a42d); color: #3b2300; box-shadow: 0 8px 20px rgba(0, 0, 0, .25), inset 0 1px 0 rgba(255, 255, 255, .5); }
.hero-btn:hover { box-shadow: 0 12px 26px rgba(0, 0, 0, .3), inset 0 1px 0 rgba(255, 255, 255, .5); }
.hero-btn.ghost { background: rgba(255, 255, 255, .12); color: #fff; border: 1px solid rgba(255, 255, 255, .28); box-shadow: none; backdrop-filter: blur(6px); }
.hero-btn.ghost:hover { background: rgba(255, 255, 255, .2); box-shadow: none; }
.top-cta { background: linear-gradient(135deg, #f7c967, #e9a42d); color: #3b2300; box-shadow: 0 6px 16px rgba(233, 164, 45, .35), inset 0 1px 0 rgba(255, 255, 255, .5); flex-shrink: 0; padding: 9px 15px; }
.top-cta:hover { box-shadow: 0 10px 22px rgba(233, 164, 45, .45), inset 0 1px 0 rgba(255, 255, 255, .5); }
.top-cta svg { width: 14px; height: 14px; flex-shrink: 0; }
@media (max-width: 860px) { .top-cta { display: none; } .hero { padding: 20px; } .hero-title { font-size: 22px; } }
.main h2 { position: relative; padding-left: 16px; }
.main h2::before { content: ""; position: absolute; left: 0; top: 5px; bottom: 5px; width: 5px; border-radius: 6px; background: linear-gradient(180deg, #f2b84b, #4f46e5); }
.hint { padding-left: 16px; max-width: 880px; }
.panel h3 { display: flex; align-items: center; gap: 9px; }
.panel h3::before { content: ""; width: 8px; height: 8px; border-radius: 3px; background: linear-gradient(135deg, #f2b84b, #e08a1e); flex-shrink: 0; box-shadow: 0 0 0 3px rgba(242, 184, 75, .18); }
input, select { height: 44px; }
input[type=checkbox], input[type=radio], input[type=file], input[type=hidden] { height: auto; }
input[type=color] { padding: 3px; }
select { appearance: none; -webkit-appearance: none; padding-right: 38px; background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%236b7390' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'><path d='m6 9 6 6 6-6'/></svg>"); background-repeat: no-repeat; background-position: right 13px center; }
label { font-size: 12.5px; letter-spacing: .01em; }
label:has(> input[type=checkbox]), label:has(> input[type=radio]) { display: flex; align-items: center; gap: 9px; font-weight: 500; cursor: pointer; }
label > input[type=checkbox], label > input[type=radio] { margin: 0; width: 17px; height: 17px; flex-shrink: 0; }
.form-grid { gap: 16px 18px; }
.panel .btn-small, .toolbar .btn-small { height: 38px; }
.toolbar .btn-small, .toolbar button, .toolbar a.btn { white-space: nowrap; }
td:first-child { font-variant-numeric: tabular-nums; }
tr[data-detail]:hover td { background: rgba(99, 102, 241, .07); }
tr[data-detail]:hover td:first-child { box-shadow: inset 3px 0 0 var(--gold); }
table .btn-small { height: 34px; padding: 6px 12px; }
.card { background-image: linear-gradient(180deg, rgba(255, 255, 255, .6), rgba(255, 255, 255, 0)); }
[data-theme="dark"] .card { background-image: linear-gradient(180deg, rgba(255, 255, 255, .04), rgba(255, 255, 255, 0)); }
.kpi-dark { background-image: radial-gradient(240px 160px at 100% 0%, rgba(99, 102, 241, .45), transparent 70%), linear-gradient(160deg, #11183d 0%, #1b1f5c 100%); }
.side-user { display: flex; align-items: center; gap: 11px; padding: 12px; margin-bottom: 12px; border-radius: 14px; background: rgba(255, 255, 255, .05); border: 1px solid rgba(255, 255, 255, .08); text-align: left; }
.side-user .av { width: 36px; height: 36px; border-radius: 11px; display: flex; align-items: center; justify-content: center; font: 800 15px var(--font-display); background: linear-gradient(135deg, #f7c967, #e08a1e); color: #3b2300; flex-shrink: 0; }
.side-user b { display: block; color: #fff; font-size: 13.5px; font-weight: 700; line-height: 1.2; }
.side-user span { color: #8b95bd; font-size: 11.5px; }

.top-search input { height: auto; border: none; box-shadow: none; padding: 4px 0; background: transparent; }
.top-search input:focus { box-shadow: none; border: none; }
td:first-child { white-space: nowrap; }
.insight-row { display: grid; grid-template-columns: 1fr; gap: 18px; margin-bottom: 18px; }
.insight-row.has-hol { grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr); }
.kv { margin-bottom: 14px; }
.insight-row .panel { margin-bottom: 0; }
@media (max-width: 860px) { .insight-row { grid-template-columns: 1fr; } }
.ai-card { background: radial-gradient(300px 160px at 100% 0%, rgba(99, 102, 241, .10), transparent 70%), var(--surface); }
.ai-badge { margin-left: auto; font: 700 10px var(--font-display); letter-spacing: .08em; text-transform: uppercase; padding: 3px 9px; border-radius: 999px; background: rgba(79, 70, 229, .12); color: var(--brand-1); }
.ai-out { font-size: 14px; line-height: 1.55; min-height: 40px; }
.ai-actions { margin-top: 12px; }
.ai-tips { margin: 0; padding: 0; list-style: none; display: grid; gap: 9px; }
.ai-tips li { position: relative; padding: 10px 12px 10px 34px; border-radius: 12px; background: var(--surface-2); border: 1px solid var(--line); }
.ai-tips li::before { content: "\u2726"; position: absolute; left: 12px; top: 9px; color: var(--gold); font-size: 14px; }

.sa-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr); gap: 18px; margin-bottom: 18px; }
.sa-grid .panel { margin-bottom: 0; }
@media (max-width: 960px) { .sa-grid { grid-template-columns: 1fr; } }
.sa-reader { width: 100%; min-height: 180px; border-radius: 14px; overflow: hidden; background: #0b1020; }
.sa-reader video { border-radius: 14px; }
.sa-manual { display: flex; gap: 8px; margin-top: 12px; }
.sa-manual input { flex: 1; min-width: 0; }
.sa-opts { display: flex; gap: 18px; flex-wrap: wrap; align-items: center; margin-top: 12px; font-size: 13px; }
.sa-opts label { display: flex; align-items: center; gap: 8px; }
.sa-empty { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; min-height: 260px; text-align: center; }
.sa-ico { font-size: 42px; opacity: .8; }
.sa-head { display: flex; gap: 14px; align-items: center; }
.sa-img { width: 72px; height: 72px; border-radius: 16px; object-fit: contain; background: var(--surface-2); border: 1px solid var(--line); flex-shrink: 0; }
.sa-img-ph { display: flex; align-items: center; justify-content: center; font-size: 30px; }
.sa-row { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; }
.sa-row label { display: grid; gap: 6px; }
/* ---------- misc polish ---------- */
.detail-panel { border-radius: 22px 0 0 22px; }
.scan-card { border-radius: 20px; }
.rail-row { border-bottom-color: var(--line); }
body.nav-collapsed .sidebar { margin-left: -268px; }
body.nav-collapsed .main { width: 100%; }
@media (min-width: 861px) { .menu-btn { display: inline-flex; } }
.menu-btn { display: inline-flex; }

/* ---------- mobile: off-canvas drawer instead of stacked menu ---------- */
@media (max-width: 860px) {
  .layout { display: block; }
  .sidebar { position: fixed; z-index: 100; top: 0; left: 0; bottom: 0; width: min(290px, 86vw); height: 100vh; padding: 20px 14px 16px; flex-direction: column; flex-wrap: nowrap; align-items: stretch; overflow-y: auto; transform: translateX(-102%); margin-left: 0 !important; box-shadow: 0 0 60px rgba(0, 0, 0, .5); }
  body.nav-open .sidebar { transform: none; }
  .sidebar h3 { display: block; }
  .sidebar .side-foot { display: block; }
  .brand { width: auto; padding: 4px 8px 20px; margin-bottom: 18px; }
  .sidebar a { padding: 9px 12px; }
  .nav-overlay { display: block; position: fixed; inset: 0; z-index: 90; background: rgba(8, 12, 30, .55); backdrop-filter: blur(3px); opacity: 0; pointer-events: none; transition: opacity .25s ease; }
  body.nav-open .nav-overlay { opacity: 1; pointer-events: auto; }
  body.nav-open { overflow: hidden; }
  .main, body.nav-collapsed .main { width: 100%; }
  .topbar { padding: 0 14px; gap: 8px; }
  .topbar .crumb { display: block; font-size: 13px; overflow: hidden; text-overflow: ellipsis; }
  .topbar .crumb span.c-pre { display: none; }
  .top-search { display: none; }
  .content { padding: 20px 16px 12px; }
  .main h2 { font-size: 23px; }
  .toasts { top: 72px; right: 12px; }
  .user-chip { padding: 3px; }
  .user-chip .user { display: none; }
  .lang-toggle { padding: 8px 10px; }
  .cards-5 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 520px) {
  .cards-5 { gap: 12px; }
  .topbar .lang-toggle:not(#install-btn) { display: none; }
  .toolbar > * { flex: 1 1 auto; }
  .srv-pager { justify-content: center; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; scroll-behavior: auto !important; }
}
@media print {
  .toasts, .cmdk, .nav-overlay, .nprog { display: none !important; }
  .content { animation: none; padding: 0; max-width: none; }
  body { background: #fff !important; }
}

/* ===== PASS 3 : polish, billing receipt layout, mobile bottom nav, shortcuts ===== */
html { scroll-behavior: smooth; }
::selection { background: rgba(99, 102, 241, .25); }
body { background-image: radial-gradient(900px 500px at 105% -10%, rgba(99, 102, 241, .10), transparent 60%), radial-gradient(700px 420px at -10% 110%, rgba(242, 184, 75, .08), transparent 60%); background-attachment: fixed; }
* { scrollbar-width: thin; scrollbar-color: rgba(100, 116, 139, .45) transparent; }
::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-thumb { background: rgba(100, 116, 139, .4); border-radius: 99px; border: 2px solid transparent; background-clip: padding-box; }
::-webkit-scrollbar-thumb:hover { background: rgba(100, 116, 139, .65); background-clip: padding-box; border: 2px solid transparent; }

/* cards & buttons: depth + tactile feel */
.panel, .card { transition: transform .25s cubic-bezier(.2, .8, .2, 1), box-shadow .25s ease, border-color .25s ease; }
.card:hover { transform: translateY(-3px); box-shadow: 0 18px 40px -12px rgba(30, 27, 90, .35); }
.panel:hover { box-shadow: 0 14px 34px -16px rgba(30, 27, 90, .22); }
button:not(.t-x):active, .btn:active, a.btn:active { transform: translateY(1px) scale(.97); }
:where(a, button, input, select, textarea, summary):focus-visible { outline: 3px solid rgba(99, 102, 241, .45); outline-offset: 2px; border-radius: 10px; }
.cards .card, .kpi-row .card { animation: p3rise .55s cubic-bezier(.2, .8, .2, 1) both; }
.cards .card:nth-child(2), .kpi-row .card:nth-child(2) { animation-delay: .06s; }
.cards .card:nth-child(3), .kpi-row .card:nth-child(3) { animation-delay: .12s; }
.cards .card:nth-child(4), .kpi-row .card:nth-child(4) { animation-delay: .18s; }
.cards .card:nth-child(5), .kpi-row .card:nth-child(5) { animation-delay: .24s; }
@keyframes p3rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .cards .card, .kpi-row .card { animation: none; } html { scroll-behavior: auto; } }

/* tables */
table tbody tr { transition: background .15s ease; }
table tbody tr:hover td { background: rgba(99, 102, 241, .06); }
[data-theme="dark"] table tbody tr:hover td { background: rgba(129, 140, 248, .10); }

/* empty / failed-chart states */
#billEmptyHint { border: 2px dashed var(--line); border-radius: 16px; padding: 30px 16px; text-align: center; color: var(--muted); background: var(--surface-2); margin: 14px 0 0; }
.chart-fail { display: flex; align-items: center; justify-content: center; min-height: 140px; text-align: center; color: var(--muted); font-size: 13.5px; border: 2px dashed var(--line); border-radius: 14px; padding: 16px; }

/* billing: two-column workspace + receipt */
@media (min-width: 1100px) {
  #billForm { display: grid; grid-template-columns: minmax(0, 1fr) 380px; gap: 20px; align-items: start; }
  #billForm > .panel { margin: 0; }
  #billForm > .panel:nth-of-type(1) { grid-column: 1; grid-row: 1; }
  #billForm > .panel:nth-of-type(2) { grid-column: 1; grid-row: 2; }
  #billForm > .panel:nth-of-type(3) { grid-column: 2; grid-row: 1 / span 2; position: sticky; top: 86px; }
}
#billForm > .panel:nth-of-type(3) { background: linear-gradient(180deg, var(--surface), var(--surface-2)); border-top: 4px solid var(--gold); }
#billForm .kv { display: grid; grid-template-columns: 1fr auto; gap: 10px 0; padding: 6px 0 14px; border-bottom: 2px dashed var(--line); margin-bottom: 16px; }
#billForm .kv dd { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }
#billForm .kv dt:nth-last-of-type(1), #billForm .kv dd:nth-last-of-type(1) { font-size: 22px; padding-top: 10px; border-top: 1px solid var(--line); color: var(--ink); }
#billForm button[type="submit"] { width: 100%; height: 52px; font-size: 16px; letter-spacing: .02em; }
#billForm .form-grid { grid-template-columns: 1fr; }

/* mobile bottom navigation */
.bnav { display: none; }
@media (max-width: 860px) {
  .bnav { display: flex; position: fixed; left: 10px; right: 10px; bottom: 10px; z-index: 95; padding: 6px; gap: 2px; border-radius: 22px; background: color-mix(in srgb, var(--surface) 88%, transparent); border: 1px solid var(--line); box-shadow: 0 16px 40px rgba(8, 12, 30, .28); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); }
  .bnav a, .bnav button { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 3px; padding: 8px 2px; border: none; background: transparent; color: var(--muted); font-size: 10.5px; font-weight: 700; border-radius: 16px; text-decoration: none; cursor: pointer; box-shadow: none; height: auto; font-family: inherit; }
  .bnav svg { width: 21px; height: 21px; }
  .bnav .on { color: #fff; background: linear-gradient(135deg, #4f46e5, #6d5df6); box-shadow: 0 8px 18px rgba(79, 70, 229, .4); }
  .content { padding-bottom: 96px !important; }
  .totop { bottom: 92px !important; }
}

/* back to top + shortcuts sheet */
.totop { position: fixed; right: 18px; bottom: 22px; z-index: 80; width: 44px; height: 44px; padding: 0; border-radius: 50%; display: flex; align-items: center; justify-content: center; opacity: 0; pointer-events: none; transform: translateY(10px); transition: all .25s ease; }
.totop.show { opacity: 1; pointer-events: auto; transform: none; }
.totop svg { width: 20px; height: 20px; }
.keys { position: fixed; inset: 0; z-index: 150; display: none; align-items: center; justify-content: center; padding: 16px; background: rgba(8, 12, 30, .55); backdrop-filter: blur(6px); }
.keys.open { display: flex; animation: fadeIn .18s ease both; }
.keys-card { width: min(520px, 100%); background: var(--surface); color: var(--ink); border: 1px solid var(--line); border-radius: 20px; padding: 22px 24px; box-shadow: 0 30px 80px rgba(8, 12, 30, .5); }
.keys-card h3 { margin: 0 0 12px; }
.keys-card .kr { display: flex; justify-content: space-between; align-items: center; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: 14px; }
.keys-card .kr:last-child { border-bottom: none; }
.keys-card .kbd { margin-left: 4px; }
@media print { .bnav, .totop, .keys { display: none !important; } }
</style></head>
<body>
<div class="nprog" id="nprog"></div>
<div class="nav-overlay" id="nav-overlay"></div>
<div class="toasts" id="toasts" aria-live="polite"></div>
<div class="cmdk" id="cmdk" role="dialog" aria-modal="true" aria-label="Quick search">
  <div class="cmdk-card">
    <div class="cmdk-in"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg><input id="cmdk-input" placeholder="Search products, orders, pages or actions\u2026" autocomplete="off" aria-label="Quick search"><span class="kbd">Esc</span></div>
    <div class="cmdk-list" id="cmdk-list"></div>
    <div class="cmdk-foot"><span><span class="kbd">\u2191\u2193</span>navigate</span><span><span class="kbd">Enter</span>open</span><span><span class="kbd">/</span>anywhere</span></div>
  </div>
</div>
<div class="layout">
  <div class="sidebar">
    <div class="brand">
      <div class="brand-mark">S</div>
      <div>
        <div class="brand-name">Sales &amp; Inventory</div>
        <div class="brand-sub">Enterprise Edition</div>
      </div>
    </div>
    {% if user_role %}
    <a href="/" class="{{ 'active' if active=='dashboard' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>{{ t('dashboard') }}</a>
    {% if user_role != 'customer' %}<h3>{{ t('sec_sales') }}</h3>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 8v8"/><path d="M8 12h8"/></svg>{{ t('new_sale') }}</a>
    <a href="/billing" class="{{ 'active' if active=='billing' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8"/><path d="M8 11h8"/><path d="M8 15h5"/></svg>{{ t('billing') }}</a>{% endif %}
    <a href="/invoices" class="{{ 'active' if active=='invoices' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M9 13h6"/><path d="M9 17h6"/></svg>{{ t('invoices') }}</a>
    {% if user_role != 'customer' %}<a href="/returns" class="{{ 'active' if active=='returns' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>{{ t('returns') }}</a>{% endif %}
    <h3>{{ t('sec_inventory') }}</h3>
    <a href="/products" class="{{ 'active' if active=='products' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8.5v7.5a2 2 0 0 1-1 1.7l-7 4a2 2 0 0 1-2 0l-7-4a2 2 0 0 1-1-1.7V8.5a2 2 0 0 1 1-1.7l7-4a2 2 0 0 1 2 0l7 4a2 2 0 0 1 1 1.7Z"/><path d="m3.3 7 8.7 5 8.7-5"/><path d="M12 22V12"/></svg>{{ t('products') }}</a>
    {% if user_role != 'customer' %}<a href="/categories" class="{{ 'active' if active=='categories' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/></svg>{{ t('categories') }}</a>
    <a href="/notifications" class="{{ 'active' if active=='notifications' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>{{ t('stock_alerts') }}</a>
    <a href="/audit" class="{{ 'active' if active=='audit' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><rect x="8" y="2" width="8" height="4" rx="1"/><path d="m9 14 2 2 4-4"/></svg>{{ t('stock_audit') }}</a>
    <a href="/reorder" class="{{ 'active' if active=='reorder' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 0 1 15-6.7L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-15 6.7L3 16"/><path d="M3 21v-5h5"/></svg>{{ t('reorder') }}</a>
    <a href="/products/scan-add" class="{{ 'active' if active=='scanadd' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7 12h10"/></svg>{{ t('scan_add') }}</a>{% endif %}
    <h3>{{ t('sec_orders') }}</h3>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h6"/></svg>{{ t('my_orders') if user_role == 'customer' else t('all_orders') }}</a>
    {% if user_role != 'customer' %}<a href="/deliveries" class="{{ 'active' if active=='deliveries' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 8.5v7.5a2 2 0 0 1-1 1.7l-7 4a2 2 0 0 1-2 0l-7-4a2 2 0 0 1-1-1.7V8.5a2 2 0 0 1 1-1.7l7-4a2 2 0 0 1 2 0l7 4a2 2 0 0 1 1 1.7Z"/><path d="m9 12 2 2 4-4"/></svg>{{ t('deliveries') }}</a>{% endif %}
    {% if user_role != 'customer' %}<h3>{{ t('sec_people') }}</h3>
    <a href="/customers" class="{{ 'active' if active=='customers' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9"/><path d="M15.5 3.1a4 4 0 0 1 0 7.8"/></svg>{{ t('customers') }}</a>
    <a href="/suppliers" class="{{ 'active' if active=='suppliers' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 3h15v13H1z"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/></svg>{{ t('suppliers') }}</a>
    <a href="/employees" class="{{ 'active' if active=='employees' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9.5" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.9"/><path d="M15.5 3.1a4 4 0 0 1 0 7.8"/></svg>{{ t('employees') }}</a>
    <a href="/attendance" class="{{ 'active' if active=='attendance' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4"/><path d="M8 2v4"/><path d="M3 10h18"/><path d="m9 16 2 2 4-4"/></svg>{{ t('attendance') }}</a>{% endif %}
    {% if user_role != 'customer' %}<h3>{{ t('sec_purchases') }}</h3>
    <a href="/purchase" class="{{ 'active' if active=='purchase' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="9" cy="21" r="1.6"/><circle cx="19" cy="21" r="1.6"/><path d="M2.5 3h2l2.6 12.5a2 2 0 0 0 2 1.5h8.8a2 2 0 0 0 2-1.6L21.5 7H6"/></svg>{{ t('purchase') }}</a>
    <a href="/supplier-orders" class="{{ 'active' if active=='supplier_orders' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6"/><path d="M9 16h6"/></svg>{{ t('supplier_orders') }}</a>
    <a href="/expenses" class="{{ 'active' if active=='expenses' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12V7H5a2 2 0 0 1 0-4h14v4"/><path d="M3 5v14a2 2 0 0 0 2 2h16v-5"/><path d="M18 12a2 2 0 0 0 0 4h4v-4Z"/></svg>{{ t('shop_expenses') }}</a>{% endif %}
    {% if user_role != 'customer' %}<h3>{{ t('sec_insight') }}</h3>
    <a href="/reports" class="{{ 'active' if active=='reports' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/></svg>{{ t('reports') }}</a>
    <a href="/assistant" class="{{ 'active' if active=='assistant' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9Z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9Z"/></svg>{{ t('assistant') }}</a>
    {% if user_role == 'admin' %}<a href="/notifications/send" class="{{ 'active' if active=='send_offers' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-10 6L2 7"/></svg>{{ t('send_offers') }}</a>
    <a href="/email-log" class="{{ 'active' if active=='email_log' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 6h13"/><path d="M8 12h13"/><path d="M8 18h13"/><path d="M3 6h.01"/><path d="M3 12h.01"/><path d="M3 18h.01"/></svg>{{ t('email_log') }}</a>{% endif %}{% endif %}
    <h3>{{ t('sec_settings') }}</h3>
    {% if user_role == 'admin' %}<a href="/users" class="{{ 'active' if active=='users' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10Z"/></svg>{{ t('user_management') }}</a>{% endif %}
    <a href="/profile" class="{{ 'active' if active=='profile' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>{{ t('profile') }}</a>
    {% if user_role == 'admin' %}<a href="/backup" class="{{ 'active' if active=='backup' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/></svg>{{ t('database_backup') }}</a>{% endif %}
    {% if user_role == 'admin' %}<a href="/settings" class="{{ 'active' if active=='settings' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/></svg>{{ t('settings') }}</a>{% endif %}
    {% if user_role != 'customer' %}<a href="/search" class="{{ 'active' if active=='search' else '' }}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>{{ t('search') }}</a>{% endif %}
    {% else %}
    <a href="/login">Log in</a>
    <a href="/register">Create an account</a>
    {% endif %}
    <div class="side-foot">{% if user_name %}<div class="side-user"><div class="av">{{ user_name[0] | upper }}</div><div><b>{{ user_name }}</b><span>{{ user_email }}</span></div></div>{% endif %}Enterprise Edition &middot; Premium UI<br>Flask + SQLite &middot; Press <b>/</b> to search</div>
  </div>
  <div class="main">
    <div class="topbar">
      <button type="button" class="icon-btn menu-btn" id="menu-btn" aria-label="Toggle menu" title="Menu"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h10"/></svg></button>
      <div class="crumb"><span class="c-pre">Sales &amp; Inventory </span><b>/ {{ title }}</b></div>
      {% if user_role and user_role != 'customer' %}<form class="top-search" method="get" action="/search"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg><input name="q" id="top-search-input" placeholder="{{ t('search_ph') }}" aria-label="Search"><span class="kbd" data-kbd>Ctrl K</span></form>{% endif %}
      <div class="spacer"></div>
      {% if user_role and user_role != 'customer' %}<a class="btn btn-small top-cta" href="/billing"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>New Bill</a>{% endif %}
      {% if user_role and user_role != 'customer' %}<button type="button" class="theme-toggle hw-btn on" id="hw-btn" title="Barcode scanner" aria-label="USB / Bluetooth barcode scanner"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5v14M7 5v14M11 5v14M14 5v14M18 5v14M21 5v14"/></svg><span class="hw-dot"></span></button>{% endif %}
      {% if user_role and user_role != 'customer' %}<a class="bell" href="/notifications" title="{{ t('notifications') }}" aria-label="Notifications"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>{% if low_count %}<span class="bell-badge">{{ low_count }}</span>{% endif %}</a>{% endif %}
      <button type="button" class="theme-toggle" id="theme-toggle" title="{{ t('toggle_theme') }}" aria-label="Toggle dark mode"><svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8Z"/></svg><svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.9 4.9 1.4 1.4"/><path d="m17.7 17.7 1.4 1.4"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m4.9 19.1 1.4-1.4"/><path d="m17.7 6.3 1.4-1.4"/></svg></button>
      <a class="lang-toggle" href="/lang/{{ 'en' if lang == 'hi' else 'hi' }}" title="{{ t('lang_toggle') }}">{{ 'English' if lang == 'hi' else '\u0939\u093f\u0928\u094d\u0926\u0940' }}</a>
      <button type="button" class="lang-toggle" id="install-btn" style="display:none" title="Install app">Install</button>
      {% if user_name %}
      <div class="user-chip">
        <div class="user-avatar">{{ user_name[0] | upper }}</div>
        <div class="user">{{ user_name }}<small>{{ user_email }} &middot; {{ user_role }}</small></div>
      </div>
      <a class="signout btn btn-small btn-ghost" href="/logout">Log out</a>
      {% endif %}
    </div>
    <div class="content">
      {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
          <div class="flash {{ 'error' if category == 'error' else '' }}">{{ message }}</div>
        {% endfor %}
      {% endwith %}
      {{ body|safe }}
      <p class="muted page-foot">{{ t('page_foot') }}</p>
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
        scope.querySelectorAll('div.qr-lg[data-value]:not([data-done])').forEach(function (el) {
          new QRCode(el, { text: el.getAttribute('data-value'), width: 150, height: 150, correctLevel: QRCode.CorrectLevel.M });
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
        new Chart(el, { type: 'line', data: { labels: pts.map(function (_, i) { return i; }), datasets: [{ data: pts, borderColor: el.getAttribute('data-color') || '#a5b4fc', backgroundColor: 'rgba(96,165,250,.12)', fill: true, tension: .4, borderWidth: 2, pointRadius: 0 }] }, options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { enabled: false } }, scales: { x: { display: false }, y: { display: false } }, animation: false } });
      } catch (e) {}
    });
  }
})();
</script>

<script>
(function () {
  var body = document.body;
  var isMac = /Mac|iPhone|iPad/.test(navigator.platform || '');
  document.querySelectorAll('.kbd[data-kbd]').forEach(function (k) { k.textContent = isMac ? '⌘K' : 'Ctrl K'; });

  /* ---- sidebar: drawer on mobile, collapse on desktop ---- */
  var mq = window.matchMedia('(max-width: 860px)');
  try { if (!mq.matches && localStorage.getItem('sales-nav') === 'collapsed') body.classList.add('nav-collapsed'); } catch (e) {}
  var menuBtn = document.getElementById('menu-btn');
  function toggleNav() {
    if (mq.matches) { body.classList.toggle('nav-open'); return; }
    body.classList.toggle('nav-collapsed');
    try { localStorage.setItem('sales-nav', body.classList.contains('nav-collapsed') ? 'collapsed' : 'open'); } catch (e) {}
  }
  if (menuBtn) menuBtn.addEventListener('click', toggleNav);
  var ov = document.getElementById('nav-overlay');
  if (ov) ov.addEventListener('click', function () { body.classList.remove('nav-open'); });
  document.querySelectorAll('.sidebar a').forEach(function (a) { a.addEventListener('click', function () { body.classList.remove('nav-open'); }); });
  var act = document.querySelector('.sidebar a.active');
  if (act && act.scrollIntoView) { try { act.scrollIntoView({ block: 'center' }); } catch (e) {} }

  /* ---- flash messages -> toasts ---- */
  var tbox = document.getElementById('toasts');
  function toast(msg, isErr) {
    if (!tbox) return;
    var t = document.createElement('div'); t.className = 'toast' + (isErr ? ' error' : ''); t.setAttribute('role', isErr ? 'alert' : 'status');
    var i = document.createElement('span'); i.className = 't-ico'; i.textContent = isErr ? '!' : '✓';
    var m = document.createElement('div'); m.className = 't-msg'; m.textContent = msg;
    var x = document.createElement('button'); x.type = 'button'; x.className = 't-x'; x.setAttribute('aria-label', 'Dismiss'); x.textContent = '×';
    t.appendChild(i); t.appendChild(m); t.appendChild(x); tbox.appendChild(t);
    function close() { t.classList.add('out'); setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 300); }
    x.addEventListener('click', close);
    setTimeout(close, isErr ? 9000 : 5500);
  }
  window.showToast = toast;
  document.querySelectorAll('.flash').forEach(function (f) { toast((f.textContent || '').trim(), f.classList.contains('error')); });

  /* ---- top progress bar on navigation / form submit ---- */
  var bar = document.getElementById('nprog');
  function startBar() { if (!bar) return; bar.classList.add('on'); bar.style.width = '18%'; setTimeout(function () { bar.style.width = '72%'; }, 160); }
  document.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[href]') : null;
    if (!a || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || a.target === '_blank' || a.hasAttribute('download')) return;
    var h = a.getAttribute('href') || '';
    if (h.charAt(0) === '#' || h.indexOf('javascript:') === 0 || /export|\\.csv|\\.pdf|backup\\/download|\\/lang\\//.test(h)) return;
    if (a.origin && a.origin !== location.origin) return;
    startBar();
  });
  document.addEventListener('submit', function (e) { if (!e.defaultPrevented) startBar(); });
  window.addEventListener('pageshow', function () { if (bar) { bar.classList.remove('on'); bar.style.width = '0'; } });

  /* ---- KPI count-up ---- */
  if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    document.querySelectorAll('.cards-5 .num, .cards .num').forEach(function (el) {
      var txt = el.textContent; var m = txt.match(/(\\d[\\d,]*(?:\\.\\d+)?)/);
      if (!m || txt.length > 14) return;
      var raw = m[1], target = parseFloat(raw.replace(/,/g, '')), dec = (raw.split('.')[1] || '').length, comma = raw.indexOf(',') !== -1;
      if (!isFinite(target) || target === 0) return;
      var pre = txt.slice(0, m.index), post = txt.slice(m.index + raw.length), t0 = null, dur = 900;
      function fmt(v) { var s = v.toFixed(dec); if (comma) s = Number(s).toLocaleString('en-IN', { minimumFractionDigits: dec, maximumFractionDigits: dec }); return pre + s + post; }
      function step(ts) { if (t0 === null) t0 = ts; var p = Math.min(1, (ts - t0) / dur); var e = 1 - Math.pow(1 - p, 3); el.textContent = p < 1 ? fmt(target * e) : txt; if (p < 1) requestAnimationFrame(step); }
      requestAnimationFrame(step);
    });
  }

  /* ---- command palette (Ctrl/Cmd+K or /) ---- */
  var pal = document.getElementById('cmdk'), inp = document.getElementById('cmdk-input'), list = document.getElementById('cmdk-list');
  if (!pal || !inp || !list) return;
  var items = [], sel = 0, remote = [], timer = null, reqId = 0;
  var navItems = [];
  document.querySelectorAll('.sidebar a').forEach(function (a) {
    var svg = a.querySelector('svg');
    navItems.push({ sec: 'Go to', title: (a.textContent || '').trim(), sub: a.getAttribute('href'), href: a.getAttribute('href'), icon: svg ? svg.outerHTML : '' });
  });
  var actions = [
    { sec: 'Actions', title: 'Toggle dark mode', sub: 'Theme', run: function () { var b = document.getElementById('theme-toggle'); if (b) b.click(); } },
    { sec: 'Actions', title: 'Switch language (हिन्दी / English)', sub: 'Language', href: (document.querySelector('.lang-toggle[href^="/lang/"]') || {}).getAttribute ? document.querySelector('.lang-toggle[href^="/lang/"]').getAttribute('href') : '/lang/hi' },
    { sec: 'Actions', title: 'Reorder list (low stock by supplier)', sub: 'Inventory', href: '/reorder' },
    { sec: 'Actions', title: 'Scan & Add products (auto-fill)', sub: 'Inventory', href: '/products/scan-add' },
    { sec: 'Actions', title: 'USB / Bluetooth barcode scanner setup', sub: 'Scanner', run: function () { if (window.hwScannerOpen) window.hwScannerOpen(); } },
    { sec: 'Actions', title: 'Add a new product', sub: 'Products', href: '/products#addProduct' },
    { sec: 'Actions', title: 'Export products (CSV)', sub: 'Download', href: '/products/export.csv' },
    { sec: 'Actions', title: 'Export orders (CSV)', sub: 'Download', href: '/orders/export.csv' },
    { sec: 'Actions', title: 'Download database backup', sub: 'Backup', href: '/backup/download' }
  ];
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function build() {
    var q = inp.value.trim().toLowerCase(), out = [];
    function match(it) { return !q || (it.title + ' ' + (it.sub || '')).toLowerCase().indexOf(q) !== -1; }
    remote.forEach(function (r) { out.push(r); });
    actions.filter(match).forEach(function (a) { out.push(a); });
    navItems.filter(match).forEach(function (n) { out.push(n); });
    items = out.slice(0, 40); if (sel >= items.length) sel = 0; render();
  }
  function render() {
    if (!items.length) { list.innerHTML = '<div class="cmdk-empty">Nothing found. Press Enter to search the whole shop.</div>'; return; }
    var html = '', last = '';
    items.forEach(function (it, i) {
      if (it.sec !== last) { html += '<div class="cmdk-sec">' + esc(it.sec) + '</div>'; last = it.sec; }
      html += '<a class="cmdk-item' + (i === sel ? ' sel' : '') + '" data-i="' + i + '" href="' + esc(it.href || '#') + '"><span class="ci">' + (it.icon || '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12 5 5L20 7"/></svg>') + '</span><span class="ct">' + esc(it.title) + '</span><span class="cs">' + esc(it.sub || '') + '</span></a>';
    });
    list.innerHTML = html;
    var s = list.querySelector('.sel'); if (s && s.scrollIntoView) s.scrollIntoView({ block: 'nearest' });
  }
  function openPal() { pal.classList.add('open'); inp.value = ''; remote = []; sel = 0; build(); inp.focus(); setTimeout(function () { inp.focus(); }, 30); }
  function closePal() { pal.classList.remove('open'); }
  function go(it) { if (!it) return; closePal(); if (it.run) { it.run(); return; } if (it.href) { startBar(); location.href = it.href; } }
  inp.addEventListener('input', function () {
    sel = 0; build(); clearTimeout(timer);
    var q = inp.value.trim();
    if (q.length < 2) { remote = []; build(); return; }
    timer = setTimeout(function () {
      var id = ++reqId;
      fetch('/api/quick-search?q=' + encodeURIComponent(q), { headers: { 'Accept': 'application/json' } }).then(function (r) { return r.json(); }).then(function (d) {
        if (id !== reqId) return;
        remote = (d.results || []).map(function (r) { return { sec: r.group, title: r.title, sub: r.sub, href: r.href }; });
        build();
      }).catch(function () {});
    }, 160);
  });
  inp.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); sel = Math.min(items.length - 1, sel + 1); render(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); sel = Math.max(0, sel - 1); render(); }
    else if (e.key === 'Enter') { e.preventDefault(); if (items[sel]) go(items[sel]); else if (inp.value.trim()) { closePal(); location.href = '/search?q=' + encodeURIComponent(inp.value.trim()); } }
  });
  list.addEventListener('click', function (e) { var a = e.target.closest('.cmdk-item'); if (!a) return; e.preventDefault(); go(items[parseInt(a.getAttribute('data-i'), 10)]); });
  list.addEventListener('mousemove', function (e) { var a = e.target.closest('.cmdk-item'); if (!a) return; var i = parseInt(a.getAttribute('data-i'), 10); if (i !== sel) { sel = i; list.querySelectorAll('.cmdk-item').forEach(function (n, k) { n.classList.toggle('sel', k === i); }); } });
  pal.addEventListener('mousedown', function (e) { if (e.target === pal) closePal(); });
  document.addEventListener('keydown', function (e) {
    var tag = (e.target && e.target.tagName || '').toLowerCase(), typing = tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable);
    if ((e.ctrlKey || e.metaKey) && (e.key === 'k' || e.key === 'K')) { e.preventDefault(); pal.classList.contains('open') ? closePal() : openPal(); }
    else if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); openPal(); }
    else if (e.key === 'Escape' && pal.classList.contains('open')) { closePal(); }
  });
  var ts = document.getElementById('top-search-input');
  if (ts) ts.addEventListener('focus', function () { if (!mq.matches) { ts.blur(); openPal(); } });
  var sb = document.getElementById('open-palette');
  if (sb) sb.addEventListener('click', openPal);
})();
</script>

<style>
.hw-btn{position:relative}
.hw-btn .hw-dot{position:absolute;top:5px;right:5px;width:8px;height:8px;border-radius:50%;background:#94a3b8;border:2px solid var(--card,#fff)}
.hw-btn.on .hw-dot{background:#22c55e;box-shadow:0 0 0 3px rgba(34,197,94,.25)}
.hw-btn.flash .hw-dot{background:#f2b84b}
.hw-modal{position:fixed;inset:0;background:rgba(15,23,42,.55);backdrop-filter:blur(3px);display:none;align-items:center;justify-content:center;z-index:1200;padding:16px}
.hw-modal.open{display:flex}
.hw-card{background:var(--card,#fff);color:var(--text,#0f172a);border-radius:18px;max-width:640px;width:100%;max-height:92vh;overflow:auto;padding:22px;box-shadow:0 30px 80px rgba(0,0,0,.35)}
.hw-card h3{margin:0 0 4px}
.hw-row{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0}
.hw-sw{display:inline-flex;align-items:center;gap:8px;cursor:pointer;font-weight:600}
.hw-test{width:100%;border:2px dashed var(--accent,#4f46e5);border-radius:12px;padding:14px;text-align:center;background:rgba(79,70,229,.06);min-height:54px}
.hw-test b{font-size:18px;letter-spacing:.5px;word-break:break-all}
.hw-steps{margin:8px 0 0;padding-left:18px;line-height:1.6;font-size:14px}
.hw-steps li{margin:3px 0}
.hw-found{margin-top:12px;padding:12px;border-radius:12px;border:1px solid var(--border,#e2e8f0)}
.hw-card details{margin-top:10px;border:1px solid var(--border,#e2e8f0);border-radius:12px;padding:10px 12px}
.hw-card summary{cursor:pointer;font-weight:700}
</style>
<div class="hw-modal" id="hwModal" role="dialog" aria-modal="true" aria-label="Barcode scanner setup">
<div class="hw-card">
<div style="display:flex;justify-content:space-between;align-items:center;gap:10px"><h3>USB / Bluetooth Barcode Scanner</h3><button type="button" class="btn btn-small btn-ghost" id="hwClose">Close</button></div>
<p class="hint" style="padding-left:0">Scanner ko laptop/PC se jodo aur seedha scan karo &mdash; kisi button ya setting ki zaroorat nahi. Billing me item cart me jud jayega, Scan &amp; Add me product fill hoga, baaki pages par product ki detail dikhegi.</p>
<div class="hw-row"><label class="hw-sw"><input type="checkbox" id="hwOn"> Scanner mode ON</label><span class="badge badge-green" id="hwState">Ready</span></div>
<div class="hw-test" id="hwTest"><span class="muted">Test: ab scanner se koi bhi barcode scan karo &mdash; yahan dikhega.</span></div>
<div id="hwResult"></div>
<details open><summary>USB scanner (sabse aasaan)</summary><ol class="hw-steps"><li>Scanner ki USB cable laptop/PC me lagao. Windows/Mac/Linux khud pehchan leta hai, driver nahi chahiye.</li><li>Scanner keyboard ki tarah kaam karta hai &mdash; barcode ke baad automatic <b>Enter</b> bhejna chahiye (zyadatar scanners me default hota hai).</li><li>Upar wala test box dekho: scan karte hi code dikhna chahiye. Bas, ho gaya.</li></ol></details>
<details><summary>Bluetooth scanner</summary><ol class="hw-steps"><li>Scanner ON karo aur uske manual wala <b>HID / Keyboard mode</b> barcode scan karo (SPP mode nahi).</li><li>Laptop me Settings &rarr; Bluetooth &rarr; Add device &rarr; scanner ka naam chuno aur pair karo.</li><li>Pair hone ke baad test box me scan karke dekho.</li></ol></details>
<details><summary>Scan ho raha hai par kuch nahi hota?</summary><ol class="hw-steps"><li>Ye page khula rakho aur kisi text box me click karne ki zaroorat nahi &mdash; bas page active ho.</li><li>Agar code type to hota hai par Enter nahi, scanner manual ka "Suffix: Enter (CR/LF)" barcode scan karo.</li><li>Bahut slow Bluetooth scanner ho to neeche Speed badha do.</li><li>Scanner me keyboard layout US-English rakho, warna digits galat aa sakte hain.</li></ol>
<div class="hw-row"><label>Speed (ms between keys) <input type="number" id="hwSpeed" min="20" max="400" value="80" style="width:90px;height:36px"></label></div></details>
<details><summary>Serial / COM-port mode scanner (advanced, Chrome/Edge)</summary><p class="hint" style="padding-left:0">Agar scanner "USB Serial / Virtual COM" mode me hai to yahan connect karo.</p>
<div class="hw-row"><select id="hwBaud"><option>9600</option><option>19200</option><option>38400</option><option>57600</option><option>115200</option></select><button type="button" class="btn btn-small" id="hwSerial">Connect serial scanner</button><span class="muted" id="hwSerialMsg"></span></div></details>
</div></div>
<script>
(function () {
  var btn = document.getElementById('hw-btn'), modal = document.getElementById('hwModal');
  if (!btn || !modal) return;
  var onBox = document.getElementById('hwOn'), speedIn = document.getElementById('hwSpeed'), stateEl = document.getElementById('hwState');
  var testEl = document.getElementById('hwTest'), resEl = document.getElementById('hwResult');
  var cfg = { on: true, speed: 80 };
  try { var s = JSON.parse(localStorage.getItem('hw-scan') || '{}'); if (s.on === false) cfg.on = false; if (s.speed > 0) cfg.speed = s.speed; } catch (e) {}
  function save() { try { localStorage.setItem('hw-scan', JSON.stringify(cfg)); } catch (e) {} }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function paint() {
    btn.classList.toggle('on', cfg.on); onBox.checked = cfg.on; speedIn.value = cfg.speed;
    stateEl.textContent = cfg.on ? 'Ready - scanner sun raha hai' : 'OFF'; stateEl.className = 'badge ' + (cfg.on ? 'badge-green' : 'badge-amber');
    btn.title = cfg.on ? 'Barcode scanner: ON (click for setup)' : 'Barcode scanner: OFF';
  }
  paint();
  function openM() { modal.classList.add('open'); }
  function closeM() { modal.classList.remove('open'); }
  window.hwScannerOpen = openM;
  btn.addEventListener('click', openM);
  document.getElementById('hwClose').addEventListener('click', closeM);
  modal.addEventListener('mousedown', function (e) { if (e.target === modal) closeM(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && modal.classList.contains('open')) closeM(); });
  onBox.addEventListener('change', function () { cfg.on = onBox.checked; save(); paint(); });
  speedIn.addEventListener('change', function () { var v = parseInt(speedIn.value, 10); if (v >= 20 && v <= 400) { cfg.speed = v; save(); } paint(); });

  function beep() { try { var a = new (window.AudioContext || window.webkitAudioContext)(), o = a.createOscillator(), g = a.createGain(); o.connect(g); g.connect(a.destination); o.frequency.value = 880; g.gain.value = .06; o.start(); setTimeout(function () { o.stop(); a.close(); }, 100); } catch (e) {} }
  function toast(m, err) { if (window.showToast) window.showToast(m, err); }
  function showCard(html) {
    resEl.innerHTML = '<div class="hw-found">' + html + '</div>'; openM();
  }
  function handle(code) {
    code = (code || '').trim(); if (!code) return;
    beep(); btn.classList.add('flash'); setTimeout(function () { btn.classList.remove('flash'); }, 600);
    testEl.innerHTML = 'Scan mila: <b>' + esc(code) + '</b>';
    var ev = new CustomEvent('hwscan', { detail: { code: code }, cancelable: true });
    if (!document.dispatchEvent(ev)) return;
    if (modal.classList.contains('open')) { lookupShow(code); return; }
    var sa = document.getElementById('saCode');
    if (sa) { sa.value = code; sa.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true })); return; }
    var path = location.pathname;
    fetch('/api/product/by-code?code=' + encodeURIComponent(code)).then(function (r) { return r.json().then(function (j) { return { s: r.status, j: j }; }); }).then(function (res) {
      var j = res.j || {};
      if (typeof window.__billingAddProduct === 'function') {
        if (j.found) { window.__billingAddProduct({ code: j.code, id: j.code, name: j.name, price: j.price, stock: j.stock }); toast(j.name + ' cart me jud gaya'); }
        else { toast('Product nahi mila: ' + code, true); }
        return;
      }
      var pid = document.getElementById('prodId'), ps = document.getElementById('prodSearch');
      if (pid && ps) {
        if (j.found) { pid.value = j.code; ps.value = j.name; var h = document.getElementById('prodHint'); if (h) h.textContent = j.name + ' select ho gaya - stock ' + j.stock + ', price ' + j.price_display; toast(j.name + ' select ho gaya'); }
        else { toast('Product nahi mila: ' + code, true); }
        return;
      }
      if (path === '/products' && j.found) { location.href = '/products?q=' + encodeURIComponent(j.name); return; }
      renderResult(code, res.s, j);
    }).catch(function () { toast('Server se jawab nahi mila', true); });
  }
  function lookupShow(code) {
    fetch('/api/product/by-code?code=' + encodeURIComponent(code)).then(function (r) { return r.json().then(function (j) { return { s: r.status, j: j }; }); }).then(function (res) { renderResult(code, res.s, res.j || {}); }).catch(function () {});
  }
  function renderResult(code, status, j) {
    if (j.found) {
      showCard('<b>' + esc(j.name) + '</b> <span class="muted">(' + esc(j.code) + ')</span><br>Price: ' + esc(j.price_display) + ' &middot; Stock: <b>' + esc(j.stock) + '</b> ' + esc(j.unit || '') + (j.expiry ? '<br><span class="muted">Expiry: ' + esc(j.expiry) + '</span>' : '') +
        '<p style="margin:10px 0 0"><a class="btn btn-small" href="/products/edit/' + encodeURIComponent(j.code) + '">Edit product</a> <a class="btn btn-small btn-ghost" href="/products/scan-add">Add stock (Scan &amp; Add)</a></p>');
    } else {
      showCard('Code <b>' + esc(code) + '</b> ka koi product nahi mila.' + (j.name_hint ? '<br>Catalogue naam: <b>' + esc(j.name_hint) + '</b>' : '') +
        '<p style="margin:10px 0 0"><a class="btn btn-small" href="/products?new_code=' + encodeURIComponent(j.gtin || code) + (j.name_hint ? '&new_name=' + encodeURIComponent(j.name_hint) : '') + '">Naya product jodein</a> <a class="btn btn-small btn-ghost" href="/products/scan-add">Scan &amp; Add (auto-fill)</a></p>');
    }
  }
  window.hwScannerHandle = handle;

  /* keyboard-wedge detection: scanners "type" a whole code very fast, then Enter */
  var buf = '', last = 0, tgt = null, startVal = null;
  function reset() { buf = ''; tgt = null; startVal = null; }
  function isText(el) { var t = (el && el.tagName || '').toLowerCase(); return t === 'input' || t === 'textarea'; }
  document.addEventListener('keydown', function (e) {
    if (!cfg.on || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
    var el = e.target;
    if (el && el.type === 'password') { reset(); return; }
    var now = Date.now();
    if (e.key === 'Enter' || e.key === 'Tab') {
      if (buf.length >= 4) {
        var code = buf, t = tgt, sv = startVal; reset();
        if (t && (t.id === 'saCode' || t.id === 'scanManualCode')) return; /* those inputs handle Enter themselves */
        e.preventDefault(); e.stopPropagation();
        if (t && t.name === 'barcode') { beep(); toast('Barcode bhar gaya: ' + code); return; }
        if (t && isText(t) && sv !== null && t.value !== sv) { t.value = sv; t.dispatchEvent(new Event('input', { bubbles: true })); }
        handle(code); return;
      }
      reset(); return;
    }
    if (!e.key || e.key.length !== 1) return;
    if (buf && now - last > cfg.speed) reset();
    if (!buf) { tgt = el; startVal = isText(el) ? el.value : null; }
    buf += e.key; last = now;
  }, true);

  /* optional: scanners in serial (virtual COM) mode via Web Serial */
  var sBtn = document.getElementById('hwSerial'), sMsg = document.getElementById('hwSerialMsg');
  if (!('serial' in navigator)) { sBtn.disabled = true; sMsg.textContent = 'Is browser me Web Serial nahi hai - Chrome/Edge use karein.'; }
  sBtn.addEventListener('click', function () {
    navigator.serial.requestPort().then(function (port) {
      return port.open({ baudRate: parseInt(document.getElementById('hwBaud').value, 10) || 9600 }).then(function () {
        sMsg.textContent = 'Connected - scan karo.'; sBtn.textContent = 'Connected';
        var dec = new TextDecoder(), acc = '', rd = port.readable.getReader(), NL = String.fromCharCode(10), CR = String.fromCharCode(13);
        (function pump() {
          rd.read().then(function (r) {
            if (r.done) { sMsg.textContent = 'Disconnected.'; sBtn.textContent = 'Connect serial scanner'; return; }
            acc += dec.decode(r.value);
            acc = acc.split(CR).join(NL);
            var parts = acc.split(NL); acc = parts.pop();
            parts.forEach(function (p) { if (p.trim()) handle(p.trim()); });
            pump();
          }).catch(function () { sMsg.textContent = 'Serial error.'; sBtn.textContent = 'Connect serial scanner'; });
        })();
      });
    }).catch(function () { sMsg.textContent = 'Connect nahi hua.'; });
  });
})();
</script>

<script>
// PWA: register the service worker; show the Install button when the
// browser fires beforeinstallprompt (Chrome/Android).
if ('serviceWorker' in navigator) { try { navigator.serviceWorker.register('/sw.js'); } catch (e) {} }
var __deferredPrompt = null;
window.addEventListener('beforeinstallprompt', function (e) {
  e.preventDefault();
  __deferredPrompt = e;
  var b = document.getElementById('install-btn');
  if (b) b.style.display = '';
});
document.addEventListener('click', function (e) {
  var b = e.target.closest ? e.target.closest('#install-btn') : null;
  if (!b || !__deferredPrompt) return;
  __deferredPrompt.prompt();
  __deferredPrompt.userChoice.then(function () { __deferredPrompt = null; b.style.display = 'none'; });
});
</script>
{% if user_role %}<nav class="bnav" id="bnav" aria-label="Quick navigation">
  <a href="/" data-p="/"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>Home</a>
  {% if user_role != 'customer' %}<a href="/billing" data-p="/billing"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M6 2h12v20l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/></svg>Bill</a>{% endif %}
  {% if user_role != 'customer' %}<a href="/products/scan-add" data-p="/products/scan-add"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2M7 12h10"/></svg>Scan</a>{% endif %}
  <a href="/products" data-p="/products"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5M12 13v8"/></svg>Items</a>
  <button type="button" id="bnav-more"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>More</button>
</nav>{% endif %}
<button type="button" class="totop btn" id="totop" aria-label="Back to top"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 15 6-6 6 6"/></svg></button>
<div class="keys" id="keys" role="dialog" aria-modal="true" aria-label="Keyboard shortcuts"><div class="keys-card">
  <h3>Keyboard shortcuts</h3>
  <div class="kr"><span>Quick search / jump anywhere</span><span><span class="kbd">Ctrl</span><span class="kbd">K</span></span></div>
  <div class="kr"><span>Focus search</span><span class="kbd">/</span></div>
  <div class="kr"><span>Dashboard</span><span><span class="kbd">g</span><span class="kbd">d</span></span></div>
  <div class="kr"><span>Billing</span><span><span class="kbd">g</span><span class="kbd">b</span></span></div>
  <div class="kr"><span>Products</span><span><span class="kbd">g</span><span class="kbd">p</span></span></div>
  <div class="kr"><span>Scan &amp; Add</span><span><span class="kbd">g</span><span class="kbd">s</span></span></div>
  <div class="kr"><span>Invoices</span><span><span class="kbd">g</span><span class="kbd">i</span></span></div>
  <div class="kr"><span>Orders</span><span><span class="kbd">g</span><span class="kbd">o</span></span></div>
  <div class="kr"><span>This sheet</span><span class="kbd">?</span></div>
</div></div>
<script>
(function () {
  /* KPI count-up */
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!reduce) {
    document.querySelectorAll('.card .num').forEach(function (el) {
      var txt = (el.textContent || '').trim();
      var m = txt.match(/^([^0-9-]*)([0-9][0-9,]*(?:[.][0-9]+)?)(.*)$/);
      if (!m) return;
      var target = parseFloat(m[2].replace(/,/g, '')); if (!isFinite(target) || target === 0) return;
      var dec = (m[2].split('.')[1] || '').length, commas = m[2].indexOf(',') > -1, t0 = null;
      function fmt(v) { var s = v.toFixed(dec); if (commas) { var p = s.split('.'); p[0] = Number(p[0]).toLocaleString('en-IN'); s = p.join('.'); } return m[1] + s + m[3]; }
      function step(ts) { if (t0 === null) t0 = ts; var k = Math.min(1, (ts - t0) / 700); k = 1 - Math.pow(1 - k, 3); el.textContent = fmt(target * k); if (k < 1) requestAnimationFrame(step); else el.textContent = txt; }
      requestAnimationFrame(step);
    });
  }
  /* charts that could not load (offline / blocked CDN) get a clear message */
  setTimeout(function () {
    if (typeof window.Chart !== 'undefined') return;
    document.querySelectorAll('canvas').forEach(function (cv) {
      if (cv.closest('.scan-modal')) return;
      var d = document.createElement('div'); d.className = 'chart-fail';
      d.textContent = 'Chart load nahi hua - internet check karke page refresh karein.';
      cv.parentNode.replaceChild(d, cv);
    });
  }, 4000);
  /* back to top */
  var tt = document.getElementById('totop');
  window.addEventListener('scroll', function () { tt.classList.toggle('show', window.scrollY > 600); }, { passive: true });
  tt.addEventListener('click', function () { window.scrollTo({ top: 0, behavior: 'smooth' }); });
  /* mobile bottom nav */
  var path = location.pathname.replace(/[/]+$/, '') || '/', best = null;
  document.querySelectorAll('#bnav a').forEach(function (a) {
    var p = a.getAttribute('data-p');
    if (path === p || (p !== '/' && path.indexOf(p + '/') === 0)) { if (!best || p.length > best.getAttribute('data-p').length) best = a; }
  });
  if (best) best.classList.add('on');
  document.getElementById('bnav-more').addEventListener('click', function () { document.body.classList.toggle('nav-open'); });
  /* shortcuts sheet + g-then-key navigation */
  var keys = document.getElementById('keys'), gAt = 0;
  var go = { d: '/', b: '/billing', p: '/products', s: '/products/scan-add', i: '/invoices', o: '/orders' };
  keys.addEventListener('mousedown', function (e) { if (e.target === keys) keys.classList.remove('open'); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') keys.classList.remove('open');
    var t = e.target, tag = (t && t.tagName || '').toLowerCase();
    if (e.ctrlKey || e.metaKey || e.altKey || tag === 'input' || tag === 'textarea' || tag === 'select' || (t && t.isContentEditable)) return;
    if (e.key === '?') { e.preventDefault(); keys.classList.toggle('open'); return; }
    if (e.key === 'g') { gAt = Date.now(); return; }
    if (gAt && Date.now() - gAt < 1200 && go[e.key]) { gAt = 0; location.href = go[e.key]; }
  });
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
    # Customers see their real email in the topbar/sidebar, never the
    # synthetic phone@customer.local login id.
    user_email = user["email"] if user else None
    if user and user["role"] == "customer":
        user_email = _customer_email_by_phone(get_db(), user["phone"]) or user["email"]
    if session.get("lang") == "hi":
        title = _i18n_body(title, _TITLE_HI)
        body = _i18n_body(body, _BODY_HI)
    return render_template_string(
        LAYOUT,
        title=title,
        body=body,
        active=active,
        user_name=(user["name"] if user else None),
        user_email=user_email,
        user_role=(user["role"] if user else None),
        low_count=low_count,
        t=t,
        lang=session.get("lang", "en"),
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
# ---------------------------------------------------------------------------
# Route - Language toggle (Hindi / English interface)
# ---------------------------------------------------------------------------
@app.route("/lang/<code>")
def set_lang(code):
    """Session language for the interface (en/hi). Redirects back."""
    if code in ("en", "hi"):
        session["lang"] = code
    return redirect(request.referrer or url_for("home"))


# ---------------------------------------------------------------------------
# Routes - Login, registration, logout (Dec 2026)
# ---------------------------------------------------------------------------
def _admin_needs_setup(db):
    """True while the local admin row (admin@local) has no password yet.
    Until the owner sets it right after deploy, anyone with the link
    could set it first — so set it immediately after the first deploy."""
    return not _local_admin_user(db)["password_hash"]


def _do_login(user):
    session.permanent = True  # honour PERMANENT_SESSION_LIFETIME (12h)
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    session["user_email"] = user["email"]


@app.route("/login", methods=["GET", "POST"])
def login():
    db = get_db()
    if request.method == "POST":
        if request.form.get("form") == "setup" and _admin_needs_setup(db):
            pw = request.form.get("password", "")
            pw2 = request.form.get("password2", "")
            if len(pw) < 8:
                flash("Admin password must be at least 8 characters.", "error")
            elif pw != pw2:
                flash("Passwords do not match.", "error")
            else:
                db.execute(
                    "UPDATE users SET password_hash=? WHERE email=?",
                    (generate_password_hash(pw), "admin@local"),
                )
                db.commit()
                log_activity(db, "admin_setup", "Admin password set (first-run setup)")
                db.commit()
                flash("Admin password set — please log in.")
            return redirect(url_for("login"))
        kind = request.form.get("kind", "shopkeeper")
        password = request.form.get("password", "")
        user = None
        if kind == "customer":
            phone = _norm_phone(request.form.get("phone", ""))
            if phone:
                user = db.execute(
                    "SELECT * FROM users WHERE role='customer' AND phone=?", (phone,)
                ).fetchone()
        else:
            ident = request.form.get("identifier", "").strip()
            if ident:
                user = db.execute(
                    "SELECT * FROM users WHERE (email=? OR name=?) AND role IN ('admin','staff')",
                    (ident, ident),
                ).fetchone()
        if (
            user is None
            or not user["password_hash"]
            or not check_password_hash(user["password_hash"], password)
        ):
            # Deliberately vague: never say whether the id or the
            # password was wrong.
            flash("Wrong login details — please try again.", "error")
            return redirect(url_for("login"))
        _do_login(user)
        return redirect(url_for("home"))
    setup = _admin_needs_setup(db)
    setup_html = """
<div class="panel"><h3>Admin setup</h3>
  <p class="hint">First run: set the shop admin password (at least 8 characters). Do this right after deploy — until it is set, anyone with this link could set it first.</p>
  <form method="post" action="/login"><input type="hidden" name="form" value="setup">
  <div class="form-grid">
    <div class="field"><label>New admin password</label><input type="password" name="password" required minlength="8" autocomplete="new-password"></div>
    <div class="field"><label>Confirm password</label><input type="password" name="password2" required minlength="8" autocomplete="new-password"></div>
  </div><button type="submit">Set Admin Password</button></form>
</div>
""" if setup else ""
    body = """
<h2>Log in</h2>
<p class="hint">Sign in to your account. Customers see only their own orders; shopkeepers run the shop; the admin is the shop owner.</p>
__SETUP__
<div class="panel"><h3>Customer</h3>
  <p class="hint">Log in with your mobile number.</p>
  <form method="post" action="/login"><input type="hidden" name="form" value="login"><input type="hidden" name="kind" value="customer">
  <div class="form-grid">
    <div class="field"><label>Phone</label><input name="phone" inputmode="numeric" placeholder="10-digit mobile number" required></div>
    <div class="field"><label>Password</label><input type="password" name="password" required autocomplete="current-password"></div>
  </div><button type="submit">Log in as Customer</button></form>
  <p class="hint">New customer? <a href="/register">Create an account</a></p>
</div>
<div class="panel"><h3>Shopkeeper</h3>
  <p class="hint">Shop staff and the admin log in here.</p>
  <form method="post" action="/login"><input type="hidden" name="form" value="login"><input type="hidden" name="kind" value="shopkeeper">
  <div class="form-grid">
    <div class="field"><label>Email or name</label><input name="identifier" placeholder="e.g. Admin or staff@shop.com" required></div>
    <div class="field"><label>Password</label><input type="password" name="password" required autocomplete="current-password"></div>
  </div><button type="submit">Log in as Shopkeeper</button></form>
</div>
""".replace("__SETUP__", setup_html)
    return page("Log in", body, active="")


@app.route("/register", methods=["GET", "POST"])
def register():
    db = get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = _norm_phone(request.form.get("phone", ""))
        pw = request.form.get("password", "")
        pw2 = request.form.get("password2", "")
        if not name:
            flash("Please enter your name.", "error")
        elif not phone:
            flash("Enter a valid 10-digit mobile number.", "error")
        elif len(pw) < 6:
            flash("Password must be at least 6 characters.", "error")
        elif pw != pw2:
            flash("Passwords do not match.", "error")
        elif db.execute(
            "SELECT id FROM users WHERE (phone=? AND role='customer') OR email=?",
            (phone, phone + "@customer.local"),
        ).fetchone():
            flash("An account already exists for this number — please log in.", "error")
        else:
            try:
                db.execute(
                    "INSERT INTO users (name, email, role, phone, password_hash, created_on)"
                    " VALUES (?,?,?,?,?,?)",
                    (name, phone + "@customer.local", "customer", phone,
                     generate_password_hash(pw), _today()),
                )
                # Keep the shop's customer list in sync with the account.
                db.execute(
                    "INSERT INTO customers (name, phone, created_on) VALUES (?,?,?)"
                    " ON CONFLICT(name) DO UPDATE SET phone=excluded.phone",
                    (name, phone, _today()),
                )
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                flash("An account already exists for this number — please log in.", "error")
                return redirect(url_for("register"))
            user = db.execute(
                "SELECT * FROM users WHERE email=?", (phone + "@customer.local",)
            ).fetchone()
            log_activity(db, "register", "Customer account created for %s" % name)
            db.commit()
            _do_login(user)
            flash("Welcome, %s! Your account is ready." % name)
            return redirect(url_for("home"))
        return redirect(url_for("register"))
    body = """
<h2>Create a Customer Account</h2>
<p class="hint">Register with your mobile number to see your orders and bills. Your details stay private to your account.</p>
<div class="panel"><h3>Customer Registration</h3>
  <form method="post" action="/register"><div class="form-grid">
    <div class="field"><label>Name</label><input name="name" placeholder="e.g. Rahul Verma" required></div>
    <div class="field"><label>Phone</label><input name="phone" inputmode="numeric" placeholder="10-digit mobile number" required></div>
    <div class="field"><label>Password</label><input type="password" name="password" required minlength="6" autocomplete="new-password"></div>
    <div class="field"><label>Confirm password</label><input type="password" name="password2" required minlength="6" autocomplete="new-password"></div>
  </div><button type="submit">Create Account</button></form>
  <p class="hint">Already have an account? <a href="/login">Log in</a></p>
</div>
"""
    return page("Create a Customer Account", body, active="")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def _customer_home(db):
    """Personal dashboard for a signed-in customer: only their own
    orders, totals and latest bills. Shop-wide numbers never appear."""
    u = current_user()
    rows = _customer_orders(db)
    ordernos = []
    for r in rows:
        if r["orderno"] not in ordernos:
            ordernos.append(r["orderno"])
    total_spent = round(sum(
        float(r["price"]) * int(r["qty"]) - float(r["discount"] or 0) for r in rows
    ), 2)
    delivered = sum(1 for o in ordernos if any(
        r["orderno"] == o and r["status"] == "Delivered" for r in rows
    ))
    pending = len(ordernos) - delivered
    latest = []
    for o in ordernos[:10]:
        first = next(r for r in rows if r["orderno"] == o)
        latest.append(
            "<tr><td>%s</td><td>%s</td><td class='num'>%s</td><td>%s</td>"
            "<td><a class='btn btn-small' href='/invoice/%s'>View Bill</a></td></tr>"
            % (
                _esc(o), _esc(first["p_name"]),
                _rs(sum(float(r["price"]) * int(r["qty"]) - float(r["discount"] or 0)
                        for r in rows if r["orderno"] == o)),
                _status_badge(first["status"]), _esc(o),
            )
        )
    body = """
<h2>Namaste, __NAME__</h2>
<p class="hint">Your orders with this shop.</p>
<div class="panel"><dl class="kv">
  <dt>Total orders</dt><dd>__N__</dd>
  <dt>Total spent</dt><dd>__SPENT__</dd>
  <dt>Delivered</dt><dd>__DEL__</dd>
  <dt>Pending</dt><dd>__PEND__</dd>
</dl></div>
<div class="panel"><h3>Latest orders</h3>
__TABLE__
<p class="hint"><a href="/orders">My Orders</a> &middot; <a href="/invoices">My Bills</a> &middot; <a href="/products">Browse Products</a></p>
</div>
""" .replace("__NAME__", _esc(u["name"])).replace("__N__", str(len(ordernos))) \
        .replace("__SPENT__", _rs(total_spent)).replace("__DEL__", str(delivered)) \
        .replace("__PEND__", str(pending)) \
        .replace("__TABLE__", ("<table><tr><th>Order</th><th>Product</th><th class='num'>Total</th><th>Status</th><th></th></tr>" + "".join(latest) + "</table>") if latest else "<p class='muted'>No orders yet.</p>")
    return page("Dashboard", body, active="dashboard")


@app.route("/")
def home():
    db = get_db()
    if current_role() == "customer":
        return _customer_home(db)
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
    # --- feature 7: next-7-days sales estimate (past sales only) --------
    d30_ago = (today - timedelta(days=29)).isoformat()
    rev_30d = q1(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0) FROM customer_orders"
        " WHERE status='Delivered' AND order_date >= ?",
        (d30_ago,),
    )
    avg_daily = rev_30d / 30.0
    est_mid = avg_daily * 7
    est_lo, est_hi = int(round(est_mid * 0.85)), int(round(est_mid * 1.15))
    if rev_30d > 0:
        estimate_html = (
            '<div class="panel"><h3>Next 7 days estimate</h3>'
            '<p style="font-size:19px;font-weight:700;margin:2px 0 4px">%s – %s</p>'
            '<p class="muted">Based on the last 30 days’ average daily revenue of %s.'
            ' An estimate from past sales — not a guarantee.</p></div>'
            % (_rs(est_lo), _rs(est_hi), _rs(avg_daily))
        )
    else:
        estimate_html = (
            '<div class="panel"><h3>Next 7 days estimate</h3>'
            '<p class="muted">No delivered sales in the last 30 days — nothing to estimate from yet.</p></div>'
        )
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
    def spark(points, color="#a5b4fc"):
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
        today_sales, spark(d_cnt, "#a5b4fc"), wow_chip(orders_7d, orders_prev_7d),
        _rs(today_revenue), spark(d_rev, "#a5b4fc"), wow_chip(rev_7d, rev_prev_7d),
        _rs(expenses), spark(m_exp, "#fbbf24"), wow_chip(exp_7d, exp_prev_7d),
        growth_txt, growth_cap,
        out_of_stock, max(len(low) - out_of_stock, 0),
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
            ("Packed", status_counts.get("Packed", 0), "#4f46e5"),
        )
    )
    rev_total = max(sum(r["rev"] for r in rev_split), 1)
    rev_bars = "".join(
        '<div class="status-bar-row"><span>%s</span><span class="status-bar"><i style="width:%d%%;background:#4f46e5"></i></span><b>%s</b></div>'
        % (_esc(r["cat"]), int(round(r["rev"] * 100.0 / rev_total)), _rs(r["rev"]))
        for r in rev_split
    )
    alert_rows = "".join(
        '<div class="rail-row"><span>%s</span><span class="low">%d left</span></div>'
        % (_esc(r["p_name"]), r["qty"])
        for r in low[:8]
    ) or '<p class="muted">No low-stock items.</p>'
    if len(low) > 8:
        alert_rows += '<div class="rail-row"><a href="/notifications">View all %d low-stock items &rarr;</a></div>' % len(low)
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
<div class="hero" id="hero">
  <div class="hero-txt"><span class="hero-eyebrow" id="hero-date"></span><div class="hero-title"><span id="hero-greet">Welcome</span>, __HERO_NAME__</div>
  <div class="hero-sub">Here is how your shop is doing today.</div></div>
  <div class="hero-cta"><a class="btn hero-btn" href="/billing">+ New Bill</a><a class="btn hero-btn ghost" href="/products#addProduct">Add Product</a><a class="btn hero-btn ghost" href="/reorder">Reorder List</a></div>
</div>
<script>(function(){var h=new Date().getHours(),g=h<5?'Good night':h<12?'Good morning':h<17?'Good afternoon':h<21?'Good evening':'Good night';var d=new Date().toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric'});var a=document.getElementById('hero-greet'),b=document.getElementById('hero-date');if(a)a.textContent=g;if(b)b.textContent=d;})();</script>
<div class="insight-row">
  <div class="panel ai-card"><h3>AI Insights <span class="ai-badge">free AI</span></h3>
    <div id="aiInsightBox" class="ai-out muted">Get quick tips from your own shop data &mdash; low stock, fast sellers, expiring items.</div>
    <div class="ai-actions"><button type="button" class="btn btn-small" id="aiInsightBtn">&#10024; Generate insights</button></div>
  </div>
  <div class="panel" id="holidayCard" style="display:none"><h3>Upcoming holidays <span class="ai-badge">stock up</span></h3><div id="holidayList"></div></div>
</div>
<script>(function(){
  function esc(t){return String(t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
  var box=document.getElementById('aiInsightBox'),btn=document.getElementById('aiInsightBtn');
  window.renderAiTips=function(el,text){var lines=String(text).split(/\\n+/).map(function(l){return l.replace(/^[-*\u2022]\\s*/,'').trim();}).filter(Boolean);el.classList.remove('muted');el.innerHTML='<ul class="ai-tips">'+lines.map(function(l){return '<li>'+esc(l)+'</li>';}).join('')+'</ul>';};
  if(btn)btn.addEventListener('click',function(){btn.disabled=true;btn.textContent='Thinking\u2026';
    fetch('/api/ai/insights',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topic:'daily'})}).then(function(r){return r.json();}).then(function(d){
      if(d.reply){window.renderAiTips(box,d.reply);}else{box.classList.add('muted');box.textContent=d.message||'AI unavailable right now.';}
    }).catch(function(){box.textContent='Could not reach the AI service.';}).then(function(){btn.disabled=false;btn.innerHTML='&#10024; Refresh insights';});});
  fetch('/api/holidays').then(function(r){return r.json();}).then(function(d){var h=d.holidays||[];if(!h.length)return;
    document.getElementById('holidayList').innerHTML=h.map(function(x){var when=x.days===0?'Today':x.days===1?'Tomorrow':'in '+x.days+' days';return '<div class="rail-row"><span><b>'+esc(x.name)+'</b><br><span class="muted">'+esc(new Date(x.date+'T00:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',weekday:'short'}))+'</span></span><span class="badge '+(x.days<=7?'badge-amber':'badge-blue')+'">'+when+'</span></div>';}).join('');
    document.getElementById('holidayCard').style.display='';document.querySelector('.insight-row').classList.add('has-hol');}).catch(function(){});
})();</script>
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
__ESTIMATE__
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
    body = body.replace("__KPI1__", kpi1).replace("__KPI2__", kpi2).replace("__ESTIMATE__", estimate_html)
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
      { label: 'Revenue', data: d.revenue, backgroundColor: '#4f46e5', borderColor: '#4f46e5', borderWidth: 2, borderRadius: 6, maxBarThickness: 42, fill: false, tension: .35, pointRadius: 3 },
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
      { label: 'Income', data: re.revenue, backgroundColor: '#4f46e5', borderRadius: 6, maxBarThickness: 40 },
      { label: 'Outcome', data: re.expenses, backgroundColor: '#94a3b8', borderRadius: 6, maxBarThickness: 40 }
    ] }, options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14 } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, x: { grid: { display: false } } } } });
  }
  var catEl = document.getElementById('chartCategory');
  if (catEl) {
    var catData = __CAT_JSON__;
    new Chart(catEl, { type: 'doughnut', data: { labels: catData.labels, datasets: [{ data: catData.values, backgroundColor: ['#4f46e5', '#6366f1', '#0ea5e9', '#f59e0b', '#10b981', '#8b5cf6'], borderWidth: 2, borderColor: '#ffffff' }] }, options: { maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom', labels: { boxWidth: 10, padding: 14, font: { size: 12 } } } } } });
  }
  var topEl = document.getElementById('chartTopProducts');
  if (topEl) {
    var tp = __TOP_JSON__;
    new Chart(topEl, { type: 'bar', data: { labels: tp.labels, datasets: [{ label: 'Revenue', data: tp.revenue, backgroundColor: '#312e81', hoverBackgroundColor: '#4f46e5', borderRadius: 6, maxBarThickness: 40 }] }, options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return ' \u20b9' + c.parsed.x.toLocaleString('en-IN'); } } } }, scales: { x: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, y: { grid: { display: false } } } } });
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
    body = body.replace("__HERO_NAME__", _esc((current_user() or {"name": "there"})["name"]))
    # Attendance reminder (staff only -- customers return early via
    # _customer_home above): red alert until today is fully marked.
    body = _attendance_reminder_banner(db) + body
    return page("Dashboard", body, active="dashboard")


# ---------------------------------------------------------------------------
# Routes - Categories (tbl_category)
# ---------------------------------------------------------------------------
@app.route("/categories", methods=["GET", "POST"])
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
# Barcode scanner (camera) -- html5-qrcode (MIT) via CDN, client-side only.
# No new Python dependency, no API key. The scanner UI is included ONLY in
# the Products, New Sale and Billing page bodies. Manual code entry always stays
# available (CDN offline, no camera, permission denied). The camera stream
# is stopped/released whenever the modal closes.
# Lookup matches p_id first, then the saved barcode, then the product
# name. A GS1 scan also yields the batch expiry (AI 17), which prefills
# Add Product. Modes: 'products' (stock form), 'orders' (select for the
# order), 'billing' (add to cart), 'addproduct' (fill the Add Product
# form in place, no navigation). The on-screen JsBarcode encodes p_id.
# On a not-found scan (except 'addproduct', which fills the page form)
# the modal shows an inline quick-add form -- name, price, stock,
# category, expiry -- saved via POST /api/product/quick-add, so the
# product is added without leaving the page; in Billing it goes
# straight into the cart and the modal stays open for the next scan.
# Auto-add (Add Product form only): after fillAddForm() fills the form,
# it calls window.__maybeAutoAdd() (defined by OCR_SCRIPT, which loads
# after this script on the Products page). When the auto-add checkbox
# is ticked and name + selling price + category are all present, a
# 3-second countdown with a Roko button runs, then the form submits
# itself. When the scan found an existing product (showFound
# 'addproduct'), fillAddForm() is never called, so no auto-add happens.
# Selling price is never invented: a scan alone has no price -- only
# the OCR-printed MRP (or a price the user typed) can complete the form.
# ---------------------------------------------------------------------------
SCAN_SCRIPT = """
<script src="https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js" defer></script>
<script>
window.__scanSuppliers = __SUPPLIERS_JSON__;
window.__scanCategories = __CATEGORIES_JSON__;
(function () {
  var modal = document.getElementById('scanModal');
  if (!modal) return;
  var mode = modal.getAttribute('data-scan-mode') || 'products';
  var defaultMode = mode;
  var statusEl = document.getElementById('scanStatus');
  var resultEl = document.getElementById('scanResult');
  var manualInput = document.getElementById('scanManualCode');
  var scanner = null, scanning = false, handled = false;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  function setStatus(msg, isErr) {
    if (!statusEl) return;
    statusEl.textContent = msg;
    if (isErr) { statusEl.classList.add('scan-error'); } else { statusEl.classList.remove('scan-error'); }
  }
  function lookup(code) {
    code = (code || '').trim();
    if (!code) { setStatus('Code khaali hai — pehle code type karein ya scan karein.', true); return; }
    setStatus('Dhoondh rahe hain: ' + code + ' ...');
    fetch('/api/product/by-code?code=' + encodeURIComponent(code))
      .then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (res.status === 200 && res.body.found) { showFound(res.body); }
        else { showNotFound(code, res.body); }
      })
      .catch(function () { setStatus('Server se jawab nahi mila — internet/server check karein, ya code manually type karein.', true); });
  }
  function showFound(p) {
    setStatus('Mil gaya: ' + p.name);
    if (mode === 'addproduct') {
      // Product already exists -- the Add form is NEVER filled with it
      // (submitting would make a duplicate). Show the saved price +
      // expiry and offer Edit instead.
      resultEl.innerHTML =
        '<div class="scan-found"><b>' + esc(p.name) + '</b> <span class="muted">(' + esc(p.code) + ')</span><br>' +
        '<span>Ye product pehle se hai — dobara add mat karein.</span><br>' +
        '<span>Price: ' + esc(p.price_display) + ' &nbsp;·&nbsp; Stock: <b>' + esc(p.stock) + '</b> ' + esc(p.unit || '') + '</span><br>' +
        (p.expiry ? '<span class="muted">Expiry: ' + esc(p.expiry) + '</span><br>' : '') +
        '<p style="margin:10px 0 0"><a class="btn btn-small" href="/products/edit/' + esc(p.code) + '">Edit Product</a></p></div>';
      return;
    }
    if (mode === 'orders') {
      var hid = document.getElementById('prodId');
      var sInput = document.getElementById('prodSearch');
      if (hid) { hid.value = p.code; }
      if (sInput) { sInput.value = p.name; }
      var sel = document.querySelector('select[name="p_id"]');
      var note = document.getElementById('scanOrderNote');
      if (sel) { sel.value = p.code; }
      if (note) {
        note.innerHTML = '<b>' + esc(p.name) + '</b> select ho gaya — stock ' + esc(p.stock) + ' ' + esc(p.unit || '') + ', price ' + esc(p.price_display) + '. Quantity bhar kar Place Order dabayein.';
      }
      closeScanner(true);
      return;
    }
    if (mode === 'billing') {
      // Billing (POS): add the scanned product to the cart (same product
      // twice merges the qty there). The hook is defined by the Billing
      // page; if it is missing, the scan is simply ignored.
      if (typeof window.__billingAddProduct === 'function') { window.__billingAddProduct(p); }
      closeScanner(true);
      return;
    }
    var sups = window.__scanSuppliers || [];
    var supOpts = sups.map(function (s) {
      return '<option value="' + esc(s) + '"' + (s === p.supplier ? ' selected' : '') + '>' + esc(s) + '</option>';
    }).join('');
    resultEl.innerHTML =
      '<div class="scan-found"><b>' + esc(p.name) + '</b> <span class="muted">(' + esc(p.code) + ')</span><br>' +
      '<span>Price: ' + esc(p.price_display) + ' &nbsp;·&nbsp; Stock: <b>' + esc(p.stock) + '</b> ' + esc(p.unit || '') + '</span><br>' +
      '<span class="muted">' + esc(p.category || '') + (p.supplier ? ' · ' + esc(p.supplier) : '') + '</span>' +
      '<form method="post" action="/purchase" class="scan-stock-form">' +
      '<input type="hidden" name="p_id" value="' + esc(p.code) + '">' +
      '<div class="field"><label>Supplier</label><select name="s_name">' + supOpts + '</select></div>' +
      '<div class="field"><label>Quantity</label><input name="qty" type="number" min="1" value="10"></div>' +
      '<button type="submit">Add Stock</button></form>' +
      '<p style="margin:10px 0 0"><a class="btn btn-small btn-ghost" href="/products/edit/' + esc(p.code) + '">View / Edit Product</a></p></div>';
  }
  function showNotFound(code, info) {
    info = info || {};
    var gtin = info.gtin || '';
    var gs1Expiry = info.gs1_expiry || '';
    // The code saved as barcode is the GTIN when a GS1 string was
    // scanned, else the raw scanned code.
    var addCode = gtin || code;
    var addUrl = '/products?new_code=' + encodeURIComponent(addCode) +
      (gs1Expiry ? '&new_expiry=' + encodeURIComponent(gs1Expiry) : '');
    setStatus('Product nahi mila: ' + code, true);
    if (mode === 'addproduct') {
      // Fill the Add Product form IN PLACE -- no navigation, the
      // half-filled form stays as it is. Barcode first, then the
      // catalogue name (if the scan found one) and the GS1 expiry
      // fill their fields; the OFF lookup is the fallback for names
      // the catalogue does not know.
      fillAddForm({ barcode: addCode, expiry: gs1Expiry, name: info.name_hint || '' });
      var note = 'Barcode bhar diya: <b>' + esc(addCode) + '</b>.';
      if (info.name_hint) { note += '<br>Naam Indian catalogue se bhara gaya: <b>' + esc(info.name_hint) + '</b> — galat ho to badal lein.'; }
      if (gs1Expiry) { note += '<br>Expiry scan se mili: <b>' + esc(gs1Expiry) + '</b>.'; }
      note += '<br><button type="button" class="btn btn-small" id="scanOffBtn">Online se dhoondho</button> ' +
        '<span class="muted">Naam online se bharega — ya khud type karein.</span>' +
        '<div id="scanOffResult" style="margin-top:10px"></div>';
      resultEl.innerHTML = '<div class="scan-notfound">' + note + '</div>';
      var offBtn = document.getElementById('scanOffBtn');
      if (offBtn) { offBtn.addEventListener('click', function () { lookupOnlineAdd(code, gtin, gs1Expiry); }); }
      return;
    }
    // Inline quick-add: the product can be added RIGHT HERE, without
    // leaving the page (the old "+ Add Product" link stays below as a
    // fallback). The scanned barcode is saved with the product, so the
    // next scan of this barcode finds it at once.
    var cats = window.__scanCategories || [];
    var catOpts = cats.map(function (c) {
      return '<option value="' + esc(c.id) + '">' + esc(c.name) + '</option>';
    }).join('');
    resultEl.innerHTML = '<div class="scan-notfound">Code <b>' + esc(code) + '</b> ka koi product nahi mila.<br>' +
      '<div class="scan-quickadd"><h4 style="margin:10px 0 4px">Naya product yahin jodein</h4>' +
      '<div class="field"><label>Product Name</label><input id="qaName" placeholder="e.g. Parle-G Biscuit" autocomplete="off"' + (info.name_hint ? ' value="' + esc(info.name_hint) + '"' : '') + '></div>' +
      (info.name_hint ? '<p class="hint" style="margin:2px 0 0">Naam Indian product catalogue se bhara gaya hai — galat ho to badal lein.</p>' : '') +
      '<div class="field"><label>Selling Price (&#8377;)</label><input id="qaPrice" type="number" step="0.01" min="0" placeholder="e.g. 10"></div>' +
      '<div class="field"><label>Opening Stock</label><input id="qaQty" type="number" min="0" value="1"></div>' +
      '<div class="field"><label>Category</label><select id="qaCat">' + catOpts + '</select></div>' +
      '<div class="field"><label>Expiry Date</label><input id="qaExpiry" type="date"' + (gs1Expiry ? ' value="' + esc(gs1Expiry) + '"' : '') + '></div>' +
      '<div id="qaError" class="scan-error" role="alert"></div>' +
      '<div style="display:flex;gap:8px;margin-top:8px"><button type="button" class="btn btn-small" id="qaSaveBtn">Add Product</button>' +
      '<button type="button" class="btn btn-small btn-ghost" id="qaScanAgainBtn">Agla scan karein</button></div>' +
      '<p class="hint" style="margin:8px 0 0">Barcode <b>' + esc(addCode) + '</b> is product ke saath save ho jayega — agli baar scan karte hi mil jayega.</p></div>' +
      '<div style="margin-top:10px"><button type="button" class="btn btn-small" id="scanOffBtn">Online se dhoondho</button> ' +
      '<a class="btn btn-small btn-ghost" href="' + addUrl + '">+ Add Product page par jayein</a></div>' +
      '<div id="scanOffResult" style="margin-top:10px"></div></div>';
    var qaSave = document.getElementById('qaSaveBtn');
    if (qaSave) { qaSave.addEventListener('click', function () { submitQuickAdd(addCode); }); }
    var qaAgain = document.getElementById('qaScanAgainBtn');
    if (qaAgain) { qaAgain.addEventListener('click', function () { startScanner(); }); }
    var offBtn2 = document.getElementById('scanOffBtn');
    if (offBtn2) { offBtn2.addEventListener('click', function () { lookupOnlineQuick(code, gtin, gs1Expiry); }); }
    if (mode === 'orders') {
      var note = document.getElementById('scanOrderNote');
      if (note) { note.innerHTML = 'Product nahi mila: <b>' + esc(code) + '</b> — scanner mein upar form se yahin jod lein.'; }
    }
    if (mode === 'billing') {
      var bnote = document.getElementById('scanBillNote');
      if (bnote) { bnote.innerHTML = 'Product nahi mila: <b>' + esc(code) + '</b> — scanner mein upar form se yahin jod lein.'; }
    }
  }
  // Acceptable option texts for a parsed pack-size unit, matched
  // against the shop's own Unit select (values differ per shop, so
  // match on text, case-insensitively, and only on confidence).
  var UNIT_TEXTS = {
    g: ['g', 'gram', 'grams'], kg: ['kg', 'kilogram', 'kilograms'],
    ml: ['ml', 'millilitre', 'millilitres', 'milliliter', 'milliliters'],
    l: ['l', 'litre', 'litres', 'liter', 'liters'],
    pcs: ['pcs', 'pc', 'piece', 'pieces']
  };
  // BEGIN matchShopCategory
  function matchShopCategory(text, categories) {
    // Guess the shop category for an OpenFoodFacts category/name.
    // First a direct name hit, then keyword groups (personal-care
    // keywords before 'oil', so hair oil does not become Grocery).
    // Returns the category id, or '' when nothing matches confidently.
    // NEVER force a wrong category -- '' leaves the select untouched.
    if (!text || !categories || !categories.length) return '';
    var t = String(text).toLowerCase();
    var i, c;
    for (i = 0; i < categories.length; i++) {
      c = categories[i];
      if (c.name && t.indexOf(String(c.name).toLowerCase()) !== -1) return c.id;
    }
    var groups = [
      { keys: ['soap', 'shampoo', 'toothpaste', 'toothbrush', 'cream', 'lotion', 'face wash', 'hair oil', 'deodorant', 'perfume', 'sanitary', 'diaper', 'talc', 'shaving'], want: ['personal', 'care', 'cosmetic', 'beauty'] },
      { keys: ['mosquito', 'repellent', 'coil', 'phenyl', 'cleaner', 'detergent', 'dishwash', 'floor cleaner', 'air freshener', 'insecticide'], want: ['home', 'household', 'cleaning'] },
      { keys: ['bulb', 'wire', 'switch', 'fan', 'socket', 'tube light', 'battery', 'torch'], want: ['electrical', 'electric', 'electronic'] },
      { keys: ['pen', 'pencil', 'notebook', 'eraser', 'paper'], want: ['stationery', 'stationary'] },
      { keys: ['rice', 'dal', 'atta', 'flour', 'sugar', 'salt', 'tea', 'coffee', 'biscuit', 'noodle', 'pasta', 'sauce', 'ketchup', 'jam', 'pickle', 'ghee', 'oil', 'snack', 'chocolate', 'candy', 'namkeen', 'spice', 'masala', 'honey', 'oats', 'cereal', 'milk', 'curd', 'paneer', 'butter', 'cheese', 'juice', 'soft drink', 'water', 'spread', 'dessert'], want: ['grocer', 'food', 'kirana', 'general'] }
    ];
    for (var g = 0; g < groups.length; g++) {
      var hit = false;
      for (var k = 0; k < groups[g].keys.length; k++) {
        if (t.indexOf(groups[g].keys[k]) !== -1) { hit = true; break; }
      }
      if (!hit) continue;
      for (i = 0; i < categories.length; i++) {
        c = categories[i];
        var name = String(c.name || '').toLowerCase();
        for (var w = 0; w < groups[g].want.length; w++) {
          if (name.indexOf(groups[g].want[w]) !== -1) return c.id;
        }
      }
      return '';
    }
    return '';
  }
  // END matchShopCategory
  // BEGIN parseQtyUnit
  function parseQtyUnit(qtyStr) {
    // "45 ml" / "500g" / "1 L" / "70 g" -> {amount, unit}; unit is one
    // of g/kg/ml/l/pcs. Returns null when no pack size is readable.
    if (!qtyStr) return null;
    var m = String(qtyStr).match(/(\d+(?:\.\d+)?)\s*(kg|g|ml|l|litre|litres|pcs|pieces|pack)\b/i);
    if (!m) return null;
    var u = m[2].toLowerCase();
    if (u === 'litre' || u === 'litres') u = 'l';
    if (u === 'pieces' || u === 'pack') u = 'pcs';
    return { amount: m[1], unit: u };
  }
  // END parseQtyUnit
  function fillAddForm(vals) {
    // Writes into the Add Product form on the Products page. Only
    // non-empty values are written (an empty value never clears what
    // the user typed); a scanned value replaces what is there. Price
    // is NEVER auto-filled for a new barcode: no source has it (OFF
    // has no price; a plain EAN has none). If the barcode was in the
    // DB, by-code would have found the product instead -- see
    // showFound 'addproduct'. Category / unit come from the OFF
    // lookup (keyword guess, only on a confident match); the
    // description fills only when the field is still empty.
    function set(name, value) {
      if (value == null || value === '') return;
      var el = document.querySelector('input[name="' + name + '"]');
      if (el) { el.value = value; }
    }
    function setIfEmpty(name, value) {
      if (value == null || value === '') return;
      var el = document.querySelector('input[name="' + name + '"]');
      if (el && !el.value) { el.value = value; }
    }
    function setSelect(name, value, texts) {
      var el = document.querySelector('select[name="' + name + '"]');
      if (!el) return;
      var i, o;
      if (value) {
        for (i = 0; i < el.options.length; i++) {
          if (el.options[i].value === value) { el.value = value; return; }
        }
      }
      if (texts) {
        for (i = 0; i < el.options.length; i++) {
          o = el.options[i];
          if (texts.indexOf(o.text.toLowerCase()) !== -1 ||
              texts.indexOf(o.value.toLowerCase()) !== -1) { el.value = o.value; return; }
        }
      }
    }
    set('barcode', vals.barcode);
    set('p_name', vals.name);
    set('expiry_date', vals.expiry);
    setSelect('cat_id', vals.categoryId);
    setSelect('mesure', '', vals.unit ? UNIT_TEXTS[vals.unit] : null);
    setIfEmpty('p_desc', vals.desc);
    // Auto-add check (Add Product form only): OCR_SCRIPT defines
    // window.__maybeAutoAdd (guarded -- that script loads after this
    // one). A scan alone has no price, so this submits only when naam
    // + MRP + category are already in the form (MRP typed earlier or
    // filled by label OCR). Existing products never reach here --
    // showFound 'addproduct' does not call fillAddForm.
    if (typeof window.__maybeAutoAdd === 'function') window.__maybeAutoAdd();
  }
  function lookupOnlineAdd(code, gtin, gs1Expiry) {
    var box = document.getElementById('scanOffResult');
    if (!box) return;
    // OFF needs a plain GTIN/EAN, not the whole GS1 element string.
    var offCode = gtin || code;
    box.innerHTML = '<span class="muted">Online dhoondh rahe hain...</span>';
    fetch('/api/product/openfoodfacts?code=' + encodeURIComponent(offCode))
      .then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (!(res.status === 200 && res.body.found)) {
          box.innerHTML = '<span class="scan-error">Online bhi nahi mila — naam manually type karke Add Product se jodein.</span>';
          return;
        }
        var p = res.body;
        // Fill everything OFF knows: name + category guess + unit
        // from the pack size + brand/quantity description. Price is
        // never filled (OFF has none) -- the user types it once.
        function fillFromOff() {
          var catId = matchShopCategory((p.category || '') + ' ' + p.name,
            window.__scanCategories || []);
          var q = parseQtyUnit(p.quantity || '');
          var desc = [p.brand, p.quantity].filter(function (s) { return !!s; }).join(' \u2022 ');
          fillAddForm({ name: p.name, categoryId: catId,
            unit: q ? q.unit : '', desc: desc });
          var filled = ['Naam'];
          if (catId) filled.push('Category');
          if (q) filled.push('Unit');
          if (desc) filled.push('Description');
          return filled;
        }
        // The OFF name may already exist in the shop (added earlier
        // without a barcode) -- offer Edit instead of a duplicate.
        fetch('/api/product/by-code?code=' + encodeURIComponent(p.name))
          .then(function (r) { return r.json(); })
          .then(function (bj) {
            if (bj && bj.found) {
              box.innerHTML = '<div class="scan-found"><b>' + esc(bj.name) + '</b> <span class="muted">(' + esc(bj.code) + ')</span><br>' +
                '<span>Is naam ka product pehle se hai — barcode usi se jodne ke liye Edit karein.</span><br>' +
                '<span>Price: ' + esc(bj.price_display || '') + '</span>' +
                '<p style="margin:10px 0 0"><a class="btn btn-small" href="/products/edit/' + esc(bj.code) + '">Edit Product</a></p></div>';
              return;
            }
            var filled = fillFromOff();
            var img = p.image ? '<img src="' + esc(p.image) + '" alt="" style="max-width:120px;max-height:120px;border-radius:8px;display:block;margin-bottom:6px">' : '';
            box.innerHTML = '<div class="scan-found">' + img + '<b>' + esc(p.name) + '</b>' +
              (p.brand ? '<br><span class="muted">' + esc(p.brand) + '</span>' : '') +
              '<br><span class="muted">' + filled.join(', ') + ' form mein bhar diye — price pehli baar khud bharein, phir save ho jayega.</span></div>';
          })
          .catch(function () {
            fillFromOff();
            box.innerHTML = '<div class="scan-found"><b>' + esc(p.name) + '</b><br><span class="muted">Naam form mein bhar diya.</span></div>';
          });
      })
      .catch(function () { box.innerHTML = '<span class="scan-error">Online lookup nahi ho paya (internet check karein) — naam manually type karke Add Product se jodein.</span>'; });
  }
  function lookupOnlineQuick(code, gtin, gs1Expiry) {
    // OFF lookup for the inline quick-add form: a found name goes
    // straight into the form's Name field (no navigation). If that
    // name already exists in the shop, offer Edit instead of a
    // duplicate -- same guard as the Add Product flow.
    var box = document.getElementById('scanOffResult');
    if (!box) return;
    // OFF needs a plain GTIN/EAN, not the whole GS1 element string.
    var offCode = gtin || code;
    box.innerHTML = '<span class="muted">Online dhoondh rahe hain...</span>';
    fetch('/api/product/openfoodfacts?code=' + encodeURIComponent(offCode))
      .then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (!(res.status === 200 && res.body.found)) {
          box.innerHTML = '<span class="scan-error">Online bhi nahi mila — naam manually type karein.</span>';
          return;
        }
        var p = res.body;
        fetch('/api/product/by-code?code=' + encodeURIComponent(p.name))
          .then(function (r) { return r.json(); })
          .then(function (bj) {
            if (bj && bj.found) {
              box.innerHTML = '<div class="scan-found"><b>' + esc(bj.name) + '</b> <span class="muted">(' + esc(bj.code) + ')</span><br>' +
                '<span>Is naam ka product pehle se hai — barcode usi se jodne ke liye Edit karein.</span><br>' +
                '<p style="margin:10px 0 0"><a class="btn btn-small" href="/products/edit/' + esc(bj.code) + '">Edit Product</a></p></div>';
              return;
            }
            var nameEl = document.getElementById('qaName');
            if (nameEl) { nameEl.value = p.name; }
            var img = p.image ? '<img src="' + esc(p.image) + '" alt="" style="max-width:120px;max-height:120px;border-radius:8px;display:block;margin-bottom:6px">' : '';
            box.innerHTML = '<div class="scan-found">' + img + '<b>' + esc(p.name) + '</b>' +
              (p.brand ? '<br><span class="muted">' + esc(p.brand) + '</span>' : '') +
              '<br><span class="muted">Naam upar form mein bhar diya — price bharein aur Add Product dabayein.</span></div>';
          })
          .catch(function () {
            var nameEl2 = document.getElementById('qaName');
            if (nameEl2) { nameEl2.value = p.name; }
            box.innerHTML = '<div class="scan-found"><b>' + esc(p.name) + '</b><br><span class="muted">Naam form mein bhar diya.</span></div>';
          });
      })
      .catch(function () { box.innerHTML = '<span class="scan-error">Online lookup nahi ho paya (internet check karein) — naam manually type karein.</span>'; });
  }
  function submitQuickAdd(barcode) {
    var errEl = document.getElementById('qaError');
    var nameEl = document.getElementById('qaName');
    var priceEl = document.getElementById('qaPrice');
    var qtyEl = document.getElementById('qaQty');
    var catEl = document.getElementById('qaCat');
    var expEl = document.getElementById('qaExpiry');
    if (!nameEl || !priceEl || !qtyEl || !catEl) return;
    var name = (nameEl.value || '').trim();
    var price = parseFloat(priceEl.value);
    var qty = parseInt(qtyEl.value, 10);
    if (!name) { if (errEl) errEl.textContent = 'Product ka naam bharna zaroori hai.'; nameEl.focus(); return; }
    if (isNaN(price) || price < 0) { if (errEl) errEl.textContent = 'Selling price 0 ya usse zyada hona chahiye.'; priceEl.focus(); return; }
    if (isNaN(qty) || qty < 0) { if (errEl) errEl.textContent = 'Stock 0 ya usse zyada hona chahiye.'; qtyEl.focus(); return; }
    var saveBtn = document.getElementById('qaSaveBtn');
    if (saveBtn) { saveBtn.disabled = true; saveBtn.textContent = 'Add ho raha hai...'; }
    if (errEl) errEl.textContent = '';
    fetch('/api/product/quick-add', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name, barcode: barcode, sprice: price, qty: qty, cat_id: catEl.value, expiry_date: (expEl && expEl.value) || '' })
    })
      .then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (res.status === 201 && res.body.created) { quickAddDone(res.body); return; }
        if (errEl) errEl.textContent = (res.body && res.body.error) || 'Add nahi ho paya — dobara try karein.';
        if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = 'Add Product'; }
      })
      .catch(function () {
        if (errEl) errEl.textContent = 'Server se jawab nahi mila — dobara try karein.';
        if (saveBtn) { saveBtn.disabled = false; saveBtn.textContent = 'Add Product'; }
      });
  }
  function quickAddDone(p) {
    // p is in by-code shape. Billing: straight into the cart and the
    // modal STAYS OPEN for the next scan. Other modes: re-run the
    // normal found path (orders fills the select + closes, products
    // shows the stock form).
    if (mode === 'billing') {
      if (typeof window.__billingAddProduct === 'function') { window.__billingAddProduct(p); }
      resultEl.innerHTML = '<div class="scan-found"><b>' + esc(p.name) + '</b> add ho gaya aur cart mein jud gaya.<br>' +
        '<span class="muted">Price: ' + esc(p.price_display || '') + ' &nbsp;·&nbsp; Stock: <b>' + esc(p.stock) + '</b></span><br>' +
        '<div style="display:flex;gap:8px;margin-top:10px"><button type="button" class="btn btn-small" id="qaNextBtn">Agla scan karein</button>' +
        '<button type="button" class="btn btn-small btn-ghost" id="qaCloseBtn">Close</button></div></div>';
      var nextBtn = document.getElementById('qaNextBtn');
      if (nextBtn) { nextBtn.addEventListener('click', function () { startScanner(); }); }
      var closeBtn = document.getElementById('qaCloseBtn');
      if (closeBtn) { closeBtn.addEventListener('click', function () { closeScanner(false); }); }
      return;
    }
    setStatus('Product add ho gaya: ' + p.name);
    lookup(p.barcode || p.code);
  }
  function stopScanner() {
    if (scanner && scanning) {
      scanning = false;
      try { var pr = scanner.stop(); if (pr && pr.catch) { pr.catch(function () {}); } } catch (e) {}
      try { scanner.clear(); } catch (e) {}
    }
  }
  function closeScanner(keepResult) {
    stopScanner();
    modal.classList.remove('open');
    if (!keepResult) { resultEl.innerHTML = ''; }
  }
  function startScanner() {
    handled = false;
    resultEl.innerHTML = '';
    if (typeof Html5Qrcode === 'undefined') {
      setStatus('Camera scanner load nahi hua (internet/CDN check karein) — neeche code manually type karke Lookup dabayein.', true);
      return;
    }
    setStatus('Camera khol rahe hain...');
    try { scanner = new Html5Qrcode('scan-reader'); }
    catch (e) { setStatus('Scanner start nahi hua — code manually type karein.', true); return; }
    var formats = [];
    try {
      var F = Html5QrcodeSupportedFormats;
      formats = [F.QR_CODE, F.EAN_13, F.EAN_8, F.UPC_A, F.UPC_E, F.CODE_128, F.CODE_39];
    } catch (e) { formats = []; }
    var config = { fps: 10, qrbox: { width: 250, height: 250 } };
    if (formats.length) { config.formatsToSupport = formats; }
    scanning = true;
    scanner.start({ facingMode: 'environment' }, config,
      function (decodedText) {
        if (handled) { return; }
        handled = true;
        stopScanner();
        lookup(decodedText);
      },
      function () {}
    ).catch(function (err) {
      scanning = false;
      var name = (err && err.name) || '';
      if (name === 'NotAllowedError') { setStatus('Camera permission nahi mili — browser settings me camera Allow karein, ya code manually type karein.', true); }
      else if (name === 'NotFoundError' || name === 'OverconstrainedError') { setStatus('Is device par camera nahi mila — code manually type karke Lookup dabayein.', true); }
      else { setStatus('Camera khol nahi paya — code manually type karein.', true); }
    });
  }
  document.querySelectorAll('[data-scan-open]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      // A button may ask for its own mode (the Add Product form's
      // Scan button uses 'addproduct'); otherwise the page default.
      mode = btn.getAttribute('data-scan-mode') || defaultMode;
      modal.classList.add('open');
      startScanner();
    });
  });
  document.querySelectorAll('[data-scan-close]').forEach(function (btn) {
    btn.addEventListener('click', function () { closeScanner(false); });
  });
  modal.addEventListener('click', function (e) { if (e.target === modal) { closeScanner(false); } });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modal.classList.contains('open')) { closeScanner(false); }
  });
  var lookupBtn = document.getElementById('scanLookupBtn');
  if (lookupBtn) { lookupBtn.addEventListener('click', function () { lookup(manualInput.value); }); }
  if (manualInput) {
    manualInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); lookup(manualInput.value); }
    });
  }
})();
</script>
"""


# ---------------------------------------------------------------------------
# Label OCR (Tesseract.js, client-side only) -- a photo of a product label
# fills the Add Product form: name, selling price (printed MRP), expiry,
# unit and a category guess. No API key, no new Python dependency, no new
# routes: the OCR runs entirely in the browser (tesseract.js v5 via
# jsDelivr CDN). Honest limits: OCR reads PRINTED text only -- it cannot
# read the barcode number (use the Scan button for that), the printed MRP
# is only a starting selling price (edit it), and the category is a
# keyword guess -- check it before saving. Cost price, supplier and
# opening stock always stay manual. parseLabelText is PURE (no DOM) so
# tests/test_ocr_parse.js can extract and test it on its own.
# Auto-add: after the OCR handler fills the form (and after a scan fills
# it via fillAddForm in SCAN_SCRIPT), window.__maybeAutoAdd() checks
# the form with the PURE autoAddReady() (missing-field list; see its
# markers -- tests/test_auto_add.js extracts it the same way). When
# the "Auto-add" checkbox (id autoAddChk, checked by default) is ticked
# and name + MRP (selling price) + category are all present, a
# 3-second countdown with a Roko (cancel) button shows in the OCR
# status line and next to the Add Product button, then the form submits
# itself. Cancelling stops the timer and leaves the filled form for a
# manual save; the guard flag stops any second submit. Honest limit:
# auto-add runs ONLY when name and MRP are both present -- the selling
# price comes ONLY from the printed MRP on the label (or a price the
# user typed); if no MRP was read, nothing auto-adds, and the status
# line names the missing field in Hinglish. The MRP price is only a
# starting selling price -- Edit Product se badal sakte hain.
# ---------------------------------------------------------------------------
OCR_SCRIPT = """
<script>
(function () {
// BEGIN parseLabelText
function parseLabelText(text, categories) {
  var out = {name: '', brand: '', mrp: '', expiry: '', netQty: '', unit: '', categoryName: '', desc: ''};
  if (!text) return out;
  var lines = String(text).split(/\\r?\\n/).map(function (l) { return l.trim(); }).filter(function (l) { return l; });
  if (!lines.length) return out;
  var full = lines.join('\\n');
  var low = full.toLowerCase();

  // MRP: first "MRP / M.R.P. / Maximum Retail Price" + a number.
  var m = full.match(/(?:M\\.?\\s*R\\.?\\s*P\\.?|Maximum\\s+Retail\\s+Price)\\s*[:\\-]?\\s*(?:Rs\\.?|₹)?\\s*([\\d,]+(?:\\.\\d{1,2})?)/i);
  if (m) {
    var v = parseFloat(m[1].replace(/,/g, ''));
    if (!isNaN(v)) out.mrp = v;
  }

  // Expiry: EXP / EXPIRY / Best Before / Use Before / BBE + a date.
  // DD/MM/YYYY -> that day; MM/YYYY or Month-name YYYY -> last day of month.
  var MONTHS = {jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12};
  function lastDay(y, mo) { return new Date(y, mo, 0).getDate(); }
  function iso(y, mo, d) {
    return y + '-' + (mo < 10 ? '0' + mo : '' + mo) + '-' + (d < 10 ? '0' + d : '' + d);
  }
  var em = full.match(/(?:EXP(?:IRY)?|Best\\s+Before|Use\\s+Before|BBE)\\b[^0-9A-Za-z]{0,3}\\s*(\\d{1,2})\\/(\\d{1,2})\\/(\\d{4})/i);
  if (em) {
    out.expiry = iso(+em[3], +em[2], +em[1]);
  } else {
    em = full.match(/(?:EXP(?:IRY)?|Best\\s+Before|Use\\s+Before|BBE)\\b[^0-9A-Za-z]{0,3}\\s*(\\d{1,2})\\/(\\d{4})/i);
    if (em && +em[1] >= 1 && +em[1] <= 12) {
      out.expiry = iso(+em[2], +em[1], lastDay(+em[2], +em[1]));
    } else {
      em = full.match(/(?:EXP(?:IRY)?|Best\\s+Before|Use\\s+Before|BBE)\\b[^0-9A-Za-z]{0,3}\\s*(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\\s+(\\d{4})/i);
      if (em) {
        var mo2 = MONTHS[em[1].toLowerCase().slice(0, 3)];
        out.expiry = iso(+em[2], mo2, lastDay(+em[2], mo2));
      }
    }
  }

  // Net qty: "Net Wt 70g" first, else any standalone "500g" / "1L" / "45ml".
  var q = full.match(/Net\\s*(?:Wt\\.?|Weight|Qty\\.?|Quantity|Content)?\\s*:?\\s*([\\d]+(?:\\.\\d+)?)\\s*(kg|g|ml|l|litres?|liters?|pcs|packs?|pieces?)\\b/i);
  if (!q) q = full.match(/\\b([\\d]+(?:\\.\\d+)?)\\s*(kg|g|ml|l|pcs)\\b/i);
  if (q) {
    out.netQty = parseFloat(q[1]);
    var u = q[2].toLowerCase();
    if (u === 'g' || u === 'kg' || u === 'ml') out.unit = u;
    else if (u === 'l' || u.indexOf('lit') === 0) out.unit = 'l';
    else out.unit = 'pcs';
  }

  // Name: best non-boilerplate lines from the top of the label.
  var BOILER = /\\bMRP\\b|M\\.?\\s*R\\.?\\s*P|\\bEXP(?:IRY)?\\b|\\bMFG\\b|\\bBatch\\b|Net\\s*(Wt|Weight|Qty|Quantity|Content)|Best\\s+Before|Use\\s+Before|Manufactured|Marketed|Customer\\s+Care|FSSAI|Regd|Incl\\.?\\s+of\\s+all\\s+taxes|Country\\s+of\\s+Origin|\\bLic\\.?\\b/i;
  function isQtyOnly(l) { return /^\\d+(?:\\.\\d+)?\\s*(kg|g|ml|l|litres?|liters?|pcs|packs?|pieces?)$/i.test(l); }
  var cand = lines.filter(function (l) {
    return !BOILER.test(l) && !isQtyOnly(l) && !/^\\d+$/.test(l) && l.length > 1;
  });
  var brand = '';
  if (cand.length) {
    var first = cand[0];
    var words = first.split(/\\s+/);
    if (words.length === 1 || (words.length === 2 && first === first.toUpperCase() && /[A-Z]/.test(first))) {
      brand = first;
      cand = cand.slice(1);
    }
  }
  var parts = [];
  if (brand) parts.push(brand);
  for (var i = 0; i < cand.length && parts.length < 3; i++) {
    if (cand[i].split(/\\s+/).length <= 6) parts.push(cand[i]);
  }
  out.brand = brand;
  out.name = parts.join(' ').slice(0, 80).trim();

  // Category guess: keywords -> a fragment of the real category name.
  // Matched case-insensitively (substring); '' when nothing is confident.
  var CATGROUPS = [
    {kw: ['soap', 'shampoo', 'toothpaste', 'detergent', 'cream', 'lotion', 'hair', 'face wash', 'body wash'], parts: ['personal', 'care']},
    {kw: ['rice', 'dal', 'atta', 'sugar', 'tea', 'coffee', 'biscuit', 'noodles', 'sauce', 'ghee', 'oil', 'salt', 'flour', 'masala', 'spice'], parts: ['grocer', 'food']},
    {kw: ['mosquito', 'repellent', 'coil', 'phenyl', 'cleaner', 'dish wash', 'floor cleaner'], parts: ['home', 'household']},
    {kw: ['bulb', 'wire', 'switch', 'fan', 'charger', 'kettle', 'tube light'], parts: ['electric']}
  ];
  var cats = (categories || []).map(function (c) {
    return typeof c === 'string' ? c : (c && c.name) || '';
  }).filter(function (c) { return c; });
  for (var gi = 0; gi < CATGROUPS.length; gi++) {
    var g = CATGROUPS[gi];
    var hit = false;
    for (var ki = 0; ki < g.kw.length; ki++) { if (low.indexOf(g.kw[ki]) !== -1) { hit = true; break; } }
    if (!hit) continue;
    var found = '';
    for (var ci = 0; ci < cats.length; ci++) {
      var cn = cats[ci].toLowerCase();
      for (var pi = 0; pi < g.parts.length; pi++) {
        if (cn.indexOf(g.parts[pi]) !== -1) { found = cats[ci]; break; }
      }
      if (found) break;
    }
    if (found) { out.categoryName = found; break; }
  }

  // Description: "Brand • 45ml • MRP ₹80" style, skipping missing parts.
  var dparts = [];
  if (out.brand) dparts.push(out.brand);
  if (out.netQty !== '' && out.unit) dparts.push(out.netQty + out.unit);
  if (out.mrp !== '') dparts.push('MRP ₹' + out.mrp);
  out.desc = dparts.join(' • ');
  return out;
}
// END parseLabelText

// BEGIN autoAddReady
function autoAddReady(vals) {
  var missing = [];
  vals = vals || {};
  var name = vals.name == null ? '' : String(vals.name).trim();
  if (!name) missing.push('name');
  var price = Number(vals.sprice);
  if (vals.sprice == null || vals.sprice === '' || isNaN(price) || price <= 0) missing.push('sprice');
  var catId = vals.catId == null ? '' : String(vals.catId).trim();
  if (!catId) missing.push('catId');
  return missing;
}
// END autoAddReady
// Exposed for SCAN_SCRIPT: fillAddForm() calls window.__maybeAutoAdd()
// after a scan fills the Add Product form (OCR_SCRIPT loads after
// SCAN_SCRIPT on the Products page, so the call is guarded there).
window.autoAddReady = autoAddReady;

(function () {
  // Shared auto-add countdown for the Add Product form. Reads the live
  // form (never invents a price), starts a cancellable 3-second
  // countdown only when autoAddReady() finds nothing missing, and
  // submits the form exactly once. Any earlier timer is cleared first.
  var autoAddTimer = null;
  var autoAddSubmitted = false;
  function autoAddField(name) {
    var form = document.querySelector('form[method="post"][action="/products"]');
    if (!form) return null;
    return form.querySelector('[name="' + name + '"]');
  }
  function autoAddSetStatus(html) {
    var statusEl = document.getElementById('ocrStatus');
    if (statusEl) statusEl.innerHTML = html;
    var noteEl = document.getElementById('autoAddNote');
    if (noteEl) noteEl.innerHTML = html;
  }
  function autoAddBindCancel() {
    var btns = document.querySelectorAll('[data-auto-add-cancel]');
    for (var i = 0; i < btns.length; i++) {
      btns[i].addEventListener('click', cancelAutoAdd);
    }
  }
  function cancelAutoAdd() {
    if (autoAddTimer) { clearInterval(autoAddTimer); autoAddTimer = null; }
    autoAddSetStatus('Auto-add roka — form bhara hua hai, Add Product dabakar manually save karein.');
    autoAddBindCancel();
  }
  function maybeAutoAdd() {
    if (autoAddSubmitted) return;
    var chk = document.getElementById('autoAddChk');
    if (!chk || !chk.checked) return;
    var form = document.querySelector('form[method="post"][action="/products"]');
    if (!form) return;
    var nameEl = autoAddField('p_name');
    var priceEl = autoAddField('sprice');
    var catEl = autoAddField('cat_id');
    var missing = autoAddReady({
      name: nameEl ? nameEl.value : '',
      sprice: priceEl ? priceEl.value : '',
      catId: catEl ? catEl.value : ''
    });
    if (missing.length) {
      var msgs = [];
      if (missing.indexOf('name') !== -1) msgs.push('Naam nahi mila — naam type karein.');
      if (missing.indexOf('sprice') !== -1) msgs.push('MRP nahi mila — price manually bharein, phir Add Product dabayein.');
      if (missing.indexOf('catId') !== -1) msgs.push('Category nahi mili — category chunein.');
      autoAddSetStatus(msgs.join(' '));
      autoAddBindCancel();
      return;
    }
    if (autoAddTimer) { clearInterval(autoAddTimer); autoAddTimer = null; }
    var secs = 3;
    var roko = ' <button type="button" class="btn btn-small" data-auto-add-cancel>Roko</button>';
    function render() {
      autoAddSetStatus('Sab bhar gaya — ' + secs + ' second me product khud add ho raha hai.' + roko);
      autoAddBindCancel();
    }
    render();
    autoAddTimer = setInterval(function () {
      secs -= 1;
      if (secs <= 0) {
        clearInterval(autoAddTimer);
        autoAddTimer = null;
        if (autoAddSubmitted) return;
        autoAddSubmitted = true;
        form.submit();
        return;
      }
      render();
    }, 1000);
  }
  window.__maybeAutoAdd = maybeAutoAdd;
  window.__cancelAutoAdd = cancelAutoAdd;
})();

  function setMesure(sel, unit) {
    if (!sel || !unit) return false;
    var opts = [];
    for (var i = 0; i < sel.options.length; i++) opts.push(sel.options[i].value || sel.options[i].text);
    var lowOpts = opts.map(function (o) { return String(o).toLowerCase(); });
    var MAP = {g: ['gram', 'grams'], kg: ['kg', 'kilogram', 'kilograms'], ml: ['ml', 'millilitre', 'millilitres', 'milliliter', 'milliliters'], l: ['litre', 'litres', 'liter', 'liters'], pcs: ['pcs', 'piece', 'pieces']};
    var cands = [unit].concat(MAP[unit] || []);
    for (var j = 0; j < cands.length; j++) {
      var idx = lowOpts.indexOf(cands[j].toLowerCase());
      if (idx !== -1) { sel.value = opts[idx]; return true; }
    }
    return false;
  }

  function setCategory(sel, catName) {
    if (!sel || !catName) return false;
    var cats = window.__scanCategories || [];
    for (var i = 0; i < cats.length; i++) {
      if (cats[i] && cats[i].name === catName) { sel.value = String(cats[i].id); return true; }
    }
    for (var j = 0; j < sel.options.length; j++) {
      if ((sel.options[j].text || '').trim() === catName) { sel.value = sel.options[j].value; return true; }
    }
    return false;
  }

  function initLabelOcr() {
    var btn = document.getElementById('ocrBtn');
    var fileInput = document.getElementById('ocrFile');
    var statusEl = document.getElementById('ocrStatus');
    var rawWrap = document.getElementById('ocrRawWrap');
    var rawEl = document.getElementById('ocrRaw');
    if (!btn || !fileInput) return;
    btn.addEventListener('click', function () { fileInput.click(); });
    fileInput.addEventListener('change', function () {
      var file = fileInput.files && fileInput.files[0];
      fileInput.value = '';
      if (!file) return;
      if (typeof Tesseract === 'undefined') {
        if (statusEl) statusEl.textContent = 'OCR load nahi hua — internet check karein aur page dobara kholein.';
        return;
      }
      var form = document.querySelector('form[method="post"][action="/products"]');
      if (!form) return;
      btn.disabled = true;
      if (statusEl) statusEl.textContent = 'Label padh raha hoon...';
      Tesseract.recognize(file, 'eng', {
        logger: function (m) {
          if (statusEl && m.status === 'recognizing text' && typeof m.progress === 'number') {
            statusEl.textContent = 'Label padh raha hoon... ' + Math.round(m.progress * 100) + '%';
          }
        }
      }).then(function (result) {
        btn.disabled = false;
        var text = (result && result.data && result.data.text) || '';
        if (rawEl) rawEl.textContent = text;
        if (rawWrap) rawWrap.open = !!text.trim();
        if (!text.trim()) {
          if (statusEl) statusEl.textContent = 'Label padh nahi paya — saaf, seedhi, roshni wali photo lein.';
          return;
        }
        var parsed = parseLabelText(text, window.__scanCategories || []);
        function field(name) { return form.querySelector('[name="' + name + '"]'); }
        var done = [];
        var nameEl = field('p_name');
        if (parsed.name && nameEl) { nameEl.value = parsed.name; done.push('Naam'); }
        var spriceEl = field('sprice');
        if (parsed.mrp !== '' && spriceEl) { spriceEl.value = parsed.mrp; done.push('MRP ₹' + parsed.mrp + ' → Selling Price'); }
        var expiryEl = field('expiry_date');
        if (parsed.expiry && expiryEl) {
          expiryEl.value = parsed.expiry;
          done.push('Expiry ' + parsed.expiry.split('-').reverse().join('/'));
        }
        if (parsed.netQty !== '' && parsed.unit) {
          setMesure(field('mesure'), parsed.unit);
          done.push(parsed.netQty + parsed.unit);
        }
        var catEl = field('cat_id');
        if (parsed.categoryName && catEl && setCategory(catEl, parsed.categoryName)) {
          done.push('Category: ' + parsed.categoryName);
        }
        var descEl = field('p_desc');
        if (parsed.desc && descEl && !descEl.value.trim()) { descEl.value = parsed.desc; done.push('Description'); }
        if (statusEl) {
          if (done.length) {
            statusEl.textContent = 'Bhar diya: ' + done.join(', ') + '. Check karke Add Product dabayein.';
            // Auto-add: checkbox ticked + naam/MRP/category poore hon to
            // 3-second countdown ke baad form khud submit hoga; kuch
            // missing ho to maybeAutoAdd status me missing field batata
            // hai aur kuch submit nahi hota. Checkbox unticked ho to
            // ye kuch nahi karta -- upar wali "Check karke" line rehti hai.
            if (typeof window.__maybeAutoAdd === 'function') window.__maybeAutoAdd();
          }
          else statusEl.textContent = 'Label padh liya, par naam/MRP/expiry kuch bhar nahi paya — fields manually bharein.';
        }
      }).catch(function () {
        btn.disabled = false;
        if (statusEl) statusEl.textContent = 'OCR me dikkat aayi — dobara try karein ya manually bharein.';
      });
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLabelOcr);
  } else {
    initLabelOcr();
  }
})();
</script>
"""


# ---------------------------------------------------------------------------
# AI features (all free) -- description writer + product photos (Pollinations,
# no key) + voice (Web Speech API, no key) + assistant chat wiring.
# pollinationsImageUrl is PURE (no DOM) so tests/test_ai_image_url.js can
# extract and test it on its own. Voice feature-detects: unsupported
# browsers get the mic buttons hidden + a one-line note, never an error.
# Honest limits: Pollinations allows 1 new image per 45 seconds per IP and
# stamps a small logo in the corner; the LLM free tiers are rate-limited
# (Gemini Flash ~a few requests a minute, Groq 30/min); voice recognition
# quality varies and Chrome sends audio to Google's servers.
# ---------------------------------------------------------------------------
AI_SCRIPT = """
<script>
(function () {
function escHtml(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function aiNote(msg) {
  var el = document.getElementById('aiStatus');
  if (el) { el.textContent = msg; return; }
  var log = document.getElementById('aiChatLog');
  if (log) addChatLine('sys', msg);
}
// BEGIN pollinationsImageUrl
function pollinationsImageUrl(name, category, seed) {
  var prompt = 'clean product photo of ' + name + (category ? ', ' + category : '') + ', on plain white background, studio lighting, centered, no text, no watermark';
  return 'https://image.pollinations.ai/prompt/' + encodeURIComponent(prompt) + '?width=512&height=512&seed=' + (seed || 1);
}
// END pollinationsImageUrl

// --- Description writer: "AI se likho" fills the form's Description. ---
document.querySelectorAll('.ai-describe-btn').forEach(function (btn) {
  btn.addEventListener('click', function () {
    var form = btn.closest('form') || document;
    var nameInput = form.querySelector('input[name="p_name"]');
    var descInput = form.querySelector('input[name="p_desc"]');
    var catSel = form.querySelector('select[name="cat_id"]');
    var name = nameInput ? nameInput.value.trim() : '';
    if (!name) { aiNote('Pehle Product Name bharein, phir AI se description likhwayein.'); return; }
    var category = '';
    if (catSel && catSel.selectedIndex >= 0) category = catSel.options[catSel.selectedIndex].text;
    btn.disabled = true;
    aiNote('AI description likh raha hai...');
    fetch('/api/ai/describe', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: name, category: category})})
      .then(function (r) { return r.json(); })
      .then(function (j) {
        btn.disabled = false;
        if (j.description) {
          if (descInput) descInput.value = j.description;
          aiNote('Description bhar di — check karke Save karein.');
        } else {
          aiNote(j.message || 'AI se description nahi bani — dobara koshish karein.');
        }
      })
      .catch(function () { btn.disabled = false; aiNote('AI se jud nahi paya — internet check karein.'); });
  });
});

// --- Product photo: "AI se photo banao" (Pollinations, no key). Preview
// first; the URL lands in the form's Photo field and is saved only when
// the user saves the product.
document.querySelectorAll('.ai-image-btn').forEach(function (btn) {
  btn.addEventListener('click', function () {
    var form = btn.closest('form') || document;
    var field = btn.closest('.field');
    var nameInput = form.querySelector('input[name="p_name"]');
    var urlInput = form.querySelector('input[name="image_url"]');
    var preview = field ? field.querySelector('.ai-img-preview') : null;
    var note = field ? field.querySelector('.ai-img-note') : null;
    var name = nameInput ? nameInput.value.trim() : '';
    if (!name) { aiNote('Pehle Product Name bharein, phir AI se photo banwayein.'); return; }
    var catSel = form.querySelector('select[name="cat_id"]');
    var category = '';
    if (catSel && catSel.selectedIndex >= 0) category = catSel.options[catSel.selectedIndex].text;
    var url = pollinationsImageUrl(name, category, Math.floor(Math.random() * 100000));
    if (urlInput) urlInput.value = url;
    if (preview) { preview.src = url; preview.style.display = 'block'; }
    if (note) note.style.display = 'block';
    aiNote('Photo ban rahi hai — 45 second tak lag sakte hain (free limit: ek photo per 45 second). Preview dekh kar Save karein.');
  });
});

// --- Voice: mic buttons (SpeechRecognition) + speaker for replies. ---
var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
if (!SR) {
  document.querySelectorAll('.ai-mic').forEach(function (b) { b.style.display = 'none'; });
  document.querySelectorAll('.voice-note').forEach(function (n) { n.textContent = 'Is browser me bol kar likhna nahi chalta — Chrome ya Edge use karein.'; });
} else {
  document.querySelectorAll('.ai-mic').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var target = document.getElementById(btn.getAttribute('data-voice-target'));
      if (!target) return;
      var rec = new SR();
      rec.lang = btn.getAttribute('data-voice-lang') || 'en-IN';
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      btn.style.opacity = '0.5';
      rec.onresult = function (e) {
        target.value = e.results[0][0].transcript;
        target.dispatchEvent(new Event('input', {bubbles: true}));
        target.focus();
      };
      rec.onerror = function () { aiNote('Awaaz samajh nahi aayi — dobara bolein ya type karein.'); };
      rec.onend = function () { btn.style.opacity = ''; };
      try { rec.start(); } catch (e) { btn.style.opacity = ''; }
    });
  });
}
function speakText(text) {
  if (!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel();
  var chunks = String(text).match(/[^.!?]+[.!?]+["']?|[^.!?]+$/g) || [text];
  var buf = '';
  var queue = [];
  chunks.forEach(function (c) {
    if ((buf + c).length > 180) { queue.push(buf); buf = c; } else { buf += c; }
  });
  if (buf) queue.push(buf);
  queue.forEach(function (part) {
    var u = new SpeechSynthesisUtterance(part);
    var voices = window.speechSynthesis.getVoices();
    var hindi = voices.filter(function (v) { return v.lang && v.lang.toLowerCase().indexOf('hi') === 0; })[0];
    if (hindi) { u.voice = hindi; u.lang = hindi.lang; }
    window.speechSynthesis.speak(u);
  });
}

// --- Assistant chat (only on the /assistant page). ---
var chatLog = document.getElementById('aiChatLog');
var chatInput = document.getElementById('aiChatInput');
var chatSend = document.getElementById('aiChatSend');
function addChatLine(who, text, provider) {
  if (!chatLog) return null;
  var div = document.createElement('div');
  if (who === 'you') {
    div.style.cssText = 'align-self:flex-end;background:var(--brand-grad);color:#fff;padding:8px 12px;border-radius:12px;max-width:85%;white-space:pre-wrap';
    div.textContent = text;
  } else if (who === 'sys') {
    div.style.cssText = 'align-self:center;color:var(--muted);font-size:13px;max-width:95%;white-space:pre-wrap';
    div.textContent = text;
  } else {
    div.style.cssText = 'align-self:flex-start;background:var(--line);padding:8px 12px;border-radius:12px;max-width:85%;white-space:pre-wrap';
    var span = document.createElement('span');
    span.textContent = text;
    div.appendChild(span);
    var foot = document.createElement('div');
    foot.style.cssText = 'margin-top:6px;display:flex;gap:8px;align-items:center';
    var spk = document.createElement('button');
    spk.type = 'button';
    spk.className = 'btn btn-small btn-ghost';
    spk.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg> Sunayein';
    spk.addEventListener('click', function () {
      if ('speechSynthesis' in window && window.speechSynthesis.speaking) { window.speechSynthesis.cancel(); return; }
      speakText(text);
    });
    foot.appendChild(spk);
    if (provider) {
      var tag = document.createElement('span');
      tag.className = 'muted';
      tag.style.fontSize = '11px';
      tag.textContent = 'via ' + (provider === 'gemini' ? 'Gemini' : 'Groq') + ' · free tier';
      foot.appendChild(tag);
    }
    div.appendChild(foot);
  }
  chatLog.appendChild(div);
  chatLog.scrollTop = chatLog.scrollHeight;
  return div;
}
function sendChat() {
  if (!chatInput || !chatLog) return;
  var q = chatInput.value.trim();
  if (!q) return;
  addChatLine('you', q);
  chatInput.value = '';
  var thinking = addChatLine('ai', 'Soch raha hoon...');
  fetch('/api/ai/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({message: q})})
    .then(function (r) { return r.json(); })
    .then(function (j) {
      if (thinking) thinking.remove();
      if (j.reply) {
        addChatLine('ai', j.reply, j.provider);
        var toggle = document.getElementById('aiSpeakToggle');
        if (toggle && toggle.checked) speakText(j.reply);
      } else {
        addChatLine('sys', j.message || 'AI se jawab nahi mila — dobara koshish karein.');
      }
    })
    .catch(function () {
      if (thinking) thinking.remove();
      addChatLine('sys', 'AI se jud nahi paya — internet check karein.');
    });
}
if (chatSend && chatInput) {
  chatSend.addEventListener('click', sendChat);
  chatInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') sendChat(); });
  document.querySelectorAll('.ai-chip').forEach(function (chip) {
    chip.addEventListener('click', function () { chatInput.value = chip.textContent; sendChat(); });
  });
}
})();
</script>
"""


# ---------------------------------------------------------------------------
# PIN-code lookup (India Post, free, no key) -- auto-fill city/state from a
# 6-digit PIN. One small script, included on the Orders, Customers and
# Suppliers pages; bind() no-ops on a page that lacks a given field triple.
# The PIN input has no `name`, so nothing extra is submitted; manual
# typing of the address keeps working exactly as before.
# ---------------------------------------------------------------------------
PIN_SCRIPT = """
<script>
(function () {
  function bind(pinId, addrId, msgId) {
    var pin = document.getElementById(pinId);
    var addr = document.getElementById(addrId);
    var msg = document.getElementById(msgId);
    if (!pin || !addr) return;
    pin.addEventListener('input', function () {
      var v = pin.value.replace(/\\D/g, '').slice(0, 6);
      if (pin.value !== v) pin.value = v;
      if (v.length !== 6) { if (msg) msg.textContent = ''; return; }
      if (msg) msg.textContent = 'PIN dhoondh rahe hain…';
      fetch('/api/pincode/' + v)
        .then(function (r) { return r.json(); })
        .then(function (j) {
          if (j && j.found) {
            var place = j.city + ', ' + j.state;
            var cur = addr.value.trim();
            if (!cur) { addr.value = place; }
            else if (cur.indexOf(place) === -1) { addr.value = cur + ', ' + place; }
            if (msg) msg.textContent = 'Mil gaya: ' + place;
          } else if (msg) {
            msg.textContent = 'Is PIN par koi jagah nahi mili — address khud type karein.';
          }
        })
        .catch(function () {
          if (msg) msg.textContent = 'PIN lookup nahi ho paya — address khud type karein.';
        });
    });
  }
  bind('pinCust', 'addrCust', 'pinCustMsg');
  bind('pinOrder', 'addrOrder', 'pinOrderMsg');
  bind('pinSupp', 'addrSupp', 'pinSuppMsg');
})();
</script>
"""


def scan_ui(mode, suppliers_json="[]", categories_json="[]"):
    """Scanner modal + scripts for one page (mode 'products', 'orders',
    'billing' or 'addproduct').

    Included ONLY in the Products, New Sale and Billing page bodies.
    categories_json is [{id, name}] for the inline quick-add form's
    category dropdown on a not-found scan.
    """
    return (
        '<div class="scan-modal" id="scanModal" data-scan-mode="' + mode + '">'
        '<div class="scan-card">'
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:10px">'
        '<h3>Scan Barcode</h3>'
        '<button type="button" class="btn-small btn-ghost" data-scan-close>Close</button>'
        '</div>'
        '<p class="hint">Camera ko barcode / QR par rakhein. Formats: EAN-13, EAN-8, UPC-A, UPC-E, Code 128, Code 39, QR.</p>'
        '<div id="scan-reader"></div>'
        '<p id="scanStatus" class="hint" role="status">Scan karne ke liye camera khul raha hai...</p>'
        '<div class="scan-manual"><label>Ya code manually type karein</label>'
        '<div style="display:flex;gap:8px"><input id="scanManualCode" placeholder="e.g. P001" autocomplete="off">'
        '<button type="button" class="btn-small" id="scanLookupBtn">Lookup</button></div></div>'
        '<div id="scanResult"></div>'
        '</div></div>'
        + SCAN_SCRIPT.replace("__SUPPLIERS_JSON__", suppliers_json).replace("__CATEGORIES_JSON__", categories_json)
    )


# ---------------------------------------------------------------------------
# Routes - Products (tbl_product)
# ---------------------------------------------------------------------------
@app.route("/products", methods=["GET", "POST"])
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
        # Product photo link -- AI-generated (Pollinations) or pasted.
        # Only http(s) URLs, max 500 chars; anything else is dropped
        # silently so a bad link never breaks adding the product.
        image_url = request.form.get("image_url", "").strip() or None
        if image_url and (len(image_url) > 500 or not image_url.startswith(("http://", "https://"))):
            image_url = None
        # Real-world barcode (EAN/GTIN) scanned off the product. Saved
        # with the product so the next scan of this barcode fills name +
        # price + expiry from the DB -- one barcode, one product.
        barcode = request.form.get("barcode", "").strip() or None
        custom_code = request.form.get("p_id", "").strip()
        if custom_code and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9\-]{0,31}", custom_code):
            flash("Product code may only use letters, digits and dashes (max 32).", "error")
            return redirect(url_for("products"))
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
        if custom_code:
            # Manual product code -- blank means an auto P-number. A
            # scanned real-world barcode goes in the Barcode field, not
            # here, so an existing product can keep its code and still
            # be found by its barcode.
            if db.execute("SELECT 1 FROM products WHERE p_id=?", (custom_code,)).fetchone():
                flash("Product code %s already exists." % custom_code, "error")
                return redirect(url_for("products"))
            p_id = custom_code
        else:
            p_id = _next_id(db, "products", "p_id", "P", 3)
        if barcode and db.execute(
            "SELECT 1 FROM products WHERE barcode=?", (barcode,)
        ).fetchone():
            flash("Barcode %s is already saved on another product." % barcode, "error")
            return redirect(url_for("products"))
        db.execute(
            "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, p_desc, supplier, expiry_date, barcode, image_url)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (p_id, name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier, expiry_date, barcode, image_url),
        )
        db.commit()
        log_activity(db, "product", "Added product %s (%s), stock %d" % (name, p_id, qty))
        log_stock(db, p_id, name, qty, "New product")
        db.commit()
        flash("Product %s added (%s)." % (name, p_id))
        return redirect(url_for("products"))
    q = request.args.get("q", "").strip()
    cat_filter = request.args.get("cat", "").strip()
    new_code = request.args.get("new_code", "").strip()
    new_name = request.args.get("new_name", "").strip()
    # Expiry prefilled from a GS1 scan (AI 17). Only a real YYYY-MM-DD
    # date is accepted; anything else is ignored (field stays blank).
    new_expiry = request.args.get("new_expiry", "").strip()
    try:
        date.fromisoformat(new_expiry)
    except ValueError:
        new_expiry = ""
    new_code_notice = (
        '<p class="hint">Barcode <b>%s</b> ka product nahi mila — neeche naya product jodein, barcode pehle se bhara hai%s.</p>'
        % (_esc(new_code), " aur expiry bhi scan se bhari hai" if new_expiry else "")
        if new_code else ""
    )
    where = "WHERE 1=1"
    params = []
    if q:
        where += " AND (p_name LIKE ? OR p_id LIKE ? OR barcode LIKE ?)"
        params += ["%" + q + "%", "%" + q + "%", "%" + q + "%"]
    if cat_filter:
        where += " AND cat_id=?"
        params.append(cat_filter)
    # Stock-level counts for the (search + category) selection -- computed in
    # SQL so the page can show one page of rows instead of all 1000+.
    cnt = db.execute(
        "SELECT COUNT(*) AS n,"
        " COALESCE(SUM(CASE WHEN qty >= 10 THEN 1 ELSE 0 END),0) AS n_in,"
        " COALESCE(SUM(CASE WHEN qty > 0 AND qty < 10 THEN 1 ELSE 0 END),0) AS n_low,"
        " COALESCE(SUM(CASE WHEN qty <= 0 THEN 1 ELSE 0 END),0) AS n_out"
        " FROM products " + where, params).fetchone()
    n_all, n_in, n_low, n_out = cnt["n"], cnt["n_in"], cnt["n_low"], cnt["n_out"]
    stock_f = request.args.get("stock", "").strip()
    row_where = where
    if stock_f == "in":
        row_where += " AND qty >= 10"
    elif stock_f == "low":
        row_where += " AND qty > 0 AND qty < 10"
    elif stock_f == "out":
        row_where += " AND qty <= 0"
    else:
        stock_f = ""
    sort_key = request.args.get("sort", "").strip()
    sort_sql = {
        "name": "p_name COLLATE NOCASE",
        "price_hi": "sprice DESC, p_id",
        "price_lo": "sprice, p_id",
        "stock_lo": "qty, p_id",
        "stock_hi": "qty DESC, p_id",
        "expiry": "(expiry_date IS NULL), expiry_date, p_id",
    }.get(sort_key)
    if sort_sql is None:
        sort_key = ""
        sort_sql = "LENGTH(p_id), p_id"
    PER_PAGE = 25
    n_rows = {"": n_all, "in": n_in, "low": n_low, "out": n_out}[stock_f]
    n_pages = max(1, (n_rows + PER_PAGE - 1) // PER_PAGE)
    try:
        page_no = int(request.args.get("page", "1"))
    except ValueError:
        page_no = 1
    page_no = min(max(page_no, 1), n_pages)
    rows = db.execute(
        "SELECT * FROM products " + row_where + " ORDER BY " + sort_sql + " LIMIT ? OFFSET ?",
        params + [PER_PAGE, (page_no - 1) * PER_PAGE],
    ).fetchall()
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    mesures = db.execute("SELECT mesure_name FROM mesures ORDER BY mesure_name").fetchall()
    suppliers = db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()
    admin = can_see_cost()
    can_del = can_delete()
    is_customer = current_role() == "customer"
    # Customers browse read-only: no import/scan/export/labels/audit
    # buttons, no add form, no edit links (the POST routes are blocked
    # by the login guard too — this only hides the affordances).
    toolbar_btns = "" if is_customer else (
        '<a class="btn btn-small btn-ghost" href="/products/import">CSV Import</a> '
        '<a class="btn btn-small" href="/products/scan-add">Scan &amp; Add</a> '
        '<a class="btn btn-small btn-ghost" href="/products/export.csv">Export CSV</a> '
        '<button type="button" class="btn btn-small" data-scan-open>Scan Barcode</button> '
        '<a class="btn btn-small btn-ghost" href="/products/labels?scope=all">Print Labels</a> '
        '<a class="btn btn-small btn-ghost" href="/products/labels?scope=low">Low-Stock Labels</a> '
        '<a class="btn btn-small btn-ghost" href="/audit">Stock Audit</a>'
    )
    n_tot = max(n_all, 1)

    def _qs(**over):
        args = {"q": q, "cat": cat_filter, "stock": stock_f, "sort": sort_key, "page": page_no}
        args.update(over)
        return "/products?" + urllib.parse.urlencode({k: v for k, v in args.items() if v not in ("", None)})

    bar = (
        '<div class="stock-bar"><span class="seg-in" style="width:%.1f%%"></span>'
        '<span class="seg-low" style="width:%.1f%%"></span>'
        '<span class="seg-out" style="width:%.1f%%"></span></div>'
        % (n_in * 100.0 / n_tot, n_low * 100.0 / n_tot, n_out * 100.0 / n_tot)
    )
    chips = '<div class="filter-chips">' + "".join(
        '<a class="chip%s" href="%s">%s <b>%d</b></a>' % (
            " active" if stock_f == key else "", _qs(stock=key, page=1), label, num)
        for key, label, num in (("", "All", n_all), ("in", "In stock", n_in), ("low", "Low stock", n_low), ("out", "Out of stock", n_out))
    ) + "</div>"
    if n_pages > 1:
        window = sorted({1, n_pages, page_no - 1, page_no, page_no + 1} & set(range(1, n_pages + 1)))
        links, prev_n = [], 0
        for n in window:
            if n - prev_n > 1:
                links.append("<span class='pg-gap'>&hellip;</span>")
            links.append("<a class='pg%s' href='%s'>%d</a>" % (" on" if n == page_no else "", _qs(page=n), n))
            prev_n = n
        pager_html = (
            "<div class='srv-pager'><span class='muted'>Showing %d&ndash;%d of %d</span><span class='pg-links'>%s%s%s</span></div>"
            % ((page_no - 1) * PER_PAGE + 1, min(page_no * PER_PAGE, n_rows), n_rows,
               ("<a class='pg' href='%s'>&lsaquo; Prev</a>" % _qs(page=page_no - 1)) if page_no > 1 else "",
               "".join(links),
               ("<a class='pg' href='%s'>Next &rsaquo;</a>" % _qs(page=page_no + 1)) if page_no < n_pages else "")
        )
    else:
        pager_html = "<div class='srv-pager'><span class='muted'>%d product%s</span></div>" % (n_rows, "" if n_rows == 1 else "s")
    body_rows = ""
    for r in rows:
        cost_cell = "<td class='num'>%s</td>" % _rs(r["price"]) if admin else ""
        thumb = (
            "<img src='%s' alt='' loading='lazy' style='width:40px;height:40px;object-fit:cover;border-radius:6px;vertical-align:middle;margin-right:8px'>"
            % _esc(r["image_url"])
        ) if r["image_url"] else ""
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
                ["Barcode", r["barcode"] or "-"],
            ],
            "links": [] if is_customer else [["/products/edit/%s" % r["p_id"], "Edit Product"]],
        }))
        body_rows += (
            "<tr data-detail='%s'><td>%s</td><td>%s</td><td>%s</td><td class='num'>%s</td>"
            "<td>%s <b>%d</b></td><td>%s</td>%s<td>%s</td><td>%s</td>"
            "<td class='code-cell'><svg class='jsbarcode' data-value='%s'></svg><div class='qr' data-value='%s'></div></td>"
            "<td>%s %s</td></tr>"
            % (
                detail,
                _esc(r["p_id"]),
                thumb + _esc(r["p_name"]),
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
                "" if is_customer else "<a class='btn btn-small btn-ghost' href='/products/edit/%s'>Edit</a>" % _esc(r["p_id"]),
                del_btn,
            )
        )
    cost_th = "<th class='num'>Cost Price</th>" if admin else ""
    cost_field = (
        '<div class="field"><label>Cost Price (&#8377;)</label><input name="price" type="number" step="0.01" min="0" placeholder="1199"></div>'
        if admin else ""
    )
    add_panel = "" if is_customer else """<div class="panel" id="addProduct"><h3>Add Product</h3>
  <div class="ocr-toolbar" style="margin-bottom:10px">
    <button type="button" class="btn btn-small" id="ocrBtn">Label Photo se Bharo (OCR)</button>
    <input type="file" id="ocrFile" accept="image/*" capture="environment" style="display:none">
    <span id="ocrStatus" class="hint" role="status" style="margin-left:8px"></span>
    <label style="display:block;margin-top:6px"><input type="checkbox" id="autoAddChk" checked> Auto-add: label photo ke baad product khud add ho jaye</label>
    <p class="hint" style="margin:2px 0 0">Sirf tab add hoga jab naam aur MRP (selling price) dono mil jayein. Galat lage to 3 second me Roko dabayein — price printed MRP hota hai, Edit se badal sakte hain.</p>
    <details id="ocrRawWrap" style="margin-top:6px"><summary>OCR ne kya padha</summary><pre id="ocrRaw" style="white-space:pre-wrap"></pre></details>
  </div>
  <form method="post" action="/products"><div class="form-grid">
    <div class="field"><label>Product Name</label><div style="display:flex;gap:8px"><input name="p_name" value="%s" id="addPName" placeholder="e.g. Ceiling Fan" required style="flex:1;min-width:0"><button type="button" class="btn btn-small btn-ghost ai-mic" data-voice-target="addPName" data-voice-lang="en-IN" title="Bol kar likhein"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button></div></div>
    <div class="field"><label>Product Code (optional)</label><input name="p_id" value="%s" placeholder="Blank = auto code"></div>
    <div class="field"><label>Barcode (EAN / GTIN, optional)</label><div style="display:flex;gap:8px"><input name="barcode" value="%s" placeholder="Scan kiya hua barcode" style="flex:1;min-width:0"><button type="button" class="btn btn-small" data-scan-open data-scan-mode="addproduct">Scan</button></div></div>
    <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
    %s
    <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" placeholder="1499" required></div>
    <div class="field"><label>Opening Stock</label><input name="qty" type="number" min="0" value="0"></div>
    <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
    <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
    <div class="field"><label>Expiry Date</label><input name="expiry_date" type="date" value="%s"></div>
    <div class="field"><label>Description</label><div style="display:flex;gap:8px"><input name="p_desc" placeholder="Optional" style="flex:1;min-width:0"><button type="button" class="btn btn-small ai-describe-btn">AI se likho</button></div></div>
    <div class="field"><label>Photo (AI / URL, optional)</label><div style="display:flex;gap:8px"><input name="image_url" placeholder="AI photo ka link" style="flex:1;min-width:0"><button type="button" class="btn btn-small ai-image-btn">AI se photo banao</button></div><img class="ai-img-preview" alt="" style="display:none;max-width:160px;max-height:160px;border-radius:8px;margin-top:6px"><div class="hint ai-img-note" style="display:none">Pollinations (free, no key) se bani photo — ek photo me 45 second tak lag sakte hain, aur corner me chhota logo hota hai. Pasand na aaye to dobara banayein ya link hata dein.</div></div>
  </div><p id="aiStatus" class="hint" role="status"></p><button type="submit">Add Product</button><span id="autoAddNote" class="hint" role="status" style="margin-left:8px"></span></form>
</div>""" % (
        _esc(new_name),
        "",
        _esc(new_code),
        _options(cats, "cat_id", "cat_name"),
        cost_field,
        _options(mesures, "mesure_name", "mesure_name"),
        _options(suppliers, "s_name", "s_name"),
        _esc(new_expiry),
    )
    body = """
<h2>Product Details</h2>
<p class="hint">Products, price and stock. Click a row for details. Add a product, or update stock from Purchase.</p>
<div class="panel">
  <form method="get" action="/products"><div class="toolbar">
    <div style="display:flex;gap:8px;flex:1;min-width:0"><input name="q" id="productsSearch" placeholder="Search products..." value="%s" style="flex:1;min-width:0"><button type="button" class="btn btn-small btn-ghost ai-mic" data-voice-target="productsSearch" data-voice-lang="en-IN" title="Bol kar likhein"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button></div>
    <select name="cat"><option value="">All categories</option>%s</select>
    <select name="sort" aria-label="Sort products">%s</select>
    <input type="hidden" name="stock" value="%s">
    <button type="submit" class="btn-small btn-ghost">Filter</button>
    %s
  </div></form>
  %s
  <table id="productsTable" data-no-enhance><tr><th>Code</th><th>Product</th><th>Category</th><th class='num'>Selling Price</th><th>Stock</th><th>Unit</th>%s<th>Supplier</th><th>Expiry</th><th>Barcode / QR</th><th></th></tr>%s</table>
  %s
</div>
%s%s
%s
""" % (
        _esc(q),
        _options(cats, "cat_id", "cat_name", cat_filter or None),
        "".join('<option value="%s"%s>%s</option>' % (k, " selected" if k == sort_key else "", lab) for k, lab in (
            ("", "Sort: Code"), ("name", "Name A-Z"), ("price_hi", "Price: high to low"), ("price_lo", "Price: low to high"),
            ("stock_lo", "Stock: low first"), ("stock_hi", "Stock: high first"), ("expiry", "Expiry: soonest"))),
        _esc(stock_f),
        toolbar_btns,
        chips + bar,
        cost_th,
        body_rows if body_rows else "<tr><td colspan='11' class='muted'>No products match.</td></tr>",
        pager_html,
        new_code_notice,
        add_panel,
        ("" if is_customer else scan_ui("products", json.dumps([s["s_name"] for s in suppliers]),
                json.dumps([{"id": c["cat_id"], "name": c["cat_name"]} for c in cats]))) + ("" if is_customer else OCR_SCRIPT) + AI_SCRIPT,
    )
    return page("Products", body, active="products")


def _csv_safe(v):
    """Neutralise spreadsheet formula injection (=, +, -, @ at cell start)."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


@app.route("/products/export.csv")
def products_csv():
    """Download the full product list (respects the cost-price permission)."""
    db = get_db()
    rows = db.execute("SELECT * FROM products ORDER BY LENGTH(p_id), p_id").fetchall()
    show_cost = can_see_cost()
    buf = io.StringIO()
    w = csv.writer(buf)
    head = ["Code", "Product", "Category", "Selling Price"] + (["Cost Price"] if show_cost else []) + [
        "Stock", "Unit", "Supplier", "Expiry", "Barcode", "Description"]
    w.writerow(head)
    for r in rows:
        w.writerow([_csv_safe(x) for x in (
            [r["p_id"], r["p_name"], r["cat_name"], r["sprice"]] + ([r["price"]] if show_cost else []) + [
                r["qty"], r["mesure"], r["supplier"], r["expiry_date"], r["barcode"], r["p_desc"]])])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="products.csv"'},
    )


SCAN_ADD_HTML = """
<h2>Scan &amp; Add</h2>
<p class="hint">Scan a product &mdash; name, pack size, expiry and category fill in by themselves, then it is saved. Re-scan something you already stock and it just adds stock. A USB / Bluetooth barcode scanner works too: just scan, the cursor is always ready.</p>
<div class="sa-grid">
  <div class="panel sa-cam">
    <h3>Scanner <span class="ai-badge" id="saCount">0 added</span></h3>
    <div id="saReader" class="sa-reader"></div>
    <p id="saStatus" class="hint" style="padding-left:0" role="status">Starting camera&hellip;</p>
    <div class="sa-manual"><input id="saCode" placeholder="Scan with a barcode gun or type a code, then press Enter" autocomplete="off" inputmode="numeric" aria-label="Barcode"><button type="button" class="btn btn-small" id="saGo">Look up</button></div>
    <div class="sa-opts">
      <label><input type="checkbox" id="saAuto" checked> Auto-save after 4 seconds</label>
      <label>Stock for new items <input type="number" id="saQty" min="1" value="1" style="width:84px;height:36px"></label>
    </div>
  </div>
  <div class="panel sa-card" id="saCard"><div class="sa-empty"><div class="sa-ico">&#128722;</div><b>Waiting for a scan</b><span class="muted">The product will appear here.</span></div></div>
</div>
<div class="panel"><h3>Added in this session</h3><div id="saLog" class="muted">Nothing yet.</div></div>
<script src="https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js" defer></script>
<script>
(function () {
  var CATS = __CATS__;
  var $ = function (id) { return document.getElementById(id); };
  var card = $('saCard'), status = $('saStatus'), codeIn = $('saCode'), qtyIn = $('saQty'), autoChk = $('saAuto');
  var added = 0, current = null, timer = null, scanner = null, busy = false, lastCode = '', lastAt = 0;
  try { autoChk.checked = localStorage.getItem('sa-auto') !== '0'; qtyIn.value = localStorage.getItem('sa-qty') || '1'; } catch (e) {}
  autoChk.addEventListener('change', function () { try { localStorage.setItem('sa-auto', autoChk.checked ? '1' : '0'); } catch (e) {} if (!autoChk.checked) cancelTimer(); });
  qtyIn.addEventListener('change', function () { try { localStorage.setItem('sa-qty', qtyIn.value); } catch (e) {} });
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function say(m, err) { status.textContent = m; status.classList.toggle('scan-error', !!err); }
  function beep() { try { var a = new (window.AudioContext || window.webkitAudioContext)(), o = a.createOscillator(), g = a.createGain(); o.connect(g); g.connect(a.destination); o.frequency.value = 880; g.gain.value = .06; o.start(); setTimeout(function () { o.stop(); a.close(); }, 110); if (navigator.vibrate) navigator.vibrate(40); } catch (e) {} }
  function cancelTimer() { if (timer) { clearInterval(timer); timer = null; } var c = $('saCountdown'); if (c) c.textContent = ''; }
  /* html5-qrcode states: 2 = SCANNING, 3 = PAUSED. pause() leaves the scanner at 3, so resume must be guarded by 3, not 2 (guarding by 2 never fires after a pause). */
  function resumeCam() { if (scanner && scanner.getState && scanner.getState() === 3) { try { scanner.resume(); } catch (e) {} } }
  function ready() { cancelTimer(); current = null; busy = false; codeIn.value = ''; codeIn.focus(); resumeCam(); say('Ready \\u2014 scan the next product.'); }
  function empty() { card.innerHTML = '<div class="sa-empty"><div class="sa-ico">&#128722;</div><b>Waiting for a scan</b><span class="muted">The product will appear here.</span></div>'; }
  function logAdd(text) { var l = $('saLog'); if (!added) { l.className = ''; l.innerHTML = ''; } added++; $('saCount').textContent = added + ' added'; var d = document.createElement('div'); d.className = 'rail-row'; d.innerHTML = text; l.insertBefore(d, l.firstChild); }

  function lookup(code) {
    code = (code || '').trim(); if (!code || busy) return;
    var now = Date.now(); if (code === lastCode && now - lastAt < 2500) return; lastCode = code; lastAt = now;
    busy = true; cancelTimer(); beep(); say('Looking up ' + code + '\\u2026');
    if (scanner && scanner.getState && scanner.getState() === 2) { try { scanner.pause(true); } catch (e) {} }
    fetch('/api/product/scan-info?code=' + encodeURIComponent(code)).then(function (r) { return r.json(); }).then(function (d) {
      if (d.error) { say(d.error, true); busy = false; resumeCam(); return; }
      if (d.status === 'exists') showExists(d); else showNew(d, code);
    }).catch(function () { say('Could not look that up. Check your connection.', true); busy = false; resumeCam(); });
  }

  function showExists(d) {
    current = d;
    card.innerHTML = '<div class="sa-found"><span class="badge badge-green">Already in stock</span><h3 style="margin:10px 0 4px">' + esc(d.name) + '</h3>' +
      '<p class="muted" style="margin:0 0 14px">' + esc(d.code) + ' &middot; ' + esc(d.category || '') + ' &middot; ' + esc(d.price_display) + ' &middot; stock <b>' + esc(d.stock) + '</b> ' + esc(d.unit || '') + '</p>' +
      '<div class="sa-row"><label>Add stock<input type="number" id="saAddQty" min="1" value="1"></label><button type="button" class="btn" id="saAddStock">Add stock</button><button type="button" class="btn btn-ghost" id="saSkip">Skip</button></div></div>';
    var q = $('saAddQty'); q.focus(); q.select();
    function go() { var n = parseInt(q.value, 10) || 1; fetch('/api/product/add-stock', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: d.code, qty: n }) }).then(function (r) { return r.json(); }).then(function (j) {
      if (j.ok) { if (window.showToast) window.showToast(j.name + ': +' + n + ' \\u2192 stock ' + j.stock); logAdd('<span><b>' + esc(j.name) + '</b> <span class="muted">+' + n + ' stock</span></span><span class="badge badge-blue">now ' + j.stock + '</span>'); empty(); ready(); }
      else { say(j.error || 'Could not add stock.', true); } }); }
    $('saAddStock').addEventListener('click', go); q.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); go(); } });
    $('saSkip').addEventListener('click', function () { empty(); ready(); });
    say('Found in your shop. Add stock or skip.');
  }

  function showNew(d, code) {
    current = d;
    var opts = '<option value="">Choose category\\u2026</option>' + CATS.map(function (c) { return '<option value="' + esc(c.id) + '">' + esc(c.name) + '</option>'; }).join('');
    var lastCat = ''; try { lastCat = localStorage.getItem('sa-cat') || ''; } catch (e) {}
    card.innerHTML = '<div class="sa-new">' +
      '<div class="sa-head">' + (d.image ? '<img src="' + esc(d.image) + '" alt="" class="sa-img" referrerpolicy="no-referrer">' : '<div class="sa-img sa-img-ph">&#128230;</div>') +
      '<div><span class="badge badge-amber">New product</span><div class="muted" style="margin-top:6px;font-size:12.5px">Barcode ' + esc(d.barcode || code) + (d.name_source ? ' &middot; name from ' + (d.name_source === 'openfoodfacts' ? 'OpenFoodFacts' : 'India catalogue') : '') + '</div></div></div>' +
      '<div class="form-grid" style="margin-top:14px">' +
      '<div class="field" style="grid-column:1/-1"><label>Product name</label><input id="saName" value="' + esc(d.name) + '" placeholder="Type the product name" autocomplete="off"></div>' +
      '<div class="field"><label>Category <span class="muted" id="saCatNote"></span></label><select id="saCat">' + opts + '</select></div>' +
      '<div class="field"><label>Selling price (\\u20b9) <span class="muted" id="saPriceNote"></span></label><input id="saPrice" type="number" min="0" step="0.01" placeholder="e.g. 45"></div>' +
      '<div class="field"><label>Stock</label><input id="saStock" type="number" min="0" value="' + esc(parseInt(qtyIn.value, 10) || 1) + '"></div>' +
      '<div class="field"><label>Expiry date</label><input id="saExp" type="date" value="' + esc(d.expiry || '') + '"></div></div>' +
      '<div class="sa-row" style="margin-top:14px"><button type="button" class="btn" id="saSave">Add product</button><button type="button" class="btn btn-ghost" id="saSkip">Skip</button><span class="muted" id="saCountdown"></span></div></div>';
    var cat = $('saCat'), name = $('saName'), price = $('saPrice');
    if (d.category_id) { cat.value = d.category_id; $('saCatNote').textContent = '(auto)'; } else if (lastCat) { cat.value = lastCat; }
    ['input', 'change'].forEach(function (ev) { card.addEventListener(ev, function (e) { if (e.target.id === 'saPrice') $('saPriceNote').textContent = ''; if (e.target.id === 'saCat') $('saCatNote').textContent = ''; cancelTimer(); }); });
    $('saSkip').addEventListener('click', function () { empty(); ready(); });
    $('saSave').addEventListener('click', save);
    card.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); save(); } });
    function guess() {
      var n = name.value.trim(); if (!n) return;
      $('saPriceNote').textContent = '(asking AI\\u2026)';
      fetch('/api/ai/product-guess', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: n, have_category: !!cat.value }) }).then(function (r) { return r.json(); }).then(function (g) {
        if (!document.body.contains(price) || name.value.trim() !== n) return;
        if (g.price && !price.value) { price.value = g.price; $('saPriceNote').textContent = '(AI est. \\u2014 verify)'; } else if (!price.value) { $('saPriceNote').textContent = ''; }
        if (g.category_id && !cat.value) { cat.value = g.category_id; $('saCatNote').textContent = '(AI)'; }
        maybeAuto();
      }).catch(function () { $('saPriceNote').textContent = ''; });
    }
    function maybeAuto() {
      if (!autoChk.checked || !name.value.trim() || !cat.value || !(parseFloat(price.value) > 0)) { if (!price.value) price.focus(); return; }
      var left = 4; cancelTimer(); var c = $('saCountdown');
      c.innerHTML = 'Saving in <b>' + left + '</b>s \\u2014 edit anything to cancel';
      timer = setInterval(function () { left--; if (left <= 0) { cancelTimer(); save(); } else if (c) c.innerHTML = 'Saving in <b>' + left + '</b>s \\u2014 edit anything to cancel'; }, 1000);
    }
    function save() {
      cancelTimer();
      var n = name.value.trim(), p = parseFloat(price.value);
      if (!n) { say('Enter the product name.', true); name.focus(); return; }
      if (!cat.value) { say('Choose a category.', true); cat.focus(); return; }
      if (!(p >= 0) || price.value === '') { say('Enter the selling price.', true); price.focus(); return; }
      $('saSave').disabled = true;
      fetch('/api/product/quick-add', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: n, cat_id: cat.value, sprice: p, qty: parseInt($('saStock').value, 10) || 0, expiry_date: $('saExp').value || '', barcode: current && current.barcode || '' }) }).then(function (r) { return r.json().then(function (j) { return { s: r.status, j: j }; }); }).then(function (res) {
        if (res.s === 201 && res.j.created) { try { localStorage.setItem('sa-cat', cat.value); } catch (e) {} if (window.showToast) window.showToast('Added ' + res.j.name + ' (' + res.j.code + ')'); logAdd('<span><b>' + esc(res.j.name) + '</b> <span class="muted">' + esc(res.j.code) + ' &middot; ' + esc(res.j.category) + '</span></span><span class="badge badge-green">' + esc(res.j.price_display) + '</span>'); empty(); ready(); }
        else { $('saSave').disabled = false; say(res.j.error || 'Could not add the product.', true); }
      }).catch(function () { $('saSave').disabled = false; say('Network problem \\u2014 try again.', true); });
    }
    name.addEventListener('change', function () { if (!price.value) guess(); });
    busy = false;
    if (d.name) { say('Filled from ' + (d.name_source === 'openfoodfacts' ? 'OpenFoodFacts' : 'the India catalogue') + '. Checking price\\u2026'); guess(); }
    else { say('This barcode is not in any free database \\u2014 type the name once.', false); name.focus(); }
  }

  codeIn.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); lookup(codeIn.value); } });
  $('saGo').addEventListener('click', function () { lookup(codeIn.value); });
  function startCam() {
    if (!window.Html5Qrcode) { if (startCam.tries++ < 20) { setTimeout(startCam, 400); } else { say('Camera scanner could not load (offline?). Type or scan the code in the box below.', true); } return; }
    scanner = new Html5Qrcode('saReader', { verbose: false });
    scanner.start({ facingMode: 'environment' }, { fps: 10, qrbox: { width: 260, height: 140 } }, function (txt) { lookup(txt); }, function () {}).then(function () { say('Point the camera at a barcode.'); }).catch(function () { say('Camera not available \\u2014 use the box below (a barcode gun works).', true); });
  }
  startCam.tries = 0; startCam();
  window.addEventListener('beforeunload', function () { try { if (scanner) scanner.stop(); } catch (e) {} });
  codeIn.focus();
})();
</script>
"""


# ---------------------------------------------------------------------------
# Scan & Add -- one scan fills everything it can and saves the product.
#   name/brand/pack size : India catalogue -> OpenFoodFacts (free, no key)
#   expiry               : GS1 barcodes (AI 17)
#   category             : keyword match on the shop's own categories, then AI
#   price                : NO free source has Indian prices, so an AI estimate
#                          is offered (clearly labelled) -- the owner verifies.
# A product that is already in the shop just gets +qty stock.
# ---------------------------------------------------------------------------
_CATEGORY_HINTS = [
    (("biscuit", "cookie", "chips", "snack", "namkeen", "noodle", "pasta", "rice", "atta", "flour", "dal", "pulse", "oil", "ghee",
      "sugar", "salt", "spice", "masala", "tea", "coffee", "juice", "drink", "beverage", "milk", "butter", "cheese", "chocolate",
      "candy", "jam", "sauce", "ketchup", "cereal", "oats", "food", "soda", "cola"),
     ("grocer", "food", "snack", "beverage", "kirana", "staple", "dairy")),
    (("soap", "shampoo", "conditioner", "cream", "lotion", "toothpaste", "toothbrush", "deodorant", "perfume", "facewash",
      "face wash", "hair", "razor", "sanitary", "talc", "cosmetic", "beauty", "lipstick"),
     ("personal", "care", "beauty", "cosmetic", "health", "hygiene")),
    (("detergent", "cleaner", "dishwash", "dish wash", "harpic", "phenyl", "mop", "broom", "bucket", "scrub", "brush",
      "cooker", "kadhai", "tawa", "utensil", "container", "plate", "steel", "kitchen"),
     ("home", "kitchen", "house", "clean", "utensil", "steel")),
    (("bulb", "led", "wire", "cable", "switch", "fan", "charger", "battery", "adapter", "plug", "heater",
      "mixer", "electric", "extension"),
     ("electr", "appliance", "gadget")),
    (("pen", "pencil", "notebook", "eraser", "marker", "glue", "stapler", "register", "diary"),
     ("stationer", "office", "school")),
]


def _guess_category_keywords(db, *texts):
    """(cat_id, 'keywords') when a shop category clearly matches, else (None, None)."""
    blob = " ".join(t for t in texts if t).lower()
    if not blob:
        return None, None
    words = set()
    for w in re.findall(r"[a-z]+", blob):
        words.add(w)
        if w.endswith("s") and len(w) > 3:
            words.add(w[:-1])
    cats = db.execute("SELECT cat_id, cat_name FROM categories").fetchall()
    best, best_score = None, 0
    for c in cats:
        cname = (c["cat_name"] or "").lower()
        score = 0
        for tok in re.findall(r"[a-z]{3,}", cname):  # category word appears in the product text
            stem = tok[:-1] if tok.endswith("s") else tok
            if stem in blob:
                score += 3
        for keys, cat_words in _CATEGORY_HINTS:
            if any(cw in cname for cw in cat_words) and any((k in blob if " " in k else k in words) for k in keys):
                score += 2
        if score > best_score:
            best, best_score = c["cat_id"], score
    return (best, "keywords") if best else (None, None)


def _find_product_row(db, code, lookup_code):
    for cand in _barcode_candidates(lookup_code):
        row = db.execute("SELECT * FROM products WHERE UPPER(p_id)=UPPER(?)", (cand,)).fetchone()
        if row is None:
            row = db.execute("SELECT * FROM products WHERE barcode=?", (cand,)).fetchone()
        if row is not None:
            return row
    return db.execute("SELECT * FROM products WHERE p_name=?", (code,)).fetchone()


@app.route("/api/product/scan-info")
def product_scan_info():
    """Everything one scan can tell us. status 'exists' (already in the shop) or 'new'."""
    code = request.args.get("code", "").strip()
    if not code or len(code) > 120:
        return jsonify({"error": "code missing"}), 400
    gs1 = parse_gs1(code)
    lookup = gs1["gtin"] or code
    db = get_db()
    row = _find_product_row(db, code, lookup)
    if row is not None:
        return jsonify({"status": "exists", "code": row["p_id"], "name": row["p_name"], "stock": row["qty"],
                        "price": row["sprice"], "price_display": _rs(row["sprice"]), "unit": row["mesure"],
                        "category": row["cat_name"], "barcode": row["barcode"]})
    digits = re.fullmatch(r"\d{6,14}", lookup) is not None
    name = _catalogue_name(lookup) if digits else None
    source = "catalogue" if name else None
    brand = quantity = image = category_hint = ""
    if digits and re.fullmatch(r"\d{8,14}", lookup):
        off = openfoodfacts_lookup(lookup)
        if off:
            brand, quantity, image, category_hint = off["brand"], off["quantity"], off["image"], off["category"]
            if not name:
                name, source = off["name"], "openfoodfacts"
    full_name = name or ""
    if full_name and quantity and quantity.lower().replace(" ", "") not in full_name.lower().replace(" ", ""):
        full_name = "%s %s" % (full_name, quantity)
    cat_id, cat_src = _guess_category_keywords(db, full_name, brand, category_hint)
    return jsonify({
        "status": "new", "barcode": lookup if digits else None, "name": full_name, "brand": brand,
        "quantity": quantity, "image": image, "name_source": source, "expiry": gs1["expiry"],
        "category_id": cat_id, "category_source": cat_src,
    })


@app.route("/api/ai/product-guess", methods=["POST"])
def api_ai_product_guess():
    """AI helper for a new product: typical MRP (rupees) + best shop category.
    Both are suggestions the owner can change -- nothing is saved here."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "") or "").strip()[:120]
    if not name:
        return jsonify({"error": "name missing"}), 400
    db = get_db()
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    want_cat = not data.get("have_category")
    prompt = (
        "You help an Indian retail shop owner. Product: %s.\n"
        "Reply with ONLY a JSON object like {\"mrp\": 45, \"category\": \"Grocery\"}.\n"
        "mrp = the typical maximum retail price in Indian rupees for this exact product and pack size (a single number, or null if unsure).\n"
        % name
    )
    if want_cat and cats:
        prompt += "category = exactly one name from this list: %s.\n" % ", ".join(c["cat_name"] for c in cats)
    text, info = _ai_complete(prompt, max_tokens=80)
    if text is None:
        return jsonify({"price": None, "category_id": None, "provider": None,
                        "error": "no_key" if info == "no_key" else "ai_error"})
    price, cat_id = None, None
    m = re.search(r"\{.*?\}", text, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            mrp = obj.get("mrp")
            if isinstance(mrp, (int, float)) and 0 < mrp <= 100000:
                price = round(float(mrp), 2)
            cname = str(obj.get("category") or "").strip().lower()
            for c in cats:
                if cname and cname == (c["cat_name"] or "").lower():
                    cat_id = c["cat_id"]
        except ValueError:
            pass
    return jsonify({"price": price, "category_id": cat_id, "provider": info})


@app.route("/api/product/add-stock", methods=["POST"])
def product_add_stock():
    """+qty on an existing product (re-scan of something already in the shop)."""
    data = request.get_json(silent=True) or {}
    code = str(data.get("code", "") or "").strip()
    try:
        qty = int(data.get("qty", 1))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "error": "Quantity must be a number."}), 400
    if qty < 1 or qty > 100000:
        return jsonify({"ok": False, "error": "Quantity must be between 1 and 100000."}), 400
    db = get_db()
    row = db.execute("SELECT p_id, p_name, qty FROM products WHERE p_id=?", (code,)).fetchone()
    if row is None:
        return jsonify({"ok": False, "error": "Product not found."}), 404
    db.execute("UPDATE products SET qty = qty + ? WHERE p_id=?", (qty, code))
    db.commit()
    log_activity(db, "product", "Scan restock %s +%d" % (row["p_name"], qty))
    log_stock(db, code, row["p_name"], qty, "Scan & Add restock")
    db.commit()
    return jsonify({"ok": True, "name": row["p_name"], "stock": row["qty"] + qty})


@app.route("/products/scan-add")
def scan_add():
    db = get_db()
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    body = SCAN_ADD_HTML.replace("__CATS__", json.dumps([{"id": c["cat_id"], "name": c["cat_name"]} for c in cats]).replace("</", "<\\/"))
    return page("Scan & Add", body, active="scanadd")


REORDER_TARGET = 30  # restock up to this many units


REORDER_AI_JS = """<script>(function(){var b=document.getElementById('aiReorderBtn');if(!b)return;
b.addEventListener('click',function(){var p=document.getElementById('aiReorderPanel'),o=document.getElementById('aiReorderOut');p.style.display='';o.classList.add('muted');o.textContent='Thinking\u2026';b.disabled=true;
fetch('/api/ai/insights',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({topic:'reorder'})}).then(function(r){return r.json();}).then(function(d){
if(d.reply&&window.renderAiTips){window.renderAiTips(o,d.reply);}else{o.textContent=d.message||'AI unavailable right now.';}}).catch(function(){o.textContent='Could not reach the AI service.';}).then(function(){b.disabled=false;});});})();</script>"""


def _reorder_items(db):
    rows = db.execute(
        "SELECT p_id, p_name, qty, price, supplier, mesure FROM products WHERE qty < 10 ORDER BY qty, p_name"
    ).fetchall()
    items = []
    for r in rows:
        items.append({
            "p_id": r["p_id"], "p_name": r["p_name"], "qty": r["qty"], "unit": r["mesure"] or "",
            "supplier": r["supplier"] or "", "cost": r["price"] or 0,
            "suggest": max(REORDER_TARGET - r["qty"], 10),
        })
    return items


@app.route("/reorder")
def reorder():
    """Low-stock products grouped by supplier, with a suggested quantity and a one-click restock."""
    db = get_db()
    items = _reorder_items(db)
    suppliers = [r["s_name"] for r in db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()]
    known = set(suppliers)
    groups = {}
    for it in items:
        groups.setdefault(it["supplier"] if it["supplier"] in known else "", []).append(it)
    total_cost = sum(i["suggest"] * i["cost"] for i in items)
    n_out = sum(1 for i in items if i["qty"] <= 0)
    cards = (
        '<div class="cards">'
        '<div class="card c4"><div class="num">%d</div><div class="lbl">Items to reorder</div><div class="cap">%d already out of stock</div></div>'
        '<div class="card c3"><div class="num">%d</div><div class="lbl">Suppliers involved</div><div class="cap">grouped below</div></div>'
        '<div class="card c1"><div class="num">%s</div><div class="lbl">Estimated cost</div><div class="cap">restocking each to %d units</div></div>'
        '</div>' % (len(items), n_out, len([g for g in groups if g]), _rs(total_cost), REORDER_TARGET)
    )
    sections = ""
    for sname in sorted(groups, key=lambda x: (x == "", x)):
        rows_html = ""
        for it in groups[sname]:
            sup_cell = (
                "<input type='hidden' name='s_name' value='%s'>" % _esc(sname) if sname else
                "<select name='s_name' aria-label='Supplier'>%s</select>" % "".join(
                    "<option>%s</option>" % _esc(x) for x in suppliers)
            )
            rows_html += (
                "<tr><td>%s</td><td>%s</td><td>%s <b>%d</b></td><td class='num'>%s</td>"
                "<td><form method='post' action='/purchase' style='display:flex;gap:8px;align-items:center'>"
                "<input type='hidden' name='p_id' value='%s'><input type='hidden' name='next' value='/reorder'>%s"
                "<input name='qty' type='number' min='1' value='%d' style='width:84px' aria-label='Quantity'>"
                "<button type='submit' class='btn-small'>Restock</button></form></td></tr>"
                % (_esc(it["p_id"]), _esc(it["p_name"]), _stock_pill(it["qty"]), it["qty"],
                   _rs(it["suggest"] * it["cost"]), _esc(it["p_id"]), sup_cell, it["suggest"])
            )
        sections += (
            "<div class='panel'><h3>%s <span class='muted'>&middot; %d item%s</span></h3>"
            "<table data-no-enhance><tr><th>Code</th><th>Product</th><th>Stock</th><th class='num'>Est. cost</th><th>Restock</th></tr>%s</table></div>"
            % (_esc(sname) if sname else "No supplier assigned", len(groups[sname]), "" if len(groups[sname]) == 1 else "s", rows_html)
        )
    if not items:
        sections = "<div class='panel'><p class='muted'>Everything is well stocked \u2014 nothing to reorder.</p></div>"
    body = (
        "<h2>Reorder List</h2><p class='hint'>Low-stock products grouped by supplier. Edit the quantity and press Restock "
        "\u2014 stock goes up and a purchase is recorded.</p>"
        "<div class='toolbar'><a class='btn btn-small btn-ghost' href='/reorder/export.csv'>Export CSV</a>"
        "<button type='button' class='btn btn-small btn-ghost' onclick='window.print()'>Print</button>"
        "<button type='button' class='btn btn-small' id='aiReorderBtn'>&#10024; AI restock advice</button></div>"
        "<div class='panel ai-card' id='aiReorderPanel' style='display:none'><h3>AI restock advice <span class='ai-badge'>free AI</span></h3><div id='aiReorderOut' class='ai-out'></div></div>"
        + cards + sections + REORDER_AI_JS
    )
    return page("Reorder List", body, active="reorder")


@app.route("/reorder/export.csv")
def reorder_csv():
    items = _reorder_items(get_db())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Supplier", "Code", "Product", "Current Stock", "Unit", "Suggested Qty"])
    for i in sorted(items, key=lambda x: (x["supplier"] == "", x["supplier"], x["p_name"])):
        w.writerow([_csv_safe(x) for x in (i["supplier"], i["p_id"], i["p_name"], i["qty"], i["unit"], i["suggest"])])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="reorder-list.csv"'},
    )


@app.route("/products/labels")
def product_labels():
    """Printable shelf labels -- name + price + barcode (JsBarcode).
    scope=all (every product) or scope=low (stock < 10). Barcodes are
    drawn by JsBarcode in the browser; a print/PDF render without JS
    shows the names and prices with empty barcode areas."""
    db = get_db()
    scope = request.args.get("scope", "all").strip()
    if scope == "low":
        rows = db.execute("SELECT * FROM products WHERE qty < 10 ORDER BY p_name").fetchall()
        title = "Low-Stock Labels"
    else:
        rows = db.execute("SELECT * FROM products ORDER BY p_name").fetchall()
        title = "Product Labels"
    def _label_card(r):
        img = (
            '<img src="%s" alt="" style="max-width:100%%;max-height:64px;object-fit:contain;border-radius:6px">'
            % _esc(r["image_url"])
        ) if r["image_url"] else ""
        return (
            '<div class="label-card">%s<div class="label-name">%s</div>'
            '<div class="label-price">%s</div>'
            '<svg class="jsbarcode" data-value="%s"></svg>'
            '<div class="label-code">%s &middot; %s</div></div>'
            % (img, _esc(r["p_name"]), _rs(r["sprice"]), _esc(r["p_id"]),
               _esc(r["p_id"]), _esc(r["cat_name"] or "-"))
        )
    cards = "".join(_label_card(r) for r in rows)
    body = """
<h2>__TITLE__</h2>
<p class="hint">Cut-out shelf labels with barcode. Use the browser Print button — sidebar and buttons are hidden on paper.</p>
<div class="toolbar no-print">
  <button type="button" onclick="window.print()">Print Labels</button>
  <a class="btn btn-ghost" href="/products/labels?scope=all">All Products</a>
  <a class="btn btn-ghost" href="/products/labels?scope=low">Low Stock Only</a>
  <a class="btn btn-ghost" href="/products">Back to Products</a>
</div>
<div class="labels">__CARDS__</div>
""" .replace("__TITLE__", title).replace("__CARDS__", cards or "<p class='muted'>No products to label.</p>")
    return page(title, body, active="products")


@app.route("/products/edit/<p_id>", methods=["GET", "POST"])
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
        barcode = request.form.get("barcode", "").strip() or None
        image_url = request.form.get("image_url", "").strip() or None
        if image_url and (len(image_url) > 500 or not image_url.startswith(("http://", "https://"))):
            image_url = None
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
        if barcode and db.execute(
            "SELECT 1 FROM products WHERE barcode=? AND p_id<>?", (barcode, p_id)
        ).fetchone():
            flash("Barcode %s is already saved on another product." % barcode, "error")
            return redirect(url_for("edit_product", p_id=p_id))
        db.execute(
            "UPDATE products SET p_name=?, cat_id=?, cat_name=?, qty=?, mesure=?, price=?, sprice=?, p_desc=?, supplier=?, expiry_date=?, barcode=?, image_url=? WHERE p_id=?",
            (name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier, expiry_date, barcode, image_url, p_id),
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
  <div class="field"><label>Product Name</label><div style="display:flex;gap:8px"><input name="p_name" value="%s" id="editPName" required style="flex:1;min-width:0"><button type="button" class="btn btn-small btn-ghost ai-mic" data-voice-target="editPName" data-voice-lang="en-IN" title="Bol kar likhein"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button></div></div>
  <div class="field"><label>Barcode (EAN / GTIN)</label><input name="barcode" value="%s" placeholder="Scan kiya hua barcode"></div>
  <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
  %s
  <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" value="%s" required></div>
  <div class="field"><label>Stock</label><input name="qty" type="number" min="0" value="%d"></div>
  <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
  <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
  <div class="field"><label>Expiry Date</label><input name="expiry_date" type="date" value="%s"></div>
  <div class="field"><label>Description</label><div style="display:flex;gap:8px"><input name="p_desc" value="%s" style="flex:1;min-width:0"><button type="button" class="btn btn-small ai-describe-btn">AI se likho</button></div></div>
  <div class="field"><label>Photo (AI / URL, optional)</label><div style="display:flex;gap:8px"><input name="image_url" value="%s" placeholder="AI photo ka link" style="flex:1;min-width:0"><button type="button" class="btn btn-small ai-image-btn">AI se photo banao</button></div><img class="ai-img-preview" src="%s" alt="" style="display:%s;max-width:160px;max-height:160px;border-radius:8px;margin-top:6px"><div class="hint ai-img-note">Pollinations (free, no key) se bani photo — ek photo me 45 second tak lag sakte hain, aur corner me chhota logo hota hai. Pasand na aaye to dobara banayein ya link hata dein.</div></div>
</div><p id="aiStatus" class="hint" role="status"></p><button type="submit">Save Changes</button>
<a class="btn btn-ghost" href="/products">Cancel</a></form></div>
""" % (
        _esc(p_id),
        _esc(row["p_name"]),
        _esc(row["barcode"] or ""),
        _options(cats, "cat_id", "cat_name", row["cat_id"]),
        cost_field,
        _esc(row["sprice"]),
        row["qty"],
        _options(mesures, "mesure_name", "mesure_name", row["mesure"]),
        _options(suppliers, "s_name", "s_name", row["supplier"]),
        _esc(row["expiry_date"] or ""),
        _esc(row["p_desc"] or ""),
        _esc(row["image_url"] or ""),
        _esc(row["image_url"] or ""),
        "block" if row["image_url"] else "none",
    ) + AI_SCRIPT
    return page("Edit Product", body, active="products")


@app.route("/products/delete/<p_id>", methods=["POST"])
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
    <div class="field"><label>PIN Code</label><input id="pinSupp" inputmode="numeric" maxlength="6" placeholder="e.g. 226001" autocomplete="off"><div id="pinSuppMsg" class="hint"></div></div>
    <div class="field"><label>Address / City</label><input id="addrSupp" name="s_add" placeholder="e.g. Kanpur"></div>
    <div class="field"><label>Phone</label><input name="s_pno" placeholder="98765 43210"></div>
    <div class="field"><label>Email</label><input name="s_eid" type="email" placeholder="you@example.com"></div>
    <div class="field"><label>Company</label><input name="s_cmpy" placeholder="Defaults to supplier name"></div>
  </div><button type="submit">Add Supplier</button></form>
</div>
<div class="panel"><table><tr><th>ID</th><th>Supplier</th><th>Address</th><th>Phone</th><th>Email</th><th>Company</th><th>Products</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='8' class='muted'>No suppliers yet.</td></tr>")
    body += PIN_SCRIPT
    return page("Suppliers", body, active="suppliers")


@app.route("/suppliers/delete/<s_id>", methods=["POST"])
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
def employees():
    db = get_db()
    if request.method == "POST":
        # Strict validation: the employee is added ONLY when every
        # field is filled correctly. All problems from one submit are
        # collected and shown together in a single alert naming each
        # bad field; on ANY error nothing is saved and no uploaded
        # file is written to disk. Mandatory: Name, Phone, Date of
        # Joining, Basic Salary, Aadhar Card. Email / Address / Shift
        # are optional but must be valid when filled; Profile Photo is
        # optional and keeps its existing file checks.
        errors = []
        ename = request.form.get("ename", "").strip()
        if not ename:
            errors.append("Name bharna zaroori hai.")
        pno_raw = request.form.get("pno", "").strip()
        pno = _valid_emp_phone(pno_raw)
        if not pno_raw:
            errors.append("Phone number bharna zaroori hai.")
        elif not pno:
            errors.append("Phone number galat hai — 10 digit ka number daalo.")
        doj_raw = request.form.get("doj", "").strip()
        doj = None
        if not doj_raw:
            errors.append("Joining date bharna zaroori hai.")
        else:
            doj = _parse_att_date(doj_raw)
            if doj is None:
                errors.append("Joining date galat hai — sahi date daalo.")
            elif doj > date.today():
                errors.append("Joining date aane wale din ki nahi ho sakti.")
        basic_raw = request.form.get("basic", "").strip()
        basic = None
        if not basic_raw:
            errors.append("Basic salary bharna zaroori hai.")
        else:
            try:
                basic = float(basic_raw)
                if basic <= 0:
                    errors.append("Salary 0 se zyada honi chahiye.")
            except ValueError:
                errors.append("Basic salary ek number honi chahiye.")
        email = request.form.get("email", "").strip() or None
        if email and not _valid_email(email):
            errors.append("Email address galat hai.")
        shift = request.form.get("shift", "").strip() or None
        empid = _next_id(db, "employees", "empid", "E", 2)
        # Profile photo (optional) + Aadhar card (MANDATORY): JPG/PNG
        # only, max 2 MB each. Validate BOTH files before writing
        # either, so a bad second file cannot orphan the first on
        # disk. Photos go under static/emp_photos/<empid>.<ext>
        # (public static route); Aadhar cards go under
        # static/emp_aadhar/<empid>.<ext> but are NEVER served from
        # the static route -- see _require_login and the
        # /employees/aadhar/<empid> route below. Invalid file -> the
        # employee is not saved at all.
        def _read_upload(field, label, required=False):
            # Returns ((ext, bytes), None) on success, (None, None)
            # when no file was chosen (and none is required),
            # (None, error-string) when the file is missing but
            # required, or bad. Errors are returned, not flashed, so
            # they join the single combined alert below.
            f = request.files.get(field)
            if f is None or not (f.filename or "").strip():
                if required:
                    return None, "%s upload karna zaroori hai." % label
                return None, None
            ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
            if ext not in ("jpg", "jpeg", "png"):
                return None, "%s must be a JPG or PNG image." % label
            data = f.read()
            if len(data) > 2 * 1024 * 1024:
                return None, "%s must be under 2 MB." % label
            return (ext, data), None

        photo_data, photo_err = _read_upload("photo", "Profile photo")
        if photo_err:
            errors.append(photo_err)
        aadhar_data, aadhar_err = _read_upload("aadhar", "Aadhar card", required=True)
        if aadhar_err:
            errors.append(aadhar_err)
        if errors:
            flash(" ".join(errors), "error")
            return redirect(url_for("employees"))
        photo_url = None
        if photo_data:
            photo_dir = os.path.join(app.static_folder, "emp_photos")
            os.makedirs(photo_dir, exist_ok=True)
            fname = "%s.%s" % (empid, photo_data[0])
            with open(os.path.join(photo_dir, fname), "wb") as fh:
                fh.write(photo_data[1])
            photo_url = "/static/emp_photos/" + fname
        aadhar_url = None
        if aadhar_data:
            aadhar_dir = os.path.join(app.static_folder, "emp_aadhar")
            os.makedirs(aadhar_dir, exist_ok=True)
            fname = "%s.%s" % (empid, aadhar_data[0])
            with open(os.path.join(aadhar_dir, fname), "wb") as fh:
                fh.write(aadhar_data[1])
            aadhar_url = "/static/emp_aadhar/" + fname
        db.execute(
            "INSERT INTO employees (empid, ename, eadd, pno, doj, basic, email, shift, photo, aadhar) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                empid,
                ename,
                request.form.get("eadd", "").strip() or None,
                pno,
                doj.isoformat(),
                basic,
                email,
                shift,
                photo_url,
                aadhar_url,
            ),
        )
        db.commit()
        log_activity(db, "employee", "Added employee %s (%s)" % (ename, empid))
        db.commit()
        flash("Employee %s added." % ename)
        return redirect(url_for("employees"))
    rows = db.execute("SELECT * FROM employees ORDER BY empid").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/employees/delete/%s' style='display:inline'>"
        "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this employee?')\">Delete</button>"
        "</form></td></tr>"
        % (
            _esc(r["empid"]),
            ('<img src="%s" alt="" style="width:48px;height:48px;object-fit:cover;border-radius:6px">' % _esc(r["photo"])) if r["photo"] else "-",
            _esc(r["ename"]),
            _esc(r["email"] or "-"),
            _esc(r["pno"] or "-"),
            _esc(r["eadd"] or "-"),
            _fmt_date(r["doj"]),
            _esc(r["shift"] or "-"),
            _rs(r["basic"]) if r["basic"] else "-",
            ('<a href="/employees/aadhar/%s" target="_blank"><img src="/employees/aadhar/%s" alt="Aadhar" style="width:48px;height:48px;object-fit:cover;border-radius:6px"></a>' % (_esc(r["empid"]), _esc(r["empid"]))) if r["aadhar"] else "-",
            _esc(r["empid"]),
        )
        for r in rows
    )
    body = """
<h2>Employee Details</h2>
<p class="hint">Staff working at the shop.</p>
<div class="panel">
  <form method="post" action="/employees" enctype="multipart/form-data"><div class="form-grid">
    <div class="field"><label>Name <span class="req">*</span></label><input name="ename" placeholder="e.g. Amit Kumar" required></div>
    <div class="field"><label>Address</label><input name="eadd" placeholder="e.g. Lucknow"></div>
    <div class="field"><label>Phone <span class="req">*</span></label><input name="pno" placeholder="98765 43210" required></div>
    <div class="field"><label>Date of Joining <span class="req">*</span></label><input name="doj" type="date" required></div>
    <div class="field"><label>Basic Salary (&#8377;) <span class="req">*</span></label><input name="basic" type="number" step="0.01" min="0.01" placeholder="18000" required></div>
    <div class="field"><label>Email Address</label><input name="email" type="email" placeholder="e.g. amit@shop.com"></div>
    <div class="field"><label>Shift Timing</label><input name="shift" list="shiftOptions" placeholder="e.g. 9 AM – 6 PM"><datalist id="shiftOptions"><option value="9 AM – 6 PM"><option value="10 AM – 7 PM"><option value="12 PM – 9 PM"></datalist></div>
    <div class="field"><label>Profile Photo</label><input name="photo" type="file" accept=".jpg,.jpeg,.png"></div>
    <div class="field"><label>Aadhar Card <span class="req">*</span></label><input name="aadhar" type="file" accept=".jpg,.jpeg,.png" required></div>
  </div><button type="submit">Add Employee</button></form>
</div>
<div class="panel"><table><tr><th>ID</th><th>Photo</th><th>Name</th><th>Email</th><th>Phone</th><th>Address</th><th>Joined</th><th>Shift</th><th>Basic</th><th>Aadhar</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='11' class='muted'>No employees yet.</td></tr>")
    return page("Employees", body, active="employees")


@app.route("/employees/delete/<empid>", methods=["POST"])
def delete_employee(empid):
    if not can_delete():
        flash("Only an admin can delete records.", "error")
        return redirect(url_for("employees"))
    db = get_db()
    row = db.execute("SELECT ename, photo, aadhar FROM employees WHERE empid=?", (empid,)).fetchone()
    db.execute("DELETE FROM employees WHERE empid=?", (empid,))
    db.execute("DELETE FROM attendance WHERE empid=?", (empid,))
    db.commit()
    # Best effort: remove the employee's photo and Aadhar files too.
    # Never fail the delete if a file is already gone.
    if row and row["photo"]:
        try:
            _photo_path = os.path.join(app.static_folder, "emp_photos", os.path.basename(row["photo"]))
            if os.path.isfile(_photo_path):
                os.remove(_photo_path)
        except OSError:
            pass
    if row and row["aadhar"]:
        try:
            _aadhar_path = os.path.join(app.static_folder, "emp_aadhar", os.path.basename(row["aadhar"]))
            if os.path.isfile(_aadhar_path):
                os.remove(_aadhar_path)
        except OSError:
            pass
    log_activity(db, "delete", "Deleted employee %s (%s)" % (empid, row["ename"] if row else "?"))
    db.commit()
    flash("Employee deleted.")
    return redirect(url_for("employees"))


@app.route("/employees/aadhar/<empid>")
def employee_aadhar(empid):
    """Stream one employee's Aadhar card image, staff/admin only.

    An Aadhar card is a government ID document, so it is never served
    from the public static route: _require_login excludes
    /static/emp_aadhar/ from the anonymous static allow-list, and this
    route checks the login itself. Customers and anonymous users are
    turned away; the file path is built from the stored value's
    basename only, so a crafted value cannot escape the folder.
    """
    user = current_user()
    if user is None:
        return redirect(url_for("login"))
    if user["role"] == "customer":
        flash("That page is not available for your account.", "error")
        return redirect(url_for("home"))
    db = get_db()
    row = db.execute("SELECT aadhar FROM employees WHERE empid=?", (empid,)).fetchone()
    if row is None or not row["aadhar"]:
        return ("Not found.", 404)
    aadhar_dir = os.path.join(app.static_folder, "emp_aadhar")
    path = os.path.join(aadhar_dir, os.path.basename(row["aadhar"]))
    if os.path.commonpath([os.path.realpath(path), os.path.realpath(aadhar_dir)]) != os.path.realpath(aadhar_dir):
        return ("Not found.", 404)
    if not os.path.isfile(path):
        return ("Not found.", 404)
    ext = path.rsplit(".", 1)[-1].lower() if "." in path else ""
    mimetype = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}.get(ext)
    if mimetype is None:
        return ("Not found.", 404)
    return send_file(path, mimetype=mimetype)


# ---------------------------------------------------------------------------
# Routes - Employee Attendance (one row per employee per day)
# ---------------------------------------------------------------------------
ATT_STATUSES = ("Present", "Absent", "Half Day", "Leave")


def _parse_att_date(raw):
    """A YYYY-MM-DD date, or None when unparseable."""
    try:
        return date.fromisoformat((raw or "").strip())
    except ValueError:
        return None


def _month_bounds(ym):
    """(first_day, last_day) dates for a YYYY-MM month, or None."""
    try:
        y_s, m_s = (ym or "").strip().split("-", 1)
        first = date(int(y_s), int(m_s), 1)
    except (ValueError, AttributeError):
        return None
    if first.month == 12:
        nxt = date(first.year + 1, 1, 1)
    else:
        nxt = date(first.year, first.month + 1, 1)
    return first, nxt - timedelta(days=1)


def _attendance_reminder_on(db):
    """True when the attendance-reminder setting is switched on (default OFF)."""
    return get_setting(db, "attendance_reminder", "0") == "1"


def _attendance_reminder_banner(db):
    """Prominent alert HTML when the reminder is ON and today's attendance
    is not fully marked; '' otherwise. Staff only -- customers never
    reach this: home() calls it past the customer early-return and
    /attendance is blocked for customers by the login guard."""
    if current_role() == "customer":
        return ""
    if not _attendance_reminder_on(db):
        return ""
    n_emp = db.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    if not n_emp:
        return ""
    today = date.today().isoformat()
    n_marked = db.execute(
        "SELECT COUNT(DISTINCT empid) FROM attendance WHERE att_date=?", (today,)
    ).fetchone()[0]
    if n_marked >= n_emp:
        return ""
    return (
        '<div class="att-banner" role="alert">'
        "Aaj ki attendance abhi nahi lagi &mdash; abhi mark karo "
        '<a href="/attendance">Attendance mark karo</a></div>'
    )


@app.route("/attendance", methods=["GET", "POST"])
def attendance():
    db = get_db()
    if request.method == "POST":
        if request.form.get("form_kind", "") == "reminder":
            # Reminder toggle (no JavaScript): a checked box posts "1",
            # an unchecked box posts nothing at all.
            on = request.form.get("reminder", "") == "1"
            set_setting(db, "attendance_reminder", "1" if on else "0")
            db.commit()
            flash(
                "Attendance reminder turned on."
                if on
                else "Attendance reminder turned off."
            )
            att_q = _parse_att_date(request.form.get("att_date", ""))
            month_q = (request.form.get("month", "") or "").strip()
            return redirect(
                url_for(
                    "attendance",
                    att_date=att_q.isoformat() if att_q else None,
                    month=month_q or None,
                )
            )
        att = _parse_att_date(request.form.get("att_date", ""))
        if att is None:
            flash("Pick a valid date for attendance.", "error")
            return redirect(url_for("attendance"))
        if att > date.today():
            flash("Attendance cannot be marked for a future date.", "error")
            return redirect(url_for("attendance", att_date=att.isoformat()))
        # Validate every submitted status before writing anything, so a
        # bad value never half-saves the day.
        rows = []
        for key, val in request.form.items():
            if not key.startswith("status_"):
                continue
            empid = key[len("status_"):]
            status = (val or "").strip()
            if status not in ATT_STATUSES:
                flash("Invalid attendance status for %s." % empid, "error")
                return redirect(url_for("attendance", att_date=att.isoformat()))
            note = (request.form.get("note_" + empid, "") or "").strip() or None
            rows.append((empid, att.isoformat(), status, note))
        if not rows:
            flash("Select a status for at least one employee.", "error")
            return redirect(url_for("attendance", att_date=att.isoformat()))
        # Posted ids are not trusted: only employees that exist are marked.
        known = {r["empid"] for r in db.execute("SELECT empid FROM employees").fetchall()}
        rows = [r for r in rows if r[0] in known]
        for empid, att_date, status, note in rows:
            db.execute(
                "INSERT INTO attendance (empid, att_date, status, note) VALUES (?,?,?,?) "
                "ON CONFLICT(empid, att_date) DO UPDATE SET status=excluded.status, note=excluded.note",
                (empid, att_date, status, note),
            )
        db.commit()
        log_activity(db, "attendance", "Marked attendance for %d employee(s) on %s" % (len(rows), att.isoformat()))
        db.commit()
        flash("Attendance saved for %d employee(s) on %s." % (len(rows), _fmt_date(att.isoformat())))
        return redirect(url_for("attendance", att_date=att.isoformat()))
    # GET: marking day + summary month (both default to today / this month).
    att = _parse_att_date(request.args.get("att_date", "")) or date.today()
    if att > date.today():
        att = date.today()
    bounds = _month_bounds(request.args.get("month", ""))
    if bounds is None:
        today = date.today()
        bounds = _month_bounds("%04d-%02d" % (today.year, today.month))
    month_first, month_last = bounds
    month_val = "%04d-%02d" % (month_first.year, month_first.month)
    employees = db.execute("SELECT * FROM employees ORDER BY empid").fetchall()
    marks = {
        r["empid"]: r
        for r in db.execute(
            "SELECT * FROM attendance WHERE att_date=?", (att.isoformat(),)
        ).fetchall()
    }
    mark_rows = ""
    for e in employees:
        m = marks.get(e["empid"])
        radios = "".join(
            '<label style="white-space:nowrap"><input type="radio" name="status_%s" value="%s"%s> %s</label>'
            % (
                _esc(e["empid"]),
                st,
                " checked" if m and m["status"] == st else "",
                st,
            )
            for st in ATT_STATUSES
        )
        mark_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td><input name=\"note_%s\" value=\"%s\" placeholder=\"Optional\" style=\"width:180px\"></td></tr>"
            % (
                ('<img src="%s" alt="" style="width:48px;height:48px;object-fit:cover;border-radius:6px">' % _esc(e["photo"])) if e["photo"] else "-",
                _esc(e["empid"]),
                _esc(e["ename"]),
                _esc(e["shift"] or "-"),
                radios,
                _esc(e["empid"]),
                _esc(m["note"] or "") if m else "",
            )
        )
    # Monthly summary: one row per employee, zeros when nothing marked.
    counts = {}
    for r in db.execute(
        "SELECT empid, status, COUNT(*) AS n FROM attendance "
        "WHERE att_date >= ? AND att_date <= ? GROUP BY empid, status",
        (month_first.isoformat(), month_last.isoformat()),
    ).fetchall():
        counts.setdefault(r["empid"], {})[r["status"]] = r["n"]
    sum_rows = ""
    for e in employees:
        c = counts.get(e["empid"], {})
        p = c.get("Present", 0)
        a = c.get("Absent", 0)
        h = c.get("Half Day", 0)
        lv = c.get("Leave", 0)
        sum_rows += (
            "<tr><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%d</td>"
            "<td class='num'>%d</td><td class='num'>%d</td><td class='num'>%d</td></tr>"
            % (_esc(e["empid"]), _esc(e["ename"]), p, a, h, lv, p + a + h + lv)
        )
    # Reminder toggle (plain form post, no JavaScript): when ON, a red
    # alert shows on the Dashboard and here until today is fully marked.
    reminder_panel = (
        '<div class="panel"><h3>Attendance Reminder</h3>'
        '<form method="post" action="/attendance">'
        '<input type="hidden" name="form_kind" value="reminder">'
        '<input type="hidden" name="att_date" value="%s">'
        '<input type="hidden" name="month" value="%s">'
        '<label><input type="checkbox" name="reminder" value="1"%s> '
        "Show an alert until today's attendance is marked</label> "
        '<button type="submit" class="btn-small">Save Reminder</button></form>'
        '<p class="hint">When ON, a red alert shows on the Dashboard and on this page '
        "until every employee is marked for today.</p></div>"
        % (
            _esc(att.isoformat()),
            _esc(month_val),
            " checked" if _attendance_reminder_on(db) else "",
        )
    )
    body = """
<h2>Attendance</h2>
<p class="hint">Mark who came to work &mdash; one entry per employee per day. Re-marking a day updates it, never duplicates it.</p>
__REMINDER__
<div class="panel"><h3>Mark Attendance</h3>
  <form method="get" action="/attendance" style="margin-bottom:10px"><input type="hidden" name="month" value="__MONTH__"><label>Date <input type="date" name="att_date" value="__ATT_DATE__"></label> <button type="submit" class="btn-small">Show</button></form>
  __MARK__
</div>
<div class="panel"><h3>Monthly Summary &mdash; __MONTH_LABEL__</h3>
  <form method="get" action="/attendance" style="margin-bottom:10px"><input type="hidden" name="att_date" value="__ATT_DATE__"><label>Month <input type="month" name="month" value="__MONTH__"></label> <button type="submit" class="btn-small">Show</button></form>
  __SUMMARY__
</div>
""" .replace("__ATT_DATE__", att.isoformat()).replace("__MONTH__", month_val) \
        .replace("__MONTH_LABEL__", month_first.strftime("%B %Y")) \
        .replace("__MARK__", (
            '<form method="post" action="/attendance"><input type="hidden" name="att_date" value="%s">'
            '<table><tr><th>Photo</th><th>ID</th><th>Name</th><th>Shift</th><th>Status</th><th>Note</th></tr>%s</table>'
            '<p style="margin-top:10px"><button type="submit">Save Attendance</button></p></form>'
            % (_esc(att.isoformat()), mark_rows)
        ) if employees else "<p class='muted'>No employees yet.</p>") \
        .replace("__SUMMARY__", (
            "<table><tr><th>ID</th><th>Name</th><th class='num'>Present</th><th class='num'>Absent</th>"
            "<th class='num'>Half Day</th><th class='num'>Leave</th><th class='num'>Total Marked</th></tr>%s</table>" % sum_rows
        ) if employees else "<p class='muted'>No employees yet.</p>") \
        .replace("__REMINDER__", reminder_panel)
    return page("Attendance", _attendance_reminder_banner(db) + body, active="attendance")


# ---------------------------------------------------------------------------
# Routes - Customer Orders (tbl_customerorder) + Delivery Details
# ---------------------------------------------------------------------------
@app.route("/orders", methods=["GET", "POST"])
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
    is_customer = current_role() == "customer"
    if is_customer:
        # A customer sees only their own phone's orders.
        ph = _customer_phone()
        rows = [r for r in rows if _norm_phone(r["phone_no"]) == ph]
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
            "links": ([["/invoice/%s" % r["orderno"], "View Invoice"]] if is_customer else
                      [["/invoice/%s" % r["orderno"], "View Invoice"], ["/deliveries", "Track Delivery"]]),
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
    # Product autocomplete data: id + name + stock as JSON for the
    # client-side filter (1000 items is fine). Embedded via __PROD_JSON__
    # after %-formatting so a '%' in a product name cannot break it.
    prod_json = json.dumps([
        {"id": p["p_id"], "name": p["p_name"], "stock": p["qty"]}
        for p in products
    ])
    # Customer-name datalist: quick-pick from known customers, free-text
    # typing still works exactly as before (a new name places the order).
    cust_names = db.execute(
        "SELECT name AS c_name FROM customers "
        "UNION SELECT c_name FROM customer_orders ORDER BY c_name"
    ).fetchall()
    cust_opts = "".join(
        '<option value="%s">' % _esc(n[0]) for n in cust_names
    )
    # Categories for the scan modal's inline quick-add form.
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    order_form = "" if is_customer else """<div class="panel"><h3>New Customer Order</h3>
  <form method="post" action="/orders"><div class="form-grid">
    <div class="field"><label>Customer Name</label><input name="c_name" list="customerList" placeholder="e.g. Rahul Verma" required></div>
    <div class="field"><label>PIN Code</label><input id="pinOrder" inputmode="numeric" maxlength="6" placeholder="e.g. 226001" autocomplete="off"><div id="pinOrderMsg" class="hint"></div></div>
    <div class="field"><label>Address</label><input id="addrOrder" name="address" placeholder="e.g. Aliganj, Lucknow"></div>
    <div class="field"><label>Phone</label><input name="phone_no" placeholder="98765 43210"></div>
    <div class="field prod-field"><label>Product</label><input id="prodSearch" placeholder="Search product by name or code…" autocomplete="off"><input type="hidden" name="p_id" id="prodId" value=""><div id="prodSuggest" class="prod-suggest" style="display:none"></div><div id="prodHint" class="hint"></div></div>
    <div class="field"><label>Scan Barcode</label><div><button type="button" class="btn btn-small" data-scan-open>Scan Barcode</button></div><div id="scanOrderNote" class="hint"></div></div>
    <div class="field"><label>Quantity</label><input name="qty" type="number" min="1" value="1"></div>
    <div class="field"><label>Discount (&#8377;)</label><input name="discount" type="number" step="0.01" min="0" value="0"></div>
  </div><button type="submit">Place Order</button></form>
  <datalist id="customerList">%s</datalist>
<script>
(function () {
  var input = document.getElementById('prodSearch');
  var hid = document.getElementById('prodId');
  var list = document.getElementById('prodSuggest');
  var hint = document.getElementById('prodHint');
  if (!input || !hid || !list) return;
  var PRODS = __PROD_JSON__;
  var picked = '';
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function hide() { list.style.display = 'none'; list.innerHTML = ''; }
  function render(q) {
    q = (q || '').trim().toLowerCase();
    if (!q) { hide(); return; }
    var matches = PRODS.filter(function (p) {
      return p.name.toLowerCase().indexOf(q) !== -1 || p.id.toLowerCase().indexOf(q) !== -1;
    }).slice(0, 8);
    if (!matches.length) {
      list.innerHTML = '<div class="no-match">No product found — naam ya code dobara check karein.</div>';
      list.style.display = 'block';
      return;
    }
    list.innerHTML = matches.map(function (p) {
      return '<button type="button" data-id="' + esc(p.id) + '" data-name="' + esc(p.name) + '">' + esc(p.name) + ' <span class="muted">(stock ' + p.stock + ')</span></button>';
    }).join('');
    list.style.display = 'block';
  }
  input.addEventListener('input', function () {
    if (input.value !== picked) { hid.value = ''; picked = ''; }
    render(input.value);
  });
  list.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-id]');
    if (!b) return;
    hid.value = b.getAttribute('data-id');
    picked = b.getAttribute('data-name');
    input.value = picked;
    hide();
  });
  input.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { hide(); return; }
    if (e.key === 'Enter') {
      var first = list.querySelector('button[data-id]');
      if (first && list.style.display !== 'none') { e.preventDefault(); first.click(); }
    }
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('#prodSuggest') && e.target !== input) { hide(); }
  });
  var form = input.closest('form');
  if (form) {
    form.addEventListener('submit', function (e) {
      if (!hid.value) {
        e.preventDefault();
        if (hint) { hint.textContent = 'Please pick a product from the suggestions.'; }
        input.focus();
      }
    });
  }
})();
</script>
</div>""" % (cust_opts,)
    order_tools = "" if is_customer else (
        '<a class="btn btn-small btn-ghost" href="/orders/export.csv">Export as CSV</a> '
        '<a class="btn btn-small" href="/products">+ New Product</a>'
    )
    body = """
<h2>Customer Orders</h2>
<p class="hint">Sales orders — placing one reduces stock automatically and creates a delivery. Click a row for details.</p>
%s
<div class="panel"><div class="toolbar" style="justify-content:space-between">
  <h3 style="margin:0">Order List</h3>
  <span>%s</span>
</div><table><tr><th>Order</th><th>Customer</th><th>Product</th><th>Price</th><th class='num'>Qty</th><th class='num'>Discount</th><th class='num'>Total</th><th>Ordered</th><th>Delivery</th><th>Status</th><th></th></tr>%s</table></div>
%s
""" % (order_form, order_tools, body_rows if body_rows else "<tr><td colspan='11' class='muted'>No orders yet.</td></tr>", "" if is_customer else scan_ui("orders", "[]", json.dumps([{"id": c["cat_id"], "name": c["cat_name"]} for c in cats])))
    body = body.replace("__PROD_JSON__", prod_json)
    body += PIN_SCRIPT
    return page("Customer Orders", body, active="orders")


# ---------------------------------------------------------------------------
# Routes - Billing (mall-counter POS)
# Mall flow: customer name + phone first, then products go into a cart by
# scan or search (same product twice merges the qty), then Generate Bill.
# Server-side validation mirrors the /orders route and blocks every
# empty/invalid bill (empty cart, missing name, missing/invalid product,
# over-stock, bad discount, bad payment method) -- nothing is created on
# failure. On success one bill = one orderno, one customer_orders row per
# product (discount on the first line), one deliveries row, stock
# decremented per line, and the bill is recorded as paid (payment method
# from the bill, pre-GST taxable amount -- the customer ledger totals are
# pre-GST by design, so the bill balances to zero there). Then the GST
# invoice for that orderno is shown.
# ---------------------------------------------------------------------------
@app.route("/billing", methods=["GET", "POST"])
def billing():
    db = get_db()
    if request.method == "POST":
        c_name = request.form.get("c_name", "").strip()
        phone = request.form.get("phone_no", "").strip() or None
        email = request.form.get("email", "").strip() or None
        email_warn = ""
        if email and not _valid_email(email):
            # Never block a sale over a bad email -- warn and continue.
            email_warn = "That email address looks invalid — the bill was saved without it."
            email = None
        p_ids = request.form.getlist("p_id")
        qtys = request.form.getlist("qty")
        try:
            discount = float(request.form.get("discount", "0") or 0)
        except ValueError:
            discount = 0.0
        method = request.form.get("method", "Cash").strip()
        if not c_name:
            flash("Customer ka naam bharna zaroori hai — pehle naam likhein.", "error")
            return redirect(url_for("billing"))
        if not p_ids:
            flash("Bill khaali hai — pehle koi product scan ya search karke jodein.", "error")
            return redirect(url_for("billing"))
        if len(p_ids) != len(qtys):
            flash("Bill ka data gadbad hai — dobara try karein.", "error")
            return redirect(url_for("billing"))
        # Group by product first: the same product twice in one bill merges
        # into a single line (the cart does this in JS; the server must not
        # trust it -- a crafted post could still send duplicates).
        merged = {}
        order = []
        for pid, q in zip(p_ids, qtys):
            pid = (pid or "").strip()
            try:
                qty = int(q)
            except (TypeError, ValueError):
                flash("Quantity galat hai — dobara try karein.", "error")
                return redirect(url_for("billing"))
            if not pid or qty < 1:
                flash("Bill mein koi product ya quantity galat hai — dobara try karein.", "error")
                return redirect(url_for("billing"))
            if pid not in merged:
                merged[pid] = 0
                order.append(pid)
            merged[pid] += qty
        lines = []
        for pid in order:
            product = db.execute("SELECT * FROM products WHERE p_id=?", (pid,)).fetchone()
            if product is None:
                flash("Product '%s' nahi mila — bill dobara banayein." % pid, "error")
                return redirect(url_for("billing"))
            if merged[pid] > product["qty"]:
                flash("'%s' ka stock kam hai. Available: %d." % (product["p_name"], product["qty"]), "error")
                return redirect(url_for("billing"))
            lines.append((product, merged[pid]))
        subtotal = round(sum(p["sprice"] * q for p, q in lines), 2)
        if discount < 0 or discount > subtotal:
            flash("Discount 0 se %s ke beech hona chahiye." % _rs(subtotal), "error")
            return redirect(url_for("billing"))
        if method not in ("Cash", "UPI", "QR", "Card"):
            flash("Payment method galat hai.", "error")
            return redirect(url_for("billing"))
        # Everything is valid -- create the bill.
        orderno = _next_id(db, "customer_orders", "orderno", "SO-", 3)
        order_date = _today()
        delivery_date = (date.today() + timedelta(days=2)).isoformat()
        existing = db.execute(
            "SELECT * FROM customers WHERE UPPER(name)=UPPER(?)", (c_name,)
        ).fetchone()
        if existing is None:
            db.execute(
                "INSERT INTO customers (name, phone, address, email, created_on) VALUES (?,?,?,?,?)",
                (c_name, phone, None, email, _today()),
            )
        else:
            if phone and not (existing["phone"] or "").strip():
                db.execute("UPDATE customers SET phone=? WHERE id=?", (phone, existing["id"]))
            if email and (existing["email"] or "").strip() != email:
                db.execute("UPDATE customers SET email=? WHERE id=?", (email, existing["id"]))
        for i, (product, qty) in enumerate(lines):
            line_discount = discount if i == 0 else 0.0
            db.execute("UPDATE products SET qty = qty - ? WHERE p_id=?", (qty, product["p_id"]))
            db.execute(
                "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status, discount)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    orderno, c_name, None, phone, product["p_name"], product["sprice"],
                    qty, order_date, delivery_date, "Packed", line_discount,
                ),
            )
            log_stock(db, product["p_id"], product["p_name"], -qty, "Bill %s" % orderno)
        db.execute(
            "INSERT INTO deliveries (id, orderno, c_name, address, delivery_date, status) VALUES (?,?,?,?,?,?)",
            (_next_id(db, "deliveries", "id", "D-", 3), orderno, c_name, None, delivery_date, "Out for delivery"),
        )
        math = _invoice_math_lines([(p["sprice"], q, discount if i == 0 else 0.0) for i, (p, q) in enumerate(lines)])
        db.execute(
            "INSERT INTO payments (c_name, orderno, amount, method, pay_date, note) VALUES (?,?,?,?,?,?)",
            (c_name, orderno, math["taxable"], method, order_date, "Billing %s" % orderno),
        )
        db.commit()
        log_activity(db, "billing", "Bill %s for %s (%d items, %s incl. GST, %s)" % (orderno, c_name, len(lines), _rs(math["total"]), method))
        db.commit()
        # Auto-email the bill: the same PDF mail as the manual
        # Email-invoice button (shared _send_invoice_email). The bill,
        # stock, payment and delivery rows are already committed above,
        # so a failed send can never block or undo the sale -- it is
        # only a warning in the flash + a failed row in the email log.
        to_email = email or _customer_email_by_phone(db, phone)
        email_note = ""
        if to_email:
            if not _email_configured(db):
                email_note = "Bill email ke liye Settings mein Brevo API key ya SMTP details daalein — email abhi setup nahi hai."
            else:
                ok, detail = _send_invoice_email(db, orderno, to_email)
                if ok:
                    email_note = "Bill %s ko email kar diya." % to_email
                elif detail == "pdf":
                    email_note = "Bill ka PDF nahi ban paya — email nahi bheja gaya."
                else:
                    email_note = "Email nahi bhej paye: %s" % detail
        if email_warn:
            flash(email_warn, "error")
        if email_note and email_note.startswith("Email nahi bhej paye"):
            flash("Bill %s ban gaya. Total %s (%s). %s" % (orderno, _rs(math["total"]), method, email_note), "error")
        elif email_note:
            flash("Bill %s ban gaya. Total %s (%s). %s" % (orderno, _rs(math["total"]), method, email_note))
        else:
            flash("Bill %s ban gaya. Total %s (%s)." % (orderno, _rs(math["total"]), method))
        return redirect(url_for("invoice_view", orderno=orderno))
    products = db.execute("SELECT p_id, p_name, qty, sprice FROM products ORDER BY p_name").fetchall()
    # Categories for the scan modal's inline quick-add form.
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    prod_json = json.dumps([
        {"id": p["p_id"], "name": p["p_name"], "stock": p["qty"], "price": p["sprice"]}
        for p in products
    ])
    cust_names = db.execute(
        "SELECT name AS c_name FROM customers "
        "UNION SELECT c_name FROM customer_orders ORDER BY c_name"
    ).fetchall()
    cust_opts = "".join('<option value="%s">' % _esc(n[0]) for n in cust_names)
    # Email prefill: known customers' emails by phone and by name, so
    # typing a known phone/name fills the email box (staff can change it).
    email_by_phone, email_by_name = {}, {}
    for r in db.execute("SELECT name, phone, email FROM customers WHERE email IS NOT NULL AND email != ''").fetchall():
        em = (r["email"] or "").strip()
        if not em:
            continue
        ph = _norm_phone(r["phone"])
        if ph:
            email_by_phone[ph] = em
        email_by_name[(r["name"] or "").strip().lower()] = em
    email_json = json.dumps({"by_phone": email_by_phone, "by_name": email_by_name}).replace("<", "\\u003c")
    upi_json = json.dumps({
        "upi_id": _upi_id(db),
        "shop_name": _shop_name(db),
    }).replace("<", "\\u003c")
    body = """
<h2>Billing</h2>
<p class="hint">Mall counter jaisa bill — pehle customer ka naam + phone, phir products scan ya search karke cart mein jodein, phir Generate Bill dabayein. GST invoice turant ban jayega.</p>
<form method="post" action="/billing" id="billForm">
<div class="panel"><h3>1. Customer</h3>
  <div class="form-grid">
    <div class="field"><label>Customer Name</label><input name="c_name" id="billCustName" list="billCustomerList" placeholder="e.g. Rahul Verma" required></div>
    <div class="field"><label>Phone</label><input name="phone_no" id="billCustPhone" placeholder="e.g. 98765 43210" inputmode="tel"></div>
    <div class="field"><label>Email (optional)</label><input name="email" id="billCustEmail" type="email" placeholder="e.g. rahul@example.com"></div>
  </div>
  <datalist id="billCustomerList">__BILL_CUST_OPTS__</datalist>
</div>
<div class="panel"><h3>2. Add Products</h3>
  <div class="form-grid">
    <div class="field prod-field"><label>Search Product</label><input id="billSearch" placeholder="Naam ya code type karein…" autocomplete="off"><div id="billSuggest" class="prod-suggest" style="display:none"></div><div id="billHint" class="hint"></div></div>
    <div class="field"><label>Scan Barcode</label><div><button type="button" class="btn btn-small" data-scan-open>Scan Barcode</button></div><div id="scanBillNote" class="hint"></div></div>
  </div>
  <table><tr><th>Product</th><th class='num'>Price</th><th class='num'>Qty</th><th class='num'>Line Total</th><th></th></tr><tbody id="billCartBody"></tbody></table>
  <p class="hint" id="billEmptyHint">Cart khaali hai — product search ya scan karke jodein.</p>
</div>
<div class="panel"><h3>3. Bill Summary</h3>
  <dl class="kv">
    <dt>Subtotal</dt><dd id="billSubtotal">₹0.00</dd>
    <dt>Taxable value</dt><dd id="billTaxable">₹0.00</dd>
    <dt>CGST @ 9%</dt><dd id="billCgst">₹0.00</dd>
    <dt>SGST @ 9%</dt><dd id="billSgst">₹0.00</dd>
    <dt><b>Total (incl. GST)</b></dt><dd><b id="billTotal">₹0.00</b></dd>
  </dl>
  <div class="form-grid">
    <div class="field"><label>Discount (₹)</label><input name="discount" id="billDiscount" type="number" step="0.01" min="0" value="0"></div>
    <div class="field"><label>Payment Method</label><select name="method" id="billMethod"><option>Cash</option><option>UPI</option><option>QR</option><option>Card</option></select></div>
  </div>
  <div id="billUpiQrBlock" style="display:none;text-align:center;margin-top:14px;padding:14px;border:1px dashed var(--line);border-radius:12px">
    <div id="billUpiQr" style="display:inline-block"></div>
    <p class="muted" id="billUpiQrText" style="margin:10px 0 0"></p>
  </div>
  <div id="billUpiQrHint" class="hint" style="display:none">UPI ID Settings mein daalein — QR dikhane ke liye.</div>
  <div id="billFormError" class="hint" style="color:#b42318;font-weight:600"></div>
  <button type="submit">Generate Bill</button>
</div>
</form>
__SCAN_UI__
<script>
(function () {
  var PRODS = __BILL_PROD_JSON__;
  var UPI = __BILL_UPI_JSON__;
  var cart = {};
  var searchInput = document.getElementById('billSearch');
  var list = document.getElementById('billSuggest');
  var hint = document.getElementById('billHint');
  var cartBody = document.getElementById('billCartBody');
  var emptyHint = document.getElementById('billEmptyHint');
  var discountInput = document.getElementById('billDiscount');
  var methodSelect = document.getElementById('billMethod');
  var qrBlock = document.getElementById('billUpiQrBlock');
  var qrBox = document.getElementById('billUpiQr');
  var qrText = document.getElementById('billUpiQrText');
  var qrHint = document.getElementById('billUpiQrHint');
  var formError = document.getElementById('billFormError');
  var custName = document.getElementById('billCustName');
  var form = document.getElementById('billForm');
  if (!searchInput || !cartBody || !form) return;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]; }); }
  function rs(n) { return '₹' + Number(n).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2}); }
  function round2(n) { return Math.round(n * 100) / 100; }
  function totals() {
    var subtotal = 0, count = 0;
    Object.keys(cart).forEach(function (code) { var l = cart[code]; subtotal += l.price * l.qty; count += l.qty; });
    subtotal = round2(subtotal);
    var discount = parseFloat(discountInput ? discountInput.value : '0') || 0;
    if (discount < 0) discount = 0;
    if (discount > subtotal) discount = subtotal;
    var taxable = round2(Math.max(subtotal - discount, 0));
    var cgst = round2(taxable * 0.09);
    var sgst = round2(taxable * 0.09);
    var total = round2(taxable + cgst + sgst);
    function set(id, v) { var el = document.getElementById(id); if (el) el.textContent = rs(v); }
    set('billSubtotal', subtotal); set('billTaxable', taxable);
    set('billCgst', cgst); set('billSgst', sgst); set('billTotal', total);
    if (emptyHint) emptyHint.style.display = count ? 'none' : '';
    updateUpiQr(total);
    return { subtotal: subtotal, discount: discount, taxable: taxable, total: total, count: count };
  }
  // UPI payment QR: shown only when method is UPI or QR, a UPI ID is saved
  // and the live total is above 0. QR is the same UPI QR (same upi://pay
  // link, live total) -- a customer scans it and pays; it does NOT verify
  // payment or mark the bill paid. The link carries the CURRENT total
  // (incl. GST, after discount), so every cart/discount/method change
  // re-renders it via totals(). Brevo-style fallback: if the QR lib
  // did not load, show the UPI ID + amount + link as plain text.
  function updateUpiQr(total) {
    if (qrBlock) qrBlock.style.display = 'none';
    if (qrHint) qrHint.style.display = 'none';
    if (!methodSelect || (methodSelect.value !== 'UPI' && methodSelect.value !== 'QR')) return;
    var upiId = (UPI && UPI.upi_id) || '';
    if (!upiId) { if (qrHint) qrHint.style.display = ''; return; }
    if (!(total > 0)) return;
    if (qrBlock) qrBlock.style.display = '';
    var link = 'upi://pay?pa=' + encodeURIComponent(upiId) +
      '&pn=' + encodeURIComponent((UPI && UPI.shop_name) || 'Sales & Inventory') +
      '&am=' + Number(total).toFixed(2) + '&cu=INR';
    if (!window.QRCode) {
      if (qrBox) qrBox.innerHTML = '';
      if (qrText) qrText.textContent = 'Scan karke ' + rs(total) + ' pay karein · UPI ID: ' + upiId + ' · UPI link: ' + link;
      return;
    }
    if (qrText) qrText.textContent = 'Scan karke ' + rs(total) + ' pay karein · UPI ID: ' + upiId;
    if (qrBox) {
      qrBox.innerHTML = '';
      try { new QRCode(qrBox, { text: link, width: 180, height: 180, correctLevel: QRCode.CorrectLevel.M }); } catch (e) {}
    }
  }
  function renderCart() {
    var codes = Object.keys(cart);
    if (!codes.length) { cartBody.innerHTML = ''; totals(); return; }
    cartBody.innerHTML = codes.map(function (code) {
      var l = cart[code];
      return '<tr><td>' + esc(l.name) + '<br><span class="muted">' + esc(l.id) + '</span>' +
        '<input type="hidden" name="p_id" value="' + esc(l.id) + '">' +
        '<input type="hidden" name="qty" value="' + l.qty + '"></td>' +
        '<td class="num">' + rs(l.price) + '</td>' +
        '<td class="num"><span class="bill-qty"><button type="button" class="btn-small" data-dec="' + esc(l.id) + '" aria-label="Decrease quantity">&minus;</button>' +
        '<span class="qty-val">' + l.qty + '</span>' +
        '<button type="button" class="btn-small" data-inc="' + esc(l.id) + '" aria-label="Increase quantity">+</button></span></td>' +
        '<td class="num">' + rs(round2(l.price * l.qty)) + '</td>' +
        '<td><button type="button" class="btn-small btn-danger" data-del="' + esc(l.id) + '">Remove</button></td></tr>';
    }).join('');
    totals();
  }
  function addToCart(p) {
    var price = parseFloat(p.price);
    var stock = parseInt(p.stock, 10);
    if (isNaN(price) || !p.code || !p.name) return;
    if (isNaN(stock)) stock = 0;
    var line = cart[p.code];
    if (line) {
      if (line.qty + 1 > stock) { if (hint) hint.textContent = 'Stock kam hai — ' + p.name + ' ke sirf ' + stock + ' bache hain.'; return; }
      line.qty += 1;
    } else {
      if (stock < 1) { if (hint) hint.textContent = p.name + ' out of stock hai.'; return; }
      cart[p.code] = { id: p.code, name: p.name, price: price, stock: stock, qty: 1 };
    }
    if (hint) hint.textContent = '';
    renderCart();
  }
  window.__billingAddProduct = function (p) {
    addToCart(p);
    var note = document.getElementById('scanBillNote');
    if (note) note.innerHTML = '<b>' + esc(p.name) + '</b> cart mein jud gaya.';
  };
  function hideSuggest() { list.style.display = 'none'; list.innerHTML = ''; }
  function renderSuggest(q) {
    q = (q || '').trim().toLowerCase();
    if (!q) { hideSuggest(); return; }
    var matches = PRODS.filter(function (p) {
      return p.name.toLowerCase().indexOf(q) !== -1 || p.id.toLowerCase().indexOf(q) !== -1;
    }).slice(0, 8);
    if (!matches.length) {
      list.innerHTML = '<div class="no-match">No product found — naam ya code dobara check karein.</div>';
      list.style.display = 'block';
      return;
    }
    list.innerHTML = matches.map(function (p) {
      return '<button type="button" data-id="' + esc(p.id) + '" data-name="' + esc(p.name) + '" data-price="' + p.price + '" data-stock="' + p.stock + '">' + esc(p.name) + ' <span class="muted">(stock ' + p.stock + ')</span></button>';
    }).join('');
    list.style.display = 'block';
  }
  searchInput.addEventListener('input', function () { renderSuggest(searchInput.value); });
  list.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-id]');
    if (!b) return;
    addToCart({ code: b.getAttribute('data-id'), name: b.getAttribute('data-name'), price: b.getAttribute('data-price'), stock: b.getAttribute('data-stock') });
    searchInput.value = '';
    hideSuggest();
    searchInput.focus();
  });
  searchInput.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { hideSuggest(); return; }
    if (e.key === 'Enter') {
      var first = list.querySelector('button[data-id]');
      if (first && list.style.display !== 'none') { e.preventDefault(); first.click(); }
    }
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('#billSuggest') && e.target !== searchInput) { hideSuggest(); }
  });
  cartBody.addEventListener('click', function (e) {
    var inc = e.target.closest('button[data-inc]');
    var dec = e.target.closest('button[data-dec]');
    var del = e.target.closest('button[data-del]');
    var code = inc ? inc.getAttribute('data-inc') : dec ? dec.getAttribute('data-dec') : del ? del.getAttribute('data-del') : null;
    if (!code || !cart[code]) return;
    if (inc) {
      if (cart[code].qty + 1 > cart[code].stock) { if (hint) hint.textContent = 'Stock kam hai — ' + cart[code].name + ' ke sirf ' + cart[code].stock + ' bache hain.'; return; }
      cart[code].qty += 1;
    } else if (dec) {
      cart[code].qty -= 1;
      if (cart[code].qty < 1) delete cart[code];
    } else if (del) {
      delete cart[code];
    }
    renderCart();
  });
  if (discountInput) discountInput.addEventListener('input', function () { totals(); });
  if (methodSelect) methodSelect.addEventListener('change', function () { totals(); });
  form.addEventListener('submit', function (e) {
    var t = totals();
    if (!custName || !custName.value.trim()) {
      e.preventDefault();
      if (formError) formError.textContent = 'Customer ka naam bharna zaroori hai.';
      if (custName) custName.focus();
      return;
    }
    if (!t.count) {
      e.preventDefault();
      if (formError) formError.textContent = 'Bill khaali hai — pehle koi product scan ya search karke jodein.';
      searchInput.focus();
      return;
    }
    if (formError) formError.textContent = '';
  });
  totals();
})();
</script>
<script>
(function () {
  var MAPS = __BILL_EMAIL_JSON__;
  var phoneEl = document.getElementById('billCustPhone');
  var nameEl = document.getElementById('billCustName');
  var emailEl = document.getElementById('billCustEmail');
  if (!phoneEl || !emailEl) return;
  function normPhone(s) { var d = String(s || '').replace(/\\D/g, ''); return d.length > 10 ? d.slice(-10) : d; }
  function fill() {
    if (emailEl.value.trim()) return;
    var byPhone = MAPS.by_phone[normPhone(phoneEl.value)];
    if (byPhone) { emailEl.value = byPhone; return; }
    var byName = MAPS.by_name[(nameEl.value || '').trim().toLowerCase()];
    if (byName) emailEl.value = byName;
  }
  phoneEl.addEventListener('change', fill);
  phoneEl.addEventListener('blur', fill);
  if (nameEl) nameEl.addEventListener('change', fill);
})();
</script>
"""
    body = body.replace("__BILL_CUST_OPTS__", cust_opts)
    body = body.replace("__BILL_EMAIL_JSON__", email_json)
    body = body.replace("__BILL_UPI_JSON__", upi_json)
    body = body.replace("__SCAN_UI__", scan_ui("billing", "[]", json.dumps([{"id": c["cat_id"], "name": c["cat_name"]} for c in cats])))
    body = body.replace("__BILL_PROD_JSON__", prod_json)
    return page("Billing", body, active="billing")


# ---------------------------------------------------------------------------
# Routes - Supplier Orders (tbl_sorder)
# ---------------------------------------------------------------------------
@app.route("/supplier-orders")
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
        nxt = request.form.get("next", "")
        if nxt in ("/reorder",):
            return redirect(nxt)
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
    # One bill = one orderno, one customer_orders row per product line.
    # A single-product order has exactly one row, so its math and layout
    # are identical to before.
    rows = db.execute(
        "SELECT * FROM customer_orders WHERE orderno=? ORDER BY id", (orderno,)
    ).fetchall()
    if not rows:
        return None
    order = rows[0]
    math = _invoice_math_lines([(r["price"], r["qty"], r["discount"] or 0) for r in rows])
    return {"order": order, "lines": rows, "math": math, "inv_no": _invoice_no(orderno, order["order_date"])}


def _invoice_html(data, upi_id="", shop_name=""):
    o = data["order"]
    m = data["math"]
    if upi_id:
        upi_link = "upi://pay?pa=%s&pn=%s&am=%.2f&cu=INR" % (
            urllib.parse.quote(upi_id, safe=""),
            urllib.parse.quote(shop_name or "Sales & Inventory", safe=""),
            m["total"],
        )
        qr_block = """
  <div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap;margin-top:18px;padding:14px;border:1px dashed var(--line);border-radius:12px">
    <div class="qr-lg" data-value="__UPI_LINK__"></div>
    <div><b>Pay via UPI</b><br><span class="muted">Scan the QR with any UPI app, or pay to</span><br><b>__UPI_ID__</b><br><span class="muted">Amount: __TOTAL__ &middot; __SHOP__</span><br><span class="muted">UPI link: __UPI_LINK_TXT__</span></div>
  </div>
""".replace("__UPI_LINK__", _esc(upi_link)).replace("__UPI_ID__", _esc(upi_id)).replace(
            "__TOTAL__", _rs(m["total"])).replace("__SHOP__", _esc(shop_name or "Sales & Inventory")).replace(
            "__UPI_LINK_TXT__", _esc(upi_link))
    else:
        qr_block = '<p class="muted">Pay via UPI — <a href="/settings">add your UPI ID in Settings</a> to show a payment QR code on invoices.</p>'
    if len(data["lines"]) == 1:
        wa_text = urllib.parse.quote(
            "Invoice %s | %s | %s x %d = %s (incl. GST). Thank you for shopping with us!"
            % (data["inv_no"], o["c_name"], o["p_name"], o["qty"], _rs(m["total"]))
        )
    else:
        wa_text = urllib.parse.quote(
            "Invoice %s | %s | %d items = %s (incl. GST). Thank you for shopping with us!"
            % (data["inv_no"], o["c_name"], len(data["lines"]), _rs(m["total"]))
        )
    rows_html = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%d</td><td class='num'>%s</td></tr>"
        % (_esc(r["p_name"]), _rs(r["price"]), r["qty"], _rs(r["price"] * r["qty"]))
        for r in data["lines"]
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
  __ROWS__</table>
  <dl class="kv" style="margin-top:16px">
    <dt>Subtotal</dt><dd>__SUBTOTAL__</dd>
    <dt>Discount</dt><dd>&minus; __DISCOUNT__</dd>
    <dt>Taxable value</dt><dd>__TAXABLE__</dd>
    <dt>CGST @ 9%</dt><dd>__CGST__</dd>
    <dt>SGST @ 9%</dt><dd>__SGST__</dd>
    <dt><b>Total (incl. GST)</b></dt><dd><b>__TOTAL__</b></dd>
  </dl>
  <p class="muted">GST 18% (CGST 9% + SGST 9%, intra-state). Prices are exclusive of GST. This is a demo invoice generated from the shop's own order data.</p>
  __QR__
  <div class="toolbar no-print">
    <button type="button" onclick="window.print()">Print Invoice</button>
    <a class="btn" href="/invoice/__ORDERNO__/pdf">Download PDF</a>
    <a class="btn btn-ghost" href="https://wa.me/?text=__WA__" target="_blank" rel="noopener">Share on WhatsApp</a>
    <a class="btn btn-ghost" href="/returns?order=__ORDERNO__">Return Items</a>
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
            .replace("__ROWS__", rows_html)
            .replace("__SUBTOTAL__", _rs(m["subtotal"]))
            .replace("__DISCOUNT__", _rs(m["discount"]))
            .replace("__TAXABLE__", _rs(m["taxable"]))
            .replace("__CGST__", _rs(m["cgst"]))
            .replace("__SGST__", _rs(m["sgst"]))
            .replace("__TOTAL__", _rs(m["total"]))
            .replace("__QR__", qr_block)
            .replace("__WA__", wa_text))


@app.route("/invoices")
def invoices():
    db = get_db()
    rows = _customer_orders(db)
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
def invoice_view(orderno):
    db = get_db()
    data = _invoice_data(db, orderno)
    if data is None:
        flash("Order not found.", "error")
        return redirect(url_for("invoices"))
    if current_role() == "customer" and not _order_is_mine(data["order"]["phone_no"]):
        flash("That bill is not yours.", "error")
        return redirect(url_for("home"))
    return page("Invoice " + data["inv_no"],
                _invoice_html(data, _upi_id(db), _shop_name(db))
                + _invoice_email_form(db, data),
                active="invoices")


@app.route("/invoice/<orderno>/pdf")
def invoice_pdf(orderno):
    db = get_db()
    data = _invoice_data(db, orderno)
    if data is None:
        flash("Order not found.", "error")
        return redirect(url_for("invoices"))
    if current_role() == "customer" and not _order_is_mine(data["order"]["phone_no"]):
        flash("That bill is not yours.", "error")
        return redirect(url_for("home"))
    pdf = _invoice_pdf_bytes(db, data)
    if pdf is None:
        flash("PDF engine (WeasyPrint) is not installed on this server — use Print, then Save as PDF.", "error")
        return redirect(url_for("invoice_view", orderno=orderno))
    return app.response_class(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="%s.pdf"' % data["inv_no"]},
    )


def _invoice_email_form(db, data):
    """Email-invoice panel shown under the invoice (never inside the
    PDF -- the PDF is built from _invoice_html alone). Customers get a
    locked To (their own stored address); staff/admin get an editable
    one prefilled with the customer's saved email."""
    o = data["order"]
    if not _email_configured(db):
        return ('<div class="panel"><h3>Email Invoice</h3>'
                '<p class="hint">Set up email in Settings first — add the Brevo API key or the SMTP details, then invoices can be emailed from here.</p></div>')
    saved = _customer_email_by_phone(db, o["phone_no"])
    if current_role() == "customer":
        if not saved:
            return ('<div class="panel"><h3>Email Invoice</h3>'
                    '<p class="hint">Add your email on your <a href="/profile">Profile</a> page first, then you can email this invoice to yourself.</p></div>')
        to_field = '<input name="email" value="%s" readonly>' % _esc(saved)
    else:
        to_field = '<input name="email" value="%s" placeholder="customer@example.com">' % _esc(saved)
    return """
<div class="panel"><h3>Email Invoice</h3>
  <form method="post" action="/invoice/__ORDERNO__/email"><div class="form-grid">
    <div class="field"><label>Send to</label>__TO__</div>
  </div><p class="hint">The invoice PDF is attached. The customer's saved email is filled in — change it here if they gave a new one.</p>
  <button type="submit">Email Invoice</button></form>
</div>
""".replace("__ORDERNO__", _esc(o["orderno"])).replace("__TO__", to_field)


def _send_invoice_email(db, orderno, to_email):
    """Build + send the invoice PDF mail for an order -- the one code
    path for both the manual Email-invoice button and the automatic
    mail on Generate Bill. Returns (ok, detail): ok False with detail
    "pdf" when the PDF engine is unavailable (no send attempted,
    nothing logged); every attempted send is logged in email_log
    (sent/failed). Never raises for a send failure."""
    data = _invoice_data(db, orderno)
    if data is None:
        return False, "Order not found."
    o = data["order"]
    m = data["math"]
    shop_name = _shop_name(db)
    pdf = _invoice_pdf_bytes(db, data)
    if pdf is None:
        return False, "pdf"
    subject = "Invoice %s — %s" % (data["inv_no"], shop_name)
    upi = _upi_id(db)
    html = (
        "<p>Namaste %s,</p>"
        "<p>Your invoice <b>%s</b> for order <b>%s</b> (%s) is attached.</p>"
        "<p>Total (incl. GST): <b>%s</b></p>"
        "%s"
        "<p>Thank you for shopping with us!</p>"
        "<p>— %s</p>"
        % (_esc(o["c_name"]), data["inv_no"], _esc(o["orderno"]), _fmt_date(o["order_date"]),
           _rs(m["total"]),
           ("<p>Pay by UPI: %s</p>" % _esc(upi)) if upi else "",
           _esc(shop_name))
    )
    text = (
        "Namaste %s,\n\nYour invoice %s for order %s (%s) is attached.\n"
        "Total (incl. GST): %s\n%s\nThank you for shopping with us!\n— %s\n"
        % (o["c_name"], data["inv_no"], o["orderno"], _fmt_date(o["order_date"]),
           _rs(m["total"]),
           ("Pay by UPI: %s\n" % upi) if upi else "",
           shop_name)
    )
    ok, detail = _send_email(db, to_email=to_email, to_name=o["c_name"], subject=subject,
                             html=html, text=text,
                             attachment=("%s.pdf" % data["inv_no"], pdf, "application/pdf"))
    _log_email(db, "invoice", to_email, subject, o["orderno"], "sent" if ok else "failed", detail)
    return ok, detail


@app.route("/invoice/<orderno>/email", methods=["POST"])
def invoice_email(orderno):
    db = get_db()
    data = _invoice_data(db, orderno)
    if data is None:
        flash("Order not found.", "error")
        return redirect(url_for("invoices"))
    if current_role() == "customer" and not _order_is_mine(data["order"]["phone_no"]):
        flash("That bill is not yours.", "error")
        return redirect(url_for("home"))
    o = data["order"]
    if not _email_configured(db):
        flash("Email is not set up yet — ask the admin to add the Brevo API key or the SMTP details in Settings first.", "error")
        return redirect(url_for("invoice_view", orderno=orderno))
    saved = _customer_email_by_phone(db, o["phone_no"])
    if current_role() == "customer":
        # A customer may only mail their own bill to their own stored
        # address -- never to an address they type in.
        to_email = saved
        if not to_email:
            flash("Add your email on your Profile page first, then email the invoice.", "error")
            return redirect(url_for("invoice_view", orderno=orderno))
    else:
        to_email = request.form.get("email", "").strip() or saved
        if not _valid_email(to_email):
            flash("No email address for this customer — type one in the box first.", "error")
            return redirect(url_for("invoice_view", orderno=orderno))
    ok, detail = _send_invoice_email(db, orderno, to_email)
    if not ok and detail == "pdf":
        flash("PDF engine (WeasyPrint) is not installed on this server — use Print, then Save as PDF.", "error")
    elif ok:
        flash("Invoice emailed to %s." % to_email)
    else:
        flash("Could not email the invoice: %s" % detail, "error")
    return redirect(url_for("invoice_view", orderno=orderno))


# ---------------------------------------------------------------------------
# Email (Dec 2026) -- invoice PDFs + offer broadcasts.
# Two transports, stdlib only, no new dependency. Credentials live in
# Settings (never in code, never logged, never rendered in full).
# BREVO FIRST: Render's free tier blocks outbound SMTP (ports 25/465/587
# all fail with [Errno 101] Network is unreachable, confirmed live 2 Dec
# 2026), so mail goes out through Brevo's HTTPS API (api.brevo.com, port
# 443) whenever a Brevo API key is set. SMTP stays as a fallback for
# servers where it works, tried only when no Brevo key is set.
# ---------------------------------------------------------------------------
BREVO_API_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TIMEOUT = 15  # HTTPS API call; well under gunicorn's worker timeout.
SMTP_TIMEOUT = 10  # Must stay well under gunicorn's 30s worker timeout
# (render.yaml startCommand has no --timeout, so the default 30s
# applies): a blocked SMTP connect used to hang the full 30s and the
# worker was killed -> "Internal Server Error" on Email invoice.
# At 10s the send fails fast with a clear message instead.
EMAIL_BROADCAST_CAP = 100


def _valid_email(addr):
    """Loose check: must contain @ and no spaces. Anything stricter
    would block real shop customers with unusual addresses."""
    addr = (addr or "").strip()
    return bool(addr) and "@" in addr and " " not in addr and len(addr) >= 3


# Env-backed shop settings -- survive Render deploys. The SQLite DB
# lives inside the container and is wiped on every deploy (no
# persistent disk), so values the owner must not re-enter live in
# Render env vars instead. Precedence: a non-empty env var wins over
# the DB setting; an absent/empty env var falls back to the DB value.
# Read lazily (at call time, not import) so tests can patch os.environ.
ENV_SETTINGS = {
    "brevo_api_key": "BREVO_API_KEY",
    "smtp_host": "SMTP_HOST",
    "smtp_port": "SMTP_PORT",
    "smtp_user": "SMTP_USER",
    "smtp_password": "SMTP_PASSWORD",
    "smtp_security": "SMTP_SECURITY",
    "smtp_sender": "SMTP_SENDER",
    "smtp_sender_name": "SMTP_SENDER_NAME",
    "upi_id": "UPI_ID",
    "shop_name": "SHOP_NAME",
}


def _env_value(env_name):
    """A Render env var, stripped; "" when absent or empty."""
    return os.environ.get(env_name, "").strip()


def _env_set(key):
    """True when the env var backing this DB setting is set (non-empty)."""
    env_name = ENV_SETTINGS.get(key)
    return bool(env_name and _env_value(env_name))


def _env_note(key):
    """'(set via environment)' label fragment for a Settings field."""
    return '<span class="muted">(set via environment)</span>' if _env_set(key) else ""


def _env_attrs(key):
    """'disabled' for a Settings input whose value comes from env."""
    return "disabled" if _env_set(key) else ""


def _setting(db, key, default=""):
    """Env-backed setting: env var wins, DB setting is the fallback."""
    env_name = ENV_SETTINGS.get(key)
    if env_name:
        val = _env_value(env_name)
        if val:
            return val
    return get_setting(db, key, default)


def _shop_name(db):
    """Effective shop name (env SHOP_NAME wins over the DB setting)."""
    return _setting(db, "shop_name", "Sales & Inventory") or "Sales & Inventory"


def _upi_id(db):
    """Effective UPI ID (env UPI_ID wins over the DB setting)."""
    return _setting(db, "upi_id")


def _smtp_config(db):
    """(host, port, user, password, security, sender, sender_name)."""
    host = _setting(db, "smtp_host", "smtp.gmail.com")
    try:
        port = int(_setting(db, "smtp_port", "587") or 587)
    except ValueError:
        port = 587
    user = _setting(db, "smtp_user")
    password = _setting(db, "smtp_password")
    security = _setting(db, "smtp_security", "starttls")
    if security not in ("starttls", "ssl"):
        security = "starttls"
    sender = _setting(db, "smtp_sender")
    name = _setting(db, "smtp_sender_name") or _shop_name(db)
    return host, port, user, password, security, sender, name


def _smtp_configured(db):
    host, _port, user, password, _sec, sender, _name = _smtp_config(db)
    return bool(host and user and password and sender)


def _brevo_config(db):
    """(api_key, sender, sender_name) for Brevo. The sender is the
    Gmail the owner verified in Brevo: the SMTP sender field when set,
    else the SMTP user. Brevo needs no SMTP host/port/password.
    Sender resolution: SMTP_SENDER env, else smtp_sender DB, else
    SMTP_USER env, else smtp_user DB."""
    key = _setting(db, "brevo_api_key")
    sender = _setting(db, "smtp_sender") or _setting(db, "smtp_user")
    name = _setting(db, "smtp_sender_name") or _shop_name(db)
    return key, sender, name


def _brevo_configured(db):
    key, sender, _name = _brevo_config(db)
    return bool(key and sender and _valid_email(sender))


def _email_configured(db):
    """True when any send path is usable: Brevo key + sender, or SMTP."""
    return _brevo_configured(db) or _smtp_configured(db)


def _customer_email_by_phone(db, phone_no):
    """Canonical address for a customer: customers.email looked up by
    the (normalised) phone number. Returns "" when none is stored --
    the caller must then refuse gracefully, never guess an address."""
    ph = _norm_phone(phone_no)
    if not ph:
        return ""
    for r in db.execute("SELECT phone, email FROM customers WHERE email IS NOT NULL AND email != ''").fetchall():
        if _norm_phone(r["phone"]) == ph:
            return (r["email"] or "").strip()
    return ""


def _save_customer_email(db, name, phone, email):
    """Upsert customers.email for a person, matched by normalised phone
    first (the identity that links accounts to orders), else by name."""
    ph = _norm_phone(phone)
    target = None
    if ph:
        for r in db.execute("SELECT id, phone FROM customers WHERE phone IS NOT NULL").fetchall():
            if _norm_phone(r["phone"]) == ph:
                target = r["id"]
                break
    if target is None and name:
        row = db.execute("SELECT id FROM customers WHERE UPPER(name)=UPPER(?)", (name,)).fetchone()
        target = row["id"] if row else None
    if target is not None:
        db.execute("UPDATE customers SET email=? WHERE id=?", (email, target))
    else:
        db.execute(
            "INSERT INTO customers (name, phone, address, email, created_on) VALUES (?,?,?,?,?)",
            (name, phone or None, None, email, _today()),
        )
    db.commit()


def _invoice_pdf_bytes(db, data):
    """Invoice PDF bytes with the existing builder, or None when the
    PDF engine is unavailable. Shared by the download route and email."""
    try:
        from weasyprint import HTML
    except Exception:
        return None
    # Note: WeasyPrint runs no JavaScript, so the UPI QR image itself does
    # not render in the PDF -- the PDF carries the UPI ID, amount and the
    # full upi:// link as text instead. The scannable QR is on the web invoice.
    return HTML(string=_invoice_html(data, _upi_id(db), _shop_name(db))).write_pdf()


def _build_email(*, sender, sender_name, to_email, to_name, subject, html, text=None, attachment=None):
    """One EmailMessage. attachment is (filename, bytes, mimetype)."""
    msg = EmailMessage()
    msg["From"] = Address(display_name=sender_name or "", addr_spec=sender)
    msg["To"] = Address(display_name=to_name or "", addr_spec=to_email)
    msg["Subject"] = subject
    if text:
        msg.set_content(text)
        msg.add_alternative(html, subtype="html")
    else:
        msg.set_content(html, subtype="html")
    if attachment is not None:
        filename, data, mimetype = attachment
        maintype, _, subtype = (mimetype or "application/octet-stream").partition("/")
        msg.add_attachment(data, maintype=maintype or "application",
                           subtype=subtype or "octet-stream", filename=filename)
    return msg


def _smtp_send_many(db, messages):
    """Send several EmailMessages over one SMTP connection (one login
    for the whole broadcast). Returns a list of (ok, detail) aligned
    with messages. Never raises: a failed send is a flash message + a
    'failed' log row, never a 500."""
    host, port, user, password, security, _sender, _name = _smtp_config(db)
    if not (host and user and password):
        return [(False, "Email is not set up yet — add the SMTP details in Settings first")] * len(messages)
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=SMTP_TIMEOUT)
        else:
            server = smtplib.SMTP(host, port, timeout=SMTP_TIMEOUT)
        try:
            server.ehlo()
            if security == "starttls":
                server.starttls()
                server.ehlo()
            server.login(user, password)
            results = []
            for msg in messages:
                try:
                    server.send_message(msg)
                    results.append((True, "Sent via %s:%d" % (host, port)))
                except smtplib.SMTPException as e:
                    results.append((False, "SMTP error: %s" % str(e)[:300]))
                except Exception as e:
                    results.append((False, "Send failed: %s" % str(e)[:200]))
            return results
        finally:
            try:
                server.quit()
            except Exception:
                pass
    except smtplib.SMTPException as e:
        return [(False, "SMTP error from %s:%d: %s" % (host, port, str(e)[:300]))] * len(messages)
    except Exception as e:
        return [(False, "Could not reach the mail server %s:%d: %s" % (host, port, str(e)[:200]))] * len(messages)


def _smtp_send(db, msg):
    """Send one EmailMessage. Returns (ok, detail)."""
    return _smtp_send_many(db, [msg])[0]


def _send_brevo(db, msg_dict):
    """Send one mail via Brevo's HTTPS API (POST api.brevo.com).
    msg_dict: to_email, to_name, subject, html, text (optional),
    attachment (optional (filename, bytes, mimetype)). Returns
    (ok, detail). Never raises: every failure is a graceful
    (False, detail) like the SMTP path, and the caller logs it.
    The API key is never put in a log line or a detail string."""
    key, sender, sender_name = _brevo_config(db)
    if not (key and sender):
        return False, "Brevo is not set up yet — add the Brevo API key in Settings first"
    # Brevo rejects an empty-string name ("name is missing in to") but
    # accepts the key omitted entirely -- so only include a name when
    # it is non-empty (test emails carry no recipient name).
    sender_entry = {"email": sender}
    if sender_name:
        sender_entry["name"] = sender_name
    to_entry = {"email": msg_dict["to_email"]}
    if msg_dict.get("to_name"):
        to_entry["name"] = msg_dict["to_name"]
    payload = {
        "sender": sender_entry,
        "to": [to_entry],
        "subject": msg_dict["subject"],
        "htmlContent": msg_dict["html"],
    }
    if msg_dict.get("text"):
        payload["textContent"] = msg_dict["text"]
    attachment = msg_dict.get("attachment")
    if attachment is not None:
        filename, data, _mimetype = attachment
        payload["attachment"] = [{"content": base64.b64encode(data).decode("ascii"),
                                  "name": filename}]
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(BREVO_API_URL, data=body, method="POST")
    req.add_header("api-key", key)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=BREVO_TIMEOUT) as resp:
            status = resp.getcode()
            resp_body = resp.read()
        if 200 <= status < 300:
            return True, "Sent via Brevo"
        return False, "Brevo error %d: %s" % (status, resp_body.decode("utf-8", "replace")[:300])
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8", "replace")
        except Exception:
            err_body = ""
        return False, "Brevo error %d: %s" % (e.code, err_body[:300])
    except Exception as e:
        return False, "Could not reach Brevo: %s" % str(e)[:200]


def _send_email(db, *, to_email, to_name, subject, html, text=None, attachment=None):
    """Send one mail to one address. Returns (ok, detail).
    Brevo (HTTPS API) is tried first when its key is set -- Render
    blocks outbound SMTP -- otherwise the SMTP path is used unchanged."""
    if _brevo_configured(db):
        return _send_brevo(db, {
            "to_email": to_email, "to_name": to_name, "subject": subject,
            "html": html, "text": text, "attachment": attachment,
        })
    _host, _port, _user, _pw, _sec, sender, sender_name = _smtp_config(db)
    if not _smtp_configured(db):
        return False, "Email is not set up yet — add the Brevo API key or the SMTP details in Settings first"
    msg = _build_email(sender=sender, sender_name=sender_name, to_email=to_email,
                       to_name=to_name, subject=subject, html=html, text=text,
                       attachment=attachment)
    return _smtp_send(db, msg)


def _log_email(db, kind, to_email, subject, orderno, status, detail):
    """One row per recipient in the email log (admins can review it)."""
    u = current_user()
    db.execute(
        "INSERT INTO email_log (kind, to_email, subject, orderno, sent_by, status, detail, created_on)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (kind, to_email, subject, orderno,
         u["name"] if u else "system", status, (detail or "")[:500], _today()),
    )
    db.commit()


# ---------------------------------------------------------------------------
# Enterprise routes - Returns & Refunds
# ---------------------------------------------------------------------------
# Preset return reasons shown as radio options (first 6 visible, the rest
# behind "Show more"). "Other" reveals a free-text box; the stored value is
# always the chosen reason (or the typed text for Other).
RETURN_REASONS = [
    "Damaged product",
    "Wrong item delivered",
    "Defective / not working",
    "Changed mind",
    "Size / fit issue",
    "Quality not as expected",
    "Not as described",
    "Late delivery",
    "Missing parts / accessories",
    "Expired / near expiry",
    "Duplicate order",
    "Other",
]


@app.route("/returns", methods=["GET", "POST"])
def returns():
    db = get_db()
    if request.method == "POST":
        orderno = request.form.get("orderno", "").strip()
        reason = request.form.get("reason", "").strip()
        if reason == "Other":
            reason = request.form.get("reason_other", "").strip() or "Other"
        reason = reason or "Customer return"
        try:
            qty = int(request.form.get("qty", "0"))
        except ValueError:
            flash("Quantity must be a whole number.", "error")
            return redirect(url_for("returns", order=orderno))
        order = db.execute("SELECT * FROM customer_orders WHERE orderno=?", (orderno,)).fetchone()
        if order is None:
            flash("Choose a valid order.", "error")
            return redirect(url_for("returns"))
        already = db.execute(
            "SELECT COALESCE(SUM(qty),0) FROM returns WHERE orderno=?", (orderno,)
        ).fetchone()[0]
        if qty <= 0 or qty > order["qty"] - already:
            flash("Quantity must be between 1 and %d (ordered %d, already returned %d)."
                  % (order["qty"] - already, order["qty"], already), "error")
            return redirect(url_for("returns", order=orderno))
        product = db.execute("SELECT * FROM products WHERE p_name=?", (order["p_name"],)).fetchone()
        # Refund = unit price x qty less the proportional share of the
        # order discount, so the refund matches what the customer paid.
        refund = round(order["price"] * qty - (order["discount"] or 0) * qty / order["qty"], 2)
        db.execute(
            "INSERT INTO returns (orderno, p_name, qty, reason, refund, return_date, by_name)"
            " VALUES (?,?,?,?,?,?,?)",
            (orderno, order["p_name"], qty, reason, refund, _today(),
             current_user()["name"] if current_user() else "system"),
        )
        if product is not None:
            db.execute("UPDATE products SET qty = qty + ? WHERE p_id=?", (qty, product["p_id"]))
            log_stock(db, product["p_id"], product["p_name"], qty, "Return %s" % orderno)
        db.commit()
        log_activity(db, "return", "Return %s: %d x %s, refund %s (%s)" % (orderno, qty, order["p_name"], _rs(refund), reason))
        db.commit()
        flash("Return recorded. Refund %s. Stock +%d." % (_rs(refund), qty))
        return redirect(url_for("returns"))
    sel_order = request.args.get("order", "").strip()
    orders = db.execute("SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC").fetchall()
    rows = db.execute(
        "SELECT r.*, c.c_name FROM returns r LEFT JOIN customer_orders c ON c.orderno = r.orderno"
        " ORDER BY r.id DESC"
    ).fetchall()
    can_del = can_delete()
    body_rows = ""
    for r in rows:
        del_btn = (
            "<form method='post' action='/returns/delete/%d' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this return? Stock will be reduced back.')\">Delete</button>"
            "</form>" % r["id"]
        ) if can_del else ""
        body_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d</td><td>%s</td>"
            "<td class='num'>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (_esc(r["orderno"]), _esc(r["c_name"] or "-"), _esc(r["p_name"]), r["qty"],
               _esc(r["reason"] or "-"), _rs(r["refund"]), _fmt_date(r["return_date"]),
               _esc(r["by_name"] or "-"), del_btn)
        )
    order_opts = "".join(
        '<option value="%s"%s>%s — %s (%s x %d)</option>'
        % (_esc(o["orderno"]), " selected" if o["orderno"] == sel_order else "",
           _esc(o["orderno"]), _esc(o["c_name"]), _esc(o["p_name"]), o["qty"])
        for o in orders
    )
    def _reason_radio(r, required=False):
        return ('<label><input type="radio" name="reason" value="%s"%s>%s</label>'
                % (_esc(r), " required" if required else "", _esc(r)))
    reason_first = "".join(_reason_radio(r, required=(i == 0))
                           for i, r in enumerate(RETURN_REASONS[:6]))
    reason_more = "".join(_reason_radio(r) for r in RETURN_REASONS[6:])
    body = """
<h2>Returns &amp; Refunds</h2>
<p class="hint">Returned items go back into stock and the refund is recorded. Staff can record returns; only an admin can delete a return record.</p>
<div class="panel"><h3>Record a Return</h3>
  <form method="post" action="/returns"><div class="form-grid">
    <div class="field"><label>Order</label><select name="orderno">%s</select></div>
    <div class="field"><label>Quantity to Return</label><input name="qty" type="number" min="1" value="1"></div>
  </div>
  <div class="field" onchange="document.getElementById('reasonOther').hidden=!document.querySelector('input[name=reason][value=Other]').checked;"><label>Reason</label>
    <div class="reason-grid">%s</div>
    <div class="reason-grid" id="reasonMore" hidden>%s</div>
    <button type="button" class="btn-small btn-ghost" data-more="Show more" data-less="Show less" onclick="var m=document.getElementById('reasonMore');m.hidden=!m.hidden;this.textContent=m.hidden?this.dataset.more:this.dataset.less;">Show more</button>
    <input name="reason_other" id="reasonOther" placeholder="Specify reason" hidden style="margin-top:10px">
  </div><p class="hint">Refund is calculated automatically: unit price x qty, less the proportional share of the order discount.</p>
  <button type="submit">Record Return</button></form>
</div>
<div class="panel"><table><tr><th>Order</th><th>Customer</th><th>Product</th><th class='num'>Qty</th><th>Reason</th><th class='num'>Refund</th><th>Date</th><th>By</th><th></th></tr>%s</table></div>
""" % (order_opts, reason_first, reason_more, body_rows if body_rows else "<tr><td colspan='9' class='muted'>No returns recorded yet.</td></tr>")
    return page("Returns & Refunds", body, active="returns")


@app.route("/returns/delete/<int:rid>", methods=["POST"])
@admin_required
def delete_return(rid):
    db = get_db()
    r = db.execute("SELECT * FROM returns WHERE id=?", (rid,)).fetchone()
    if r is None:
        flash("Return not found.", "error")
        return redirect(url_for("returns"))
    product = db.execute("SELECT * FROM products WHERE p_name=?", (r["p_name"],)).fetchone()
    if product is not None and product["qty"] < r["qty"]:
        flash("Cannot delete this return — only %d in stock, need %d to reverse it."
              % (product["qty"], r["qty"]), "error")
        return redirect(url_for("returns"))
    if product is not None:
        db.execute("UPDATE products SET qty = qty - ? WHERE p_id=?", (r["qty"], product["p_id"]))
        log_stock(db, product["p_id"], product["p_name"], -r["qty"], "Return %d deleted" % rid)
    db.execute("DELETE FROM returns WHERE id=?", (rid,))
    db.commit()
    log_activity(db, "return-delete", "Deleted return %d (%s, %d x %s)" % (rid, r["orderno"], r["qty"], r["p_name"]))
    db.commit()
    flash("Return record deleted; stock reduced back.")
    return redirect(url_for("returns"))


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
        shop_exp = db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM expenses"
            " WHERE exp_date >= ? AND exp_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        n = db.execute(
            "SELECT COUNT(*) FROM customer_orders WHERE order_date >= ? AND order_date < ?",
            (lo.isoformat(), hi.isoformat()),
        ).fetchone()[0]
        months.append({"label": lo.strftime("%b %Y"), "revenue": rev, "cost": cost,
                       "profit": rev - cost, "expenses": exp, "orders": n,
                       "shop_exp": shop_exp, "net_profit": rev - cost - shop_exp})
    return months


@app.route("/reports")
def reports():
    db = get_db()
    months = _monthly_pnl(db)
    revenue = sum(m["revenue"] for m in months)
    cost = sum(m["cost"] for m in months)
    profit = revenue - cost
    expenses = sum(m["expenses"] for m in months)
    shop_exp = sum(m["shop_exp"] for m in months)
    net_profit = revenue - cost - shop_exp
    best = db.execute(
        "SELECT p_name, SUM(qty) AS units, SUM(price*qty - COALESCE(discount,0)) AS rev"
        " FROM customer_orders GROUP BY p_name ORDER BY units DESC, rev DESC LIMIT 5"
    ).fetchall()
    pnl_rows = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%d</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["cost"]), _rs(m["profit"]), _rs(m["expenses"]),
           _rs(m["shop_exp"]), _rs(m["net_profit"]), m["orders"])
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
  <div class="card c3"><div class="num">__SHOPEXP__</div><div class="lbl">Shop Expenses</div><div class="cap">Rent, bills, salary — recorded, last 6 months</div></div>
  <div class="card c4"><div class="num">__NETPROFIT__</div><div class="lbl">Net Profit</div><div class="cap">Revenue minus cost and shop expenses</div></div>
</div>
<div class="panel"><h3>Profit &amp; Loss — Monthly</h3>
<p class="hint">Gross profit is revenue minus cost price. Net profit also subtracts recorded shop expenses. Purchases (stock bought) are shown separately.</p>
<table><tr><th>Month</th><th class='num'>Revenue</th><th class='num'>Cost</th><th class='num'>Gross Profit</th><th class='num'>Purchases</th><th class='num'>Shop Exp.</th><th class='num'>Net Profit</th><th class='num'>Orders</th></tr>__PNL__</table></div>
<div class="charts">
  <div class="panel chart-panel"><h3>Monthly Sales Comparison</h3><div class="chart-wrap"><canvas id="chartMonthly" width="520" height="250">__MONTHLY_FB__</canvas></div></div>
  <div class="panel chart-panel"><h3>Purchase vs Sales</h3><div class="chart-wrap"><canvas id="chartPvS" width="520" height="250">__PVS_FB__</canvas></div></div>
</div>
<div class="panel"><h3>Best-Selling Products</h3><table><tr><th>Product</th><th class='num'>Units Sold</th><th class='num'>Revenue</th></tr>__BEST__</table></div>
<div class="panel"><h3>Cash Book</h3><p class="hint">Cash in from delivered orders and recorded payments; cash out from purchases and recorded shop expenses. Net is revenue minus purchases and shop expenses for the period.</p>
<table><tr><th>Month</th><th class='num'>Cash In (Revenue)</th><th class='num'>Cash Out (Purchases)</th><th class='num'>Shop Expenses</th><th class='num'>Net</th></tr>__CASHROWS__</table></div>
<div class="toolbar no-print">
  <a class="btn" href="/reports/export/csv">Export P&amp;L as CSV (Excel)</a>
  <a class="btn btn-ghost" href="/reports/gst">GST Summary</a>
  <a class="btn btn-ghost" href="/reports/export/pdf">Export Report as PDF</a>
  <button type="button" class="btn btn-ghost" onclick="window.print()">Print</button>
</div>
<script>
document.addEventListener('DOMContentLoaded', function () {
  if (!window.Chart) return;
  var m = __MONTHS_JSON__;
  var mEl = document.getElementById('chartMonthly');
  if (mEl) {
    new Chart(mEl, { type: 'bar', data: { labels: m.labels, datasets: [{ label: 'Revenue', data: m.revenue, backgroundColor: '#4f46e5', borderRadius: 6, maxBarThickness: 40 }] }, options: { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: function (c) { return ' \u20b9' + c.parsed.y.toLocaleString('en-IN'); } } } }, scales: { y: { beginAtZero: true, ticks: { callback: function (v) { return '\u20b9' + v; } } }, x: { grid: { display: false } } } } });
  }
  var pEl = document.getElementById('chartPvS');
  if (pEl) {
    new Chart(pEl, { type: 'bar', data: { labels: m.labels, datasets: [
      { label: 'Sales', data: m.revenue, backgroundColor: '#312e81', borderRadius: 6, maxBarThickness: 36 },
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
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["expenses"]), _rs(m["shop_exp"]),
           _rs(m["revenue"] - m["expenses"] - m["shop_exp"]))
        for m in months
    )
    body = (body.replace("__REVENUE__", _rs(revenue)).replace("__PROFIT__", _rs(profit))
            .replace("__SHOPEXP__", _rs(shop_exp)).replace("__NETPROFIT__", _rs(net_profit))
            .replace("__PNL__", pnl_rows).replace("__BEST__", best_rows)
            .replace("__MONTHLY_FB__", _esc(monthly_fb)).replace("__PVS_FB__", _esc(pvs_fb))
            .replace("__CASHROWS__", cash_rows).replace("__MONTHS_JSON__", months_json))
    return page("Reports & Analytics", body, active="reports")


def _gst_months(db):
    """Month-wise GST from DELIVERED orders (completed sales), using the
    exact per-order invoice math so the report matches the invoices."""
    orders = db.execute(
        "SELECT * FROM customer_orders WHERE status='Delivered' ORDER BY order_date"
    ).fetchall()
    months = {}
    for o in orders:
        math = _invoice_math(o["price"], o["qty"], o["discount"] or 0)
        key = (o["order_date"] or "")[:7]
        m = months.setdefault(key, {"label": key, "taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "orders": 0})
        m["taxable"] += math["taxable"]
        m["cgst"] += math["cgst"]
        m["sgst"] += math["sgst"]
        m["orders"] += 1
    out = []
    for key in sorted(months, reverse=True):
        m = months[key]
        y, mo = key.split("-") if "-" in key else ("", "")
        try:
            label = date(int(y), int(mo), 1).strftime("%b %Y")
        except Exception:
            label = key
        m["label"] = label
        m["gst"] = round(m["cgst"] + m["sgst"], 2)
        out.append(m)
    return out


@app.route("/reports/gst")
def gst_report():
    db = get_db()
    months = _gst_months(db)
    rows = "".join(
        "<tr><td>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%s</td><td class='num'>%d</td></tr>"
        % (m["label"], _rs(m["taxable"]), _rs(m["cgst"]), _rs(m["sgst"]), _rs(m["gst"]), m["orders"])
        for m in months
    )
    tot_tax = sum(m["taxable"] for m in months)
    tot_cgst = sum(m["cgst"] for m in months)
    tot_sgst = sum(m["sgst"] for m in months)
    body = """
<h2>GST Summary</h2>
<p class="hint">CGST 9%% + SGST 9%% collected on delivered orders, month by month. Matches the per-invoice GST math exactly.</p>
<div class="cards">
  <div class="card c1"><div class="num">__TAX__</div><div class="lbl">Taxable Value</div><div class="cap">Delivered sales</div></div>
  <div class="card c2"><div class="num">__CGST__</div><div class="lbl">CGST Collected (9%%)</div><div class="cap">All months</div></div>
  <div class="card c3"><div class="num">__SGST__</div><div class="lbl">SGST Collected (9%%)</div><div class="cap">All months</div></div>
  <div class="card c4"><div class="num">__GST__</div><div class="lbl">Total GST (18%%)</div><div class="cap">CGST + SGST</div></div>
</div>
<div class="panel"><table><tr><th>Month</th><th class='num'>Taxable Value</th><th class='num'>CGST @ 9%%</th><th class='num'>SGST @ 9%%</th><th class='num'>Total GST</th><th class='num'>Orders</th></tr>__ROWS__
<tr><td><b>Total</b></td><td class='num'><b>__TAX__</b></td><td class='num'><b>__CGST__</b></td><td class='num'><b>__SGST__</b></td><td class='num'><b>__GST__</b></td><td class='num'><b>__N__</b></td></tr></table></div>
<div class="toolbar no-print">
  <a class="btn" href="/reports/gst/export.csv">Export GST as CSV (Excel)</a>
  <a class="btn btn-ghost" href="/reports">Back to Reports</a>
  <button type="button" class="btn btn-ghost" onclick="window.print()">Print</button>
</div>
""" .replace("__ROWS__", rows if rows else "<tr><td colspan='6' class='muted'>No delivered orders yet — no GST collected.</td></tr>") \
        .replace("__TAX__", _rs(tot_tax)).replace("__CGST__", _rs(tot_cgst)).replace("__SGST__", _rs(tot_sgst)) \
        .replace("__GST__", _rs(tot_cgst + tot_sgst)).replace("__N__", str(sum(m["orders"] for m in months)))
    return page("GST Summary", body, active="reports")


@app.route("/reports/gst/export.csv")
def gst_csv():
    db = get_db()
    months = _gst_months(db)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Taxable Value", "CGST (9%)", "SGST (9%)", "Total GST", "Orders"])
    for m in months:
        w.writerow([m["label"], round(m["taxable"], 2), round(m["cgst"], 2), round(m["sgst"], 2), m["gst"], m["orders"]])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="gst-summary.csv"'},
    )


@app.route("/reports/export/csv")
def reports_csv():
    months = _monthly_pnl(get_db())
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Month", "Revenue", "Cost", "Gross Profit", "Purchase Expenses", "Shop Expenses", "Net Profit", "Orders"])
    for m in months:
        w.writerow([m["label"], m["revenue"], m["cost"], m["profit"], m["expenses"], m["shop_exp"], m["net_profit"], m["orders"]])
    return app.response_class(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="profit-loss-report.csv"'},
    )


@app.route("/reports/export/pdf")
def reports_pdf():
    try:
        from weasyprint import HTML
    except Exception:
        flash("PDF engine (WeasyPrint) is not installed on this server — use Print, then Save as PDF.", "error")
        return redirect(url_for("reports"))
    months = _monthly_pnl(get_db())
    rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td></tr>"
        % (m["label"], _rs(m["revenue"]), _rs(m["cost"]), _rs(m["profit"]), _rs(m["expenses"]),
           _rs(m["shop_exp"]), _rs(m["net_profit"]), m["orders"])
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
        "<th class='num'>Gross Profit</th><th class='num'>Purchases</th><th class='num'>Shop Exp.</th>"
        "<th class='num'>Net Profit</th><th class='num'>Orders</th></tr>%s</table>"
        "</body></html>"
        % (_fmt_date(_today()), rows)
    )
    pdf = HTML(string=html_doc).write_pdf()
    return app.response_class(
        pdf, mimetype="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="profit-loss-report.pdf"'},
    )


# ---------------------------------------------------------------------------
# Enterprise routes - Shop Expenses (rent, bills, salary, other)
# ---------------------------------------------------------------------------
EXPENSE_CATEGORIES = ("Rent", "Electricity", "Salary", "Transport", "Other")


@app.route("/expenses", methods=["GET", "POST"])
def expenses():
    db = get_db()
    if request.method == "POST":
        category = request.form.get("category", "").strip()
        note = request.form.get("note", "").strip() or None
        exp_date = request.form.get("exp_date", "").strip() or _today()
        try:
            amount = float(request.form.get("amount", "0"))
        except ValueError:
            flash("Amount must be a number.", "error")
            return redirect(url_for("expenses"))
        if category not in EXPENSE_CATEGORIES or amount <= 0:
            flash("Choose a category and an amount above zero.", "error")
            return redirect(url_for("expenses"))
        db.execute(
            "INSERT INTO expenses (exp_date, category, amount, note, by_name) VALUES (?,?,?,?,?)",
            (exp_date, category, amount, note, current_user()["name"] if current_user() else "system"),
        )
        db.commit()
        log_activity(db, "expense", "Recorded expense %s %s (%s)" % (_rs(amount), category, note or "-"))
        db.commit()
        flash("Expense recorded: %s (%s)." % (_rs(amount), category))
        return redirect(url_for("expenses"))
    rows = db.execute("SELECT * FROM expenses ORDER BY exp_date DESC, id DESC").fetchall()
    total = db.execute("SELECT COALESCE(SUM(amount),0) FROM expenses").fetchone()[0]
    this_month = db.execute(
        "SELECT COALESCE(SUM(amount),0) FROM expenses WHERE substr(exp_date,1,7) = substr(?,1,7)",
        (_today(),),
    ).fetchone()[0]
    can_del = can_delete()
    body_rows = ""
    for r in rows:
        del_btn = (
            "<form method='post' action='/expenses/delete/%d' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this expense?')\">Delete</button>"
            "</form>" % r["id"]
        ) if can_del else ""
        body_rows += (
            "<tr><td>%s</td><td>%s</td><td class='num'>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (_fmt_date(r["exp_date"]), _esc(r["category"]), _rs(r["amount"]),
               _esc(r["note"] or "-"), _esc(r["by_name"] or "-"), del_btn)
        )
    cat_opts = "".join('<option value="%s">%s</option>' % (c, c) for c in EXPENSE_CATEGORIES)
    body = """
<h2>Shop Expenses</h2>
<p class="hint">Rent, electricity, salary and other running costs. Recorded expenses flow into the P&amp;L report — net profit is revenue minus cost price and these expenses. Only an admin can delete an expense.</p>
<div class="cards">
  <div class="card c1"><div class="num">__TOTAL__</div><div class="lbl">All Recorded Expenses</div><div class="cap">All time</div></div>
  <div class="card c2"><div class="num">__MONTH__</div><div class="lbl">This Month</div><div class="cap">Recorded expenses</div></div>
</div>
<div class="panel"><h3>Record an Expense</h3>
  <form method="post" action="/expenses"><div class="form-grid">
    <div class="field"><label>Date</label><input name="exp_date" type="date" value="__TODAY__"></div>
    <div class="field"><label>Category</label><select name="category">__CATS__</select></div>
    <div class="field"><label>Amount (&#8377;)</label><input name="amount" type="number" step="0.01" min="0" placeholder="5000" required></div>
    <div class="field"><label>Note</label><input name="note" placeholder="e.g. June shop rent"></div>
  </div><button type="submit">Record Expense</button></form>
</div>
<div class="panel"><table><tr><th>Date</th><th>Category</th><th class='num'>Amount</th><th>Note</th><th>By</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='6' class='muted'>No expenses recorded yet.</td></tr>")
    body = body.replace("__TOTAL__", _rs(total)).replace("__MONTH__", _rs(this_month)) \
        .replace("__TODAY__", _today()).replace("__CATS__", cat_opts)
    return page("Shop Expenses", body, active="expenses")


@app.route("/expenses/delete/<int:eid>", methods=["POST"])
@admin_required
def delete_expense(eid):
    db = get_db()
    r = db.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
    if r is None:
        flash("Expense not found.", "error")
        return redirect(url_for("expenses"))
    db.execute("DELETE FROM expenses WHERE id=?", (eid,))
    db.commit()
    log_activity(db, "expense-delete", "Deleted expense %s %s (%s)" % (_rs(r["amount"]), r["category"], r["note"] or "-"))
    db.commit()
    flash("Expense deleted.")
    return redirect(url_for("expenses"))


# ---------------------------------------------------------------------------
# Enterprise routes - Stock Audit (feature 8)
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# GS1 element strings (GS1-128 / DataMatrix). A plain EAN-13/UPC barcode
# carries NO price and NO expiry -- it is only the product's identity.
# Price is set by the shop, expiry belongs to the batch, not the barcode.
# Only a GS1 code with Application Identifier (17) carries an expiry
# date (YYMMDD), and only AI (01) carries the GTIN. The scanner returns
# the raw decoded text, so parse it here: "(01)0890...(17)251231..." or
# the FNC1-separated raw form "010890...17251231...". A plain 8-14 digit
# barcode never matches: the parenthesised form needs a literal "(17)",
# and the raw form needs a GS1 marker (FNC1 \x1d or a 24+ char string).
# ---------------------------------------------------------------------------
_GS1_AI01_PAREN = re.compile(r"\(01\)(\d{14})")
_GS1_AI17_PAREN = re.compile(r"\(17\)(\d{6})")


def _gs1_date(yymmdd):
    """GS1 YYMMDD -> ISO date. Day 00 means the last day of the month.
    Returns None for impossible dates."""
    try:
        year = 2000 + int(yymmdd[0:2])
        month = int(yymmdd[2:4])
        day = int(yymmdd[4:6])
        if day == 0:
            nxt = date(year + (1 if month == 12 else 0), month % 12 + 1, 1)
            return (nxt - timedelta(days=1)).isoformat()
        return date(year, month, day).isoformat()
    except (ValueError, IndexError):
        return None


def parse_gs1(code):
    """Parse a scanned string for GS1 data. Returns {"gtin": 14 digits
    or None, "expiry": ISO date or None}. Never raises; a plain barcode
    returns both None (there is no expiry to read)."""
    if not code:
        return {"gtin": None, "expiry": None}
    s = code.strip()
    # Strip a symbology identifier (]C1 GS1-128, ]d2 DataMatrix, ...).
    s = re.sub(r"^\][A-Za-z][0-9]", "", s)
    gtin = expiry = None
    m = _GS1_AI01_PAREN.search(s)
    if m:
        gtin = m.group(1)
    m = _GS1_AI17_PAREN.search(s)
    if m:
        expiry = _gs1_date(m.group(1))
    if gtin is None and expiry is None and ("\x1d" in s or len(s) >= 24):
        # Raw FNC1 form: 01<14-digit GTIN>17<YYMMDD>...
        m = re.match(r"01(\d{14})", s)
        if m:
            gtin = m.group(1)
        m = re.search(r"17(\d{6})", s)
        if m:
            expiry = _gs1_date(m.group(1))
    return {"gtin": gtin, "expiry": expiry}


_BARCODE_NAMES = None


def _load_barcode_names():
    """Indian product-name catalogue (PackSense India, release
    2026-11-03 -- a cleaned copy of Open Food Facts data, ODbL):
    barcode -> product name, ~22,000 named Indian products. Used for
    scan autofill when the product is not in the shop DB yet and OFF
    has no record either. Loaded lazily once per process; a missing
    file just means no hints. Source + licence are noted in
    README.md (Barcode-name catalogue)."""
    global _BARCODE_NAMES
    if _BARCODE_NAMES is None:
        names = {}
        try:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "barcode_names.csv")
            with open(path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    code = (row.get("code") or "").strip()
                    name = (row.get("name") or "").strip()
                    if code and name:
                        names[code] = name
        except OSError:
            names = {}
        _BARCODE_NAMES = names
    return _BARCODE_NAMES


def _catalogue_name(code):
    """Name hint from the Indian catalogue, trying GTIN-14/13 forms
    (a leading-0 GTIN-14 is the same product as its GTIN-13)."""
    names = _load_barcode_names()
    for cand in _barcode_candidates(code):
        if cand in names:
            return names[cand]
    return None


def _barcode_candidates(code):
    """GTIN forms to try for one scanned code. A GTIN-14 with a leading
    0 is the same product as its GTIN-13 (and vice versa): a shop may
    save the EAN-13 off the pack while a GS1-128 scan yields the
    14-digit GTIN, so both forms must match."""
    cands = [code]
    if len(code) == 14 and code.startswith("0") and code.isdigit():
        cands.append(code[1:])
    elif len(code) == 13 and code.isdigit():
        cands.append("0" + code)
    return cands


# ---------------------------------------------------------------------------
# Free AI helpers (Gemini + Groq) -- 100% free tiers only, keys from the
# environment only (GEMINI_API_KEY / GROQ_API_KEY). Gemini first
# (gemini-3.8-flash, then gemini-3.5-flash-lite -- the current free-tier
# Flash models; 2.0/2.5-flash are deprecated for new projects from
# 1 Dec 2026), Groq second (openai/gpt-oss-20b, 30 RPM / 1,000 req/day
# free). No key at all -> _ai_complete returns (None, 'no_key') and the
# pages explain, in Hinglish, how to get a free key. Nothing here ever
# raises, and no key is ever logged or returned to the client.
# ---------------------------------------------------------------------------
AI_TIMEOUT = 10
GEMINI_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash-lite"]
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"


# Keyless free fallback (Pollinations text API, OpenAI-compatible, no signup).
# Used only when no Gemini/Groq key is configured or both fail. Disable with
# AI_KEYLESS=0 or the Settings checkbox (questions then never leave the shop).
POLLINATIONS_URL = "https://text.pollinations.ai/openai"
AI_KEYLESS_ENV = os.environ.get("AI_KEYLESS", "1").strip() != "0"


def _saved_setting(name):
    """A shop setting from the DB, only inside a request. Never raises."""
    try:
        if has_request_context():
            return get_setting(get_db(), name)
    except Exception:
        pass
    return ""


def _gemini_key():
    return GEMINI_API_KEY or _saved_setting("gemini_api_key")


def _groq_key():
    return GROQ_API_KEY or _saved_setting("groq_api_key")


def _keyless_enabled():
    return AI_KEYLESS_ENV and _saved_setting("ai_keyless") != "off"


def _ai_post_json(url, payload, headers):
    """POST JSON, return parsed JSON or None. Never raises."""
    try:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers=headers, method="POST",
        )
        with urllib.request.urlopen(req, timeout=AI_TIMEOUT) as resp:
            return json.loads(resp.read(200000).decode("utf-8", "replace"))
    except Exception:
        return None


def _gemini_complete(prompt, max_tokens):
    """Free-tier Gemini. Returns the reply text or None."""
    key = _gemini_key()
    if not key:
        return None
    for model in GEMINI_MODELS:
        data = _ai_post_json(
            GEMINI_URL % model + "?key=" + urllib.parse.quote(key),
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7}},
            {"Content-Type": "application/json"},
        )
        if not data:
            continue
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except (KeyError, IndexError, TypeError):
            continue
        if text:
            return text
    return None


def _groq_complete(prompt, max_tokens):
    """Free-tier Groq (openai/gpt-oss-20b, OpenAI-compatible). Returns
    the reply text or None."""
    key = _groq_key()
    if not key:
        return None
    data = _ai_post_json(
        GROQ_URL,
        {"model": GROQ_MODEL,
         "messages": [{"role": "user", "content": prompt}],
         "max_tokens": max_tokens, "temperature": 0.7},
        {"Content-Type": "application/json",
         "Authorization": "Bearer " + key},
    )
    if not data:
        return None
    try:
        text = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        return None
    return text or None


def _keyless_complete(prompt, max_tokens):
    """Free public AI, no key. Returns text or None."""
    data = _ai_post_json(
        POLLINATIONS_URL,
        {"model": "openai", "messages": [{"role": "user", "content": prompt}],
         "max_tokens": max_tokens, "temperature": 0.7},
        {"Content-Type": "application/json", "User-Agent": "SalesInventoryApp/1.0"},
    )
    try:
        text = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError):
        return None
    return text or None


def _ai_complete(prompt, max_tokens=400):
    """Ask a free LLM: Gemini first, Groq second. Returns (text,
    provider) or (None, reason) with reason 'no_key' (no key set) or
    'error' (both providers failed). Never raises, never leaks a key."""
    text = _gemini_complete(prompt, max_tokens)
    if text:
        return text, "gemini"
    text = _groq_complete(prompt, max_tokens)
    if text:
        return text, "groq"
    if _keyless_enabled():
        text = _keyless_complete(prompt, max_tokens)
        if text:
            return text, "free"
    if not _gemini_key() and not _groq_key():
        return None, "no_key"
    return None, "error"


def _shop_summary(db):
    """Small shop snapshot for the AI assistant prompt: counts, low
    stock (top 8), today's sales, top 5 sellers, expiring soon.
    Aggregates only -- no customer names, phones or addresses."""
    today = date.today().isoformat()
    n_products = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    n_low = db.execute(
        "SELECT COUNT(*) FROM products WHERE qty > 0 AND qty < 10"
    ).fetchone()[0]
    n_out = db.execute("SELECT COUNT(*) FROM products WHERE qty <= 0").fetchone()[0]
    low = db.execute(
        "SELECT p_name, qty FROM products WHERE qty < 10 ORDER BY qty LIMIT 8"
    ).fetchall()
    today_n = db.execute(
        "SELECT COUNT(*) FROM customer_orders WHERE order_date = ?", (today,)
    ).fetchone()[0]
    today_rev = db.execute(
        "SELECT COALESCE(SUM(price*qty - COALESCE(discount,0)),0)"
        " FROM customer_orders WHERE order_date = ?",
        (today,),
    ).fetchone()[0]
    top = db.execute(
        "SELECT p_name, SUM(qty) AS units FROM customer_orders"
        " GROUP BY p_name ORDER BY units DESC LIMIT 5"
    ).fetchall()
    exp = db.execute(
        "SELECT p_name, expiry_date FROM products WHERE expiry_date IS NOT NULL"
        " AND expiry_date <= date('now', '+30 days') ORDER BY expiry_date LIMIT 5"
    ).fetchall()
    parts = [
        "Products: %d total, %d low stock, %d out of stock." % (n_products, n_low, n_out),
        "Low stock: " + (", ".join("%s (%d)" % (r["p_name"], r["qty"]) for r in low) or "none"),
        "Today: %d orders, revenue Rs %.0f." % (today_n, today_rev),
        "Top sellers: " + (", ".join("%s (%d)" % (r["p_name"], r["units"]) for r in top) or "none yet"),
        "Expiring within 30 days: " + (", ".join("%s (%s)" % (r["p_name"], r["expiry_date"]) for r in exp) or "none"),
    ]
    return "\n".join(parts)


def _assistant_prompt(summary, question):
    return (
        "You are a helpful shop assistant for a small Indian retail shop.\n"
        "Answer in the same language the user asked in (Hindi, Hinglish or English), briefly, in plain words.\n"
        "Use ONLY the shop data below -- never invent products, prices or sales numbers.\n"
        "If the data does not answer the question, say so plainly.\n\n"
        "SHOP DATA:\n" + summary + "\n\nUSER QUESTION: " + question
    )


@app.route("/api/quick-search")
def quick_search():
    """Feeds the Ctrl+K command palette: a few products, orders and customers."""
    q = request.args.get("q", "").strip()[:60]
    results = []
    if len(q) >= 2:
        db = get_db()
        like = "%" + q + "%"
        for r in db.execute(
            "SELECT p_id, p_name, qty, sprice FROM products"
            " WHERE p_name LIKE ? OR p_id LIKE ? OR barcode LIKE ? ORDER BY p_name LIMIT 6",
            (like, like, like),
        ).fetchall():
            results.append({
                "group": "Products", "title": r["p_name"],
                "sub": "%s \u00b7 %s \u00b7 stock %d" % (r["p_id"], _rs(r["sprice"]), r["qty"]),
                "href": "/products/edit/" + urllib.parse.quote(r["p_id"]),
            })
        for r in db.execute(
            "SELECT orderno, c_name, p_name FROM customer_orders"
            " WHERE orderno LIKE ? OR c_name LIKE ? OR p_name LIKE ? ORDER BY order_date DESC, orderno DESC LIMIT 4",
            (like, like, like),
        ).fetchall():
            results.append({
                "group": "Orders", "title": "%s \u2014 %s" % (r["orderno"], r["c_name"]),
                "sub": r["p_name"], "href": "/invoice/" + urllib.parse.quote(r["orderno"]),
            })
    return jsonify(results=results)


@app.route("/api/product/by-code")
def product_by_code():
    """Product lookup by a scanned code. Matches, in order: the product
    code (p_id, case-insensitive), the saved real-world barcode, then
    the product name. A GS1 element string is parsed first: AI (01)
    gives the GTIN used for the barcode match, AI (17) gives the batch
    expiry (gs1_expiry) -- a plain EAN has neither. Serves both the
    camera scanner (flat fields) and the stock audit (nested "product").
    Cost price is admin-only, like everywhere else -- staff never see
    it. The expiry of a found product comes from the DB; gs1_expiry is
    the expiry read off THIS scanned code, used to prefill Add Product
    for a product not in the DB yet."""
    code = request.args.get("code", "").strip()
    if not code:
        return jsonify({"found": False, "error": "code missing"}), 400
    gs1 = parse_gs1(code)
    lookup_code = gs1["gtin"] or code
    db = get_db()
    # GTIN-14 with a leading 0 is the same product as its GTIN-13
    # (and vice versa) -- try both forms for the p_id/barcode match.
    row = None
    for cand in _barcode_candidates(lookup_code):
        row = db.execute("SELECT * FROM products WHERE UPPER(p_id)=UPPER(?)", (cand,)).fetchone()
        if row is None:
            row = db.execute("SELECT * FROM products WHERE barcode=?", (cand,)).fetchone()
        if row is not None:
            break
    if row is None:
        row = db.execute("SELECT * FROM products WHERE p_name=?", (code,)).fetchone()
    if row is None:
        # Not in the shop yet -- but the Indian product-name catalogue
        # may know it: the name then prefills in the quick-add form /
        # Add Product form, so only the price stays manual (no source
        # has prices). Still 404: the product itself is not found.
        hint = _catalogue_name(lookup_code)
        resp = {"found": False, "code": code, "gtin": gs1["gtin"],
                "gs1_expiry": gs1["expiry"]}
        if hint:
            resp["name_hint"] = hint
            resp["name_source"] = "catalogue"
        return jsonify(resp), 404
    product = {"name": row["p_name"], "code": row["p_id"], "price": row["sprice"], "stock": row["qty"]}
    if can_see_cost():
        product["cost"] = row["price"]
    return jsonify({
        "found": True,
        "code": row["p_id"],
        "name": row["p_name"],
        "category": row["cat_name"],
        "stock": row["qty"],
        "unit": row["mesure"],
        "price": row["sprice"],
        "price_display": _rs(row["sprice"]),
        "supplier": row["supplier"],
        "expiry": row["expiry_date"],
        "barcode": row["barcode"],
        "gs1_expiry": gs1["expiry"],
        "product": product,
    })


@app.route("/api/product/quick-add", methods=["POST"])
def product_quick_add():
    """Inline quick-add from the scan modal: a scanned barcode that is
    not in the DB can be added right there, without leaving the page.
    Same validation as the Add Product form -- name required, price and
    stock >= 0, a real category, a real date when given, one barcode
    per product. Cost price is NOT part of the quick form (no source
    has it) -- it is saved equal to the selling price, like the staff
    path of the form; an admin can change it later via Edit. Returns
    the new product in by-code shape, so the modal can show it or add
    it to the bill cart at once."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "") or "").strip()
    barcode = str(data.get("barcode", "") or "").strip() or None
    cat_id = str(data.get("cat_id", "") or "").strip()
    expiry = str(data.get("expiry_date", "") or "").strip() or None
    try:
        qty = int(data.get("qty", 0))
        sprice = float(data.get("sprice", 0))
    except (TypeError, ValueError):
        return jsonify({"created": False, "error": "Quantity aur price number hone chahiye."}), 400
    if not name:
        return jsonify({"created": False, "error": "Product ka naam bharna zaroori hai."}), 400
    if qty < 0 or sprice < 0:
        return jsonify({"created": False, "error": "Quantity aur price 0 ya usse zyada hone chahiye."}), 400
    if expiry:
        try:
            date.fromisoformat(expiry)
        except ValueError:
            return jsonify({"created": False, "error": "Expiry date galat hai."}), 400
    db = get_db()
    cat = db.execute("SELECT cat_name, mesure_name FROM categories WHERE cat_id=?", (cat_id,)).fetchone()
    if cat is None:
        return jsonify({"created": False, "error": "Sahi category chunein."}), 400
    if barcode and db.execute("SELECT 1 FROM products WHERE barcode=?", (barcode,)).fetchone():
        return jsonify({"created": False, "error": "Is barcode ka product pehle se hai.", "duplicate": True}), 409
    p_id = _next_id(db, "products", "p_id", "P", 3)
    mesure = cat["mesure_name"] or "Piece"
    db.execute(
        "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, p_desc, supplier, expiry_date, barcode)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (p_id, name, cat_id, cat["cat_name"], qty, mesure, sprice, sprice, None, None, expiry, barcode),
    )
    db.commit()
    log_activity(db, "product", "Quick-add %s (%s), stock %d" % (name, p_id, qty))
    log_stock(db, p_id, name, qty, "Quick-add from scanner")
    db.commit()
    return jsonify({
        "created": True,
        "code": p_id,
        "name": name,
        "category": cat["cat_name"],
        "stock": qty,
        "unit": mesure,
        "price": sprice,
        "price_display": _rs(sprice),
        "supplier": None,
        "expiry": expiry,
        "barcode": barcode,
        "product": {"name": name, "code": p_id, "price": sprice, "stock": qty},
    }), 201


# ---------------------------------------------------------------------------
# OpenFoodFacts barcode lookup (free API, no key)
# When a scanned barcode is NOT in the shop's own DB, the scanner offers
# an "Online se dhoondho" lookup against OpenFoodFacts, which knows
# real-world grocery/food/cosmetic products by EAN-13/UPC barcode.
# Stdlib urllib only -- no new pip dependency. The API being down is a
# plain not-found, never a 500, so the scanner keeps working offline.
# ---------------------------------------------------------------------------
OFF_API_URL = "https://world.openfoodfacts.org/api/v0/product/%s.json"
OFF_USER_AGENT = "SalesInventory/1.0 (shop inventory lookup)"


def openfoodfacts_lookup(code):
    """Look a barcode up on OpenFoodFacts. Returns a small dict with
    name/brand/image/category/quantity, or None when the product is
    absent or the API cannot be reached. Never raises. Quantity is
    the printed pack size (e.g. "45 ml") -- it fills the unit in the
    Add Product form; OFF has no price and no expiry, and none is
    invented here."""
    url = OFF_API_URL % urllib.parse.quote(code, safe="")
    req = urllib.request.Request(url, headers={"User-Agent": OFF_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
    except Exception:
        return None
    if not isinstance(data, dict) or data.get("status") != 1:
        return None
    prod = data.get("product") or {}
    if not isinstance(prod, dict):
        return None
    name = (prod.get("product_name") or prod.get("product_name_en")
            or prod.get("generic_name") or "").strip()
    if not name:
        return None
    brands = (prod.get("brands") or "").strip()
    image = (prod.get("image_url") or prod.get("image_front_url") or "").strip()
    cats = (prod.get("categories") or "").strip()
    category = cats.split(",")[0].strip() if cats else ""
    quantity = (prod.get("quantity") or "").strip()
    return {"name": name, "brand": brands, "image": image, "category": category,
            "quantity": quantity}


@app.route("/api/product/openfoodfacts")
def product_openfoodfacts():
    """Free OpenFoodFacts lookup for a scanned barcode that is NOT in
    the shop's own DB. Digits only, 8-14 chars; anything else is a 400.
    {found: true, name, brand, image, category} or {found: false}."""
    code = request.args.get("code", "").strip()
    if not re.fullmatch(r"\d{8,14}", code):
        return jsonify({"found": False, "error": "invalid code"}), 400
    result = openfoodfacts_lookup(code)
    if result is None:
        return jsonify({"found": False, "code": code})
    return jsonify({"found": True, "code": code, **result})


PIN_API_URL = "https://api.postalpincode.in/pincode/%s"
PIN_USER_AGENT = "SalesInventory/1.0 (shop pincode lookup)"


def pincode_lookup(pin):
    """Look a 6-digit Indian PIN up on the free India Post API.
    Returns {city, district, state} (city = first PostOffice's
    District) or None when not found / unreachable. Never raises."""
    url = PIN_API_URL % urllib.parse.quote(pin, safe="")
    req = urllib.request.Request(url, headers={"User-Agent": PIN_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read(2_000_000).decode("utf-8", "replace"))
    except Exception:
        return None
    if not isinstance(data, list) or not data:
        return None
    first = data[0]
    if not isinstance(first, dict) or first.get("Status") != "Success":
        return None
    offices = first.get("PostOffice") or []
    if not offices or not isinstance(offices[0], dict):
        return None
    po = offices[0]
    district = (po.get("District") or "").strip()
    state = (po.get("State") or "").strip()
    if not district or not state:
        return None
    return {"city": district, "district": district, "state": state}


@app.route("/api/pincode/<pincode>")
def pincode_lookup_route(pincode):
    """Free India Post PIN lookup: exactly 6 digits, else 400.
    {found: true, city, district, state} or {found: false}."""
    pin = (pincode or "").strip()
    if not re.fullmatch(r"\d{6}", pin):
        return jsonify({"found": False, "error": "invalid pincode"}), 400
    result = pincode_lookup(pin)
    if result is None:
        return jsonify({"found": False, "pincode": pin})
    return jsonify({"found": True, "pincode": pin, **result})


# ---------------------------------------------------------------------------
# AI Assistant (free LLM) + description writer -- Gemini first, Groq
# second, both free tiers, keys from env only. Without a key the page
# still loads and explains (in Hinglish) how to get a free key; the
# endpoints then answer {error: 'no_key'} instead of failing.
# ---------------------------------------------------------------------------
AI_NO_KEY_MSG = (
    "AI abhi available nahi hai. Free Gemini key Google AI Studio se lein "
    "(ai.google.dev, no card) ya Groq ki free key (console.groq.com) aur use "
    "Settings page me paste karein (ya GEMINI_API_KEY / GROQ_API_KEY "
    "Environment Variable me daalein). Key lagte hi AI kaam karne lagega."
)


@app.route("/assistant")
def assistant():
    """AI Assistant chat page. The shop summary is computed fresh on
    every question (in api_ai_chat), never stored. Without a key the
    page shows the setup notice instead of a broken chat."""
    ai_ready = bool(_gemini_key() or _groq_key() or _keyless_enabled())
    notice = (
        '<div class="panel"><h3>AI Assistant — key chahiye</h3><p>%s</p></div>'
        % AI_NO_KEY_MSG
    ) if not ai_ready else ""
    body = """
<h2>AI Assistant</h2>
<p class="hint">Apni dukaan ke baare mein sawal poochhein — low stock, aaj ki sale, sabse zyada bikne wale products. Jawab aapki dukaan ke asli data se aata hai.</p>
__NOTICE__
<div class="panel">
  <div id="aiChatLog" style="display:flex;flex-direction:column;gap:10px;min-height:180px;max-height:420px;overflow-y:auto"></div>
  <div style="display:flex;gap:8px;margin-top:12px">
    <input id="aiChatInput" placeholder="Sawal likhein ya bol kar bolein..." autocomplete="off" style="flex:1;min-width:0">
    <button type="button" class="btn btn-small btn-ghost ai-mic" data-voice-target="aiChatInput" data-voice-lang="hi-IN" title="Bol kar likhein"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg></button>
    <button type="button" class="btn btn-small" id="aiChatSend">Bhejein</button>
  </div>
  <p class="hint" style="margin-top:8px">Aazma kar dekhein:
    <button type="button" class="btn btn-small btn-ghost ai-chip">Kaun se products low stock mein hain?</button>
    <button type="button" class="btn btn-small btn-ghost ai-chip">Aaj ki sale kitni hui?</button>
    <button type="button" class="btn btn-small btn-ghost ai-chip">Sabse zyada bikne wale products kaun se hain?</button>
  </p>
  <p class="hint">🔊 <label><input type="checkbox" id="aiSpeakToggle"> Jawab bol kar sunayein</label> <span class="voice-note"></span></p>
</div>
""" .replace("__NOTICE__", notice)
    return page("AI Assistant", body + AI_SCRIPT, active="assistant")


@app.route("/api/ai/chat", methods=["POST"])
def api_ai_chat():
    """Chat with the shop assistant. The prompt carries a small live
    shop summary (counts, low stock, today's sales, top sellers) --
    never the whole DB and never customer details. Reply capped at
    ~400 tokens; errors are plain Hinglish, never raw API text."""
    data = request.get_json(silent=True) or {}
    q = str(data.get("message", "") or "").strip()
    if not q:
        return jsonify({"error": "message missing"}), 400
    if len(q) > 500:
        return jsonify({"error": "message too long (max 500 characters)"}), 400
    db = get_db()
    text, info = _ai_complete(_assistant_prompt(_shop_summary(db), q), max_tokens=400)
    if text is None:
        if info == "no_key":
            return jsonify({"error": "no_key", "needs_key": True, "message": AI_NO_KEY_MSG})
        return jsonify({"error": "ai_error", "message": "AI se jawab nahi mila — thodi der baad dobara koshish karein (free limit bhar gaya ho sakta hai)."})
    return jsonify({"reply": text, "provider": info})


_AI_CACHE = {}
AI_CACHE_SECONDS = 600


@app.route("/api/ai/insights", methods=["POST"])
def api_ai_insights():
    """Short AI advice from the live shop summary (aggregates only). Cached for
    10 minutes per topic/language so the free-tier quotas are not burnt."""
    import time
    data = request.get_json(silent=True) or {}
    topic = str(data.get("topic", "daily"))
    if topic not in ("daily", "reorder"):
        return jsonify({"error": "unknown topic"}), 400
    lang = "Hinglish (Hindi in Roman letters)" if session.get("lang") == "hi" else "simple English"
    key = (topic, lang)
    hit = _AI_CACHE.get(key)
    if hit and time.time() - hit[0] < AI_CACHE_SECONDS and not data.get("refresh"):
        return jsonify({"reply": hit[1], "provider": hit[2], "cached": True})
    goal = (
        "Give 3 short, practical tips for the shop owner for today (sales, slow/fast movers, expiring stock)."
        if topic == "daily" else
        "Tell the owner which of the low-stock items to reorder first and why, and roughly how many to order. Max 5 bullet points."
    )
    prompt = (
        "You are a smart advisor for a small Indian retail shop. Reply in " + lang + ".\n"
        "Use ONLY the shop data below; never invent numbers or products. " + goal + "\n"
        "Format: one tip per line starting with '- ', each under 25 words, no headings.\n\n"
        "SHOP DATA:\n" + _shop_summary(get_db())
    )
    text, info = _ai_complete(prompt, max_tokens=350)
    if text is None:
        if info == "no_key":
            return jsonify({"error": "no_key", "needs_key": True, "message": AI_NO_KEY_MSG})
        return jsonify({"error": "ai_error", "message": "AI se jawab nahi mila — thodi der baad dobara koshish karein."})
    _AI_CACHE[key] = (time.time(), text, info)
    return jsonify({"reply": text, "provider": info})


# Free public-holiday API (Nager.Date, no key) -> "stock up before the festival".
HOLIDAY_URL = "https://date.nager.at/api/v3/PublicHolidays/%d/IN"
_HOLIDAY_CACHE = {"at": 0.0, "rows": []}

# Nager.Date returns HTTP 204 (no data) for India — verified 2 Dec 2026:
# PublicHolidays/2025/IN and /2026/IN are both empty while /2026/US works.
# Fall back to fixed-date Indian holidays so the dashboard "stock up" card
# still shows something. Only fixed Gregorian dates are listed — movable
# festivals (Holi/Eid/Diwali) are left out rather than guessed.
_FIXED_IN_HOLIDAYS = [("01-01", "New Year's Day"), ("01-26", "Republic Day"),
                      ("05-01", "Labour Day"), ("08-15", "Independence Day"),
                      ("10-02", "Gandhi Jayanti"), ("11-14", "Children's Day"),
                      ("12-25", "Christmas Day")]


def _india_fixed_holidays(year):
    return [{"date": "%d-%s" % (year, md), "name": name}
            for md, name in _FIXED_IN_HOLIDAYS]


def _fetch_holidays(year):
    try:
        req = urllib.request.Request(HOLIDAY_URL % year, headers={"User-Agent": "SalesInventoryApp/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            rows = json.loads(resp.read(300000).decode("utf-8", "replace"))
        rows = [r for r in rows if isinstance(r, dict) and r.get("date")]
        if rows:
            return rows
    except Exception:
        pass
    return _india_fixed_holidays(year)


def _upcoming_holidays(limit=4):
    import time
    today = date.today()
    if time.time() - _HOLIDAY_CACHE["at"] > 12 * 3600 or not _HOLIDAY_CACHE["rows"]:
        rows = _fetch_holidays(today.year)
        if today.month >= 11:
            rows += _fetch_holidays(today.year + 1)
        if rows:
            _HOLIDAY_CACHE.update(at=time.time(), rows=rows)
        elif time.time() - _HOLIDAY_CACHE["at"] > 600:
            _HOLIDAY_CACHE["at"] = time.time() - 12 * 3600 + 600  # retry in 10 min
    out, seen = [], set()
    for r in _HOLIDAY_CACHE["rows"]:
        try:
            d = date.fromisoformat(r["date"])
        except ValueError:
            continue
        if (r["date"], r.get("name")) in seen:
            continue
        seen.add((r["date"], r.get("name")))
        if d >= today:
            out.append({"date": d.isoformat(), "name": r.get("name") or r.get("localName") or "Holiday",
                        "days": (d - today).days})
    out.sort(key=lambda x: x["date"])
    return out[:limit]


@app.route("/api/holidays")
def api_holidays():
    return jsonify(holidays=_upcoming_holidays())


@app.route("/api/ai/describe", methods=["POST"])
def api_ai_describe():
    """Write a short catalogue description for a product name. The
    user reviews the text in the form before saving -- nothing is
    saved by this endpoint."""
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "") or "").strip()
    category = str(data.get("category", "") or "").strip()
    if not name:
        return jsonify({"error": "name missing"}), 400
    if len(name) > 120:
        return jsonify({"error": "name too long (max 120 characters)"}), 400
    prompt = (
        "Write a short 1-2 line product description for a small Indian shop catalogue, in simple English"
        " (a Hindi touch is fine if natural). Product: %s. Category: %s. Keep it under 30 words,"
        " no prices, no false claims, no emojis. Reply with ONLY the description."
        % (name, category or "general")
    )
    text, info = _ai_complete(prompt, max_tokens=120)
    if text is None:
        if info == "no_key":
            return jsonify({"error": "no_key", "needs_key": True, "message": AI_NO_KEY_MSG})
        return jsonify({"error": "ai_error", "message": "AI se description nahi bani — thodi der baad dobara koshish karein."})
    return jsonify({"description": text, "provider": info})


def _audit_save_counts(db, aid):
    """Persist the counted quantities posted from the counting page.
    system_qty is snapshotted from the products table on the FIRST
    count of a product, so later stock movements do not move the base
    the differences are measured against."""
    products = {r["p_id"]: r for r in db.execute("SELECT p_id, p_name, qty FROM products").fetchall()}
    for p_id, prod in products.items():
        raw = request.form.get("count_" + p_id, "").strip()
        if raw == "":
            continue
        try:
            counted = int(raw)
        except ValueError:
            continue
        if counted < 0:
            continue
        existing = db.execute(
            "SELECT id FROM audit_counts WHERE session_id=? AND p_id=?", (aid, p_id)
        ).fetchone()
        if existing:
            db.execute(
                "UPDATE audit_counts SET counted_qty=?, counted_on=? WHERE id=?",
                (counted, _today(), existing["id"]),
            )
        else:
            db.execute(
                "INSERT INTO audit_counts (session_id, p_id, p_name, system_qty, counted_qty, counted_on)"
                " VALUES (?,?,?,?,?,?)",
                (aid, p_id, prod["p_name"], prod["qty"], counted, _today()),
            )
    db.commit()


@app.route("/audit", methods=["GET", "POST"])
def audit_list():
    db = get_db()
    if request.method == "POST":
        note = request.form.get("note", "").strip() or None
        cur = db.execute(
            "INSERT INTO audit_sessions (started_on, status, by_name, note) VALUES (?,?,?,?)",
            (_today(), "open", current_user()["name"] if current_user() else "system", note),
        )
        db.commit()
        log_activity(db, "audit", "Started stock audit #%d" % cur.lastrowid)
        db.commit()
        flash("Stock audit #%d started." % cur.lastrowid)
        return redirect(url_for("audit_detail", aid=cur.lastrowid))
    sessions = db.execute("SELECT * FROM audit_sessions ORDER BY id DESC").fetchall()
    rows = ""
    for s in sessions:
        n = db.execute(
            "SELECT COUNT(*) FROM audit_counts WHERE session_id=? AND counted_qty IS NOT NULL",
            (s["id"],),
        ).fetchone()[0]
        diffs = db.execute(
            "SELECT COUNT(*) FROM audit_counts WHERE session_id=? AND counted_qty IS NOT NULL AND counted_qty != system_qty",
            (s["id"],),
        ).fetchone()[0]
        del_btn = (
            "<form method='post' action='/audit/delete/%d' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this open audit session?')\">Delete</button></form>" % s["id"]
        ) if (s["status"] == "open" and can_delete()) else ""
        rows += (
            "<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d counted</td>"
            "<td class='num'>%d differ</td><td>%s</td>"
            "<td><a class='btn btn-small' href='/audit/%d'>%s</a> %s</td></tr>"
            % (s["id"], _fmt_date(s["started_on"]), _esc(s["status"]), _esc(s["by_name"] or "-"),
               n, diffs, _esc(s["note"] or "-"), s["id"],
               "Continue" if s["status"] == "open" else "View", del_btn)
        )
    body = """
<h2>Stock Audit</h2>
<p class="hint">Count the physical stock, compare it with the system stock, and apply the differences. Applying writes stock-history and activity-log entries.</p>
<div class="panel"><h3>Start a New Audit</h3>
  <form method="post" action="/audit"><div class="toolbar">
    <input name="note" placeholder="Note (optional), e.g. Monthly count — Nov 2026">
    <button type="submit">Start Audit</button>
  </div></form>
</div>
<div class="panel"><table><tr><th>#</th><th>Started</th><th>Status</th><th>By</th><th class='num'>Counted</th><th class='num'>Differ</th><th>Note</th><th></th></tr>%s</table></div>
""" % (rows if rows else "<tr><td colspan='8' class='muted'>No audit sessions yet.</td></tr>")
    return page("Stock Audit", body, active="audit")


@app.route("/audit/<int:aid>", methods=["GET", "POST"])
def audit_detail(aid):
    db = get_db()
    sess = db.execute("SELECT * FROM audit_sessions WHERE id=?", (aid,)).fetchone()
    if sess is None:
        flash("Audit session not found.", "error")
        return redirect(url_for("audit_list"))
    if request.method == "POST" and sess["status"] == "open":
        _audit_save_counts(db, aid)
        flash("Counts saved.")
        return redirect(url_for("audit_detail", aid=aid))
    counts = {c["p_id"]: c for c in db.execute(
        "SELECT * FROM audit_counts WHERE session_id=?", (aid,)).fetchall()}
    products = db.execute("SELECT * FROM products ORDER BY p_name").fetchall()
    lookup_code = request.args.get("code", "").strip()
    lookup = None
    lookup_miss = False
    if lookup_code:
        lookup = db.execute(
            "SELECT * FROM products WHERE UPPER(p_id)=UPPER(?)", (lookup_code,)
        ).fetchone()
        if lookup is None:
            lookup = db.execute("SELECT * FROM products WHERE p_name=?", (lookup_code,)).fetchone()
        if lookup is None:
            lookup_miss = True
    hit_id = lookup["p_id"] if lookup else None
    is_open = sess["status"] == "open"
    table_rows = ""
    for r in products:
        c = counts.get(r["p_id"])
        counted = c["counted_qty"] if c else None
        # Compare against the snapshot taken at first count, not the
        # live stock -- after applying, live stock equals the count.
        sys_qty = c["system_qty"] if c else r["qty"]
        if counted is not None:
            diff = counted - sys_qty
            diff_txt = ("<span class='low'>%+d</span>" % diff) if diff < 0 else (
                "<span class='badge badge-green'>%+d</span>" % diff) if diff > 0 else "<span class='muted'>0</span>"
            counted_cell = str(counted)
        else:
            diff_txt = "<span class='muted'>—</span>"
            counted_cell = ""
        if is_open:
            counted_cell = (
                '<input name="count_%s" type="number" min="0" value="%s" style="width:90px;padding:6px 8px">'
                % (_esc(r["p_id"]), counted if counted is not None else "")
            )
        table_rows += (
            "<tr%s><td>%s</td><td>%s</td><td>%s</td><td class='num'>%d</td><td class='num'>%s</td><td class='num'>%s</td></tr>"
            % (" class='audit-hit'" if r["p_id"] == hit_id else "",
               _esc(r["p_id"]), _esc(r["p_name"]), _esc(r["cat_name"] or "-"),
               sys_qty, counted_cell, diff_txt)
        )
    lookup_html = ""
    if lookup:
        lookup_html = (
            '<p class="flash">Found: <b>%s</b> — code %s, system stock %d %s.</p>'
            % (_esc(lookup["p_name"]), _esc(lookup["p_id"]), lookup["qty"], _esc(lookup["mesure"] or ""))
        )
    elif lookup_miss:
        lookup_html = '<p class="flash error">No product with code &lsquo;%s&rsquo;.</p>' % _esc(lookup_code)
    if is_open:
        actions = """
<div class="toolbar no-print">
  <button type="submit">Save Counts</button>
  <button type="submit" formaction="/audit/__AID__/apply" onclick="return confirm('Apply all differences to stock and close this audit?')">Apply Adjustments &amp; Close</button>
  <a class="btn btn-ghost" href="/audit">Back to Audits</a>
</div>""".replace("__AID__", str(aid))
        table_open = '<form method="post" action="/audit/%d">' % aid
        table_close = "</form>"
    else:
        actions = '<div class="toolbar"><a class="btn btn-ghost" href="/audit">Back to Audits</a></div>'
        table_open = ""
        table_close = ""
    body = """
<h2>Stock Audit #__AID__ — __STATUS__</h2>
<p class="hint">Started __STARTED__ by __BY____NOTE__ Counts are compared with the system stock shown; differences are applied only when you press Apply.</p>
<div class="panel"><h3>Find Product by Code</h3>
  <form method="get" action="/audit/__AID__"><div class="toolbar">
    <input name="code" placeholder="e.g. P042 or product name" value="__CODE__">
    <button type="submit" class="btn-small">Find</button>
  </div></form>__LOOKUP__
</div>
__TABLE_OPEN__
<div class="panel"><table data-no-enhance><tr><th>Code</th><th>Product</th><th>Category</th><th class='num'>System</th><th class='num'>Counted</th><th class='num'>Difference</th></tr>__ROWS__</table></div>
__ACTIONS__
__TABLE_CLOSE__
""" .replace("__AID__", str(aid)).replace("__STATUS__", _esc(sess["status"])) \
        .replace("__STARTED__", _fmt_date(sess["started_on"])).replace("__BY__", _esc(sess["by_name"] or "-")) \
        .replace("__NOTE__", (" — " + _esc(sess["note"]) + ". ") if sess["note"] else "") \
        .replace("__CODE__", _esc(lookup_code)).replace("__LOOKUP__", lookup_html) \
        .replace("__ROWS__", table_rows).replace("__ACTIONS__", actions) \
        .replace("__TABLE_OPEN__", table_open).replace("__TABLE_CLOSE__", table_close)
    return page("Stock Audit #%d" % aid, body, active="audit")


@app.route("/audit/<int:aid>/apply", methods=["POST"])
def audit_apply(aid):
    db = get_db()
    sess = db.execute("SELECT * FROM audit_sessions WHERE id=?", (aid,)).fetchone()
    if sess is None:
        flash("Audit session not found.", "error")
        return redirect(url_for("audit_list"))
    if sess["status"] != "open":
        flash("This audit is already closed.", "error")
        return redirect(url_for("audit_detail", aid=aid))
    _audit_save_counts(db, aid)
    applied = 0
    for c in db.execute("SELECT * FROM audit_counts WHERE session_id=?", (aid,)).fetchall():
        if c["counted_qty"] is None or c["counted_qty"] == c["system_qty"]:
            continue
        db.execute("UPDATE products SET qty=? WHERE p_id=?", (c["counted_qty"], c["p_id"]))
        log_stock(db, c["p_id"], c["p_name"], c["counted_qty"] - c["system_qty"], "Stock audit #%d" % aid)
        applied += 1
    db.execute("UPDATE audit_sessions SET status='closed' WHERE id=?", (aid,))
    db.commit()
    log_activity(db, "audit", "Applied stock audit #%d: %d product(s) adjusted" % (aid, applied))
    db.commit()
    flash("Audit #%d applied: %d product(s) adjusted, session closed." % (aid, applied))
    return redirect(url_for("audit_detail", aid=aid))


@app.route("/audit/delete/<int:aid>", methods=["POST"])
@admin_required
def audit_delete(aid):
    db = get_db()
    sess = db.execute("SELECT * FROM audit_sessions WHERE id=?", (aid,)).fetchone()
    if sess is None:
        flash("Audit session not found.", "error")
    elif sess["status"] != "open":
        flash("Only an open audit session can be deleted.", "error")
    else:
        db.execute("DELETE FROM audit_counts WHERE session_id=?", (aid,))
        db.execute("DELETE FROM audit_sessions WHERE id=?", (aid,))
        db.commit()
        log_activity(db, "audit-delete", "Deleted open audit session #%d" % aid)
        db.commit()
        flash("Audit session #%d deleted." % aid)
    return redirect(url_for("audit_list"))


@app.route("/orders/export.csv")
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
def customers():
    db = get_db()
    if request.method == "POST":
        if request.form.get("form_kind", "") == "add_customer":
            # Add Customer form -- a new person with no orders yet.
            name = request.form.get("cust_name", "").strip()
            phone = request.form.get("phone", "").strip() or None
            address = request.form.get("address", "").strip() or None
            email = request.form.get("email", "").strip() or None
            if not name:
                flash("Customer ka naam bharna zaroori hai.", "error")
                return redirect(url_for("customers"))
            if email and not _valid_email(email):
                flash("That email address looks invalid.", "error")
                return redirect(url_for("customers"))
            exists = db.execute(
                "SELECT 1 FROM customers WHERE UPPER(name)=UPPER(?)", (name,)
            ).fetchone()
            if exists:
                flash("Customer '%s' pehle se hai." % name, "error")
                return redirect(url_for("customers"))
            try:
                db.execute(
                    "INSERT INTO customers (name, phone, address, email, created_on)"
                    " VALUES (?,?,?,?,?)",
                    (name, phone, address, email, _today()),
                )
                db.commit()
            except sqlite3.IntegrityError:
                flash("Customer '%s' pehle se hai." % name, "error")
                return redirect(url_for("customers"))
            log_activity(db, "customer", "Added customer %s" % name)
            db.commit()
            flash("Customer %s add ho gaya." % name)
            return redirect(url_for("customers"))
        if request.form.get("form_kind", "") == "set_email":
            # Inline email edit on a customer's ledger panel.
            c_name = request.form.get("c_name", "").strip()
            email = request.form.get("email", "").strip() or None
            if email and not _valid_email(email):
                flash("That email address looks invalid.", "error")
                return redirect(url_for("customers"))
            if not c_name:
                flash("Choose a customer first.", "error")
                return redirect(url_for("customers"))
            row = db.execute("SELECT id FROM customers WHERE UPPER(name)=UPPER(?)", (c_name,)).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO customers (name, phone, address, email, created_on) VALUES (?,?,?,?,?)",
                    (c_name, None, None, email, _today()),
                )
            else:
                db.execute("UPDATE customers SET email=? WHERE id=?", (email, row["id"]))
            db.commit()
            flash("Email saved for %s." % c_name)
            return redirect(url_for("customers"))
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
    # Payment dropdown + ledger: customers table UNION names from orders,
    # so a newly added customer appears immediately, before any order.
    names = db.execute(
        "SELECT name AS c_name FROM customers "
        "UNION SELECT c_name FROM customer_orders ORDER BY c_name"
    ).fetchall()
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
        em_row = db.execute("SELECT email FROM customers WHERE UPPER(name)=UPPER(?)", (c_name,)).fetchone()
        ledger.append({"name": c_name, "orders": orders, "total": total, "paid": paid, "pays": pays,
                       "email": (em_row["email"] if em_row else "") or ""})
    panels = []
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
        panels.append("""
<div class="panel"><h3>__NAME__</h3>
<p class="hint">__N__ order(s) &middot; Total __TOTAL__ &middot; Paid __PAID__ &middot; Balance due __DUE__ &middot; Email __EMAIL__</p>
<form method="post" action="/customers" style="margin-bottom:10px"><input type="hidden" name="form_kind" value="set_email"><input type="hidden" name="c_name" value="__NAME__"><input type="email" name="email" value="__EMAIL__" placeholder="Add email" style="width:240px"> <button type="submit" class="btn-small">Save Email</button></form>
<table><tr><th>Order</th><th>Product</th><th class='num'>Qty</th><th class='num'>Total</th><th>Date</th><th>Status</th></tr>__ORDERS__</table>
<h3 style="margin-top:18px">Payment History</h3>
__PAYS__
</div>""".replace("__NAME__", _esc(led["name"])).replace("__N__", str(len(led["orders"]))) \
            .replace("__TOTAL__", _rs(led["total"])).replace("__PAID__", _rs(led["paid"])) \
            .replace("__DUE__", _rs(led["total"] - led["paid"])).replace("__ORDERS__", o_rows) \
            .replace("__EMAIL__", _esc(led["email"])) \
            .replace("__PAYS__", ("<table><tr><th>Date</th><th>Method</th><th class='num'>Amount</th><th>Order</th><th>Note</th></tr>" + p_rows + "</table>") if p_rows else "<p class='muted'>No payments recorded yet.</p>"))
    # Ledger paging (display-only): first 5 panels render as-is; the rest
    # hide behind the same Show more / Show less toggle the Returns page
    # uses, so the Hindi translation applies unchanged. 5 or fewer
    # customers render exactly as before -- no button, no hidden container.
    if len(panels) > 5:
        sections = "".join(panels[:5]) + """
<button type="button" class="btn-small btn-ghost" data-more="Show more" data-less="Show less" onclick="var m=document.getElementById('custMore');m.hidden=!m.hidden;this.textContent=m.hidden?this.dataset.more:this.dataset.less;">Show more</button>
<div id="custMore" hidden>""" + "".join(panels[5:]) + "</div>"
    else:
        sections = "".join(panels)
    body = """
<h2>Customer Management</h2>
<p class="hint">Customer ledger — every customer's orders, totals, paid amount and balance due, plus payment history.</p>
<div class="panel"><h3>Add Customer</h3>
  <form method="post" action="/customers"><div class="form-grid">
    <input type="hidden" name="form_kind" value="add_customer">
    <div class="field"><label>Customer Name</label><input name="cust_name" placeholder="e.g. Ramesh Kumar" required></div>
    <div class="field"><label>Phone</label><input name="phone" placeholder="e.g. 9876543210"></div>
    <div class="field"><label>Email</label><input name="email" type="email" placeholder="e.g. rahul@example.com"></div>
    <div class="field"><label>PIN Code</label><input id="pinCust" inputmode="numeric" maxlength="6" placeholder="e.g. 226001" autocomplete="off"><div id="pinCustMsg" class="hint"></div></div>
    <div class="field"><label>Address</label><input id="addrCust" name="address" placeholder="Optional"></div>
  </div><button type="submit">Add Customer</button></form>
</div>
<div class="panel"><h3>Record a Payment</h3>
  <form method="post" action="/customers"><div class="form-grid">
    <div class="field"><label>Customer</label><select name="c_name">__OPTS__</select></div>
    <div class="field"><label>Amount (&#8377;)</label><input name="amount" type="number" step="0.01" min="0" required></div>
    <div class="field"><label>Method</label><select name="method"><option>Cash</option><option>UPI</option><option>QR</option><option>Card</option><option>Bank Transfer</option></select></div>
    <div class="field"><label>Date</label><input name="pay_date" type="date" value="__TODAY__"></div>
    <div class="field"><label>Order (optional)</label><input name="orderno" placeholder="e.g. SO-101"></div>
    <div class="field"><label>Note</label><input name="note" placeholder="e.g. Partial payment"></div>
  </div><button type="submit">Record Payment</button></form>
</div>
__SECTIONS__
""" .replace("__OPTS__", "".join('<option>%s</option>' % _esc(n[0]) for n in names)) \
        .replace("__TODAY__", _today()).replace("__SECTIONS__", sections if sections else "<p class='muted'>No customers yet.</p>")
    body += PIN_SCRIPT
    return page("Customers", body, active="customers")


# ---------------------------------------------------------------------------
# Enterprise routes - Notifications center, Activity, Stock history
# ---------------------------------------------------------------------------
@app.route("/notifications")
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
    if is_admin():
        body += """<div class="panel"><h3>Email Offers</h3><p class="hint">Send a festival offer or notification to customers by email — each customer gets their own message.</p><p><a class="btn" href="/notifications/send">Send Offers</a> <a class="btn btn-ghost" href="/email-log">Email Log</a></p></div>"""
    return page("Notifications", body, active="notifications")


def _broadcast_recipients(db):
    """(name, email) for every customer with a saved valid email,
    deduplicated by lowercase email, sorted by name. Nobody without
    a stored address is ever mailed."""
    seen = {}
    for r in db.execute("SELECT name, email FROM customers WHERE email IS NOT NULL AND email != '' ORDER BY name").fetchall():
        email = (r["email"] or "").strip()
        if _valid_email(email):
            seen.setdefault(email.lower(), ((r["name"] or "").strip(), email))
    return sorted(seen.values())


@app.route("/notifications/send", methods=["GET", "POST"])
@admin_required
def send_offers():
    db = get_db()
    recipients = _broadcast_recipients(db)
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        message = request.form.get("message", "").strip()
        if not subject or not message:
            flash("Subject and message are both needed.", "error")
            return redirect(url_for("send_offers"))
        if not recipients:
            flash("No customer has an email address saved yet.", "error")
            return redirect(url_for("send_offers"))
        if len(recipients) > EMAIL_BROADCAST_CAP:
            flash("Too many recipients (%d) — at most %d customers per send. Split the list and send in batches." % (len(recipients), EMAIL_BROADCAST_CAP), "error")
            return redirect(url_for("send_offers"))
        if not _email_configured(db):
            flash("Email is not set up yet — add the Brevo API key or the SMTP details in Settings first.", "error")
            return redirect(url_for("send_offers"))
        shop_name = _shop_name(db)
        bodies = []
        for name, email in recipients:
            greet = name or "Customer"
            html = ("<p>Namaste %s,</p><p>%s</p>"
                    "<hr><p><small>%s<br>Reply to this email to stop these offers.</small></p>"
                    % (_esc(greet), _esc(message).replace("\n", "<br>"), _esc(shop_name)))
            text = ("Namaste %s,\n\n%s\n\n--\n%s\nReply to this email to stop these offers."
                    % (greet, message, shop_name))
            bodies.append((name, email, html, text))
        if _brevo_configured(db):
            # Brevo has no shared-connection send: one HTTPS call per
            # recipient. A failure (incl. a 429 rate-limit) fails only
            # that recipient; the rest of the batch still goes out.
            results = [_send_email(db, to_email=email, to_name=name or "",
                                   subject=subject, html=html, text=text)
                       for name, email, html, text in bodies]
        else:
            _host, _port, _user, _pw, _sec, sender, sender_name = _smtp_config(db)
            messages = [_build_email(sender=sender, sender_name=sender_name, to_email=email,
                                     to_name=name or "", subject=subject, html=html, text=text)
                        for name, email, html, text in bodies]
            results = _smtp_send_many(db, messages)
        sent = sum(1 for ok, _d in results if ok)
        for (name, email), (ok, detail) in zip(recipients, results):
            _log_email(db, "offer", email, subject, None, "sent" if ok else "failed", detail)
        if sent == len(recipients):
            flash("Offer sent to %d customers." % sent)
        else:
            flash("Offer sent to %d of %d customers — check the Email Log for failures." % (sent, len(recipients)), "error")
        return redirect(url_for("send_offers"))
    body = """
<h2>Send Offers</h2>
<p class="hint">Email an offer or festival notification to every customer with a saved email address. Each customer gets their own message — nobody sees anyone else's address.</p>
<div class="panel"><h3>New Offer</h3>
  <p class="hint">__COUNT__ customers have an email address. At most 100 per send — split into batches if there are more.</p>
  <form method="post" action="/notifications/send"><div class="form-grid">
    <div class="field"><label>Subject</label><input name="subject" placeholder="e.g. Diwali Offer — 20% off everything!" required></div>
  </div>
  <div class="field"><label>Message</label><textarea name="message" rows="6" placeholder="Write the offer here — Hindi or English." required style="width:100%"></textarea></div>
  <button type="submit">Send to __COUNT__ Customers</button></form>
</div>
<p class="hint">Every mail ends with the shop name and "Reply to this email to stop these offers." Sends are listed in the <a href="/email-log">Email Log</a>.</p>
""".replace("__COUNT__", str(len(recipients)))
    return page("Send Offers", body, active="send_offers")


@app.route("/email-log")
@admin_required
def email_log():
    rows = get_db().execute(
        "SELECT * FROM email_log ORDER BY id DESC LIMIT 200"
    ).fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (_fmt_date(r["created_on"]), _esc(r["kind"]), _esc(r["to_email"]), _esc(r["subject"] or "-"),
           _esc(r["orderno"] or "-"), _esc(r["sent_by"] or "-"),
           '<span class="badge badge-green">sent</span>' if r["status"] == "sent" else '<span class="badge badge-red">failed</span>',
           _esc(r["detail"] or "-"))
        for r in rows
    )
    body = """
<h2>Email Log</h2>
<p class="hint">Every invoice, offer and test email sent from the shop — newest first.</p>
<div class="panel"><table><tr><th>Date</th><th>Kind</th><th>To</th><th>Subject</th><th>Order</th><th>By</th><th>Status</th><th>Detail</th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='8' class='muted'>No emails sent yet.</td></tr>")
    return page("Email Log", body, active="email_log")


@app.route("/activity")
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
@admin_required
def users():
    rows = get_db().execute("SELECT id, name, email, role, created_on FROM users ORDER BY id").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/users/role/%d' style='display:inline'>"
        "<select name='role'>%s</select> <button type='submit' class='btn-small'>Set Role</button></form></td>"
        "<td><form method='post' action='/users/set-password/%d' style='display:inline'>"
        "<input type='password' name='password' placeholder='New password' required minlength='6' style='width:130px'> "
        "<button type='submit' class='btn-small'>Set Password</button></form></td></tr>"
        % (
            _esc(r["name"]), _esc(r["email"]), _esc(r["role"]), _fmt_date(r["created_on"] or ""),
            r["id"],
            "".join('<option value="%s"%s>%s</option>' % (role, " selected" if role == r["role"] else "", role)
                    for role in ("admin", "staff", "customer")),
            r["id"],
        )
        for r in rows
    )
    body = """
<h2>User Management</h2>
<p class="hint">Shop user accounts. Admin sees everything including cost prices and deletes; staff cannot delete and cannot see cost prices; customer is view-only for management actions. Roles are enforced on the server, not just by hiding buttons.</p>
<div class="panel"><h3>Add User</h3>
  <form method="post" action="/users/add"><div class="form-grid">
    <div class="field"><label>Name</label><input name="name" placeholder="e.g. Ramesh Kumar" required></div>
    <div class="field"><label>Email</label><input name="email" placeholder="staff@shop.com (staff/admin)"></div>
    <div class="field"><label>Role</label><select name="role"><option value="staff">staff</option><option value="admin">admin</option><option value="customer">customer</option></select></div>
    <div class="field"><label>Phone</label><input name="phone" inputmode="numeric" placeholder="10-digit mobile (customer)"></div>
    <div class="field"><label>Password</label><input type="password" name="password" required minlength="6" autocomplete="new-password"></div>
  </div><p class="hint">Customer accounts log in with their mobile number; the email is made from it automatically. Staff and admin log in with email (or name) + password. Passwords are stored hashed, never shown.</p>
  <button type="submit">Add User</button></form>
</div>
<div class="panel"><table><tr><th>Name</th><th>Email</th><th>Role</th><th>Joined</th><th></th><th>Set Password</th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='6' class='muted'>No users yet.</td></tr>")
    return page("User Management", body, active="users")


@app.route("/users/add", methods=["POST"])
@admin_required
def add_user():
    db = get_db()
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    role = request.form.get("role", "").strip()
    phone = _norm_phone(request.form.get("phone", ""))
    pw = request.form.get("password", "")
    if not name or role not in ("admin", "staff", "customer"):
        flash("Fill the name and choose a valid role.", "error")
    elif role == "customer" and not phone:
        flash("A customer account needs a 10-digit mobile number.", "error")
    elif role in ("admin", "staff") and ("@" not in email or " " in email):
        flash("Enter a valid email for staff/admin accounts.", "error")
    elif len(pw) < 6:
        flash("Password must be at least 6 characters.", "error")
    else:
        if role == "customer":
            email = phone + "@customer.local"
        if db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone():
            flash("An account with that email already exists.", "error")
            return redirect(url_for("users"))
        try:
            db.execute(
                "INSERT INTO users (name, email, role, phone, password_hash, created_on)"
                " VALUES (?,?,?,?,?,?)",
                (name, email, role, phone or None, generate_password_hash(pw), _today()),
            )
            if role == "customer":
                db.execute(
                    "INSERT INTO customers (name, phone, created_on) VALUES (?,?,?)"
                    " ON CONFLICT(name) DO UPDATE SET phone=excluded.phone",
                    (name, phone, _today()),
                )
            db.commit()
        except sqlite3.IntegrityError:
            db.rollback()
            flash("An account with that email already exists.", "error")
            return redirect(url_for("users"))
        log_activity(db, "add_user", "Admin added %s (%s) as %s" % (name, email, role))
        db.commit()
        flash("User %s added as %s." % (name, role))
    return redirect(url_for("users"))


@app.route("/users/set-password/<int:uid>", methods=["POST"])
@admin_required
def set_user_password(uid):
    db = get_db()
    pw = request.form.get("password", "")
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if target is None:
        flash("User not found.", "error")
    elif len(pw) < 6:
        flash("Password must be at least 6 characters.", "error")
    else:
        db.execute(
            "UPDATE users SET password_hash=? WHERE id=?",
            (generate_password_hash(pw), uid),
        )
        db.commit()
        log_activity(db, "set_password", "Admin reset password for %s" % target["email"])
        db.commit()
        flash("Password set for %s." % target["email"])
    return redirect(url_for("users"))


@app.route("/users/role/<int:uid>", methods=["POST"])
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


def _key_status(name, env_val, db):
    if env_val:
        return "set via environment"
    saved = get_setting(db, name)
    return ("saved \u2022\u2022\u2022\u2022" + saved[-4:]) if saved else "not set"


@app.route("/settings", methods=["GET", "POST"])
def settings():
    """Shop settings -- name + UPI ID for the invoice payment QR.
    Anyone signed in can view; only admins can change."""
    db = get_db()
    if request.method == "POST":
        if not is_admin():
            flash("Admin role required to change settings.", "error")
            return redirect(url_for("settings"))
        upi_id = request.form.get("upi_id", "").strip()
        shop_name = request.form.get("shop_name", "").strip() or "Sales & Inventory"
        # Env-backed values are never clobbered by a form save: when the
        # env var is set it wins, and the DB value stays as the fallback
        # (the fields are also disabled in the form when env-set, so a
        # normal save submits nothing for them).
        if not _env_set("upi_id"):
            if upi_id and ("@" not in upi_id or " " in upi_id):
                flash("UPI ID looks invalid — it should look like name@bank.", "error")
                return redirect(url_for("settings"))
            set_setting(db, "upi_id", upi_id)
        if not _env_set("shop_name"):
            set_setting(db, "shop_name", shop_name)
        for field in ("gemini_api_key", "groq_api_key"):
            val = request.form.get(field, "").strip()
            if request.form.get("clear_" + field):
                set_setting(db, field, "")
            elif val:
                if len(val) > 200 or any(c.isspace() for c in val):
                    flash("That API key looks invalid.", "error")
                    return redirect(url_for("settings"))
                set_setting(db, field, val)
        set_setting(db, "ai_keyless", "on" if request.form.get("ai_keyless") else "off")
        smtp_host = request.form.get("smtp_host", "").strip()
        smtp_port = request.form.get("smtp_port", "").strip()
        smtp_user = request.form.get("smtp_user", "").strip()
        smtp_sender = request.form.get("smtp_sender", "").strip()
        smtp_sender_name = request.form.get("smtp_sender_name", "").strip()
        smtp_security = request.form.get("smtp_security", "starttls").strip()
        if not _env_set("smtp_port") and smtp_port and not smtp_port.isdigit():
            flash("SMTP port must be a number.", "error")
            return redirect(url_for("settings"))
        if not _env_set("smtp_sender") and smtp_sender and not _valid_email(smtp_sender):
            flash("Sender email looks invalid.", "error")
            return redirect(url_for("settings"))
        if smtp_security not in ("starttls", "ssl"):
            smtp_security = "starttls"
        if not _env_set("smtp_host"):
            set_setting(db, "smtp_host", smtp_host or "smtp.gmail.com")
        if not _env_set("smtp_port"):
            set_setting(db, "smtp_port", smtp_port or "587")
        if not _env_set("smtp_user"):
            set_setting(db, "smtp_user", smtp_user)
        if not _env_set("smtp_sender"):
            set_setting(db, "smtp_sender", smtp_sender)
        if not _env_set("smtp_sender_name"):
            set_setting(db, "smtp_sender_name", smtp_sender_name)
        if not _env_set("smtp_security"):
            set_setting(db, "smtp_security", smtp_security)
        smtp_pw = request.form.get("smtp_password", "").strip()
        if _env_set("smtp_password"):
            pass  # env wins; DB fallback untouched (incl. clear checkbox)
        elif request.form.get("clear_smtp_password"):
            set_setting(db, "smtp_password", "")
        elif smtp_pw:
            if len(smtp_pw) > 200 or any(c.isspace() for c in smtp_pw):
                flash("That SMTP password looks invalid.", "error")
                return redirect(url_for("settings"))
            set_setting(db, "smtp_password", smtp_pw)
        brevo_key = request.form.get("brevo_api_key", "").strip()
        if _env_set("brevo_api_key"):
            pass  # env wins; DB fallback untouched (incl. clear checkbox)
        elif request.form.get("clear_brevo_api_key"):
            set_setting(db, "brevo_api_key", "")
        elif brevo_key:
            if len(brevo_key) > 200 or any(c.isspace() for c in brevo_key):
                flash("That Brevo API key looks invalid.", "error")
                return redirect(url_for("settings"))
            set_setting(db, "brevo_api_key", brevo_key)
        db.commit()
        log_activity(db, "settings", "Updated shop settings (UPI ID %s)" % ("set" if _upi_id(db) else "cleared"))
        db.commit()
        flash("Settings saved.")
        return redirect(url_for("settings"))
    upi_id = _upi_id(db)
    shop_name = _shop_name(db)
    status = ("Payment QR is ON — invoices show a scannable UPI QR for %s." % _esc(upi_id)) if upi_id \
        else "No UPI ID saved yet — invoices show a hint instead of a payment QR."
    if _env_set("upi_id"):
        status += " (UPI ID set via environment)"
    body = """
<h2>Settings</h2>
<p class="hint">Shop details used across the app — the name on invoices and the UPI ID for payment QR codes.</p>
<div class="panel"><dl class="kv"><dt>UPI QR status</dt><dd>__STATUS__</dd></dl>
  <form method="post" action="/settings"><div class="form-grid">
    <div class="field"><label>Shop Name __SHOP_ENV__</label><input name="shop_name" value="__SHOP__" placeholder="Sales & Inventory" __SHOP_ATTRS__></div>
    <div class="field"><label>UPI ID __UPI_ENV__</label><input name="upi_id" value="__UPI__" placeholder="e.g. myshop@okhdfcbank" __UPI_ATTRS__></div>
  </div><p class="hint">The UPI ID is shown on every invoice as a scannable QR code with the invoice total. Leave it blank to hide the QR. Values set as Render environment variables (UPI_ID, SHOP_NAME) survive deploys and are shown here read-only.</p>
  <h3 style="margin-top:22px">Free AI &amp; API keys</h3>
  <p class="hint" style="padding-left:0">Optional. Paste a free key to power the AI Assistant, AI Insights and product descriptions. Keys are stored only in this shop's database and are never shown again.</p>
  <div class="form-grid">
    <div class="field"><label>Gemini API key <span class="muted">(__GEM_STATUS__)</span></label><input type="password" name="gemini_api_key" autocomplete="off" placeholder="Paste to set or replace &mdash; free at ai.google.dev"><label><input type="checkbox" name="clear_gemini_api_key"> Remove saved key</label></div>
    <div class="field"><label>Groq API key <span class="muted">(__GROQ_STATUS__)</span></label><input type="password" name="groq_api_key" autocomplete="off" placeholder="Paste to set or replace &mdash; free at console.groq.com"><label><input type="checkbox" name="clear_groq_api_key"> Remove saved key</label></div>
  </div>
  <label style="margin-top:6px"><input type="checkbox" name="ai_keyless" __KEYLESS__> Use the free keyless AI when no key works (questions about your shop totals are sent to a public free AI service; turn off to keep everything private)</label>
  <h3 style="margin-top:22px">Email</h3>
  <p class="hint" style="padding-left:0">Invoices and offer mails go out through Brevo when its API key is set below (recommended — this server blocks SMTP, so Brevo is how mail actually goes out). The sender is the Gmail you verified in Brevo, taken from the SMTP sender / user fields below. Keys are stored only in this shop's database and never shown again. The SMTP details are kept as a fallback for servers where SMTP works. Values set as Render environment variables (BREVO_API_KEY, SMTP_*) survive deploys and are shown here read-only.</p>
  <div class="form-grid">
    <div class="field"><label>Brevo API key <span class="muted">(__BREVO_STATUS__)</span></label><input type="password" name="brevo_api_key" autocomplete="off" placeholder="Paste to set or replace &mdash; free at brevo.com"><label><input type="checkbox" name="clear_brevo_api_key"> Remove saved key</label></div>
    <div class="field"><label>SMTP host __SMTP_HOST_ENV__</label><input name="smtp_host" value="__SMTP_HOST__" placeholder="smtp.gmail.com" __SMTP_HOST_ATTRS__></div>
    <div class="field"><label>SMTP port __SMTP_PORT_ENV__</label><input name="smtp_port" value="__SMTP_PORT__" placeholder="587" inputmode="numeric" __SMTP_PORT_ATTRS__></div>
    <div class="field"><label>SMTP user __SMTP_USER_ENV__</label><input name="smtp_user" value="__SMTP_USER__" placeholder="you@gmail.com" autocomplete="off" __SMTP_USER_ATTRS__></div>
    <div class="field"><label>SMTP password <span class="muted">(__SMTP_PW_STATUS__)</span></label><input type="password" name="smtp_password" autocomplete="off" placeholder="Paste to set or replace"><label><input type="checkbox" name="clear_smtp_password"> Remove saved password</label></div>
    <div class="field"><label>Security __SEC_ENV__</label><select name="smtp_security" __SEC_ATTRS__><option value="starttls" __SEC_TLS__>STARTTLS (port 587)</option><option value="ssl" __SEC_SSL__>SSL (port 465)</option></select></div>
    <div class="field"><label>Sender email __SMTP_SENDER_ENV__</label><input name="smtp_sender" value="__SMTP_SENDER__" placeholder="you@gmail.com" __SMTP_SENDER_ATTRS__></div>
    <div class="field"><label>Sender name __SMTP_SENDER_NAME_ENV__</label><input name="smtp_sender_name" value="__SMTP_SENDER_NAME__" placeholder="Shop name" __SMTP_SENDER_NAME_ATTRS__></div>
  </div>
  __ADMIN_NOTE__
  <button type="submit">Save Settings</button></form>
</div>
<div class="panel"><h3>Send a Test Email</h3>
  <p class="hint">Sends a short test message to the address you type — this checks the email setup and send in one go.</p>
  <form method="post" action="/settings/test-email"><div class="form-grid">
    <div class="field"><label>Send test to</label><input name="test_email" type="email" placeholder="you@example.com" required></div>
  </div><button type="submit">Send Test Email</button></form>
</div>
""" .replace("__STATUS__", status).replace("__GEM_STATUS__", _key_status("gemini_api_key", GEMINI_API_KEY, db)) \
        .replace("__GROQ_STATUS__", _key_status("groq_api_key", GROQ_API_KEY, db)) \
        .replace("__KEYLESS__", "checked" if (AI_KEYLESS_ENV and get_setting(db, "ai_keyless") != "off") else "").replace("__SHOP__", _esc(shop_name)).replace("__UPI__", _esc(upi_id)) \
        .replace("__SHOP_ENV__", _env_note("shop_name")).replace("__SHOP_ATTRS__", _env_attrs("shop_name")) \
        .replace("__UPI_ENV__", _env_note("upi_id")).replace("__UPI_ATTRS__", _env_attrs("upi_id")) \
        .replace("__SMTP_HOST__", _esc(_setting(db, "smtp_host", "smtp.gmail.com"))).replace("__SMTP_PORT__", _esc(_setting(db, "smtp_port", "587"))) \
        .replace("__SMTP_HOST_ENV__", _env_note("smtp_host")).replace("__SMTP_HOST_ATTRS__", _env_attrs("smtp_host")) \
        .replace("__SMTP_PORT_ENV__", _env_note("smtp_port")).replace("__SMTP_PORT_ATTRS__", _env_attrs("smtp_port")) \
        .replace("__BREVO_STATUS__", _key_status("brevo_api_key", _env_value("BREVO_API_KEY"), db)) \
        .replace("__SMTP_USER__", _esc(_setting(db, "smtp_user"))).replace("__SMTP_PW_STATUS__", _key_status("smtp_password", _env_value("SMTP_PASSWORD"), db)) \
        .replace("__SMTP_USER_ENV__", _env_note("smtp_user")).replace("__SMTP_USER_ATTRS__", _env_attrs("smtp_user")) \
        .replace("__SEC_TLS__", "selected" if _setting(db, "smtp_security", "starttls") != "ssl" else "").replace("__SEC_SSL__", "selected" if _setting(db, "smtp_security", "starttls") == "ssl" else "") \
        .replace("__SEC_ENV__", _env_note("smtp_security")).replace("__SEC_ATTRS__", _env_attrs("smtp_security")) \
        .replace("__SMTP_SENDER__", _esc(_setting(db, "smtp_sender"))).replace("__SMTP_SENDER_NAME__", _esc(_setting(db, "smtp_sender_name"))) \
        .replace("__SMTP_SENDER_ENV__", _env_note("smtp_sender")).replace("__SMTP_SENDER_ATTRS__", _env_attrs("smtp_sender")) \
        .replace("__SMTP_SENDER_NAME_ENV__", _env_note("smtp_sender_name")).replace("__SMTP_SENDER_NAME_ATTRS__", _env_attrs("smtp_sender_name")) \
        .replace("__ADMIN_NOTE__", "" if is_admin() else '<p class="hint">Only an admin can change settings.</p>')
    return page("Settings", body, active="settings")


@app.route("/settings/test-email", methods=["POST"])
@admin_required
def settings_test_email():
    db = get_db()
    to_email = request.form.get("test_email", "").strip()
    if not _valid_email(to_email):
        flash("Enter a valid email address for the test.", "error")
        return redirect(url_for("settings"))
    if not _email_configured(db):
        flash("Email is not set up yet — fill in the Brevo API key or the SMTP details above first.", "error")
        return redirect(url_for("settings"))
    shop_name = _shop_name(db)
    ok, detail = _send_email(db, to_email=to_email, to_name="", subject="Test email — %s" % shop_name,
                             html="<p>This is a test email from %s. If you can read this, email works.</p>" % _esc(shop_name),
                             text="This is a test email from %s. If you can read this, email works." % shop_name)
    _log_email(db, "test", to_email, "Test email — %s" % shop_name, None, "sent" if ok else "failed", detail)
    if ok:
        flash("Test email sent to %s." % to_email)
    else:
        flash("Test email failed: %s" % detail, "error")
    return redirect(url_for("settings"))


@app.route("/profile", methods=["GET", "POST"])
def profile():
    u = current_user()
    db = get_db()
    if request.method == "POST":
        if request.form.get("form") == "email":
            if u["role"] != "customer":
                flash("Only customer accounts set an email here.", "error")
                return redirect(url_for("profile"))
            email = request.form.get("email", "").strip() or None
            if email and not _valid_email(email):
                flash("That email address looks invalid.", "error")
                return redirect(url_for("profile"))
            if not _norm_phone(u["phone"]):
                flash("No phone number on this account — ask the admin to add one.", "error")
                return redirect(url_for("profile"))
            _save_customer_email(db, u["name"], u["phone"], email)
            flash("Email saved." if email else "Email removed.")
            return redirect(url_for("profile"))
        current = request.form.get("current", "")
        new = request.form.get("new", "")
        confirm = request.form.get("confirm", "")
        stored = db.execute(
            "SELECT password_hash FROM users WHERE id=?", (u["id"],)
        ).fetchone()
        stored_hash = stored["password_hash"] if stored else None
        if stored_hash and not check_password_hash(stored_hash, current):
            flash("Current password is wrong.", "error")
        elif not stored_hash:
            flash("No password is set for this account yet — ask the admin to set one on the Users page.", "error")
        elif len(new) < 6:
            flash("New password must be at least 6 characters.", "error")
        elif new != confirm:
            flash("New passwords do not match.", "error")
        else:
            db.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (generate_password_hash(new), u["id"]),
            )
            db.commit()
            log_activity(db, "change_password", "Password changed for %s" % u["email"])
            db.commit()
            flash("Password changed.")
        return redirect(url_for("profile"))
    role_desc = {
        "admin": "Full access — cost prices, deletes, user management, backup and restore.",
        "staff": "Can add/edit and record sales — cannot delete records or see cost prices.",
        "customer": "Shop user — management actions are limited.",
    }.get(u["role"], "")
    # Customers see their real (customers-table) email, not the synthetic
    # phone@customer.local login id.
    cust_email = _customer_email_by_phone(db, u["phone"]) if u["role"] == "customer" else ""
    display_email = cust_email or (u["email"] if u["role"] != "customer" else "—")
    email_panel = """
<div class="panel"><h3>Email for Invoices &amp; Offers</h3>
  <p class="hint">Your bills and shop offers go to this address.</p>
  <form method="post" action="/profile"><input type="hidden" name="form" value="email"><div class="form-grid">
    <div class="field"><label>Email</label><input name="email" type="email" value="__CUST_EMAIL__" placeholder="you@example.com"></div>
  </div><button type="submit">Save Email</button></form>
</div>
""".replace("__CUST_EMAIL__", _esc(cust_email)) if u["role"] == "customer" else ""
    body = """
<h2>Profile</h2>
<p class="hint">Your signed-in account.</p>
<div class="panel"><dl class="kv">
  <dt>Name</dt><dd>__NAME__</dd>
  <dt>Email</dt><dd>__EMAIL__</dd>
  <dt>Phone</dt><dd>__PHONE__</dd>
  <dt>Role</dt><dd>__ROLE__</dd>
  <dt>Access</dt><dd>__DESC__</dd>
  <dt>Theme</dt><dd>Use the sun/moon toggle in the topbar — saved on this device.</dd>
  <dt>Joined</dt><dd>__JOINED__</dd>
</dl></div>
__EMAIL_PANEL__
<div class="panel"><h3>Change Password</h3>
  <form method="post" action="/profile"><input type="hidden" name="form" value="password"><div class="form-grid">
    <div class="field"><label>Current password</label><input type="password" name="current" required autocomplete="current-password"></div>
    <div class="field"><label>New password</label><input type="password" name="new" required minlength="6" autocomplete="new-password"></div>
    <div class="field"><label>Confirm new password</label><input type="password" name="confirm" required minlength="6" autocomplete="new-password"></div>
  </div><button type="submit">Change Password</button></form>
</div>
""" .replace("__NAME__", _esc(u["name"])).replace("__EMAIL__", _esc(display_email)) \
        .replace("__EMAIL_PANEL__", email_panel) \
        .replace("__PHONE__", _esc(u["phone"] or "-")) \
        .replace("__ROLE__", _esc(u["role"])).replace("__DESC__", role_desc) \
        .replace("__JOINED__", _fmt_date(u["created_on"] or ""))
    return page("Profile", body, active="profile")


# ---------------------------------------------------------------------------
# Enterprise routes - Backup & Restore
# ---------------------------------------------------------------------------
@app.route("/backup")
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




# ---------------------------------------------------------------------------
# PWA (feature 9) -- install + fast load. No offline DATA sync: navigations
# and /api calls are network-first, so data is always fresh; only the app
# shell and CDN assets are cached. Manifest, worker and icons are public
# (no login) so the browser can install the app from the login page too.
# ---------------------------------------------------------------------------
MANIFEST = {
    "name": "Sales & Inventory",
    "short_name": "SalesInv",
    "description": "Sales and Inventory Management System — Enterprise Edition",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#0f2440",
    "theme_color": "#312e81",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
    ],
}

SW_JS = """
var CACHE = 'sales-inventory-v2';
var ASSETS = [
  '/',
  'https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js',
  'https://cdn.jsdelivr.net/npm/jsbarcode@3.11.6/dist/JsBarcode.all.min.js',
  'https://cdnjs.cloudflare.com/ajax/libs/qrcodejs/1.0.0/qrcode.min.js',
  'https://cdn.jsdelivr.net/npm/tesseract.js@5.1.1/dist/tesseract.min.js',
  'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap',
  '/icon-192.png', '/icon-512.png', '/manifest.json'
];
self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(ASSETS); }).catch(function () {}));
  self.skipWaiting();
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }));
  self.clients.claim();
});
self.addEventListener('fetch', function (e) {
  if (e.request.method !== 'GET') return;
  var url = new URL(e.request.url);
  if (e.request.mode === 'navigate' || url.pathname.indexOf('/api/') === 0) {
    e.respondWith(fetch(e.request).catch(function () { return caches.match(e.request); }));
    return;
  }
  e.respondWith(caches.match(e.request).then(function (hit) {
    if (hit) return hit;
    return fetch(e.request).then(function (res) {
      var copy = res.clone();
      caches.open(CACHE).then(function (c) { c.put(e.request, copy); });
      return res;
    }).catch(function () { return caches.match('/'); });
  }));
});
"""


def _png_icon(size):
    """App icon PNG, stdlib only: navy background, white 'S' from a 5x7
    bitmap, scaled to fill the canvas."""
    glyph = ["01110", "10001", "10000", "01110", "00001", "10001", "01110"]
    scale = max(1, size // 14)
    gw, gh = 5 * scale, 7 * scale
    ox, oy = (size - gw) // 2, (size - gh) // 2
    navy, white = (22, 54, 92), (255, 255, 255)
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            gx, gy = (x - ox) // scale, (y - oy) // scale
            on = 0 <= gx < 5 and 0 <= gy < 7 and glyph[gy][gx] == "1"
            raw.extend(white if on else navy)

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


@app.route("/manifest.json")
def manifest():
    return jsonify(MANIFEST)


@app.route("/sw.js")
def service_worker():
    return app.response_class(SW_JS, mimetype="application/javascript",
                              headers={"Cache-Control": "no-cache"})


@app.route("/icon-192.png")
def icon_192():
    return app.response_class(_png_icon(192), mimetype="image/png",
                              headers={"Cache-Control": "public, max-age=86400"})


@app.route("/icon-512.png")
def icon_512():
    return app.response_class(_png_icon(512), mimetype="image/png",
                              headers={"Cache-Control": "public, max-age=86400"})


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
else:
    # Under gunicorn (Render) __name__ is "app", not "__main__" -- without
    # this the tables are never created and every DB route returns 500.
    init_db()
