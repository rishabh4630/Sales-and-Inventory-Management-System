"""
Sales and Inventory Management System - Cross-Platform Web Version
====================================================================
Original project: Visual Basic .NET WinForms (.NET 3.5) + SQL Server
                  Express (database INVENTORY) -> Windows only
                  (WinForms and SQL Server Express do not run on macOS)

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

import html
import os
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps

from flask import Flask, flash, g, jsonify, redirect, render_template_string, request, session, url_for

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
        """
    )
    if seed:
        _seed(db)
    db.commit()
    db.close()


def _seed(db):
    """Demo data -- the SAME rows as the static GitHub Pages demo
    (sales-inventory-demo/index.html), so the two demos agree."""
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] > 0:
        return  # already seeded; never seed twice
    for m in ("Piece", "Kg", "Litre", "Packet", "Box"):
        db.execute("INSERT OR IGNORE INTO mesures (mesure_name) VALUES (?)", (m,))
    for cat_id, cat_name, mesure in (
        ("CT01", "Electronics", "Piece"),
        ("CT02", "Groceries", "Kg"),
        ("CT03", "Stationery", "Piece"),
        ("CT04", "Clothing", "Piece"),
    ):
        db.execute(
            "INSERT INTO categories (cat_id, cat_name, mesure_name) VALUES (?,?,?)",
            (cat_id, cat_name, mesure),
        )
    # price = cost price (80% of the demo selling price); sprice = the
    # selling price shown in the demo.
    for p_id, p_name, cat_id, cat_name, qty, mesure, sprice, supplier in (
        ("P001", "LED Bulb 9W", "CT01", "Electronics", 45, "Piece", 120, "Gupta Electronics"),
        ("P002", "Mobile Charger", "CT01", "Electronics", 32, "Piece", 299, "Gupta Electronics"),
        ("P003", "Ceiling Fan", "CT01", "Electronics", 8, "Piece", 1499, "Gupta Electronics"),
        ("P004", "Basmati Rice 1kg", "CT02", "Groceries", 120, "Kg", 65, "Sharma Traders"),
        ("P005", "Sugar 1kg", "CT02", "Groceries", 80, "Kg", 45, "Sharma Traders"),
        ("P006", "Notebook 200pg", "CT03", "Stationery", 200, "Piece", 40, "Verma General Store"),
        ("P007", "Ball Pen (Pack of 10)", "CT03", "Stationery", 500, "Packet", 50, "Verma General Store"),
        ("P008", "Cotton T-Shirt", "CT04", "Clothing", 25, "Piece", 399, "Khan Garments"),
        ("P009", "School Bag", "CT04", "Clothing", 6, "Piece", 599, "Khan Garments"),
        ("P010", "Mustard Oil 1L", "CT02", "Groceries", 15, "Litre", 180, "Sharma Traders"),
    ):
        db.execute(
            "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, supplier)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (p_id, p_name, cat_id, cat_name, qty, mesure, round(sprice * 0.8, 2), sprice, supplier),
        )
    for s_id, s_name, s_add, s_pno, s_eid, s_cmpy in (
        ("S01", "Gupta Electronics", "Lucknow", "98765 43210", "", "Gupta Electronics"),
        ("S02", "Sharma Traders", "Kanpur", "98765 12345", "", "Sharma Traders"),
        ("S03", "Verma General Store", "Lucknow", "98123 45678", "", "Verma General Store"),
        ("S04", "Khan Garments", "Delhi", "97987 65432", "", "Khan Garments"),
    ):
        db.execute(
            "INSERT INTO suppliers (s_id, s_name, s_add, s_pno, s_eid, s_cmpy) VALUES (?,?,?,?,?,?)",
            (s_id, s_name, s_add, s_pno, s_eid, s_cmpy),
        )
    for empid, ename, eadd, pno, doj, basic in (
        ("E01", "Amit Kumar", "Lucknow", "98711 22334", "2025-01-10", 18000),
        ("E02", "Priya Sharma", "Lucknow", "98711 55667", "2025-02-01", 16000),
        ("E03", "Rohit Singh", "Lucknow", "98111 77889", "2025-03-01", 15000),
    ):
        db.execute(
            "INSERT INTO employees (empid, ename, eadd, pno, doj, basic) VALUES (?,?,?,?,?,?)",
            (empid, ename, eadd, pno, doj, basic),
        )
    for orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status in (
        ("SO-101", "Rahul Verma", "Aliganj, Lucknow", "", "LED Bulb 9W", 120, 4, "2026-11-28", "2026-11-28", "Delivered"),
        ("SO-102", "Neha Gupta", "Hazratganj, Lucknow", "", "Cotton T-Shirt", 399, 2, "2026-11-28", "2026-11-28", "Delivered"),
        ("SO-103", "Arjun Yadav", "Jankipuram, Lucknow", "", "Ceiling Fan", 1499, 1, "2026-11-27", "2026-11-29", "Packed"),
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
    ):
        db.execute(
            "INSERT INTO supplier_orders (o_no, s_name, p_name, qty, odate, ddate, status) VALUES (?,?,?,?,?,?,?)",
            (o_no, s_name, p_name, qty, odate, ddate, status),
        )
    for did, orderno, c_name, address, delivery_date, status in (
        ("D-301", "SO-101", "Rahul Verma", "Aliganj, Lucknow", "2026-11-28", "Delivered"),
        ("D-302", "SO-102", "Neha Gupta", "Hazratganj, Lucknow", "2026-11-28", "Delivered"),
        ("D-303", "SO-103", "Arjun Yadav", "Jankipuram, Lucknow", "2026-11-29", "Out for delivery"),
    ):
        db.execute(
            "INSERT INTO deliveries (id, orderno, c_name, address, delivery_date, status) VALUES (?,?,?,?,?,?)",
            (did, orderno, c_name, address, delivery_date, status),
        )
    for p_name, s_name, qty, purchase_date in (
        ("LED Bulb 9W", "Gupta Electronics", 50, "2026-11-26"),
        ("Basmati Rice 1kg", "Sharma Traders", 100, "2026-11-25"),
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
        "SELECT id, name, email, role FROM users WHERE id=?", (session["user_id"],)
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
    db.execute(
        "INSERT INTO users (name, email, firebase_uid, role, created_on) VALUES (?,?,?,?,?)",
        (name, email, uid or None, "customer", _today()),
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
<h2>Sign In</h2>
<p class="hint">Sign in with your Firebase account to manage the shop inventory.</p>
""" + fb + """
<p class="hint" style="margin-top:16px">New here? Use the <b>Create a Firebase account</b>
form above, confirm your email from the link in your inbox, then sign in below.
Demo data is pre-loaded; anything you change is stored in the local
<code>inventory.db</code> file.</p>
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
<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: "Segoe UI", Arial, sans-serif; background: #eef2f7; color: #1f2a37; }
a { color: #2563eb; }
.topbar { background: #16233f; color: #fff; padding: 0 20px; height: 56px; display: flex; align-items: center; gap: 16px; }
.topbar .logo { font-size: 18px; font-weight: 700; }
.topbar .logo span { color: #60a5fa; }
.topbar .spacer { flex: 1; }
.topbar .user { font-size: 13px; color: #cbd5e1; }
.topbar a { color: #fff; text-decoration: none; font-size: 14px; }
.layout { display: flex; }
.sidebar { width: 220px; background: #1e293b; min-height: calc(100vh - 56px); padding: 14px 0; }
.sidebar h3 { font-size: 11px; letter-spacing: 1px; color: #94a3b8; padding: 14px 18px 6px; }
.sidebar a { display: block; padding: 10px 18px; color: #e2e8f0; font-size: 14px; text-decoration: none; border-left: 3px solid transparent; }
.sidebar a:hover { background: #334155; }
.sidebar a.active { background: #0f172a; border-left-color: #60a5fa; color: #fff; }
.main { flex: 1; padding: 24px; min-width: 0; }
.main h2 { font-size: 22px; margin-bottom: 4px; }
.hint { color: #6b7280; font-size: 13px; margin-bottom: 18px; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 14px; margin-bottom: 20px; }
.card { background: #fff; border-radius: 10px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }
.card .num { font-size: 28px; font-weight: 700; color: #16233f; }
.card .lbl { font-size: 13px; color: #6b7280; margin-top: 2px; }
.panel { background: #fff; border-radius: 10px; padding: 18px; box-shadow: 0 1px 3px rgba(0,0,0,.08); margin-bottom: 20px; }
.panel h3 { font-size: 16px; margin-bottom: 12px; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { padding: 9px 10px; text-align: left; border-bottom: 1px solid #e5e7eb; }
th { background: #f8fafc; font-size: 12px; text-transform: uppercase; letter-spacing: .4px; color: #6b7280; }
tr:hover td { background: #f8fafc; }
.badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }
.badge-green { background: #dcfce7; color: #166534; }
.badge-red { background: #fee2e2; color: #991b1b; }
.badge-amber { background: #fef3c7; color: #92400e; }
.badge-blue { background: #dbeafe; color: #1e40af; }
.toolbar { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 14px; }
input, select { padding: 9px 12px; border: 1px solid #d1d5db; border-radius: 8px; font-size: 14px; }
button, .btn { display: inline-block; padding: 10px 18px; border: none; border-radius: 8px; font-size: 15px; font-weight: 600; cursor: pointer; background: #2563eb; color: #fff; text-decoration: none; }
button:hover, .btn:hover { background: #1d4ed8; }
.btn-small { padding: 6px 10px; font-size: 13px; }
.btn-danger { background: #dc2626; }
.btn-danger:hover { background: #b91c1c; }
.btn-ghost { background: #e5e7eb; color: #1f2a37; }
.btn-ghost:hover { background: #d1d5db; }
.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 12px; }
.field label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 5px; }
.field input, .field select { width: 100%; }
label { display: block; font-size: 13px; font-weight: 600; margin-bottom: 5px; }
.flash { padding: 10px 12px; border-radius: 8px; font-size: 14px; margin-bottom: 14px; background: #dbeafe; color: #1e40af; }
.flash.error { background: #fee2e2; color: #991b1b; }
.low { color: #dc2626; font-weight: 700; }
.muted { color: #6b7280; font-size: 13px; }
@media (max-width: 760px) { .sidebar { width: 160px; } .main { padding: 14px; } .topbar .user { display: none; } }
</style></head>
<body>
<div class="topbar">
  <div class="logo">Sales <span>&amp;</span> Inventory</div>
  <div class="spacer"></div>
  {% if user_name %}<div class="user">{{ user_name }} ({{ user_email }})</div><a href="/logout">Sign Out</a>{% endif %}
</div>
<div class="layout">
  {% if user_name %}
  <div class="sidebar">
    <a href="/" class="{{ 'active' if active=='dashboard' else '' }}">Dashboard</a>
    <h3>MASTER</h3>
    <a href="/categories" class="{{ 'active' if active=='categories' else '' }}">Category Details</a>
    <a href="/products" class="{{ 'active' if active=='products' else '' }}">Product Details</a>
    <a href="/suppliers" class="{{ 'active' if active=='suppliers' else '' }}">Supplier Details</a>
    <a href="/employees" class="{{ 'active' if active=='employees' else '' }}">Employee Details</a>
    <a href="/search" class="{{ 'active' if active=='search' else '' }}">Search</a>
    <h3>ORDERS</h3>
    <a href="/orders" class="{{ 'active' if active=='orders' else '' }}">Customer Orders</a>
    <a href="/supplier-orders" class="{{ 'active' if active=='supplier_orders' else '' }}">Supplier Order</a>
    <a href="/purchase" class="{{ 'active' if active=='purchase' else '' }}">Purchase</a>
    <a href="/deliveries" class="{{ 'active' if active=='deliveries' else '' }}">Delivery Details</a>
  </div>
  {% endif %}
  <div class="main">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% for category, message in messages %}
        <div class="flash {{ 'error' if category == 'error' else '' }}">{{ message }}</div>
      {% endfor %}
    {% endwith %}
    {{ body|safe }}
    <p class="muted" style="text-align:center;margin-top:24px">Sales and Inventory Management System — Flask + SQLite cross-platform version (original: VB.NET WinForms + SQL Server Express). Login by Firebase Auth.</p>
  </div>
</div>
</body></html>
"""


def page(title, body, active=""):
    user = current_user()
    return render_template_string(
        LAYOUT,
        title=title,
        body=body,
        active=active,
        user_name=session.get("user_name") if user else None,
        user_email=session.get("user_email") if user else None,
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
    n_products = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    n_categories = db.execute("SELECT COUNT(*) FROM categories").fetchone()[0]
    n_suppliers = db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0]
    low = db.execute(
        "SELECT p_id, p_name, cat_name, qty, supplier FROM products WHERE qty < 10 ORDER BY qty"
    ).fetchall()
    recent = db.execute(
        "SELECT orderno, c_name, p_name, qty, price, status FROM customer_orders"
        " ORDER BY order_date DESC, orderno DESC LIMIT 5"
    ).fetchall()
    low_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td class='low'>%d</td><td>%s</td></tr>"
        % (_esc(r["p_name"]), _esc(r["cat_name"]), r["qty"], _esc(r["supplier"] or "-"))
        for r in low
    )
    recent_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%s</td></tr>"
        % (
            _esc(r["orderno"]),
            _esc(r["c_name"]),
            _esc(r["p_name"]),
            r["qty"],
            _rs(r["price"] * r["qty"]),
            _status_badge(r["status"]),
        )
        for r in recent
    )
    body = """
<h2>Dashboard</h2>
<p class="hint">Overview of your shop — stock, orders and low-stock alerts.</p>
<div class="cards">
  <div class="card"><div class="num">%d</div><div class="lbl">Total Products</div></div>
  <div class="card"><div class="num">%d</div><div class="lbl">Categories</div></div>
  <div class="card"><div class="num">%d</div><div class="lbl">Suppliers</div></div>
  <div class="card"><div class="num">%d</div><div class="lbl">Low Stock Items (&lt; 10)</div></div>
</div>
<div class="panel"><h3>Low Stock Alerts</h3>%s</div>
<div class="panel"><h3>Recent Customer Orders</h3>%s</div>
""" % (
        n_products,
        n_categories,
        n_suppliers,
        len(low),
        ("<table><tr><th>Product</th><th>Category</th><th>Stock</th><th>Supplier</th></tr>" + low_rows + "</table>")
        if low_rows
        else "<p class='muted'>No low-stock items. All good.</p>",
        ("<table><tr><th>Order</th><th>Customer</th><th>Product</th><th>Qty</th><th>Total</th><th>Status</th></tr>" + recent_rows + "</table>")
        if recent_rows
        else "<p class='muted'>No orders yet.</p>",
    )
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
    db = get_db()
    if db.execute("SELECT COUNT(*) FROM products WHERE cat_id=?", (cat_id,)).fetchone()[0] > 0:
        flash("Cannot delete — products exist in this category.", "error")
    else:
        db.execute("DELETE FROM categories WHERE cat_id=?", (cat_id,))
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
        if not name or qty < 0 or price < 0 or sprice < 0:
            flash("Fill the product name and valid numbers.", "error")
            return redirect(url_for("products"))
        cat = db.execute("SELECT cat_name FROM categories WHERE cat_id=?", (cat_id,)).fetchone()
        if cat is None:
            flash("Choose a valid category.", "error")
            return redirect(url_for("products"))
        p_id = _next_id(db, "products", "p_id", "P", 3)
        db.execute(
            "INSERT INTO products (p_id, p_name, cat_id, cat_name, qty, mesure, price, sprice, p_desc, supplier)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (p_id, name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier),
        )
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
    body_rows = ""
    for r in rows:
        body_rows += (
            "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td class='%s'>%d</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td><a class='btn btn-small btn-ghost' href='/products/edit/%s'>Edit</a> "
            "<form method='post' action='/products/delete/%s' style='display:inline'>"
            "<button type='submit' class='btn-small btn-danger' onclick=\"return confirm('Delete this product?')\">Delete</button>"
            "</form></td></tr>"
            % (
                _esc(r["p_id"]),
                _esc(r["p_name"]),
                _esc(r["cat_name"] or "-"),
                _rs(r["sprice"]),
                "low" if r["qty"] < 10 else "",
                r["qty"],
                _esc(r["mesure"] or "-"),
                _rs(r["price"]),
                _esc(r["supplier"] or "-"),
                _esc(r["p_id"]),
                _esc(r["p_id"]),
            )
        )
    body = """
<h2>Product Details</h2>
<p class="hint">Products, price and stock. Add a product, or update stock from Purchase.</p>
<div class="panel">
  <form method="get" action="/products"><div class="toolbar">
    <input name="q" placeholder="Search products..." value="%s">
    <select name="cat"><option value="">All categories</option>%s</select>
    <button type="submit" class="btn-small btn-ghost">Filter</button>
  </div></form>
  <table><tr><th>Code</th><th>Product</th><th>Category</th><th>Selling Price</th><th>Stock</th><th>Unit</th><th>Cost Price</th><th>Supplier</th><th></th></tr>%s</table>
</div>
<div class="panel"><h3>Add Product</h3>
  <form method="post" action="/products"><div class="form-grid">
    <div class="field"><label>Product Name</label><input name="p_name" placeholder="e.g. Ceiling Fan" required></div>
    <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
    <div class="field"><label>Cost Price (&#8377;)</label><input name="price" type="number" step="0.01" min="0" placeholder="1199"></div>
    <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" placeholder="1499" required></div>
    <div class="field"><label>Opening Stock</label><input name="qty" type="number" min="0" value="0"></div>
    <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
    <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
    <div class="field"><label>Description</label><input name="p_desc" placeholder="Optional"></div>
  </div><button type="submit">Add Product</button></form>
</div>
""" % (
        _esc(q),
        _options(cats, "cat_id", "cat_name", cat_filter or None),
        body_rows if body_rows else "<tr><td colspan='9' class='muted'>No products match.</td></tr>",
        _options(cats, "cat_id", "cat_name"),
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
        if not name or qty < 0 or price < 0 or sprice < 0:
            flash("Fill the product name and valid numbers.", "error")
            return redirect(url_for("edit_product", p_id=p_id))
        cat = db.execute("SELECT cat_name FROM categories WHERE cat_id=?", (cat_id,)).fetchone()
        if cat is None:
            flash("Choose a valid category.", "error")
            return redirect(url_for("edit_product", p_id=p_id))
        db.execute(
            "UPDATE products SET p_name=?, cat_id=?, cat_name=?, qty=?, mesure=?, price=?, sprice=?, p_desc=?, supplier=? WHERE p_id=?",
            (name, cat_id, cat["cat_name"], qty, mesure, price, sprice, p_desc, supplier, p_id),
        )
        db.commit()
        flash("Product %s updated." % p_id)
        return redirect(url_for("products"))
    cats = db.execute("SELECT cat_id, cat_name FROM categories ORDER BY cat_name").fetchall()
    mesures = db.execute("SELECT mesure_name FROM mesures ORDER BY mesure_name").fetchall()
    suppliers = db.execute("SELECT s_name FROM suppliers ORDER BY s_name").fetchall()
    body = """
<h2>Edit Product %s</h2>
<p class="hint">Update the product details.</p>
<div class="panel"><form method="post"><div class="form-grid">
  <div class="field"><label>Product Name</label><input name="p_name" value="%s" required></div>
  <div class="field"><label>Category</label><select name="cat_id">%s</select></div>
  <div class="field"><label>Cost Price (&#8377;)</label><input name="price" type="number" step="0.01" min="0" value="%s"></div>
  <div class="field"><label>Selling Price (&#8377;)</label><input name="sprice" type="number" step="0.01" min="0" value="%s" required></div>
  <div class="field"><label>Stock</label><input name="qty" type="number" min="0" value="%d"></div>
  <div class="field"><label>Unit</label><select name="mesure">%s</select></div>
  <div class="field"><label>Supplier</label><select name="supplier">%s</select></div>
  <div class="field"><label>Description</label><input name="p_desc" value="%s"></div>
</div><button type="submit">Save Changes</button>
<a class="btn btn-ghost" href="/products">Cancel</a></form></div>
""" % (
        _esc(p_id),
        _esc(row["p_name"]),
        _options(cats, "cat_id", "cat_name", row["cat_id"]),
        _esc(row["price"]),
        _esc(row["sprice"]),
        row["qty"],
        _options(mesures, "mesure_name", "mesure_name", row["mesure"]),
        _options(suppliers, "s_name", "s_name", row["supplier"]),
        _esc(row["p_desc"] or ""),
    )
    return page("Edit Product", body, active="products")


@app.route("/products/delete/<p_id>", methods=["POST"])
@login_required
def delete_product(p_id):
    db = get_db()
    db.execute("DELETE FROM products WHERE p_id=?", (p_id,))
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
    db = get_db()
    db.execute("DELETE FROM suppliers WHERE s_id=?", (s_id,))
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
    db = get_db()
    db.execute("DELETE FROM employees WHERE empid=?", (empid,))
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
        orderno = _next_id(db, "customer_orders", "orderno", "SO-", 3)
        order_date = _today()
        delivery_date = (date.today() + timedelta(days=2)).isoformat()
        db.execute("UPDATE products SET qty = qty - ? WHERE p_id=?", (qty, p_id))
        db.execute(
            "INSERT INTO customer_orders (orderno, c_name, address, phone_no, p_name, price, qty, order_date, delivery_date, status)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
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
        flash("Order %s placed. Total %s." % (orderno, _rs(product["sprice"] * qty)))
        return redirect(url_for("orders"))
    rows = db.execute("SELECT * FROM customer_orders ORDER BY order_date DESC, orderno DESC").fetchall()
    products = db.execute("SELECT p_id, p_name, qty FROM products ORDER BY p_name").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (
            _esc(r["orderno"]),
            _esc(r["c_name"]),
            _esc(r["p_name"]),
            _rs(r["price"]),
            r["qty"],
            _rs(r["price"] * r["qty"]),
            _fmt_date(r["order_date"]),
            _fmt_date(r["delivery_date"]),
            _status_badge(r["status"]),
        )
        for r in rows
    )
    prod_opts = "".join(
        '<option value="%s">%s (stock %d)</option>' % (_esc(p["p_id"]), _esc(p["p_name"]), p["qty"])
        for p in products
    )
    body = """
<h2>Customer Orders</h2>
<p class="hint">Sales orders — placing one reduces stock automatically and creates a delivery.</p>
<div class="panel"><h3>New Customer Order</h3>
  <form method="post" action="/orders"><div class="form-grid">
    <div class="field"><label>Customer Name</label><input name="c_name" placeholder="e.g. Rahul Verma" required></div>
    <div class="field"><label>Address</label><input name="address" placeholder="e.g. Aliganj, Lucknow"></div>
    <div class="field"><label>Phone</label><input name="phone_no" placeholder="98765 43210"></div>
    <div class="field"><label>Product</label><select name="p_id">%s</select></div>
    <div class="field"><label>Quantity</label><input name="qty" type="number" min="1" value="1"></div>
  </div><button type="submit">Place Order</button></form>
</div>
<div class="panel"><table><tr><th>Order</th><th>Customer</th><th>Product</th><th>Price</th><th>Qty</th><th>Total</th><th>Ordered</th><th>Delivery</th><th>Status</th></tr>%s</table></div>
""" % (prod_opts, body_rows if body_rows else "<tr><td colspan='9' class='muted'>No orders yet.</td></tr>")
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
        if status not in ("Packed", "Out for delivery", "Delivered"):
            flash("Invalid status.", "error")
            return redirect(url_for("deliveries"))
        db.execute("UPDATE deliveries SET status=? WHERE id=?", (status, did))
        if status == "Delivered":
            db.execute(
                "UPDATE customer_orders SET status='Delivered' WHERE orderno="
                "(SELECT orderno FROM deliveries WHERE id=?)",
                (did,),
            )
        db.commit()
        flash("Delivery %s updated to %s." % (did, status))
        return redirect(url_for("deliveries"))
    rows = db.execute("SELECT * FROM deliveries ORDER BY delivery_date DESC, id DESC").fetchall()
    body_rows = "".join(
        "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
        "<td><form method='post' action='/deliveries' style='display:inline'>"
        "<input type='hidden' name='id' value='%s'>"
        "<select name='status'>%s</select> "
        "<button type='submit' class='btn-small'>Update</button></form></td></tr>"
        % (
            _esc(r["id"]),
            _esc(r["orderno"] or "-"),
            _esc(r["c_name"]),
            _esc(r["address"] or "-"),
            _fmt_date(r["delivery_date"]),
            _status_badge(r["status"]),
            _esc(r["id"]),
            "".join(
                '<option value="%s"%s>%s</option>' % (s, " selected" if s == r["status"] else "", s)
                for s in ("Packed", "Out for delivery", "Delivered")
            ),
        )
        for r in rows
    )
    body = """
<h2>Delivery Details</h2>
<p class="hint">Deliveries against customer orders. Marking one Delivered also marks its order Delivered.</p>
<div class="panel"><table><tr><th>Delivery</th><th>Order</th><th>Customer</th><th>Address</th><th>Date</th><th>Status</th><th></th></tr>%s</table></div>
""" % (body_rows if body_rows else "<tr><td colspan='7' class='muted'>No deliveries yet.</td></tr>")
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
<p class="hint">Search products, orders and suppliers together.</p>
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
        if not p_hits and not o_hits and not s_hits:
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
            body += "</table>"
    else:
        body += '<p class="muted">Type something to search the inventory.</p>'
    body += "</div>"
    return page("Search", body, active="search")


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)
else:
    # Under gunicorn (Render) __name__ is "app", not "__main__" -- without
    # this the tables are never created and every DB route returns 500.
    init_db()
