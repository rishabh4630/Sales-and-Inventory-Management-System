// Barcode-fill helper tests -- extracts the PURE matchShopCategory()
// and parseQtyUnit() from SCAN_SCRIPT in app.py (between the
// // BEGIN / // END markers) and runs them against realistic
// OpenFoodFacts category / quantity strings. No browser needed.
//
// Run: node tests/test_barcode_fill.js
const fs = require('fs');
const path = require('path');

const APP_PY = path.join(__dirname, '..', 'app.py');
const src = fs.readFileSync(APP_PY, 'utf8');

function extract(marker) {
  const re = new RegExp(
    '// BEGIN ' + marker + '\\n([\\s\\S]*?)// END ' + marker
  );
  const m = src.match(re);
  if (!m) {
    console.error('FAIL: ' + marker + ' markers not found in app.py');
    process.exit(1);
  }
  // The segment is Python source: backslashes are doubled there (the
  // file's non-raw triple-quoted string evaluates them to single ones,
  // which is what the browser gets). Unescape the same way so the
  // tested function is byte-identical to the shipped JS.
  return m[1].replace(/\\\\/g, '\\');
}

const matchShopCategory = new Function(
  extract('matchShopCategory') + '\n; return matchShopCategory;'
)();
const parseQtyUnit = new Function(
  extract('parseQtyUnit') + '\n; return parseQtyUnit;'
)();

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

// matchShopCategory: OFF category + product name -> shop category id.
check(
  'snacks -> Groceries',
  matchShopCategory('Snacks', CATS) === 'CT02',
  matchShopCategory('Snacks', CATS)
);
check(
  'desserts/spreads -> Groceries',
  matchShopCategory('Desserts, Spreads Nutella', CATS) === 'CT02',
  matchShopCategory('Desserts, Spreads Nutella', CATS)
);
check(
  'toothpaste -> Personal Care',
  matchShopCategory('Toothpaste', CATS) === 'CT06',
  matchShopCategory('Toothpaste', CATS)
);
check(
  'mosquito repellent -> Home & Kitchen',
  matchShopCategory('Mosquito Repellent', CATS) === 'CT05',
  matchShopCategory('Mosquito Repellent', CATS)
);
check(
  'hair oil -> Personal Care (personal group beats grocery oil)',
  matchShopCategory('Hair Oil', CATS) === 'CT06',
  matchShopCategory('Hair Oil', CATS)
);
check(
  'cooking oil -> Groceries',
  matchShopCategory('Cooking Oil', CATS) === 'CT02',
  matchShopCategory('Cooking Oil', CATS)
);
check(
  'bulb -> Electronics',
  matchShopCategory('LED Bulb', CATS) === 'CT01',
  matchShopCategory('LED Bulb', CATS)
);
check(
  'unknown -> no match, select untouched',
  matchShopCategory('Something Unknown', CATS) === '',
  matchShopCategory('Something Unknown', CATS)
);
check(
  'direct shop-name hit wins',
  matchShopCategory('Home & Kitchen cleaners', CATS) === 'CT05',
  matchShopCategory('Home & Kitchen cleaners', CATS)
);

// parseQtyUnit: OFF quantity string -> {amount, unit}.
check(
  '45 ml',
  JSON.stringify(parseQtyUnit('45 ml')) ===
    JSON.stringify({ amount: '45', unit: 'ml' }),
  parseQtyUnit('45 ml')
);
check(
  '500g (no space)',
  JSON.stringify(parseQtyUnit('500g')) ===
    JSON.stringify({ amount: '500', unit: 'g' }),
  parseQtyUnit('500g')
);
check(
  '1 L',
  JSON.stringify(parseQtyUnit('1 L')) ===
    JSON.stringify({ amount: '1', unit: 'l' }),
  parseQtyUnit('1 L')
);
check(
  '70 g',
  JSON.stringify(parseQtyUnit('70 g')) ===
    JSON.stringify({ amount: '70', unit: 'g' }),
  parseQtyUnit('70 g')
);
check(
  '2 litres -> l',
  JSON.stringify(parseQtyUnit('2 litres')) ===
    JSON.stringify({ amount: '2', unit: 'l' }),
  parseQtyUnit('2 litres')
);
check(
  '12 pcs',
  JSON.stringify(parseQtyUnit('12 pcs')) ===
    JSON.stringify({ amount: '12', unit: 'pcs' }),
  parseQtyUnit('12 pcs')
);
check('empty -> null', parseQtyUnit('') === null, parseQtyUnit(''));
check(
  'no qty -> null',
  parseQtyUnit('no qty here') === null,
  parseQtyUnit('no qty here')
);

console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
