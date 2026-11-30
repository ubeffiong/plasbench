// Runs the report's inline explorer scripts against a minimal fake DOM with hostile names,
// then prints every HTML string they assigned (innerHTML / insertAdjacentHTML) as JSON.
const fs = require('fs'), vm = require('vm');
const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const html = [], errors = [], byId = {};
function el(tag, id) {
  const e = {tag, id, dataset: {}, children: [], handlers: {}, style: {}, value: '', textContent: '', checked: false, options: [],
    classList: {add() {}, remove() {}, contains() { return false; }, toggle() {}},
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {}, addEventListener(t, f) { (this.handlers[t] = this.handlers[t] || []).push(f); },
    appendChild(c) { return c; }, append() {}, after() {}, before() {}, prepend() {}, remove() {}, click() {}, focus() {}, dispatchEvent() {},
    querySelector() { return null; }, querySelectorAll() { return []; }, closest() { return el('label'); },
    getBoundingClientRect() { return {left: 0, top: 0, right: 0, width: 0, height: 0}; },
    insertAdjacentHTML(_where, s) { html.push(String(s)); }};
  let inner = '';
  Object.defineProperty(e, 'innerHTML', {get() { return inner; }, set(v) { inner = String(v); html.push(inner); }});
  return e;
}
function get(id) { return byId[id] || (byId[id] = el('div', id)); }
const document = {getElementById: get, createElement: t => el(t), createElementNS: t => el(t), querySelector: () => null, querySelectorAll: () => [],
  addEventListener() {}, body: el('body'), documentElement: el('html')};
const ctx = {document, window: {}, console, setTimeout: f => { try { f(); } catch (e) { errors.push(String(e)); } return 0; }, clearTimeout() {},
  URL: {createObjectURL: () => '', revokeObjectURL() {}}, Blob: function () {}, Event: function (t) { this.type = t; }, navigator: {}, localStorage: {getItem: () => null, setItem() {}},
  addEventListener() {}, requestAnimationFrame() {}, getComputedStyle: () => ({}), matchMedia: () => ({matches: false, addEventListener() {}})};
ctx.window = ctx; ctx.globalThis = ctx;
vm.createContext(ctx);
get('vq-data').textContent = JSON.stringify(input.data);
// The page defines pbEsc once, before these scripts (build_html_report.py); run that definition as shipped.
vm.runInContext(input.pbEsc, ctx);
const N = input.name;
for (const id of ['vq-sample', 'vq-tool', 'vq-plasmid']) get(id).value = N;
get('vq-start').value = '0'; get('vq-end').value = '5000';
let n = 0;
for (const src of input.scripts) {
  try { vm.runInContext(src, ctx); n++; } catch (e) { errors.push('script ' + n + ': ' + e.message); n++; }
  for (const id of ['vq-sample', 'vq-tool', 'vq-plasmid']) get(id).value = N;
  // let each script's change handlers redraw with the hostile selection
  for (const id of ['vq-sample', 'vq-tool', 'vq-plasmid']) {
    const e = get(id);
    for (const f of [e.onchange].concat(e.handlers.change || [])) { if (typeof f === 'function') { try { f({target: e}); } catch (x) { errors.push('change: ' + x.message); } } }
    for (const k of Object.keys(e)) void k;
  }
}
console.log(JSON.stringify({html, errors}));
