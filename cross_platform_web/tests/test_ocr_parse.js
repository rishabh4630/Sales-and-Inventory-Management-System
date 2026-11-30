// Label-OCR parser tests -- extracts the PURE parseLabelText() from
// app.py (between the // BEGIN / // END parseLabelText markers) and
// runs it against realistic label texts. No browser, no Tesseract needed.
//
// Run: node tests/test_ocr_parse.js
const fs = require('fs');
const path = require('path');

const APP_PY = path.join(__dirname, '..', 'app.py');
const src = fs.readFileSync(APP_PY, 'utf8');
const m = src.match(/\/\/ BEGIN parseLabelText\n([\s\S]*?)\/\/ END parseLabelText/);
if (!m) {
  console.error('FAIL: parseLabelText markers not found in app.py');
  process.exit(1);
}
// The segment is Python source: backslashes are doubled there (the
// file's non-raw triple-quoted string evaluates them to single ones,
// which is what the browser gets). Unescape the same way so the
// tested function is byte-identical to the shipped JS.
const fnSrc = m[1].replace(/\\\\/g, '\\');
const parseLabelText = new Function(fnSrc + '\n; return parseLabelText;')();

// Seed categories from the app (CT01-CT06).
const CATS = [
  { id: 'CT01', name: 'Electronics' },
  { id: 'CT02', name: 'Groceries' },
  { id: 'CT03', name: 'Stationery' },
  { id: 'CT04', name: 'Clothing' },
  { id: 'CT05', name: 'Home & Kitchen' },
  { id: 'CT06', name: 'Personal Care' },
];

let pass = 0;
let fail = 0;
function check(name, cond, got) {
  if (cond) {
    pass++;
    console.log('PASS: ' + name);
  } else {
    fail++;
    console.log('FAIL: ' + name + ' -- got: ' + JSON.stringify(got));
  }
}

// (1) Maxo mosquito-repellent label -- the product Rishabh scanned live.
const maxo = parseLabelText(
  'MAXO\nGenius Mosquito Repellent\nLiquid Refill\n45ml\n' +
    'MRP ₹80.00 (Incl. of all taxes)\nMFG 01/2026 EXP 12/2027',
  CATS
);
check('maxo: name contains Maxo', /maxo/i.test(maxo.name), maxo);
check('maxo: mrp is 80', maxo.mrp === 80, maxo);
check('maxo: expiry is 2027-12-31 (last day of Dec)', maxo.expiry === '2027-12-31', maxo);
check('maxo: netQty 45 + unit ml', maxo.netQty === 45 && maxo.unit === 'ml', maxo);
check('maxo: category is Home & Kitchen', maxo.categoryName === 'Home & Kitchen', maxo);
check('maxo: brand is MAXO', maxo.brand === 'MAXO', maxo);
check('maxo: desc joins brand/qty/MRP', maxo.desc === 'MAXO • 45ml • MRP ₹80', maxo);

// (2) Maggi noodles -- "Best Before 9 Months" has no date, so no expiry.
const maggi = parseLabelText(
  'MAGGI\n2-Minute Noodles\nMasala\nNet Wt 70g\nMRP ₹14.00\nBest Before 9 Months from MFG',
  CATS
);
check('maggi: mrp is 14', maggi.mrp === 14, maggi);
check('maggi: unit is g', maggi.unit === 'g' && maggi.netQty === 70, maggi);
check('maggi: no expiry (relative Best Before)', maggi.expiry === '', maggi);
check('maggi: category is Groceries', maggi.categoryName === 'Groceries', maggi);
check('maggi: name contains MAGGI + Noodles', /maggi/i.test(maggi.name) && /noodles/i.test(maggi.name), maggi);

// (3) Lux soap -- MM/YYYY expiry -> last day of that month.
const lux = parseLabelText('LUX\nSoft Touch Soap\n100g\nMRP ₹45\nEXP 06/2028', CATS);
check('lux: expiry is 2028-06-30', lux.expiry === '2028-06-30', lux);
check('lux: mrp is 45', lux.mrp === 45, lux);
check('lux: unit is g', lux.unit === 'g' && lux.netQty === 100, lux);
check('lux: category is Personal Care', lux.categoryName === 'Personal Care', lux);

// (4) No MRP on the label -- mrp empty, name still parsed.
const nomrp = parseLabelText('TATA\nSalt\nIodised\n1kg', CATS);
check('nomrp: mrp empty', nomrp.mrp === '', nomrp);
check('nomrp: name parsed', /tata/i.test(nomrp.name) && /salt/i.test(nomrp.name), nomrp);
check('nomrp: unit is kg', nomrp.unit === 'kg' && nomrp.netQty === 1, nomrp);
check('nomrp: category is Groceries', nomrp.categoryName === 'Groceries', nomrp);

// (5) Month-name expiry -- "Best Before Dec 2027".
const monthName = parseLabelText(
  'LUX\nSoft Touch Soap\n100g\nMRP ₹45\nBest Before Dec 2027',
  CATS
);
check('month-name: expiry is 2027-12-31', monthName.expiry === '2027-12-31', monthName);

// (6) Full DD/MM/YYYY expiry.
const fullDate = parseLabelText(
  'DABUR\nHoney\n500g\nMRP ₹350\nEXP 31/12/2027',
  CATS
);
check('full-date: expiry is 2027-12-31', fullDate.expiry === '2027-12-31', fullDate);
check('full-date: mrp is 350', fullDate.mrp === 350, fullDate);

// (7) "M.R.P." dotted form + comma in the number.
const dotted = parseLabelText('NESTLE\nMilk Powder\n400g\nM.R.P. Rs. 1,250.00', CATS);
check('dotted: mrp is 1250 (comma stripped)', dotted.mrp === 1250, dotted);

// (8) Nothing parseable -- no crash, empty fields.
const empty = parseLabelText('hello world', CATS);
check('empty: no mrp/expiry/unit/category', empty.mrp === '' && empty.expiry === '' && empty.unit === '' && empty.categoryName === '', empty);
check('empty: name is the line itself', empty.name === 'hello world', empty);

console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
