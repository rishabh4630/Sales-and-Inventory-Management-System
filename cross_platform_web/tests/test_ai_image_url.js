// Pollinations image-URL helper tests -- extracts the PURE
// pollinationsImageUrl() from app.py (between the // BEGIN / // END
// pollinationsImageUrl markers) and checks the URL it builds. No
// network, no key: Pollinations' legacy endpoint needs neither.
//
// Run: node tests/test_ai_image_url.js
const fs = require('fs');
const path = require('path');

const APP_PY = path.join(__dirname, '..', 'app.py');
const src = fs.readFileSync(APP_PY, 'utf8');
const m = src.match(/\/\/ BEGIN pollinationsImageUrl\n([\s\S]*?)\/\/ END pollinationsImageUrl/);
if (!m) {
  console.error('FAIL: pollinationsImageUrl markers not found in app.py');
  process.exit(1);
}
// The segment is Python source: backslashes are doubled there (the
// file's non-raw triple-quoted string evaluates them to single ones,
// which is what the browser gets). Unescape the same way so the
// tested function is byte-identical to the shipped JS.
const fnSrc = m[1].replace(/\\\\/g, '\\');
const pollinationsImageUrl = new Function(fnSrc + '\n; return pollinationsImageUrl;')();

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

const url = pollinationsImageUrl('Ceiling Fan', 'Electronics', 7);
check('legacy host, no key needed', url.startsWith('https://image.pollinations.ai/prompt/'), url);
check('name is URL-encoded', url.includes('Ceiling%20Fan'), url);
check('category in prompt', url.includes('Electronics'), url);
check('clean product photo on white background', url.includes('clean%20product%20photo') && url.includes('white%20background'), url);
check('no text, no watermark requested', url.includes('no%20text') && url.includes('no%20watermark'), url);
check('512x512 size', url.includes('width=512') && url.includes('height=512'), url);
check('seed passed through', url.includes('seed=7'), url);
check('no API key anywhere in the URL', !/key|token|secret/i.test(url), url);

const def = pollinationsImageUrl('Mosquito Repellent', '', undefined);
check('default seed is 1', def.includes('seed=1'), def);
check('empty category is omitted cleanly', !def.includes('%2C%20%2C') && !def.includes(',%20,'), def);

const hindi = pollinationsImageUrl('मच्छर भगाने वाला', 'Home & Kitchen', 3);
check('Hindi name is encoded, not raw', !hindi.includes('मच्छर') && hindi.includes('seed=3'), hindi);

console.log(pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
