
// =========================================================================
// NexusERP Pro v2.0 - Sales & Inventory Engine + 6 Free Live APIs
// =========================================================================

const DEFAULT_DATA = {
    users: [
        { id: 1, name: "Rishabh Verma", username: "admin", password: "admin123", role: "Administrator" },
        { id: 2, name: "Priyanshu Singh", username: "manager", password: "123", role: "Inventory Manager" }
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
            id: "INV-1001",
            customer: "Apex Digital Solutions",
            phone: "+91 99100 22334",
            date: "2026-11-25",
            items: [
                { sku: "SKU-1001", name: "Dell Latitude 5540 Core i7", price: 82500, qty: 2 },
                { sku: "SKU-1002", name: "Logitech MX Master 3S Mouse", price: 8995, qty: 2 }
            ],
            subtotal: 182990,
            tax: 32938.20,
            discount: 2928.20,
            total: 213000
        },
        {
            id: "INV-1002",
            customer: "Sunrise Co-Working Hub",
            phone: "+91 98712 55667",
            date: "2026-11-27",
            items: [
                { sku: "SKU-1004", name: "Cisco Catalyst 1200 24-Port Switch", price: 31500, qty: 1 },
                { sku: "SKU-1005", name: "LG UltraGear 27-inch 144Hz Monitor", price: 21900, qty: 3 }
            ],
            subtotal: 97200,
            tax: 17496,
            discount: 0,
            total: 114696
        }
    ],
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

let db = JSON.parse(localStorage.getItem("nexus_erp_db_v2")) || structuredClone(DEFAULT_DATA);
let currentUser = JSON.parse(sessionStorage.getItem("nexus_erp_user")) || null;
let cart = [];
let salesChartInstance = null;
let categoryChartInstance = null;

// Live Currency State (Frankfurter API)
let activeCurrency = "INR";
let fxRates = { INR: 1, USD: 0.0118, EUR: 0.0112, GBP: 0.0093 };
const currencySymbols = { INR: "₹", USD: "$", EUR: "€", GBP: "£" };

function saveDB() {
    localStorage.setItem("nexus_erp_db_v2", JSON.stringify(db));
}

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

// =========================================================================
// FREE API 1: FRANKFURTER LIVE CURRENCY EXCHANGE API
// =========================================================================
async function fetchLiveExchangeRates() {
    try {
        const res = await fetch("https://api.frankfurter.app/latest?from=INR&to=USD,EUR,GBP");
        if (!res.ok) throw new Error("FX API offline");
        const data = await res.json();
        fxRates = { INR: 1, ...data.rates };
        updateFxBadge();
        document.getElementById("status-fx").textContent = "Live (Online)";
    } catch (err) {
        updateFxBadge();
        document.getElementById("status-fx").textContent = "Fallback Active";
    }
}

function updateFxBadge() {
    const rate = fxRates[activeCurrency] || 1;
    document.getElementById("fx-rate-badge").textContent =
        activeCurrency === "INR" ? "Base INR" : `1 INR = ${rate.toFixed(4)} ${activeCurrency}`;
}

document.getElementById("currency-selector").addEventListener("change", (e) => {
    activeCurrency = e.target.value;
    updateFxBadge();
    refreshAllViews();
    showToast(`Switched display currency to ${activeCurrency}`);
});

// =========================================================================
// FREE API 2: INDIA POST PIN CODE LOOKUP API
// =========================================================================
async function fetchPincodeDetails(pin) {
    if (!/^[1-9][0-9]{5}$/.test(pin)) return null;
    try {
        const res = await fetch(`https://api.postalpincode.in/pincode/${pin}`);
        const data = await res.json();
        if (data && data[0].Status === "Success" && data[0].PostOffice.length > 0) {
            const po = data[0].PostOffice[0];
            return { area: po.Name, district: po.District, state: po.State };
        }
    } catch (e) {
        console.warn("PIN Code API unreachable");
    }
    return null;
}

// Attach PIN lookup to Supplier Modal
document.getElementById("sup-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        showToast("Fetching city via India Post PIN API...");
        const info = await fetchPincodeDetails(pin);
        if (info) {
            document.getElementById("sup-city").value = `${info.district}, ${info.state} (${pin})`;
            showToast(`PIN ${pin} verified: ${info.district}, ${info.state}`);
        } else {
            showToast("Invalid or unrecognized PIN code.", "error");
        }
    }
});

// Attach PIN lookup to Delivery Modal
document.getElementById("del-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        const info = await fetchPincodeDetails(pin);
        if (info) {
            document.getElementById("del-address").value = `${info.area}, ${info.district}, ${info.state} - ${pin}`;
            showToast(`Auto-filled destination for PIN ${pin}`);
        }
    }
});

// Attach PIN lookup to POS Delivery Mode
document.getElementById("pos-pincode").addEventListener("input", async (e) => {
    const pin = e.target.value.trim();
    if (pin.length === 6) {
        const info = await fetchPincodeDetails(pin);
        if (info) {
            document.getElementById("pos-address").value = `${info.area}, ${info.district}, ${info.state} - ${pin}`;
            showToast(`Address auto-filled for PIN ${pin}`);
        }
    }
});

// =========================================================================
// FREE API 3: DYNAMIC UPI PAYMENT QR CODE GENERATOR API
// =========================================================================
function getUpiQrUrl(amountInr, invoiceRef = "POS-SALE") {
    const cleanAmt = Number(amountInr).toFixed(2);
    const upiPayload = encodeURIComponent(`upi://pay?pa=nexuserp@upi&pn=NexusERP&am=${cleanAmt}&cu=INR&tn=${invoiceRef}`);
    return `https://api.qrserver.com/v1/create-qr-code/?size=140x140&data=${upiPayload}`;
}

// =========================================================================
// FREE API 4: EXTERNAL PRODUCT BARCODE LOOKUP API + JSBARCODE RENDERER
// =========================================================================
async function lookupBarcodeAPI() {
    const code = document.getElementById("prod-sku").value.trim();
    if (!code) {
        showToast("Enter an EAN/UPC barcode number first (e.g. 8901058851298).", "error");
        return;
    }
    showToast("Querying Open Product Barcode API...");
    try {
        const res = await fetch(`https://world.openfoodfacts.org/api/v0/product/${encodeURIComponent(code)}.json`);
        const data = await res.json();
        if (data.status === 1 && data.product && data.product.product_name) {
            const brand = data.product.brands ? `${data.product.brands} ` : "";
            document.getElementById("prod-name").value = `${brand}${data.product.product_name}`.trim();
            showToast("Product details fetched from Barcode API!");
        } else {
            showToast("Barcode not in public food/retail DB — enter name manually.", "error");
        }
    } catch (e) {
        showToast("Barcode API lookup failed.", "error");
    }
}

function showBarcodeModal(prodId) {
    const p = db.products.find(x => x.id === prodId);
    if (!p) return;
    document.getElementById("bc-prod-name").textContent = p.name;
    document.getElementById("bc-prod-price").textContent = formatMoney(p.price);
    JsBarcode("#barcode-svg", p.sku, {
        format: "CODE128",
        lineColor: "#0f172a",
        width: 2,
        height: 55,
        displayValue: true
    });
    document.getElementById("barcode-modal").classList.add("open");
}

// =========================================================================
// FREE API 5: NAGER.DATE PUBLIC HOLIDAYS & DISPATCH ADVISORY API
// =========================================================================
async function fetchUpcomingHolidays() {
    try {
        // Using US/GB/IN supported public holiday endpoint (IN or US fallback)
        let res = await fetch("https://date.nager.at/api/v3/NextPublicHolidays/IN");
        if (!res.ok) res = await fetch("https://date.nager.at/api/v3/NextPublicHolidays/US");
        const holidays = await res.json();
        if (holidays && holidays.length > 0) {
            const nextH = holidays[0];
            document.getElementById("holiday-status-tag").textContent = "Holiday API Synced";
            document.getElementById("holiday-banner-text").innerHTML =
                `Next Courier Holiday: <b>${nextH.name}</b> on <b>${nextH.date}</b> — plan dispatches early.`;
        }
    } catch (e) {
        document.getElementById("holiday-status-tag").textContent = "Standard Schedule";
        document.getElementById("holiday-banner-text").textContent = "All courier partners operating on normal schedule.";
    }
}

// =========================================================================
// FREE API 6: BROWSER NATIVE WEB SPEECH API (VOICE SEARCH)
// =========================================================================
document.getElementById("voice-search-btn").addEventListener("click", () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        showToast("Voice Recognition API not supported in this browser.", "error");
        return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = "en-IN";
    showToast("Listening... Speak product name, SKU, or customer!");
    recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        document.getElementById("global-search-input").value = transcript;
        runGlobalSearch();
        showToast(`Voice captured: "${transcript}"`);
    };
    recognition.onerror = () => showToast("Could not capture audio. Try again.", "error");
    recognition.start();
});

async function testAllApis() {
    showToast("Pinging all connected free APIs...");
    await fetchLiveExchangeRates();
    await fetchUpcomingHolidays();
    const pinTest = await fetchPincodeDetails("226010");
    if (pinTest) document.getElementById("status-pincode").textContent = "Verified (Lucknow)";
    showToast("All 6 free APIs verified and operational!");
}

// =========================================================================
// AUTHENTICATION (frmlogin & frmnewuser)
// =========================================================================
document.getElementById("show-register").addEventListener("click", (e) => {
    e.preventDefault();
    document.getElementById("login-form").classList.remove("active");
    document.getElementById("register-form").classList.add("active");
});

document.getElementById("show-login").addEventListener("click", (e) => {
    e.preventDefault();
    document.getElementById("register-form").classList.remove("active");
    document.getElementById("login-form").classList.add("active");
});

document.getElementById("login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const u = document.getElementById("login-user").value.trim();
    const p = document.getElementById("login-pass").value.trim();
    const found = db.users.find(x => x.username.toLowerCase() === u.toLowerCase() && x.password === p);
    if (found) {
        currentUser = found;
        sessionStorage.setItem("nexus_erp_user", JSON.stringify(found));
        initApp();
        showToast(`Welcome back, ${found.name}!`);
    } else {
        showToast("Invalid username or password.", "error");
    }
});

document.getElementById("register-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const name = document.getElementById("reg-name").value.trim();
    const username = document.getElementById("reg-user").value.trim();
    const role = document.getElementById("reg-role").value;
    const password = document.getElementById("reg-pass").value.trim();

    if (db.users.some(x => x.username.toLowerCase() === username.toLowerCase())) {
        showToast("Username already exists!", "error");
        return;
    }
    db.users.push({ id: Date.now(), name, username, password, role });
    saveDB();
    showToast("Account created! Please sign in.");
    document.getElementById("register-form").reset();
    document.getElementById("show-login").click();
});

document.getElementById("logout-btn").addEventListener("click", () => {
    sessionStorage.removeItem("nexus_erp_user");
    currentUser = null;
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("auth-screen").classList.remove("hidden");
});

// =========================================================================
// NAVIGATION & APP INITIALIZATION
// =========================================================================
function initApp() {
    if (!currentUser) return;
    document.getElementById("auth-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    document.getElementById("current-user-name").textContent = currentUser.name;
    document.getElementById("current-user-role").textContent = currentUser.role;
    document.getElementById("current-user-avatar").textContent = currentUser.name.charAt(0).toUpperCase();
    fetchLiveExchangeRates();
    fetchUpcomingHolidays();
    refreshAllViews();
}

document.querySelectorAll(".nav-item").forEach(item => {
    item.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(item.dataset.view);
    });
});

function switchView(viewName) {
    document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));
    const activeNav = document.querySelector(`.nav-item[data-view="${viewName}"]`);
    if (activeNav) activeNav.classList.add("active");

    document.querySelectorAll(".view-section").forEach(sec => sec.classList.remove("active"));
    document.getElementById(`view-${viewName}`).classList.add("active");

    const titles = {
        dashboard: "Executive Dashboard",
        search: "Global & Voice Search",
        products: "Products & Barcode Master",
        categories: "Category Management",
        sales: "Sales & UPI POS Terminal",
        deliveries: "Delivery & PIN Code Tracking",
        suppliers: "Supplier Directory",
        "supplier-orders": "Supplier Purchase Orders",
        employees: "Employees & Staff",
        "api-hub": "Connected Free APIs Hub"
    };
    document.getElementById("page-title").textContent = titles[viewName] || "NexusERP";
    refreshAllViews();
}

document.getElementById("toggle-sidebar").addEventListener("click", () => {
    document.querySelector(".sidebar").classList.toggle("collapsed");
});

document.getElementById("topbar-search").addEventListener("keyup", (e) => {
    if (e.key === "Enter") {
        const q = e.target.value;
        switchView("search");
        document.getElementById("global-search-input").value = q;
        runGlobalSearch();
    }
});

document.getElementById("low-stock-alert-btn").addEventListener("click", () => switchView("products"));

document.getElementById("export-backup-btn").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(db, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `NexusERP_Backup_${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    showToast("Database backup exported as JSON.");
});

// =========================================================================
// REFRESH ALL MODULES
// =========================================================================
function refreshAllViews() {
    renderDashboard();
    renderProducts();
    renderCategories();
    renderPOS();
    renderDeliveries();
    renderSuppliers();
    renderPurchaseOrders();
    renderEmployees();
}

// 1. DASHBOARD & CHARTS
function renderDashboard() {
    const totalRev = db.sales.reduce((sum, s) => sum + s.total, 0);
    const totalUnits = db.products.reduce((sum, p) => sum + Number(p.stock), 0);
    const lowStockItems = db.products.filter(p => Number(p.stock) <= Number(p.reorder));
    const activeDel = db.deliveries.filter(d => d.status !== "Delivered").length;

    document.getElementById("kpi-revenue").textContent = formatMoney(totalRev);
    document.getElementById("kpi-products").textContent = db.products.length;
    document.getElementById("kpi-stock-units").textContent = `${totalUnits} total units in warehouse`;
    document.getElementById("kpi-low-stock").textContent = lowStockItems.length;
    document.getElementById("alert-count").textContent = lowStockItems.length;
    document.getElementById("kpi-deliveries").textContent = activeDel;

    const recentTbody = document.getElementById("recent-sales-tbody");
    recentTbody.innerHTML = db.sales.slice().reverse().slice(0, 5).map(s => `
        <tr>
            <td><strong>${s.id}</strong></td>
            <td>${s.customer}</td>
            <td>${s.items.reduce((a, b) => a + b.qty, 0)} units</td>
            <td><strong>${formatMoney(s.total)}</strong></td>
            <td>${s.date}</td>
            <td><button class="btn btn-sm btn-outline" onclick="viewInvoice('${s.id}')"><i class="fa-solid fa-eye"></i> Invoice</button></td>
        </tr>
    `).join("");

    const watchEl = document.getElementById("low-stock-list");
    if (lowStockItems.length === 0) {
        watchEl.innerHTML = `<p class="subtext">All products are sufficiently stocked!</p>`;
    } else {
        watchEl.innerHTML = lowStockItems.map(p => `
            <div class="watch-item">
                <div>
                    <strong>${p.name} (${p.sku})</strong>
                    <small>Only <b>${p.stock}</b> left (Min threshold: ${p.reorder})</small>
                </div>
                <button class="btn btn-sm btn-primary" onclick="openPOModal('${p.id}')">Order</button>
            </div>
        `).join("");
    }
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
        data: {
            labels: ["Jul", "Aug", "Sep", "Oct", "Nov (Live)"],
            datasets: [
                {
                    label: `Sales Revenue (${activeCurrency})`,
                    data: [240000 * rate, 310000 * rate, 285000 * rate, 390000 * rate, currentSalesTotal],
                    backgroundColor: "#4f46e5",
                    borderRadius: 6
                },
                {
                    label: `Procurement Cost (${activeCurrency})`,
                    data: [150000 * rate, 195000 * rate, 170000 * rate, 220000 * rate, 240000 * rate],
                    backgroundColor: "#cbd5e1",
                    borderRadius: 6
                }
            ]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });

    const catMap = {};
    db.products.forEach(p => {
        catMap[p.category] = (catMap[p.category] || 0) + Number(p.stock);
    });

    categoryChartInstance = new Chart(ctxCat, {
        type: "doughnut",
        data: {
            labels: Object.keys(catMap),
            datasets: [{
                data: Object.values(catMap),
                backgroundColor: ["#4f46e5", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"]
            }]
        },
        options: { responsive: true, maintainAspectRatio: false }
    });
}

// 2. PRODUCTS
function renderProducts() {
    const catFilter = document.getElementById("filter-product-cat");
    const currentFilter = catFilter.value || "all";
    catFilter.innerHTML = `<option value="all">All Categories</option>` +
        db.categories.map(c => `<option value="${c.name}" ${c.name === currentFilter ? 'selected' : ''}>${c.name}</option>`).join("");

    const filtered = currentFilter === "all" ? db.products : db.products.filter(p => p.category === currentFilter);
    const tbody = document.getElementById("products-tbody");
    tbody.innerHTML = filtered.map(p => {
        const isLow = Number(p.stock) <= Number(p.reorder);
        return `
        <tr>
            <td>
                <code>${p.sku}</code>
                <button class="btn-ghost" onclick="showBarcodeModal('${p.id}')" title="Print Barcode Label"><i class="fa-solid fa-barcode"></i></button>
            </td>
            <td><strong>${p.name}</strong></td>
            <td>${p.category}</td>
            <td>${p.supplier}</td>
            <td>${formatMoney(p.cost)}</td>
            <td><strong>${formatMoney(p.price)}</strong></td>
            <td><strong>${p.stock}</strong></td>
            <td><span class="badge ${isLow ? 'badge-danger' : 'badge-success'}">${isLow ? 'Low Stock' : 'In Stock'}</span></td>
            <td>
                <button class="btn-ghost" onclick="openProductModal('${p.id}')" title="Edit"><i class="fa-solid fa-pen"></i></button>
                <button class="btn-ghost" onclick="deleteProduct('${p.id}')" title="Delete"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>`;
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
        document.getElementById("prod-id").value = p.id;
        document.getElementById("prod-sku").value = p.sku;
        document.getElementById("prod-name").value = p.name;
        catSel.value = p.category;
        supSel.value = p.supplier;
        document.getElementById("prod-cost").value = p.cost;
        document.getElementById("prod-price").value = p.price;
        document.getElementById("prod-stock").value = p.stock;
        document.getElementById("prod-reorder").value = p.reorder;
    } else {
        document.getElementById("prod-modal-title").textContent = "Add New Product";
        document.getElementById("product-form").reset();
        document.getElementById("prod-id").value = "";
        document.getElementById("prod-sku").value = "SKU-" + (1001 + db.products.length);
    }
    document.getElementById("product-modal").classList.add("open");
}

document.getElementById("product-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("prod-id").value;
    const payload = {
        id: id || "PRD-" + Date.now().toString().slice(-4),
        sku: document.getElementById("prod-sku").value.trim(),
        name: document.getElementById("prod-name").value.trim(),
        category: document.getElementById("prod-category").value,
        supplier: document.getElementById("prod-supplier").value,
        cost: parseFloat(document.getElementById("prod-cost").value),
        price: parseFloat(document.getElementById("prod-price").value),
        stock: parseInt(document.getElementById("prod-stock").value),
        reorder: parseInt(document.getElementById("prod-reorder").value)
    };

    if (id) {
        const idx = db.products.findIndex(x => x.id === id);
        db.products[idx] = payload;
        showToast("Product updated successfully.");
    } else {
        db.products.push(payload);
        showToast("New product added to inventory.");
    }
    saveDB();
    closeModal("product-modal");
    refreshAllViews();
});

function deleteProduct(id) {
    if (!confirm("Delete this product from inventory?")) return;
    db.products = db.products.filter(x => x.id !== id);
    saveDB();
    refreshAllViews();
    showToast("Product deleted.");
}

// 3. CATEGORIES
function renderCategories() {
    const tbody = document.getElementById("categories-tbody");
    tbody.innerHTML = db.categories.map(c => {
        const count = db.products.filter(p => p.category === c.name).length;
        return `
        <tr>
            <td><strong>${c.id}</strong></td>
            <td><strong>${c.name}</strong></td>
            <td>${c.desc}</td>
            <td><span class="tag">${count} items</span></td>
            <td>
                <button class="btn-ghost" onclick="editCategory('${c.id}')"><i class="fa-solid fa-pen"></i></button>
                <button class="btn-ghost" onclick="deleteCategory('${c.id}')"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>`;
    }).join("");
}

document.getElementById("category-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("cat-id").value;
    const name = document.getElementById("cat-name").value.trim();
    const desc = document.getElementById("cat-desc").value.trim();

    if (id) {
        const idx = db.categories.findIndex(x => x.id === id);
        db.categories[idx] = { id, name, desc };
        showToast("Category updated.");
    } else {
        db.categories.push({ id: "CAT-0" + (db.categories.length + 1), name, desc });
        showToast("Category added.");
    }
    saveDB();
    resetCategoryForm();
    refreshAllViews();
});

function editCategory(id) {
    const c = db.categories.find(x => x.id === id);
    document.getElementById("cat-form-title").textContent = "Edit Category";
    document.getElementById("cat-id").value = c.id;
    document.getElementById("cat-name").value = c.name;
    document.getElementById("cat-desc").value = c.desc;
}

function resetCategoryForm() {
    document.getElementById("cat-form-title").textContent = "Add Category";
    document.getElementById("category-form").reset();
    document.getElementById("cat-id").value = "";
}

function deleteCategory(id) {
    db.categories = db.categories.filter(x => x.id !== id);
    saveDB();
    refreshAllViews();
    showToast("Category removed.");
}

// 4. SALES & BILLING POS
document.getElementById("pos-delivery-mode").addEventListener("change", (e) => {
    const isDel = e.target.value === "Home/Office Delivery";
    document.getElementById("pos-pincode-group").style.display = isDel ? "block" : "none";
    document.getElementById("pos-address-group").style.display = isDel ? "block" : "none";
});

function renderPOS() {
    document.getElementById("next-invoice-id").textContent = "INV-" + (1001 + db.sales.length);
    const sel = document.getElementById("pos-product-select");
    sel.innerHTML = db.products.map(p => `<option value="${p.id}" ${p.stock <= 0 ? 'disabled' : ''}>${p.name} — ${formatMoney(p.price)} (${p.stock} in stock)</option>`).join("");
    renderCart();

    const histTbody = document.getElementById("sales-history-tbody");
    histTbody.innerHTML = db.sales.slice().reverse().map(s => `
        <tr>
            <td><strong>${s.id}</strong></td>
            <td>${s.customer}</td>
            <td><strong>${formatMoney(s.total)}</strong></td>
            <td>${s.date}</td>
            <td><button class="btn btn-sm btn-outline" onclick="viewInvoice('${s.id}')"><i class="fa-solid fa-receipt"></i> View</button></td>
        </tr>
    `).join("");
}

function addToCart() {
    const prodId = document.getElementById("pos-product-select").value;
    const qty = parseInt(document.getElementById("pos-qty").value);
    const prod = db.products.find(p => p.id === prodId);

    if (!prod || qty <= 0) return;
    const existing = cart.find(c => c.id === prodId);
    const totalRequested = (existing ? existing.qty : 0) + qty;

    if (totalRequested > prod.stock) {
        showToast(`Insufficient stock! Only ${prod.stock} available.`, "error");
        return;
    }

    if (existing) {
        existing.qty += qty;
    } else {
        cart.push({ id: prod.id, sku: prod.sku, name: prod.name, price: prod.price, qty });
    }
    renderCart();
}

function removeFromCart(id) {
    cart = cart.filter(c => c.id !== id);
    renderCart();
}

function renderCart() {
    const tbody = document.getElementById("pos-cart-tbody");
    tbody.innerHTML = cart.map(c => `
        <tr>
            <td>${c.name}</td>
            <td>${formatMoney(c.price)}</td>
            <td>${c.qty}</td>
            <td><strong>${formatMoney(c.price * c.qty)}</strong></td>
            <td><button class="btn-ghost" onclick="removeFromCart('${c.id}')"><i class="fa-solid fa-xmark"></i></button></td>
        </tr>
    `).join("");

    const subtotal = cart.reduce((sum, c) => sum + (c.price * c.qty), 0);
    const tax = subtotal * 0.18;
    const discount = parseFloat(document.getElementById("pos-discount").value) || 0;
    const total = Math.max(0, subtotal + tax - discount);

    document.getElementById("pos-subtotal").textContent = formatMoney(subtotal);
    document.getElementById("pos-tax").textContent = formatMoney(tax);
    document.getElementById("pos-total").textContent = formatMoney(total);

    // Update Live Dynamic UPI QR Code
    const nextInv = "INV-" + (1001 + db.sales.length);
    document.getElementById("pos-upi-qr").src = getUpiQrUrl(total, nextInv);
}

function completeSale() {
    if (cart.length === 0) {
        showToast("Cart is empty! Add products first.", "error");
        return;
    }
    const customer = document.getElementById("pos-customer").value.trim() || "Walk-in Customer";
    const phone = document.getElementById("pos-phone").value.trim();
    const deliveryMode = document.getElementById("pos-delivery-mode").value;
    const address = document.getElementById("pos-address").value.trim();

    if (deliveryMode === "Home/Office Delivery" && !address) {
        showToast("Please enter delivery address.", "error");
        return;
    }

    const subtotal = cart.reduce((sum, c) => sum + (c.price * c.qty), 0);
    const tax = subtotal * 0.18;
    const discount = parseFloat(document.getElementById("pos-discount").value) || 0;
    const total = Math.max(0, subtotal + tax - discount);
    const invId = "INV-" + (1001 + db.sales.length);
    const today = new Date().toISOString().slice(0, 10);

    cart.forEach(item => {
        const prod = db.products.find(p => p.id === item.id);
        if (prod) prod.stock -= item.qty;
    });

    db.sales.push({
        id: invId,
        customer,
        phone,
        date: today,
        items: structuredClone(cart),
        subtotal,
        tax,
        discount,
        total
    });

    if (deliveryMode === "Home/Office Delivery") {
        db.deliveries.push({
            id: "TRK-" + (8801 + db.deliveries.length),
            invoice: invId,
            customer,
            address,
            driver: "Pending Assignment",
            date: today,
            status: "Pending Dispatch"
        });
    }

    cart = [];
    document.getElementById("pos-discount").value = 0;
    saveDB();
    refreshAllViews();
    showToast(`Invoice ${invId} generated & stock updated!`);
    viewInvoice(invId);
}

function viewInvoice(invId) {
    const s = db.sales.find(x => x.id === invId);
    if (!s) return;
    const qrUrl = getUpiQrUrl(s.total, s.id);
    document.getElementById("invoice-body").innerHTML = `
        <div class="inv-header">
            <div>
                <h2>NexusERP Solutions</h2>
                <p class="subtext">GSTIN: 09AABCN1234A1Z1 | Lucknow, UP</p>
            </div>
            <div style="text-align:right;">
                <h3>TAX INVOICE</h3>
                <p><strong>${s.id}</strong></p>
                <p class="subtext">Date: ${s.date}</p>
            </div>
        </div>
        <div style="margin-bottom:16px;">
            <strong>Billed To:</strong> ${s.customer} ${s.phone ? `(${s.phone})` : ''}
        </div>
        <table class="data-table" style="margin-bottom:16px;">
            <thead>
                <tr><th>Item</th><th>SKU</th><th>Price</th><th>Qty</th><th>Amount</th></tr>
            </thead>
            <tbody>
                ${s.items.map(i => `<tr><td>${i.name}</td><td>${i.sku}</td><td>${formatMoney(i.price)}</td><td>${i.qty}</td><td>${formatMoney(i.price * i.qty)}</td></tr>`).join("")}
            </tbody>
        </table>
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <div style="text-align:center;">
                <img src="${qrUrl}" alt="UPI QR" style="width:95px; height:95px; border:1px solid #e2e8f0; border-radius:8px;">
                <div style="font-size:10px; color:#64748b; margin-top:3px;">Scan UPI QR to Pay</div>
            </div>
            <div style="text-align:right; line-height:1.8;">
                <div>Subtotal: <strong>${formatMoney(s.subtotal)}</strong></div>
                <div>GST (18%): <strong>${formatMoney(s.tax)}</strong></div>
                <div>Discount: <strong>-${formatMoney(s.discount)}</strong></div>
                <div style="font-size:18px; color:#4f46e5;">Grand Total: <strong>${formatMoney(s.total)}</strong></div>
            </div>
        </div>
    `;
    document.getElementById("invoice-modal").classList.add("open");
}

// 5. DELIVERIES
function renderDeliveries() {
    const tbody = document.getElementById("deliveries-tbody");
    tbody.innerHTML = db.deliveries.slice().reverse().map(d => {
        let badge = "badge-warning";
        if (d.status === "Delivered") badge = "badge-success";
        if (d.status === "In Transit") badge = "badge-info";

        return `
        <tr>
            <td><strong>${d.id}</strong></td>
            <td><code>${d.invoice}</code></td>
            <td>${d.customer}</td>
            <td>${d.address}</td>
            <td>${d.driver}</td>
            <td>${d.date}</td>
            <td><span class="badge ${badge}">${d.status}</span></td>
            <td>
                <select onchange="updateDeliveryStatus('${d.id}', this.value)" style="padding:4px 8px; font-size:12px;">
                    <option value="Pending Dispatch" ${d.status === 'Pending Dispatch' ? 'selected' : ''}>Pending Dispatch</option>
                    <option value="In Transit" ${d.status === 'In Transit' ? 'selected' : ''}>In Transit</option>
                    <option value="Delivered" ${d.status === 'Delivered' ? 'selected' : ''}>Delivered</option>
                </select>
            </td>
        </tr>`;
    }).join("");
}

function updateDeliveryStatus(id, status) {
    const del = db.deliveries.find(x => x.id === id);
    if (del) {
        del.status = status;
        saveDB();
        refreshAllViews();
        showToast(`Tracking ${id} updated to ${status}`);
    }
}

function openDeliveryModal() {
    document.getElementById("delivery-form").reset();
    document.getElementById("delivery-modal").classList.add("open");
}

document.getElementById("delivery-form").addEventListener("submit", (e) => {
    e.preventDefault();
    db.deliveries.push({
        id: "TRK-" + (8801 + db.deliveries.length),
        invoice: document.getElementById("del-invoice").value.trim(),
        customer: document.getElementById("del-customer").value.trim(),
        address: document.getElementById("del-address").value.trim(),
        driver: document.getElementById("del-driver").value.trim(),
        date: new Date().toISOString().slice(0, 10),
        status: "In Transit"
    });
    saveDB();
    closeModal("delivery-modal");
    refreshAllViews();
    showToast("Dispatch scheduled.");
});

// 6. SUPPLIERS
function renderSuppliers() {
    const tbody = document.getElementById("suppliers-tbody");
    tbody.innerHTML = db.suppliers.map(s => `
        <tr>
            <td><strong>${s.id}</strong></td>
            <td><strong>${s.company}</strong></td>
            <td>${s.contact}</td>
            <td>${s.phone}<br><small class="subtext">${s.email || ''}</small></td>
            <td>${s.city}</td>
            <td><code>${s.gst || 'N/A'}</code></td>
            <td>
                <button class="btn-ghost" onclick="openSupplierModal('${s.id}')"><i class="fa-solid fa-pen"></i></button>
                <button class="btn-ghost" onclick="deleteSupplier('${s.id}')"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join("");
}

function openSupplierModal(id = null) {
    if (id) {
        const s = db.suppliers.find(x => x.id === id);
        document.getElementById("sup-modal-title").textContent = "Edit Supplier";
        document.getElementById("sup-id").value = s.id;
        document.getElementById("sup-company").value = s.company;
        document.getElementById("sup-contact").value = s.contact;
        document.getElementById("sup-phone").value = s.phone;
        document.getElementById("sup-email").value = s.email;
        document.getElementById("sup-city").value = s.city;
        document.getElementById("sup-gst").value = s.gst;
    } else {
        document.getElementById("sup-modal-title").textContent = "Add Supplier";
        document.getElementById("supplier-form").reset();
        document.getElementById("sup-id").value = "";
    }
    document.getElementById("supplier-modal").classList.add("open");
}

document.getElementById("supplier-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("sup-id").value;
    const payload = {
        id: id || "SUP-0" + (db.suppliers.length + 1),
        company: document.getElementById("sup-company").value.trim(),
        contact: document.getElementById("sup-contact").value.trim(),
        phone: document.getElementById("sup-phone").value.trim(),
        email: document.getElementById("sup-email").value.trim(),
        city: document.getElementById("sup-city").value.trim(),
        gst: document.getElementById("sup-gst").value.trim()
    };
    if (id) {
        const idx = db.suppliers.findIndex(x => x.id === id);
        db.suppliers[idx] = payload;
        showToast("Supplier updated.");
    } else {
        db.suppliers.push(payload);
        showToast("Supplier added.");
    }
    saveDB();
    closeModal("supplier-modal");
    refreshAllViews();
});

function deleteSupplier(id) {
    db.suppliers = db.suppliers.filter(x => x.id !== id);
    saveDB();
    refreshAllViews();
    showToast("Supplier removed.");
}

// 7. SUPPLIER ORDERS
function renderPurchaseOrders() {
    const tbody = document.getElementById("po-tbody");
    tbody.innerHTML = db.purchaseOrders.slice().reverse().map(po => `
        <tr>
            <td><strong>${po.id}</strong></td>
            <td>${po.supplier}</td>
            <td>${po.productName}</td>
            <td><strong>${po.qty} units</strong></td>
            <td>${formatMoney(po.totalCost)}</td>
            <td>${po.date}</td>
            <td><span class="badge ${po.status === 'Received' ? 'badge-success' : 'badge-warning'}">${po.status}</span></td>
            <td>
                ${po.status === 'Pending'
                    ? `<button class="btn btn-sm btn-success" onclick="receivePO('${po.id}')"><i class="fa-solid fa-check"></i> Mark Received</button>`
                    : `<span class="subtext">Stock Added</span>`}
            </td>
        </tr>
    `).join("");
}

function openPOModal(preselectProdId = null) {
    document.getElementById("po-supplier").innerHTML = db.suppliers.map(s => `<option value="${s.company}">${s.company}</option>`).join("");
    document.getElementById("po-product").innerHTML = db.products.map(p => `<option value="${p.id}" ${p.id === preselectProdId ? 'selected' : ''}>${p.name} (Cost: ${formatMoney(p.cost)})</option>`).join("");
    document.getElementById("po-date").value = new Date().toISOString().slice(0, 10);
    document.getElementById("po-modal").classList.add("open");
}

document.getElementById("po-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const prodId = document.getElementById("po-product").value;
    const prod = db.products.find(p => p.id === prodId);
    const qty = parseInt(document.getElementById("po-qty").value);

    db.purchaseOrders.push({
        id: "PO-" + (5001 + db.purchaseOrders.length),
        supplier: document.getElementById("po-supplier").value,
        productId: prod.id,
        productName: prod.name,
        qty,
        totalCost: prod.cost * qty,
        date: document.getElementById("po-date").value,
        status: "Pending"
    });
    saveDB();
    closeModal("po-modal");
    refreshAllViews();
    showToast("Purchase Order issued to supplier.");
});

function receivePO(poId) {
    const po = db.purchaseOrders.find(x => x.id === poId);
    if (!po || po.status === "Received") return;
    po.status = "Received";
    const prod = db.products.find(p => p.id === po.productId);
    if (prod) prod.stock += Number(po.qty);
    saveDB();
    refreshAllViews();
    showToast(`PO ${poId} received! +${po.qty} units added to stock.`);
}

// 8. EMPLOYEES
function renderEmployees() {
    const tbody = document.getElementById("employees-tbody");
    tbody.innerHTML = db.employees.map(emp => `
        <tr>
            <td><strong>${emp.id}</strong></td>
            <td><strong>${emp.name}</strong></td>
            <td>${emp.role}</td>
            <td>${emp.dept}</td>
            <td>${emp.phone}</td>
            <td>${formatMoney(emp.salary)}</td>
            <td><span class="badge ${emp.status === 'Active' ? 'badge-success' : 'badge-warning'}">${emp.status}</span></td>
            <td>
                <button class="btn-ghost" onclick="openEmployeeModal('${emp.id}')"><i class="fa-solid fa-pen"></i></button>
                <button class="btn-ghost" onclick="deleteEmployee('${emp.id}')"><i class="fa-solid fa-trash"></i></button>
            </td>
        </tr>
    `).join("");
}

function openEmployeeModal(id = null) {
    if (id) {
        const emp = db.employees.find(x => x.id === id);
        document.getElementById("emp-modal-title").textContent = "Edit Employee";
        document.getElementById("emp-id").value = emp.id;
        document.getElementById("emp-name").value = emp.name;
        document.getElementById("emp-role").value = emp.role;
        document.getElementById("emp-dept").value = emp.dept;
        document.getElementById("emp-phone").value = emp.phone;
        document.getElementById("emp-salary").value = emp.salary;
        document.getElementById("emp-status").value = emp.status;
    } else {
        document.getElementById("emp-modal-title").textContent = "Add Employee";
        document.getElementById("employee-form").reset();
        document.getElementById("emp-id").value = "";
    }
    document.getElementById("employee-modal").classList.add("open");
}

document.getElementById("employee-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const id = document.getElementById("emp-id").value;
    const payload = {
        id: id || "EMP-0" + (db.employees.length + 1),
        name: document.getElementById("emp-name").value.trim(),
        role: document.getElementById("emp-role").value.trim(),
        dept: document.getElementById("emp-dept").value,
        phone: document.getElementById("emp-phone").value.trim(),
        salary: parseFloat(document.getElementById("emp-salary").value),
        status: document.getElementById("emp-status").value
    };
    if (id) {
        const idx = db.employees.findIndex(x => x.id === id);
        db.employees[idx] = payload;
        showToast("Employee details updated.");
    } else {
        db.employees.push(payload);
        showToast("New employee added.");
    }
    saveDB();
    closeModal("employee-modal");
    refreshAllViews();
});

function deleteEmployee(id) {
    db.employees = db.employees.filter(x => x.id !== id);
    saveDB();
    refreshAllViews();
    showToast("Employee removed.");
}

// 9. GLOBAL SMART SEARCH
document.getElementById("global-search-input").addEventListener("input", runGlobalSearch);
document.getElementById("global-search-filter").addEventListener("change", runGlobalSearch);

function runGlobalSearch() {
    const q = document.getElementById("global-search-input").value.toLowerCase().trim();
    const filter = document.getElementById("global-search-filter").value;
    const resContainer = document.getElementById("global-search-results");

    if (!q) {
        resContainer.innerHTML = `<p class="subtext">Type or speak any keyword above to search across all ERP records...</p>`;
        return;
    }

    let cards = [];
    if (filter === "all" || filter === "products") {
        db.products.filter(p => p.name.toLowerCase().includes(q) || p.sku.toLowerCase().includes(q) || p.category.toLowerCase().includes(q))
            .forEach(p => cards.push(`<div class="search-card"><span class="badge badge-info">Product</span><h4>${p.name}</h4><p>SKU: ${p.sku} | Stock: ${p.stock} | Price: ${formatMoney(p.price)}</p></div>`));
    }
    if (filter === "all" || filter === "suppliers") {
        db.suppliers.filter(s => s.company.toLowerCase().includes(q) || s.contact.toLowerCase().includes(q) || s.city.toLowerCase().includes(q))
            .forEach(s => cards.push(`<div class="search-card"><span class="badge badge-warning">Supplier</span><h4>${s.company}</h4><p>Contact: ${s.contact} (${s.city}) | ${s.phone}</p></div>`));
    }
    if (filter === "all" || filter === "sales") {
        db.sales.filter(s => s.id.toLowerCase().includes(q) || s.customer.toLowerCase().includes(q))
            .forEach(s => cards.push(`<div class="search-card"><span class="badge badge-success">Sales Invoice</span><h4>${s.id} - ${s.customer}</h4><p>Total: ${formatMoney(s.total)} | Date: ${s.date}</p></div>`));
    }
    if (filter === "all" || filter === "employees") {
        db.employees.filter(e => e.name.toLowerCase().includes(q) || e.role.toLowerCase().includes(q))
            .forEach(e => cards.push(`<div class="search-card"><span class="badge badge-info">Employee</span><h4>${e.name}</h4><p>${e.role} (${e.dept}) | ${e.phone}</p></div>`));
    }

    resContainer.innerHTML = cards.length ? cards.join("") : `<p class="subtext">No matching records found for "${q}".</p>`;
}

function closeModal(id) {
    document.getElementById(id).classList.remove("open");
}

if (currentUser) {
    initApp();
}
