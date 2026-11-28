
const DEFAULT_DATA = {
    users: [
        { id: 1, name: "Rishabh Verma", username: "admin", password: "admin123", role: "Administrator" },
        { id: 2, name: "Priyanshu Singh", username: "manager", password: "123", role: "Inventory Manager" },
        { id: 3, name: "Counter Staff", username: "sales", password: "123", role: "Sales Executive" }
    ],
    categories: [
        { id: "CAT-01", name: "Laptops & Computers", desc: "Workstations, ultrabooks, and desktop systems" },
        { id: "CAT-02", name: "Computer Peripherals", desc: "Keyboards, mice, monitors, and docking stations" },
        { id: "CAT-03", name: "Networking Gear", desc: "Enterprise routers, switches, and access points" },
        { id: "CAT-04", name: "Office Supplies", desc: "Printers, toners, and workstation accessories" }
    ],
    suppliers: [
        { id: "SUP-01", company: "TechSource Distributors Pvt Ltd", contact: "Amitabh Kulkarni", phone: "+91 98201 11223", email: "sales@techsource.in", city: "Mumbai, Maharashtra", gst: "27AABCT1234F1Z5" },
        { id: "SUP-02", company: "Global Peripherals India", contact: "Sneha Nair", phone: "+91 98450 44556", email: "orders@globalperipherals.in", city: "Bengaluru, Karnataka", gst: "29AABCG5678K1Z2" },
        { id: "SUP-03", company: "NetCore Systems", contact: "Vikramaditya Rao", phone: "+91 98111 77889", email: "supply@netcore.co.in", city: "New Delhi, Delhi", gst: "07AABCN9012M1Z9" }
    ],
    products: [
        { id: "PRD-01", sku: "SKU-1001", name: "Dell Latitude 5540 Core i7", category: "Laptops & Computers", supplier: "TechSource Distributors Pvt Ltd", cost: 68000, price: 82500, stock: 18, reorder: 8 },
        { id: "PRD-02", sku: "SKU-1002", name: "Logitech MX Master 3S Mouse", category: "Computer Peripherals", supplier: "Global Peripherals India", cost: 6500, price: 8995, stock: 6, reorder: 10 },
        { id: "PRD-03", sku: "SKU-1003", name: "Keychron K8 Pro Mechanical Keyboard", category: "Computer Peripherals", supplier: "Global Peripherals India", cost: 7200, price: 9800, stock: 24, reorder: 10 },
        { id: "PRD-04", sku: "SKU-1004", name: "Cisco Catalyst 1200 24-Port Switch", category: "Networking Gear", supplier: "NetCore Systems", cost: 24000, price: 31500, stock: 4, reorder: 6 },
        { id: "PRD-05", sku: "SKU-1005", name: "LG UltraGear 27-inch 144Hz Monitor", category: "Computer Peripherals", supplier: "TechSource Distributors Pvt Ltd", cost: 16500, price: 21900, stock: 15, reorder: 5 },
        { id: "PRD-06", sku: "SKU-1006", name: "HP LaserJet Pro MFP M428fdw", category: "Office Supplies", supplier: "TechSource Distributors Pvt Ltd", cost: 28000, price: 34900, stock: 3, reorder: 5 }
    ],
    sales: [
        {
            id: "INV-1001", customer: "Apex Digital Solutions", phone: "919910022334", paymentType: "Paid (UPI / Cash / Card)", dueAmount: 0, date: "2026-11-25",
            items: [{ sku: "SKU-1001", name: "Dell Latitude 5540 Core i7", price: 82500, qty: 2 }, { sku: "SKU-1002", name: "Logitech MX Master 3S Mouse", price: 8995, qty: 2 }],
            subtotal: 182990, tax: 32938.20, discount: 2928.20, total: 213000
        },
        {
            id: "INV-1002", customer: "Sunrise Co-Working Hub", phone: "919871255667", paymentType: "Credit / Khata (Udhaar)", dueAmount: 50000, date: "2026-11-27",
            items: [{ sku: "SKU-1004", name: "Cisco Catalyst 1200 24-Port Switch", price: 31500, qty: 1 }, { sku: "SKU-1005", name: "LG UltraGear 27-inch 144Hz Monitor", price: 21900, qty: 3 }],
            subtotal: 97200, tax: 17496, discount: 0, total: 114696
        }
    ],
    returns: [{ id: "RET-301", productName: "Logitech MX Master 3S Mouse", qty: 1, reason: "Open box return - INV-1001", date: "2026-11-28" }],
    deliveries: [
        { id: "TRK-8801", invoice: "INV-1001", customer: "Apex Digital Solutions", address: "Plot 42, Sector 62, Noida, UP (201309)", driver: "Delhivery Express", date: "2026-11-26", status: "Delivered" },
        { id: "TRK-8802", invoice: "INV-1002", customer: "Sunrise Co-Working Hub", address: "Gomti Nagar, Lucknow, UP (226010)", driver: "Rajesh Kumar (Van #04)", date: "2026-11-28", status: "In Transit" }
    ],
    purchaseOrders: [
        { id: "PO-5001", supplier: "Global Peripherals India", productId: "PRD-02", productName: "Logitech MX Master 3S Mouse", qty: 20, totalCost: 130000, date: "2026-11-28", status: "Pending" },
        { id: "PO-5002", supplier: "NetCore Systems", productId: "PRD-04", productName: "Cisco Catalyst 1200 24-Port Switch", qty: 10, totalCost: 240000, date: "2026-11-20", status: "Received" }
    ],
    employees: [
        { id: "EMP-01", name: "Rishabh Verma", role: "Operations Head", dept: "Administration", phone: "+91 98390 11221", salary: 75000, status: "Active" },
        { id: "EMP-02", name: "Priyanshu Singh", role: "Inventory Manager", dept: "Inventory & Warehouse", phone: "+91 98390 33442", salary: 52000, status: "Active" },
        { id: "EMP-03", name: "Ananya Mishra", role: "Senior Sales Executive", dept: "Sales & Billing", phone: "+91 98390 55663", salary: 44000, status: "Active" },
        { id: "EMP-04", name: "Rajesh Kumar", role: "Dispatch Coordinator", dept: "Logistics & Delivery", phone: "+91 98390 77884", salary: 32000, status: "Active" }
    ]
};

let db = JSON.parse(localStorage.getItem("nexus_erp_db_v3")) || structuredClone(DEFAULT_DATA);
let currentUser = JSON.parse(sessionStorage.getItem("nexus_erp_user")) || null;
let cart = [];
let salesChartInstance = null;
let categoryChartInstance = null;
let html5QrScanner = null;
let scannerMode = "pos";

let activeCurrency = "INR";
let fxRates = { INR: 1, USD: 0.0118, EUR: 0.0112, GBP: 0.0093 };
const currencySymbols = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };

function saveDB() { localStorage.setItem("nexus_erp_db_v3", JSON.stringify(db)); }

function formatMoney(inrAmount) {
    const rate = fxRates[activeCurrency] || 1;
    const converted = Number(inrAmount) * rate;
    const sym = currencySymbols[activeCurrency] || "₹";
    const locale = activeCurrency === "INR" ? "en-IN" : "en-US";
    return sym + converted.toLocaleString(locale, { minimumFractionDigits: activeCurrency === "INR" ? 0 : 2, maximumFractionDigits: 2 });
}

function showToast(msg, type = "success") {
    const container = document.getElementById("toast-container");
    const toast = document.createElement("div");
    toast.className = `toast ${type}`;
    toast.innerHTML = `<i class="fa-solid ${type === 'success' ? 'fa-circle-check' : 'fa-circle-exclamation'}"></i> <span>${msg}</span>`;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 3400);
}

const savedTheme = localStorage.getItem("nexus_theme") || "light";
applyTheme(savedTheme);
document.getElementById("theme-toggle-btn").addEventListener("click", () => {
    const next = document.body.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
    localStorage.setItem("nexus_theme", next);
});
function applyTheme(theme) {
    document.body.setAttribute("data-theme", theme);
    const icon = document.getElementById("theme-icon");
    if (icon) icon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
}

function applyRolePermissions() {
    const isAdmin = currentUser && currentUser.role === "Administrator";
    document.querySelectorAll(".admin-only").forEach(el => { el.style.display = isAdmin ? "" : "none"; });
}

function openCameraScanner(mode) {
    scannerMode = mode;
    document.getElementById("scanner-modal").classList.add("open");
    if (!window.Html5Qrcode) { showToast("Camera scanner library not loaded.", "error"); return; }
    html5QrScanner = new Html5Qrcode("qr-reader");
    html5QrScanner.start({ facingMode: "environment" }, { fps: 10, qrbox: { width: 240, height: 150 } },
        (decodedText) => { handleScannedCode(decodedText.trim()); closeCameraScanner(); }, () => {}
    ).catch(() => showToast("Camera permission denied or no camera detected.", "error"));
}

function handleScannedCode(code) {
    const prod = db.products.find(p => p.sku.toLowerCase() === code.toLowerCase() || p.name.toLowerCase().includes(code.toLowerCase()));
    if (scannerMode === "pos") {
        if (prod) { document.getElementById("pos-product-select").value = prod.id; addToCart(); showToast(`Scanned & added: ${prod.name}`); }
        else showToast(`Scanned "${code}" — not found.`, "error");
    } else {
        openProductModal();
        document.getElementById("prod-sku").value = code;
        showToast(`Scanned SKU: ${code}`);
    }
}

function closeCameraScanner() {
    if (html5QrScanner) { html5QrScanner.stop().then(() => { html5QrScanner.clear(); html5QrScanner = null; }).catch(() => {}); }
    document.getElementById("scanner-modal").classList.remove("open");
}

document.getElementById("csv-import-input").addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
        const lines = ev.target.result.split(/\r?\n/).filter(l => l.trim());
        let added = 0;
        lines.forEach((line, idx) => {
            if (idx === 0 && line.toLowerCase().includes("sku")) return;
            const cols = line.split(",").map(c => c.trim());
            if (cols.length >= 6) {
                db.products.push({
                    id: "PRD-" + (Date.now() + idx).toString().slice(-4),
                    sku: cols[0] || ("SKU-" + (2000 + db.products.length)),
                    name: cols[1] || "Imported Item",
                    category: cols[2] || "Office Supplies",
                    supplier: cols[3] || "TechSource Distributors Pvt Ltd",
                    cost: parseFloat(cols[4]) || 500,
                    price: parseFloat(cols[5]) || 800,
                    stock: parseInt(cols[6]) || 10,
                    reorder: parseInt(cols[7]) || 5
                });
                added++;
            }
        });
        saveDB(); refreshAllViews(); showToast(`${added} products imported from CSV!`);
    };
    reader.readAsText(file);
    e.target.value = "";
});

document.getElementById("export-csv-btn").addEventListener("click", () => {
    let csv = "InvoiceID,Date,Customer,Phone,PaymentType,Subtotal_INR,GST_18_INR,Discount_INR,GrandTotal_INR,PendingDue_INR\n";
    db.sales.forEach(s => {
        csv += `"${s.id}","${s.date}","${s.customer}","${s.phone || ''}","${s.paymentType || 'Paid'}",${s.subtotal},${s.tax},${s.discount},${s.total},${s.dueAmount || 0}\n`;
    });
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `NexusERP_GST_Sales_${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    showToast("GST Sales CSV report downloaded!");
});

function shareInvoiceWhatsApp(invId) {
    const s = db.sales.find(x => x.id === invId);
    if (!s) return;
    const phoneClean = (s.phone || "").replace(/[^0-9]/g, "");
    const itemsText = s.items.map(i => `• ${i.name} x${i.qty} = ₹${(i.price * i.qty).toLocaleString("en-IN")}`).join("%0A");
    const msg = `*NexusERP Tax Invoice: ${s.id}*%0ADate: ${s.date}%0ACustomer: ${s.customer}%0A%0A${itemsText}%0A%0AGrand Total: *₹${Number(s.total).toLocaleString("en-IN")}*%0AThank you for your business!`;
    window.open(phoneClean ? `https://wa.me/${phoneClean}?text=${msg}` : `https://wa.me/?text=${msg}`, "_blank");
}

async function fetchLiveExchangeRates() {
    try {
        const res = await fetch("https://api.frankfurter.app/latest?from=INR&to=USD,EUR,GBP");
        if (!res.ok) throw new Error();
        const data = await res.json();
        fxRates = { INR: 1, ...data.rates };
        updateFxBadge();
        const el = document.getElementById("status-fx");
        if (el) el.textContent = "Live (Online)";
    } catch (e) { updateFxBadge(); }
}

function updateFxBadge() {
    const rate = fxRates[activeCurrency] || 1;
    document.getElementById("fx-rate-badge").textContent = activeCurrency === "INR" ? "Base INR" : `1 INR = ${rate.toFixed(4)} ${activeCurrency}`;
}

document.getElementById("currency-selector").addEventListener("change", (e) => {
    activeCurrency = e.target.value; updateFxBadge(); refreshAllViews(); showToast(`Currency: ${activeCurrency}`);
});

async function fetchPincodeDetails(pin) {
    if (!/^[1-9][0-9]{5}$/.test(pin)) return null;
    try {
        const res = await fetch(`https://api.postalpincode.in/pincode/${pin}`);
        const data = await res.json();
        if (data && data[0].Status === "Success" && data[0].PostOffice.length > 0) {
            const po = data[0].PostOffice[0];
            return { area: po.Name, district: po.District, state: po.State };
        }
    } catch (e) {}
    return null;
}

document.getElementById("sup-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        const info = await fetchPincodeDetails(pin);
        if (info) { document.getElementById("sup-city").value = `${info.district}, ${info.state} (${pin})`; showToast(`PIN ${pin}: ${info.district}`); }
    }
});

document.getElementById("del-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        const info = await fetchPincodeDetails(pin);
        if (info) { document.getElementById("del-address").value = `${info.area}, ${info.district}, ${info.state} - ${pin}`; showToast(`PIN ${pin} verified`); }
    }
});

document.getElementById("pos-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        const info = await fetchPincodeDetails(pin);
        if (info) { document.getElementById("pos-address").value = `${info.area}, ${info.district}, ${info.state} - ${pin}`; showToast(`PIN ${pin} verified`); }
    }
});

function getUpiQrUrl(amountInr, invoiceRef = "POS-SALE") {
    const upiPayload = encodeURIComponent(`upi://pay?pa=nexuserp@upi&pn=NexusERP&am=${Number(amountInr).toFixed(2)}&cu=INR&tn=${invoiceRef}`);
    return `https://api.qrserver.com/v1/create-qr-code/?size=140x140&data=${upiPayload}`;
}

async function lookupBarcodeAPI() {
    const code = document.getElementById("prod-sku").value.trim();
    if (!code) { showToast("Enter an EAN/UPC barcode first.", "error"); return; }
    try {
        const res = await fetch(`https://world.openfoodfacts.org/api/v0/product/${encodeURIComponent(code)}.json`);
        const data = await res.json();
        if (data.status === 1 && data.product && data.product.product_name) {
            document.getElementById("prod-name").value = `${data.product.brands ? data.product.brands + ' ' : ''}${data.product.product_name}`.trim();
            showToast("Product fetched from Barcode API!");
        } else showToast("Barcode not in public DB — enter manually.", "error");
    } catch (e) { showToast("Barcode lookup failed.", "error"); }
}

function showBarcodeModal(prodId) {
    const p = db.products.find(x => x.id === prodId);
    if (!p) return;
    document.getElementById("bc-prod-name").textContent = p.name;
    document.getElementById("bc-prod-price").textContent = formatMoney(p.price);
    JsBarcode("#barcode-svg", p.sku, { format: "CODE128", lineColor: "#0f172a", width: 2, height: 55, displayValue: true });
    document.getElementById("barcode-modal").classList.add("open");
}

async function fetchUpcomingHolidays() {
    try {
        let res = await fetch("https://date.nager.at/api/v3/NextPublicHolidays/IN");
        if (!res.ok) res = await fetch("https://date.nager.at/api/v3/NextPublicHolidays/US");
        const holidays = await res.json();
        if (holidays && holidays.length > 0) {
            document.getElementById("holiday-status-tag").textContent = "Holiday API Synced";
            document.getElementById("holiday-banner-text").innerHTML = `Next Courier Holiday: <b>${holidays[0].name}</b> on <b>${holidays[0].date}</b> — plan dispatches early.`;
        }
    } catch (e) { document.getElementById("holiday-banner-text").textContent = "All courier partners operating on normal schedule."; }
}

document.getElementById("voice-search-btn").addEventListener("click", () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) { showToast("Voice Recognition not supported in this browser.", "error"); return; }
    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    showToast("Listening...");
    recognition.onresult = (event) => { document.getElementById("global-search-input").value = event.results[0][0].transcript; runGlobalSearch(); };
    recognition.start();
});

async function testAllApis() {
    await fetchLiveExchangeRates();
    await fetchUpcomingHolidays();
    const pinTest = await fetchPincodeDetails("226010");
    if (pinTest) document.getElementById("status-pincode").textContent = "Verified (Lucknow)";
    showToast("All free APIs pinged and active!");
}

document.getElementById("show-register").addEventListener("click", (e) => { e.preventDefault(); document.getElementById("login-form").classList.remove("active"); document.getElementById("register-form").classList.add("active"); });
document.getElementById("show-login").addEventListener("click", (e) => { e.preventDefault(); document.getElementById("register-form").classList.remove("active"); document.getElementById("login-form").classList.add("active"); });

document.getElementById("login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const u = document.getElementById("login-user").value.trim();
    const p = document.getElementById("login-pass").value.trim();
    const found = db.users.find(x => x.username.toLowerCase() === u.toLowerCase() && x.password === p);
    if (found) { currentUser = found; sessionStorage.setItem("nexus_erp_user", JSON.stringify(found)); initApp(); showToast(`Welcome back, ${found.name}!`); }
    else showToast("Invalid username or password.", "error");
});

document.getElementById("register-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const name = document.getElementById("reg-name").value.trim();
    const username = document.getElementById("reg-user").value.trim();
    const role = document.getElementById("reg-role").value;
    const password = document.getElementById("reg-pass").value.trim();
    if (db.users.some(x => x.username.toLowerCase() === username.toLowerCase())) { showToast("Username exists!", "error"); return; }
    db.users.push({ id: Date.now(), name, username, password, role });
    saveDB(); showToast("Account created!"); document.getElementById("register-form").reset(); document.getElementById("show-login").click();
});

document.getElementById("logout-btn").addEventListener("click", () => {
    sessionStorage.removeItem("nexus_erp_user"); currentUser = null;
    document.getElementById("app-shell").classList.add("hidden"); document.getElementById("auth-screen").classList.remove("hidden");
});

function initApp() {
    if (!currentUser) return;
    document.getElementById("auth-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    document.getElementById("current-user-name").textContent = currentUser.name;
    document.getElementById("current-user-role").textContent = currentUser.role;
    document.getElementById("current-user-avatar").textContent = currentUser.name.charAt(0).toUpperCase();
    applyRolePermissions(); fetchLiveExchangeRates(); fetchUpcomingHolidays(); refreshAllViews();
}

document.querySelectorAll(".nav-item").forEach(item => { item.addEventListener("click", (e) => { e.preventDefault(); switchView(item.dataset.view); }); });

function switchView(viewName) {
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    const activeNav = document.querySelector(`.nav-item[data-view="${viewName}"]`);
    if (activeNav) activeNav.classList.add("active");
    document.querySelectorAll(".view-section").forEach(sec => sec.classList.remove("active"));
    document.getElementById(`view-${viewName}`).classList.add("active");
    const titles = { dashboard: "Executive Dashboard", search: "Global & Voice Search", products: "Products, Barcodes & CSV", categories: "Category Management", sales: "Sales, UPI QR & WhatsApp POS", khata: "Customer Khata & Sales Returns", deliveries: "Delivery & PIN Code Tracking", suppliers: "Supplier Directory", "supplier-orders": "Supplier Purchase Orders", employees: "Employees & Salary", "api-hub": "Connected Free APIs Hub" };
    document.getElementById("page-title").textContent = titles[viewName] || "NexusERP";
    refreshAllViews(); applyRolePermissions();
}

document.getElementById("toggle-sidebar").addEventListener("click", () => document.querySelector(".sidebar").classList.toggle("collapsed"));
document.getElementById("topbar-search").addEventListener("keyup", (e) => { if (e.key === "Enter") { switchView("search"); document.getElementById("global-search-input").value = e.target.value; runGlobalSearch(); } });
document.getElementById("low-stock-alert-btn").addEventListener("click", () => switchView("products"));
document.getElementById("export-backup-btn").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(db, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = `NexusERP_v3_Backup_${new Date().toISOString().slice(0, 10)}.json`; a.click();
    showToast("Full JSON backup downloaded!");
});

function refreshAllViews() {
    renderDashboard(); renderProducts(); renderCategories(); renderPOS(); renderKhataAndReturns(); renderDeliveries(); renderSuppliers(); renderPurchaseOrders(); renderEmployees();
}

function renderDashboard() {
    const totalRev = db.sales.reduce((sum, s) => sum + s.total, 0);
    const estProfit = db.sales.reduce((sum, s) => sum + s.items.reduce((acc, item) => {
        const p = db.products.find(x => x.sku === item.sku);
        return acc + ((item.price - (p ? p.cost : item.price * 0.75)) * item.qty);
    }, 0), 0);
    const totalUnits = db.products.reduce((sum, p) => sum + Number(p.stock), 0);
    const lowStockItems = db.products.filter(p => Number(p.stock) <= Number(p.reorder));
    const pendingKhata = db.sales.reduce((sum, s) => sum + (Number(s.dueAmount) || 0), 0);

    document.getElementById("kpi-revenue").textContent = formatMoney(totalRev);
    const profitEl = document.getElementById("kpi-profit");
    if (profitEl) profitEl.textContent = formatMoney(Math.max(0, estProfit));
    document.getElementById("kpi-stock-units").textContent = `${totalUnits} units`;
    document.getElementById("kpi-products-count").textContent = `${db.products.length} active SKUs`;
    document.getElementById("kpi-khata").textContent = formatMoney(pendingKhata);
    document.getElementById("kpi-low-stock-sub").textContent = `${lowStockItems.length} low-stock alerts`;
    document.getElementById("alert-count").textContent = lowStockItems.length;

    document.getElementById("recent-sales-tbody").innerHTML = db.sales.slice().reverse().slice(0, 5).map(s => `
        <tr><td><strong>${s.id}</strong></td><td>${s.customer}</td><td>${s.items.reduce((a, b) => a + b.qty, 0)} units</td><td><strong>${formatMoney(s.total)}</strong></td><td>${s.date}</td><td><button class="btn btn-sm btn-outline" onclick="viewInvoice('${s.id}')"><i class="fa-solid fa-eye"></i></button></td></tr>
    `).join("");

    const watchEl = document.getElementById("low-stock-list");
    watchEl.innerHTML = lowStockItems.length === 0 ? `<p class="subtext">All products are sufficiently stocked!</p>` : lowStockItems.map(p => `
        <div class="watch-item"><div><strong>${p.name} (${p.sku})</strong><small>Only <b>${p.stock}</b> left (Min: ${p.reorder})</small></div><button class="btn btn-sm btn-primary" onclick="openPOModal('${p.id}')">Order</button></div>
    `).join("");
    renderCharts();
}

function renderCharts() {
    const ctxSales = document.getElementById("salesChart");
    const ctxCat = document.getElementById("categoryChart");
    if (!ctxSales || !ctxCat) return;
    if (salesChartInstance) salesChartInstance.destroy();
    if (categoryChartInstance) categoryChartInstance.destroy();

    const rate = fxRates[activeCurrency] || 1;
    const currentSalesTotal = db.sales.reduce((a, b) => a + b.total, 0) * rate;
    salesChartInstance = new Chart(ctxSales, {
        type: "bar",
        data: { labels: ["Jul", "Aug", "Sep", "Oct", "Nov (Live)"], datasets: [{ label: `Sales (${activeCurrency})`, data: [240000 * rate, 310000 * rate, 285000 * rate, 390000 * rate, currentSalesTotal], backgroundColor: "#4f46e5", borderRadius: 6 }, { label: `Procurement (${activeCurrency})`, data: [150000 * rate, 195000 * rate, 170000 * rate, 220000 * rate, 240000 * rate], backgroundColor: "#cbd5e1", borderRadius: 6 }] },
        options: { responsive: true, maintainAspectRatio: false }
    });

    const catMap = {};
    db.products.forEach(p => { catMap[p.category] = (catMap[p.category] || 0) + Number(p.stock); });
    categoryChartInstance = new Chart(ctxCat, {
        type: "doughnut",
        data: { labels: Object.keys(catMap), datasets: [{ data: Object.values(catMap), backgroundColor: ["#4f46e5", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"] }] },
        options: { responsive: true, maintainAspectRatio: false }
    });
}

function renderProducts() {
    const catFilter = document.getElementById("filter-product-cat");
    const currentFilter = catFilter.value || "all";
    catFilter.innerHTML = `<option value="all">All Categories</option>` + db.categories.map(c => `<option value="${c.name}" ${c.name === currentFilter ? 'selected' : ''}>${c.name}</option>`).join("");
    const isAdmin = currentUser && currentUser.role === "Administrator";
    const filtered = currentFilter === "all" ? db.products : db.products.filter(p => p.category === currentFilter);
    document.getElementById("products-tbody").innerHTML = filtered.map(p => {
        const isLow = Number(p.stock) <= Number(p.reorder);
        return `<tr><td><code>${p.sku}</code> <button class="btn-ghost" onclick="showBarcodeModal('${p.id}')" title="Print Barcode"><i class="fa-solid fa-barcode"></i></button></td><td><strong>${p.name}</strong></td><td>${p.category}</td><td>${p.supplier}</td>${isAdmin ? `<td>${formatMoney(p.cost)}</td>` : ""}<td><strong>${formatMoney(p.price)}</strong></td><td><strong>${p.stock}</strong></td><td><span class="badge ${isLow ? 'badge-danger' : 'badge-success'}">${isLow ? 'Low Stock' : 'In Stock'}</span></td><td><button class="btn-ghost" onclick="openProductModal('${p.id}')"><i class="fa-solid fa-pen"></i></button><button class="btn-ghost" onclick="deleteProduct('${p.id}')"><i class="fa-solid fa-trash"></i></button></td></tr>`;
    }).join("");
}

document.getElementById("filter-product-cat").addEventListener("change", renderProducts);

function openProductModal(id = null) {
    const catSel = document.getElementById("prod-category");
    const supSel = document.getElementById("prod-supplier");
    catSel.innerHTML = db.categories.map(c => `<option value="${c.name}">${c.name}</option>`).join("");
    supSel.innerHTML = db.suppliers.map(s => `<option value="${s.company}">${s.company}</option>`).join("");
    if (id) {
        const p = db.products.find(x => x.id === id);
        document.getElementById("prod-modal-title").textContent = "Edit Product";
        document.getElementById("prod-id").value = p.id; document.getElementById("prod-sku").value = p.sku; document.getElementById("prod-name").value = p.name;
        catSel.value = p.category; supSel.value = p.supplier; document.getElementById("prod-cost").value = p.cost; document.getElementById("prod-price").value = p.price; document.getElementById("prod-stock").value = p.stock; document.getElementById("prod-reorder").value = p.reorder;
    } else {
        document.getElementById("prod-modal-title").textContent = "Add New Product";
        document.getElementById("product-form").reset(); document.getElementById("prod-id").value = ""; document.getElementById("prod-sku").value = "SKU-" + (1001 + db.products.length);
    }
    document.getElementById("product-modal").classList.add("open");
}

document.getElementById("product-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("prod-id").value;
    const payload = { id: id || "PRD-" + Date.now().toString().slice(-4), sku: document.getElementById("prod-sku").value.trim(), name: document.getElementById("prod-name").value.trim(), category: document.getElementById("prod-category").value, supplier: document.getElementById("prod-supplier").value, cost: parseFloat(document.getElementById("prod-cost").value), price: parseFloat(document.getElementById("prod-price").value), stock: parseInt(document.getElementById("prod-stock").value), reorder: parseInt(document.getElementById("prod-reorder").value) };
    if (id) { const idx = db.products.findIndex(x => x.id === id); db.products[idx] = payload; } else db.products.push(payload);
    saveDB(); closeModal("product-modal"); refreshAllViews(); showToast("Product saved.");
});

function deleteProduct(id) { if (!confirm("Delete this product?")) return; db.products = db.products.filter(x => x.id !== id); saveDB(); refreshAllViews(); }

function renderCategories() {
    document.getElementById("categories-tbody").innerHTML = db.categories.map(c => {
        const count = db.products.filter(p => p.category === c.name).length;
        return `<tr><td><strong>${c.id}</strong></td><td><strong>${c.name}</strong></td><td>${c.desc}</td><td><span class="tag">${count} items</span></td><td><button class="btn-ghost" onclick="editCategory('${c.id}')"><i class="fa-solid fa-pen"></i></button><button class="btn-ghost" onclick="deleteCategory('${c.id}')"><i class="fa-solid fa-trash"></i></button></td></tr>`;
    }).join("");
}

document.getElementById("category-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("cat-id").value;
    const name = document.getElementById("cat-name").value.trim();
    const desc = document.getElementById("cat-desc").value.trim();
    if (id) { const idx = db.categories.findIndex(x => x.id === id); db.categories[idx] = { id, name, desc }; } else db.categories.push({ id: "CAT-0" + (db.categories.length + 1), name, desc });
    saveDB(); resetCategoryForm(); refreshAllViews(); showToast("Category saved.");
});

function editCategory(id) { const c = db.categories.find(x => x.id === id); document.getElementById("cat-form-title").textContent = "Edit Category"; document.getElementById("cat-id").value = c.id; document.getElementById("cat-name").value = c.name; document.getElementById("cat-desc").value = c.desc; }
function resetCategoryForm() { document.getElementById("cat-form-title").textContent = "Add Category"; document.getElementById("category-form").reset(); document.getElementById("cat-id").value = ""; }
function deleteCategory(id) { db.categories = db.categories.filter(x => x.id !== id); saveDB(); refreshAllViews(); }

document.getElementById("pos-delivery-mode").addEventListener("change", (e) => {
    const isDel = e.target.value === "Home/Office Delivery";
    document.getElementById("pos-pincode-group").style.display = isDel ? "block" : "none";
    document.getElementById("pos-address-group").style.display = isDel ? "block" : "none";
});

function renderPOS() {
    document.getElementById("next-invoice-id").textContent = "INV-" + (1001 + db.sales.length);
    document.getElementById("pos-product-select").innerHTML = db.products.map(p => `<option value="${p.id}" ${p.stock <= 0 ? 'disabled' : ''}>${p.name} — ${formatMoney(p.price)} (${p.stock} left)</option>`).join("");
    renderCart();
    document.getElementById("sales-history-tbody").innerHTML = db.sales.slice().reverse().map(s => `
        <tr><td><strong>${s.id}</strong></td><td>${s.customer}</td><td><strong>${formatMoney(s.total)}</strong></td><td>${s.date}</td><td style="white-space:nowrap;"><button class="btn btn-sm btn-outline" onclick="viewInvoice('${s.id}')"><i class="fa-solid fa-receipt"></i></button> <button class="btn btn-sm btn-success" onclick="shareInvoiceWhatsApp('${s.id}')"><i class="fa-brands fa-whatsapp"></i></button></td></tr>
    `).join("");
}

function addToCart() {
    const prodId = document.getElementById("pos-product-select").value;
    const qty = parseInt(document.getElementById("pos-qty").value);
    const prod = db.products.find(p => p.id === prodId);
    if (!prod || qty <= 0) return;
    const existing = cart.find(c => c.id === prodId);
    if ((existing ? existing.qty : 0) + qty > prod.stock) { showToast(`Only ${prod.stock} left.`, "error"); return; }
    if (existing) existing.qty += qty; else cart.push({ id: prod.id, sku: prod.sku, name: prod.name, price: prod.price, qty });
    renderCart();
}

function removeFromCart(id) { cart = cart.filter(c => c.id !== id); renderCart(); }

function renderCart() {
    document.getElementById("pos-cart-tbody").innerHTML = cart.map(c => `<tr><td>${c.name}</td><td>${formatMoney(c.price)}</td><td>${c.qty}</td><td><strong>${formatMoney(c.price * c.qty)}</strong></td><td><button class="btn-ghost" onclick="removeFromCart('${c.id}')"><i class="fa-solid fa-xmark"></i></button></td></tr>`).join("");
    const subtotal = cart.reduce((sum, c) => sum + (c.price * c.qty), 0);
    const tax = subtotal * 0.18;
    const discount = parseFloat(document.getElementById("pos-discount").value) || 0;
    const total = Math.max(0, subtotal + tax - discount);
    document.getElementById("pos-subtotal").textContent = formatMoney(subtotal);
    document.getElementById("pos-tax").textContent = formatMoney(tax);
    document.getElementById("pos-total").textContent = formatMoney(total);
    document.getElementById("pos-upi-qr").src = getUpiQrUrl(total, "INV-" + (1001 + db.sales.length));
}

function completeSale() {
    if (cart.length === 0) { showToast("Cart is empty!", "error"); return; }
    const customer = document.getElementById("pos-customer").value.trim() || "Walk-in Customer";
    const phone = document.getElementById("pos-phone").value.trim();
    const paymentType = document.getElementById("pos-payment-type").value;
    const deliveryMode = document.getElementById("pos-delivery-mode").value;
    const address = document.getElementById("pos-address").value.trim();
    if (deliveryMode === "Home/Office Delivery" && !address) { showToast("Enter delivery address.", "error"); return; }

    const subtotal = cart.reduce((sum, c) => sum + (c.price * c.qty), 0);
    const tax = subtotal * 0.18;
    const discount = parseFloat(document.getElementById("pos-discount").value) || 0;
    const total = Math.max(0, subtotal + tax - discount);
    const invId = "INV-" + (1001 + db.sales.length);
    const today = new Date().toISOString().slice(0, 10);

    cart.forEach(item => { const prod = db.products.find(p => p.id === item.id); if (prod) prod.stock -= item.qty; });
    db.sales.push({ id: invId, customer, phone, paymentType, dueAmount: paymentType.includes("Credit") ? total : 0, date: today, items: structuredClone(cart), subtotal, tax, discount, total });
    if (deliveryMode === "Home/Office Delivery") {
        db.deliveries.push({ id: "TRK-" + (8801 + db.deliveries.length), invoice: invId, customer, address, driver: "Pending Assignment", date: today, status: "Pending Dispatch" });
    }
    cart = []; document.getElementById("pos-discount").value = 0;
    saveDB(); refreshAllViews(); showToast(`Invoice ${invId} generated!`); viewInvoice(invId);
}

function viewInvoice(invId) {
    const s = db.sales.find(x => x.id === invId);
    if (!s) return;
    document.getElementById("invoice-body").innerHTML = `
        <div class="inv-header"><div><h2>NexusERP Solutions</h2><p class="subtext">GSTIN: 09AABCN1234A1Z1 | Lucknow, UP</p></div><div style="text-align:right;"><h3>TAX INVOICE</h3><p><strong>${s.id}</strong></p><p class="subtext">Date: ${s.date} | ${s.paymentType || 'Paid'}</p></div></div>
        <div style="margin-bottom:14px;"><strong>Billed To:</strong> ${s.customer} ${s.phone ? `(${s.phone})` : ''}</div>
        <table class="data-table" style="margin-bottom:14px;"><thead><tr><th>Item</th><th>SKU</th><th>Price</th><th>Qty</th><th>Amount</th></tr></thead><tbody>${s.items.map(i => `<tr><td>${i.name}</td><td>${i.sku}</td><td>${formatMoney(i.price)}</td><td>${i.qty}</td><td>${formatMoney(i.price * i.qty)}</td></tr>`).join("")}</tbody></table>
        <div style="display:flex; justify-content:space-between; align-items:center;"><div style="text-align:center;"><img src="${getUpiQrUrl(s.total, s.id)}" style="width:95px; height:95px; border:1px solid #e2e8f0; border-radius:8px;"><div style="font-size:10px; color:#64748b;">Scan UPI QR</div></div><div style="text-align:right; line-height:1.75;"><div>Subtotal: <strong>${formatMoney(s.subtotal)}</strong></div><div>GST (18%): <strong>${formatMoney(s.tax)}</strong></div><div>Discount: <strong>-${formatMoney(s.discount)}</strong></div><div style="font-size:17px; color:#4f46e5;">Grand Total: <strong>${formatMoney(s.total)}</strong></div></div></div>
    `;
    document.getElementById("modal-wa-btn").onclick = () => shareInvoiceWhatsApp(s.id);
    document.getElementById("invoice-modal").classList.add("open");
}

function renderKhataAndReturns() {
    const dues = db.sales.filter(s => Number(s.dueAmount) > 0);
    document.getElementById("khata-tbody").innerHTML = dues.length ? dues.map(s => `<tr><td><strong>${s.id}</strong></td><td>${s.customer}</td><td>${s.phone || '-'}</td><td><strong style="color:#ef4444;">${formatMoney(s.dueAmount)}</strong></td><td><button class="btn btn-sm btn-success" onclick="settleKhata('${s.id}')">Mark Paid</button></td></tr>`).join("") : `<tr><td colspan="5" class="subtext">No pending credit balances.</td></tr>`;
    document.getElementById("ret-product").innerHTML = db.products.map(p => `<option value="${p.id}">${p.name} (${p.sku})</option>`).join("");
    document.getElementById("returns-tbody").innerHTML = db.returns.slice().reverse().map(r => `<tr><td><strong>${r.id}</strong></td><td>${r.productName}</td><td>+${r.qty}</td><td>${r.reason}</td><td>${r.date}</td></tr>`).join("");
}

function settleKhata(invId) {
    const s = db.sales.find(x => x.id === invId);
    if (s) { s.dueAmount = 0; s.paymentType = "Settled (Paid)"; saveDB(); refreshAllViews(); showToast(`Credit settled for ${invId}!`); }
}

document.getElementById("return-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const prodId = document.getElementById("ret-product").value;
    const qty = parseInt(document.getElementById("ret-qty").value);
    const reason = document.getElementById("ret-reason").value.trim() || "Customer Return";
    const prod = db.products.find(p => p.id === prodId);
    if (!prod || qty <= 0) return;
    prod.stock += qty;
    db.returns.push({ id: "RET-" + (301 + db.returns.length), productName: prod.name, qty, reason, date: new Date().toISOString().slice(0, 10) });
    saveDB(); document.getElementById("return-form").reset(); refreshAllViews(); showToast(`Returned ${qty}x ${prod.name} & restocked!`);
});

function renderDeliveries() {
    document.getElementById("deliveries-tbody").innerHTML = db.deliveries.slice().reverse().map(d => {
        let badge = d.status === "Delivered" ? "badge-success" : (d.status === "In Transit" ? "badge-info" : "badge-warning");
        return `<tr><td><strong>${d.id}</strong></td><td><code>${d.invoice}</code></td><td>${d.customer}</td><td>${d.address}</td><td>${d.driver}</td><td>${d.date}</td><td><span class="badge ${badge}">${d.status}</span></td><td><select onchange="updateDeliveryStatus('${d.id}', this.value)" style="padding:4px 8px; font-size:12px;"><option value="Pending Dispatch" ${d.status === 'Pending Dispatch' ? 'selected' : ''}>Pending Dispatch</option><option value="In Transit" ${d.status === 'In Transit' ? 'selected' : ''}>In Transit</option><option value="Delivered" ${d.status === 'Delivered' ? 'selected' : ''}>Delivered</option></select></td></tr>`;
    }).join("");
}

function updateDeliveryStatus(id, status) { const del = db.deliveries.find(x => x.id === id); if (del) { del.status = status; saveDB(); refreshAllViews(); showToast(`Tracking ${id} -> ${status}`); } }
function openDeliveryModal() { document.getElementById("delivery-form").reset(); document.getElementById("delivery-modal").classList.add("open"); }
document.getElementById("delivery-form").addEventListener("submit", (e) => {
    e.preventDefault();
    db.deliveries.push({ id: "TRK-" + (8801 + db.deliveries.length), invoice: document.getElementById("del-invoice").value.trim(), customer: document.getElementById("del-customer").value.trim(), address: document.getElementById("del-address").value.trim(), driver: document.getElementById("del-driver").value.trim(), date: new Date().toISOString().slice(0, 10), status: "In Transit" });
    saveDB(); closeModal("delivery-modal"); refreshAllViews(); showToast("Dispatch scheduled.");
});

function renderSuppliers() {
    document.getElementById("suppliers-tbody").innerHTML = db.suppliers.map(s => `<tr><td><strong>${s.id}</strong></td><td><strong>${s.company}</strong></td><td>${s.contact}</td><td>${s.phone}<br><small class="subtext">${s.email || ''}</small></td><td>${s.city}</td><td><code>${s.gst || 'N/A'}</code></td><td><button class="btn-ghost" onclick="openSupplierModal('${s.id}')"><i class="fa-solid fa-pen"></i></button><button class="btn-ghost" onclick="deleteSupplier('${s.id}')"><i class="fa-solid fa-trash"></i></button></td></tr>`).join("");
}

function openSupplierModal(id = null) {
    if (id) {
        const s = db.suppliers.find(x => x.id === id);
        document.getElementById("sup-modal-title").textContent = "Edit Supplier"; document.getElementById("sup-id").value = s.id; document.getElementById("sup-company").value = s.company; document.getElementById("sup-contact").value = s.contact; document.getElementById("sup-phone").value = s.phone; document.getElementById("sup-email").value = s.email; document.getElementById("sup-city").value = s.city; document.getElementById("sup-gst").value = s.gst;
    } else { document.getElementById("sup-modal-title").textContent = "Add Supplier"; document.getElementById("supplier-form").reset(); document.getElementById("sup-id").value = ""; }
    document.getElementById("supplier-modal").classList.add("open");
}

document.getElementById("supplier-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("sup-id").value;
    const payload = { id: id || "SUP-0" + (db.suppliers.length + 1), company: document.getElementById("sup-company").value.trim(), contact: document.getElementById("sup-contact").value.trim(), phone: document.getElementById("sup-phone").value.trim(), email: document.getElementById("sup-email").value.trim(), city: document.getElementById("sup-city").value.trim(), gst: document.getElementById("sup-gst").value.trim() };
    if (id) { const idx = db.suppliers.findIndex(x => x.id === id); db.suppliers[idx] = payload; } else db.suppliers.push(payload);
    saveDB(); closeModal("supplier-modal"); refreshAllViews(); showToast("Supplier saved.");
});
function deleteSupplier(id) { db.suppliers = db.suppliers.filter(x => x.id !== id); saveDB(); refreshAllViews(); }

function renderPurchaseOrders() {
    document.getElementById("po-tbody").innerHTML = db.purchaseOrders.slice().reverse().map(po => `<tr><td><strong>${po.id}</strong></td><td>${po.supplier}</td><td>${po.productName}</td><td><strong>${po.qty} units</strong></td><td>${formatMoney(po.totalCost)}</td><td>${po.date}</td><td><span class="badge ${po.status === 'Received' ? 'badge-success' : 'badge-warning'}">${po.status}</span></td><td>${po.status === 'Pending' ? `<button class="btn btn-sm btn-success" onclick="receivePO('${po.id}')"><i class="fa-solid fa-check"></i> Receive Stock</button>` : `<span class="subtext">Stock Added</span>`}</td></tr>`).join("");
}

function openPOModal(preselectProdId = null) {
    document.getElementById("po-supplier").innerHTML = db.suppliers.map(s => `<option value="${s.company}">${s.company}</option>`).join("");
    document.getElementById("po-product").innerHTML = db.products.map(p => `<option value="${p.id}" ${p.id === preselectProdId ? 'selected' : ''}>${p.name} (Cost: ${formatMoney(p.cost)})</option>`).join("");
    document.getElementById("po-date").value = new Date().toISOString().slice(0, 10);
    document.getElementById("po-modal").classList.add("open");
}

document.getElementById("po-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const prod = db.products.find(p => p.id === document.getElementById("po-product").value);
    const qty = parseInt(document.getElementById("po-qty").value);
    db.purchaseOrders.push({ id: "PO-" + (5001 + db.purchaseOrders.length), supplier: document.getElementById("po-supplier").value, productId: prod.id, productName: prod.name, qty, totalCost: prod.cost * qty, date: document.getElementById("po-date").value, status: "Pending" });
    saveDB(); closeModal("po-modal"); refreshAllViews(); showToast("Purchase Order issued.");
});

function receivePO(poId) {
    const po = db.purchaseOrders.find(x => x.id === poId);
    if (!po || po.status === "Received") return;
    po.status = "Received";
    const prod = db.products.find(p => p.id === po.productId);
    if (prod) prod.stock += Number(po.qty);
    saveDB(); refreshAllViews(); showToast(`+${po.qty} units added to stock!`);
}

function renderEmployees() {
    document.getElementById("employees-tbody").innerHTML = db.employees.map(emp => `<tr><td><strong>${emp.id}</strong></td><td><strong>${emp.name}</strong></td><td>${emp.role}</td><td>${emp.dept}</td><td>${emp.phone}</td><td>${formatMoney(emp.salary)}</td><td><span class="badge ${emp.status === 'Active' ? 'badge-success' : 'badge-warning'}">${emp.status}</span></td><td><button class="btn-ghost" onclick="openEmployeeModal('${emp.id}')"><i class="fa-solid fa-pen"></i></button><button class="btn-ghost" onclick="deleteEmployee('${emp.id}')"><i class="fa-solid fa-trash"></i></button></td></tr>`).join("");
}

function openEmployeeModal(id = null) {
    if (id) {
        const emp = db.employees.find(x => x.id === id);
        document.getElementById("emp-modal-title").textContent = "Edit Employee"; document.getElementById("emp-id").value = emp.id; document.getElementById("emp-name").value = emp.name; document.getElementById("emp-role").value = emp.role; document.getElementById("emp-dept").value = emp.dept; document.getElementById("emp-phone").value = emp.phone; document.getElementById("emp-salary").value = emp.salary; document.getElementById("emp-status").value = emp.status;
    } else { document.getElementById("emp-modal-title").textContent = "Add Employee"; document.getElementById("employee-form").reset(); document.getElementById("emp-id").value = ""; }
    document.getElementById("employee-modal").classList.add("open");
}

document.getElementById("employee-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("emp-id").value;
    const payload = { id: id || "EMP-0" + (db.employees.length + 1), name: document.getElementById("emp-name").value.trim(), role: document.getElementById("emp-role").value.trim(), dept: document.getElementById("emp-dept").value, phone: document.getElementById("emp-phone").value.trim(), salary: parseFloat(document.getElementById("emp-salary").value), status: document.getElementById("emp-status").value };
    if (id) { const idx = db.employees.findIndex(x => x.id === id); db.employees[idx] = payload; } else db.employees.push(payload);
    saveDB(); closeModal("employee-modal"); refreshAllViews(); showToast("Employee saved.");
});
function deleteEmployee(id) { db.employees = db.employees.filter(x => x.id !== id); saveDB(); refreshAllViews(); }

document.getElementById("global-search-input").addEventListener("input", runGlobalSearch);
document.getElementById("global-search-filter").addEventListener("change", runGlobalSearch);

function runGlobalSearch() {
    const q = document.getElementById("global-search-input").value.toLowerCase().trim();
    const filter = document.getElementById("global-search-filter").value;
    const resContainer = document.getElementById("global-search-results");
    if (!q) { resContainer.innerHTML = `<p class="subtext">Type or speak any keyword above...</p>`; return; }
    let cards = [];
    if (filter === "all" || filter === "products") db.products.filter(p => p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q)).forEach(p => cards.push(`<div class="search-card"><span class="badge badge-info">Product</span><h4>${p.name}</h4><p>SKU: ${p.sku} | Stock: ${p.stock} | Price: ${formatMoney(p.price)}</p></div>`));
    if (filter === "all" || filter === "suppliers") db.suppliers.filter(s => s.company.toLowerCase().includes(q) || s.city.toLowerCase().includes(q)).forEach(s => cards.push(`<div class="search-card"><span class="badge badge-warning">Supplier</span><h4>${s.company}</h4><p>${s.city} | ${s.phone}</p></div>`));
    if (filter === "all" || filter === "sales") db.sales.filter(s => s.id.toLowerCase().includes(q) || s.customer.toLowerCase().includes(q)).forEach(s => cards.push(`<div class="search-card"><span class="badge badge-success">Invoice</span><h4>${s.id} - ${s.customer}</h4><p>Total: ${formatMoney(s.total)} | ${s.date}</p></div>`));
    if (filter === "all" || filter === "employees") db.employees.filter(e => e.name.toLowerCase().includes(q) || e.role.toLowerCase().includes(q)).forEach(e => cards.push(`<div class="search-card"><span class="badge badge-info">Employee</span><h4>${e.name}</h4><p>${e.role} | ${e.phone}</p></div>`));
    resContainer.innerHTML = cards.length ? cards.join("") : `<p class="subtext">No matches for "${q}".</p>`;
}

function closeModal(id) { document.getElementById(id).classList.remove("open"); }
if (currentUser) initApp();
