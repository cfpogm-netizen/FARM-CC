/* GT-surface + pages-registry snapshot after loading the given files with browser stubs.
   Usage: node gt_snapshot.cjs <files...> <dump.json> */
const fs = require('fs');
const path = require('path');

globalThis.window = globalThis;
function fakeEl(id) {
  return { id, style: {}, dataset: {}, innerHTML: '', textContent: '', children: [],
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    addEventListener() {}, removeEventListener() {}, appendChild() {}, removeChild() {},
    setAttribute() {}, removeAttribute() {}, getAttribute: () => null, focus() {}, scrollIntoView() {},
    querySelector: () => null, querySelectorAll: () => [],
    getBoundingClientRect: () => ({ top: 0, left: 0, width: 0, height: 0 }) };
}
const elCache = {};
process.on('unhandledRejection', (e) => {
  console.log('UNHANDLED (stub artifact):', String(e && e.message || e).slice(0, 160));
});
globalThis.GT = { pages: {}, head() {}, section() {}, ui: {}, start() {}, meta: {} };
globalThis.Bridge = { call: () => Promise.resolve({ ok: true, data: {} }) };
globalThis.Charts = { line: () => '<div>', bars: () => '<div>' };
globalThis.I18N = { lang: 'fr', ar: {}, t: s => s, dual: null };
globalThis.document = {
  getElementById: (id) => elCache[id] ||= fakeEl(id),
  querySelector: (s) => fakeEl(s),
  querySelectorAll: () => [],
  addEventListener() {}, createElement: () => fakeEl('new'),
  createTextNode: () => ({}), body: fakeEl('body'), documentElement: fakeEl('html'),
};
globalThis.localStorage = { getItem: () => null, setItem() {}, removeItem() {} };
globalThis.location = { hash: '', protocol: 'http:' };
globalThis.requestAnimationFrame = (fn) => 0;
globalThis.addEventListener = () => {};
globalThis.removeEventListener = () => {};
globalThis.close = () => {};
globalThis.MutationObserver = class { observe() {} disconnect() {} };
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };

const files = process.argv.slice(2, -1).map(f => path.resolve(f));
for (const f of files) (0, eval)(fs.readFileSync(f, 'utf8'));

const out = {
  gt: Object.keys(globalThis.GT).sort(),
  pages: {},
};
for (const [k, v] of Object.entries(globalThis.GT.pages)) out.pages[k] = Object.keys(v || {}).sort();
const dump = process.argv[process.argv.length - 1];
fs.writeFileSync(dump, JSON.stringify(out, null, 1));
console.log(`GT keys: ${out.gt.length}; pages: ${Object.keys(out.pages).length} -> ${dump}`);
