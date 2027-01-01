// Drives a real Chrome or Edge through the Evidence atlas: node atlas_browser.mjs <url> <port> <screenshot.png>
//   a mark is clicked and every card highlights that tool; the filter bar dims a tool everywhere; Clear undoes both;
//   the state is in the URL hash; SVG and CSV exports carry the version stamp and the plotted rows; the page makes no network request.
import fs from "node:fs";
const [url, port, shot] = process.argv.slice(2);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
const page = targets.find(t => t.type === "page" && t.url.startsWith(url.split("#")[0])) || targets.find(t => t.type === "page" && t.url.startsWith("file:")) || targets.find(t => t.type === "page");
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener("open", r));
let id = 0; const pending = new Map(); const requests = [];
ws.addEventListener("message", e => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  if (m.method === "Network.requestWillBeSent") requests.push(m.params.request.url);
});
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({id: i, method, params})); });
const ev = async expr => { const r = await send("Runtime.evaluate", {expression: expr, returnByValue: true}); if (r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result.result.value; };
const until = async (expr, ms = 15000) => { const t = Date.now(); while (Date.now() - t < ms) { try { if (await ev(expr)) return true; } catch (e) {} await sleep(200); } return false; };
const results = [];
const check = (name, ok, detail = "") => { results.push(ok); console.log((ok ? "  ok    " : "  FAIL  ") + name + (ok ? "" : `  [${detail}]`)); };
await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable");
await send("Page.navigate", {url}); await sleep(1500);
await ev("window.__errs = []; window.addEventListener('error', e => window.__errs.push(String(e.message))); window.__blobs = []; var o = URL.createObjectURL; URL.createObjectURL = function (b) { window.__blobs.push(b); return o.call(URL, b); }; 1");
check("the atlas and its cards are on the page", await until("document.querySelectorAll('.gs-card').length >= 10"), await ev("document.querySelectorAll('.gs-card').length"));
check("the filter bar is shown (the kit ran)", await ev("!document.getElementById('gs-bar').hidden"));
const tools = await ev("Array.from(document.querySelectorAll('#gs-bar .gs-tool')).map(b => b.value)");
check("the filter bar lists at least two tools to link", tools.length >= 2, tools);
const [a, b] = tools;

await ev(`document.querySelector('.gs-card [data-tool="${a}"]').dispatchEvent(new MouseEvent('click', {bubbles: true})); 1`);
const hotCards = await ev(`new Set(Array.from(document.querySelectorAll('.gs-card .gs-hot')).map(e => e.closest('.gs-card') && e.closest('.gs-card').getAttribute('data-figure'))).size`);
check("clicking a mark highlights that tool in more than one card", hotCards > 1, hotCards);
check("only that tool is highlighted", await ev(`Array.from(document.querySelectorAll('.gs-card .gs-hot')).every(e => e.getAttribute('data-tool') === ${JSON.stringify(a)})`));
check("the choice is written into the URL hash", await ev("decodeURIComponent(location.hash).includes('atlas=')"), await ev("location.hash"));
await ev(`document.querySelector('.gs-card [data-tool="${a}"]').dispatchEvent(new MouseEvent('click', {bubbles: true})); 1`);
check("clicking it again clears the highlight", await ev("document.querySelectorAll('.gs-card .gs-hot').length === 0"));

await ev(`(function () { var c = document.querySelector('#gs-bar .gs-tool[value=${JSON.stringify(b)}]'); c.checked = false; c.dispatchEvent(new Event('change', {bubbles: true})); })(); 1`);
const dimInfo = await ev(`JSON.stringify({dim: document.querySelectorAll('.gs-card .gs-dim').length, dimTools: Array.from(new Set(Array.from(document.querySelectorAll('.gs-card .gs-dim')).map(e => e.getAttribute('data-tool')))), b: ${JSON.stringify(b)}, tools: Array.from(document.querySelectorAll('#gs-bar .gs-tool')).map(b => b.value + ':' + b.checked), hash: location.hash.slice(0, 120)})`);
check("unticking a tool dims it in every card", await ev(`(function () { var d = document.querySelectorAll('.gs-card .gs-dim'); return d.length > 0 && Array.from(d).every(e => e.getAttribute('data-tool') === ${JSON.stringify(b)}); })()`), dimInfo);
check("and no other tool is dimmed", await ev(`Array.from(document.querySelectorAll('.gs-card [data-tool]')).filter(e => e.getAttribute('data-tool') !== ${JSON.stringify(b)}).every(e => !e.classList.contains('gs-dim'))`));
await ev("document.getElementById('gs-clear').click(); 1");
check("Clear brings every tool back", await ev("document.querySelectorAll('.gs-card .gs-dim, .gs-card .gs-hot').length === 0 && Array.from(document.querySelectorAll('#gs-bar .gs-tool')).every(b => b.checked)"));

await ev("document.getElementById('gs-dense').click(); 1");
check("Compact changes the density", await ev("document.documentElement.classList.contains('gs-compact')"));
await ev("document.getElementById('gs-dense').click(); 1");

const fig = await ev("document.querySelector('.gs-card[data-figure] [data-gs-export=\"csv\"]').closest('.gs-card').getAttribute('data-figure')");
await ev(`document.querySelector('.gs-card[data-figure="${fig}"] [data-gs-export="csv"]').click(); 1`); await sleep(400);
const csv = await ev("window.__blobs.length ? window.__blobs[window.__blobs.length - 1].text() : Promise.resolve('')").catch(() => "");
const csvText = await (async () => { const r = await send("Runtime.evaluate", {expression: "window.__blobs[window.__blobs.length - 1].text()", awaitPromise: true, returnByValue: true}); return r.result.result.value || ""; })();
check("the CSV export starts with the PlasBench version stamp and names its figure", /^# PlasBench[^\n]*figure /.test(csvText) && csvText.includes(fig), csvText.slice(0, 200));
check("and has a header and at least one data row", csvText.trim().split("\n").length >= 3, csvText.split("\n").length);
await ev(`document.querySelector('.gs-card[data-figure="${fig}"] [data-gs-export="svg"]').click(); 1`); await sleep(400);
const svgText = (await send("Runtime.evaluate", {expression: "window.__blobs[window.__blobs.length - 1].text()", awaitPromise: true, returnByValue: true})).result.result.value || "";
check("the SVG export is an svg with the stamp inside it", svgText.startsWith("<svg") && /PlasBench/.test(svgText), svgText.slice(0, 120));

check("the page ran without a script error", (await ev("window.__errs.length")) === 0, await ev("window.__errs.join(' | ')"));
const external = requests.filter(u => !u.startsWith("file:") && !u.startsWith("blob:") && !u.startsWith("data:") && !u.startsWith("about:"));
check("the atlas made no network request", external.length === 0, external.slice(0, 3));
await send("Emulation.setDeviceMetricsOverride", {width: 420, height: 900, deviceScaleFactor: 1, mobile: true}); await sleep(500);
check("at a phone width the page does not scroll sideways", await ev("document.documentElement.scrollWidth <= window.innerWidth + 2"), await ev("document.documentElement.scrollWidth + ' > ' + window.innerWidth"));
if (shot) { await send("Emulation.setDeviceMetricsOverride", {width: 1400, height: 1800, deviceScaleFactor: 1, mobile: false}); await sleep(400); await send("Page.captureScreenshot", {format: "png"}).then(r => fs.writeFileSync(shot, Buffer.from(r.result.data, "base64"))); }
ws.close();
process.exit(results.every(Boolean) ? 0 : 1);
