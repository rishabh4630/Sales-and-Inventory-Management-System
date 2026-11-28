# Sales and Inventory Management System

A desktop **Sales and Inventory Management System** built with **VB.NET (Windows Forms)** and **SQL Server Express**. It manages products, categories, suppliers, employees, purchases, customer orders, supplier orders and deliveries for a small business — with login and user management.

## Features

- **Login & user management** — login screen with new-user registration (`tbl_login`)
- **Master data**
  - Category details (add / edit categories)
  - Product details (add / edit products, stock, price, unit of measure)
  - Supplier details
  - Employee details
  - Search products across the inventory
- **Orders**
  - Customer orders (sales order view)
  - Supplier orders
  - Purchase entry
  - Delivery details
- **Main dashboard** — menu-driven navigation (`MASTER` and `ORDERS` menus) with live
  totals: products, categories, low-stock count and stock value
- **Analytics** — stock quantity / value charts by category, stock value in INR, USD,
  EUR and GBP (free exchange-rate API, no key)
- **Tools** — refresh dashboard, low-stock alert, export products to CSV, product QR
  code, logout, live weather + USD/INR rate on the dashboard

## Tech stack

| Layer | Technology |
|---|---|
| Language | VB.NET |
| UI | Windows Forms (.NET Framework 4.8) |
| IDE | Visual Studio 2019 / 2022 (solution opens in newer Visual Studio too) |
| Database | SQL Server Express — database `INVENTORY` (8 tables) |

### Database tables

`tbl_login`, `tbl_category`, `tbl_product`, `tbl_supplier`, `tbl_employee`,
`tbl_customerorder`, `tbl_sorder`, `tbl_mesure`

## Requirements

- Windows (the app is Windows-only — WinForms)
- Visual Studio 2019 or newer
- SQL Server Express (any recent version) with a database named `INVENTORY`

## Setup

### 1. Restore the database

The database backup is in `DATABASE/INVENTORY.bak`. Restore it in SQL Server
Management Studio (SSMS):

1. Right-click **Databases** → **Restore Database…**
2. Select **Device** → add `DATABASE/INVENTORY.bak`
3. Restore as database name **`INVENTORY`**

### 2. Point the app at your SQL Server

Edit `Sales and inventory/App.config` and change `Data Source` to your own
SQL Server Express instance, for example:

```xml
<add name="INVENTORY"
     connectionString="Data Source=YOUR-PC\SQLEXPRESS;Initial Catalog=INVENTORY;Integrated Security=True"
     providerName="System.Data.SqlClient" />
```

`Integrated Security=True` uses your Windows login — no password is stored in code.
(The original project had the author's machine name hardcoded; it now reads
from `App.config`.)

### 3. Run

1. Open `Sales and inventory.sln` in Visual Studio.
2. Build the solution and press **F5**.
3. On first run, create a user from the **New User** button on the login screen,
   then log in with it.

## Project structure

```
Sales and inventory.sln              Solution file
Sales and inventory/                 VB.NET WinForms project
├── App.config                       Connection string (edit Data Source here)
├── general.vb                       Shared connection + globals
├── Theme.vb                         Premium theme (applies to every form)
├── frmlogin.vb                      Login screen
├── frmnewuser.vb                    New user registration
├── frmmain.vb                       Main menu / dashboard
├── frmanalytics.vb                  Analytics charts + currency values
├── frmcategory.vb                   Category master
├── frmproduct.vb / frmproducts.vb   Product master / product list
├── frmsupplier.vb                   Supplier master
├── frmemployee.vb                   Employee master
├── frmpurchase.vb                   Purchase entry
├── frmsupplierorder.vb              Supplier orders
├── frmsorderview.vb                 Customer orders view
├── frmdeliverydetails.vb            Delivery details
├── frmsearch.vb                     Product search
├── DATABASE/
│   └── INVENTORY.bak                SQL Server backup of the INVENTORY database
└── Resources/                       Images used by the forms
```

## What's improved in this version

Compared with the original project archive:

- **Premium Edition restyle** — one `Theme.vb` module restyles every form
  (Segoe UI font, indigo/navy palette, flat buttons, modern data grids, dark
  menu bar). New login screen with split layout, Enter key signs in, loading
  bar, thought of the day (free ZenQuotes API, no key).
- **Dashboard on the main window** — total products, categories, low-stock
  count, stock value; status bar with signed-in user and live clock; LOGOUT
  menu item; closing the main window exits the app properly.
- **Analytics + tools** — `ANALYTICS` menu (stock charts by category, stock
  value in INR/USD/EUR/GBP via the free open.er-api.com rates); `TOOLS` menu
  (refresh dashboard, low-stock alert, export products to CSV, product QR
  code via api.qrserver.com, about). Live weather (Open-Meteo, no key) and
  USD/INR rate on the dashboard header. All online features fail silently
  when offline.
- **Startup form is the login screen** (the original opened straight on the
  products form).
- **Product update fixed** — the original update query had a syntax error
  (double comma) and updated every product in the category; it now updates
  only the selected product, with the combined quantity and the selling price.
- **No hardcoded machine name** — the SQL Server connection string moved from
  `general.vb` (it pointed at the author's PC) into `App.config`, so anyone can
  run it by changing one line.
- **SQL injection fixed on login & registration** — `frmlogin.vb` and
  `frmnewuser.vb` now use parameterized queries; duplicate usernames are
  blocked and the password-confirm check is enforced.
- **Cleaned for GitHub** — build outputs (`bin/`, `obj/`), Visual Studio user
  options (`.suo`), duplicate backups and live database files (`.mdf`, `.ldf`)
  removed; a `.gitignore` added. The database ships as the portable
  `INVENTORY.bak` backup instead.
- **README + setup guide** added.

## Known limitations

- Passwords in `tbl_login` are stored as plain text — fine for a college demo,
  but hash them (e.g. bcrypt) before using this for anything real.
- The other forms still build some SQL by string concatenation; only the
  login/registration paths were parameterized in this cleanup.
- Windows-only (WinForms, .NET Framework 4.8). It does not run on Linux/macOS
  as-is.
- The desktop code has not been compile-verified on this machine (no .NET
  here) — build once in Visual Studio and fix any error line it reports.

## Web version — runs on Mac and Windows

The original app is Windows-only (WinForms + SQL Server Express). A cross-platform
web version lives in `cross_platform_web/` (Python + Flask + SQLite, same features
— dashboard, categories, products, suppliers, employees, orders, purchase,
delivery, search — with Firebase Authentication instead of `tbl_login`):

```sh
cd cross_platform_web
pip install -r requirements.txt
python app.py        # Windows: run_windows.bat, Mac/Linux: ./run_mac_linux.sh
# open http://127.0.0.1:5000 — sign in with Firebase (create account → verify email → sign in)
```

Live hosted version: https://sales-inventory-tcvc.onrender.com — sign in with Firebase (email verification enforced).
Static demo (NexusERP Pro v3.0 Ultimate — Khata & returns, CSV import + GST export, camera barcode scanner, WhatsApp invoice share, role permissions, live currency, PIN-code lookup, UPI QR, barcode lookup, holidays, voice search): https://rishabh4630.github.io/Sales-and-Inventory-Management-System/ — demo logins admin / admin123 (Administrator) and sales / 123 (Staff); data is stored only in your browser.
Demo data is seeded automatically on first run. The hosted version uses an
ephemeral SQLite database on Render's free tier, so demo data resets when the
service restarts.

## License

Free to use and modify for learning and academic projects.
