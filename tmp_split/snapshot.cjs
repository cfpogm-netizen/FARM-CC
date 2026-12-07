/* Snapshot GT.pages keys + methods after loading the given files (in order) with browser-global stubs. */
const fs = require('fs');
const path = require('path');

globalThis.window = globalThis;
globalThis.GT = { pages: {}, head() {}, section() {}, ui: {}, start() {}, meta: {} };
globalThis.Bridge = { call: () => Promise.resolve({ ok: true, data: {} }) };
globalThis.Charts = { line: () => '<div>', bars: () => '<div>' };
globalThis.I18N = { lang: 'fr', ar: {}, t: s => s };
globalThis.document = {
  getElementById: () => null, querySelector: () => null, querySelectorAll: () => [],
  addEventListener() {}, createElement: () => ({ style: {}, setAttribute() {}, appendChild() {}, addEventListener() {} }),
};
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };

const files = process.argv.slice(2, -1).map(f => path.resolve(f));
for (const f of files) (0, eval)(fs.readFileSync(f, 'utf8'));

const out = {};
for (const [k, v] of Object.entries(globalThis.GT.pages)) out[k] = Object.keys(v || {}).sort();
const dump = process.argv[process.argv.length - 1];
fs.writeFileSync(dump, JSON.stringify(out, null, 1));
console.log(`pages registered: ${Object.keys(out).length} -> ${dump}`);
