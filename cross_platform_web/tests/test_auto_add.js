// Auto-add readiness tests -- extracts the PURE autoAddReady() from
// app.py (between the // BEGIN / // END autoAddReady markers) and
// checks the missing-field list it returns. No browser, no DOM needed:
// autoAddReady reads only its argument, never the page.
//
// Run: node tests/test_auto_add.js
const fs = require('fs');
const path = require('path');

const APP_PY = path.join(__dirname, '..', 'app.py');
const src = fs.readFileSync(APP_PY, 'utf8');
const m = src.match(/\/\/ BEGIN autoAddReady\n([\s\S]*?)\/\/ END autoAddReady/);
if (!m) {
  console.error('FAIL: autoAddReady markers not found in app.py');
  process.exit(1);
}
// Same unescape as test_ocr_parse.js: the segment is Python source
// with doubled backslashes; the browser gets single ones.
const fnSrc = m[1].replace(/\\\\/g, '\\');
const autoAddReady = new Function(fnSrc + '\n; return autoAddReady;')();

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
function same(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

// (1) Ready: name + MRP + category all present.
check('ready: full fields -> []',
  same(autoAddReady({ name: 'Maxo Genius Mosquito Repellent', sprice: 80, catId: 'CT05' }), []),
  autoAddReady({ name: 'Maxo Genius Mosquito Repellent', sprice: 80, catId: 'CT05' }));

// (2) Ready: sprice as a numeric string still counts (form values are strings).
check('ready: sprice "80" (string) -> []',
  same(autoAddReady({ name: 'Lux Soap', sprice: '80', catId: 'CT06' }), []),
  autoAddReady({ name: 'Lux Soap', sprice: '80', catId: 'CT06' }));

// (3) Missing name.
check('missing name: empty -> ["name"]',
  same(autoAddReady({ name: '', sprice: 80, catId: 'CT05' }), ['name']),
  autoAddReady({ name: '', sprice: 80, catId: 'CT05' }));

// (4) Whitespace-only name is missing.
check('missing name: spaces only -> ["name"]',
  same(autoAddReady({ name: '   ', sprice: 80, catId: 'CT05' }), ['name']),
  autoAddReady({ name: '   ', sprice: 80, catId: 'CT05' }));

// (5) sprice 0 is missing (no free products via auto-add).
check('missing sprice: 0 -> ["sprice"]',
  same(autoAddReady({ name: 'Lux Soap', sprice: 0, catId: 'CT06' }), ['sprice']),
  autoAddReady({ name: 'Lux Soap', sprice: 0, catId: 'CT06' }));

// (6) sprice empty is missing (no MRP read).
check('missing sprice: empty -> ["sprice"]',
  same(autoAddReady({ name: 'Lux Soap', sprice: '', catId: 'CT06' }), ['sprice']),
  autoAddReady({ name: 'Lux Soap', sprice: '', catId: 'CT06' }));

// (7) sprice non-numeric is missing (never invents a price).
check('missing sprice: "abc" -> ["sprice"]',
  same(autoAddReady({ name: 'Lux Soap', sprice: 'abc', catId: 'CT06' }), ['sprice']),
  autoAddReady({ name: 'Lux Soap', sprice: 'abc', catId: 'CT06' }));

// (8) sprice negative is missing.
check('missing sprice: -5 -> ["sprice"]',
  same(autoAddReady({ name: 'Lux Soap', sprice: -5, catId: 'CT06' }), ['sprice']),
  autoAddReady({ name: 'Lux Soap', sprice: -5, catId: 'CT06' }));

// (9) Missing category.
check('missing catId: empty -> ["catId"]',
  same(autoAddReady({ name: 'Lux Soap', sprice: 45, catId: '' }), ['catId']),
  autoAddReady({ name: 'Lux Soap', sprice: 45, catId: '' }));

// (10) Nothing at all -> all three missing, in name/sprice/catId order.
check('missing all: {} -> ["name","sprice","catId"]',
  same(autoAddReady({}), ['name', 'sprice', 'catId']),
  autoAddReady({}));

// (11) Null argument -> all three missing, no crash.
check('missing all: null -> ["name","sprice","catId"]',
  same(autoAddReady(null), ['name', 'sprice', 'catId']),
  autoAddReady(null));

// (12) Only the category is missing -- the other two do not mask it.
check('missing catId only: name+price present -> ["catId"]',
  same(autoAddReady({ name: 'Tata Salt', sprice: 28, catId: null }), ['catId']),
  autoAddReady({ name: 'Tata Salt', sprice: 28, catId: null }));

console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
