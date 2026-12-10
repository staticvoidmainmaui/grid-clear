// Headless check of the viewer: loads web/data.js, scenarios.js, app.js in a fake DOM and runs every preset.
// Usage: node tests/viewer_harness.js [webDir]   (exit code 1 if any preset fails)
const fs = require("fs"), vm = require("vm"), path = require("path");
const dir = process.argv[2] || path.join(__dirname, "..", "web");
const els = {};
const ctx2d = new Proxy({}, { get: (t, k) => (k in t ? t[k] : () => ({ addColorStop() {} })), set: (t, k, v) => ((t[k] = v), true) });
function el(id) {
  if (!els[id]) {
    const kids = [];
    els[id] = { id, value: "", checked: true, innerHTML: "", textContent: "", style: {}, children: kids, dataset: {},
      clientWidth: 900, clientHeight: 560, options: [], classList: { add() {}, remove() {}, toggle() {} },
      add(o) { this.options.push(o); if (this.value === "") this.value = o.value; },
      getContext: () => ctx2d, toDataURL: () => "data:,", prepend(c) { kids.unshift(c); }, appendChild(c) { kids.push(c); },
      get lastChild() { return { remove: () => kids.pop() }; }, setAttribute() {}, addEventListener() {} };
  }
  return els[id];
}
const win = { addEventListener() {}, devicePixelRatio: 1 };
const sb = { window: win, document: { getElementById: el, createElement: () => el("_tmp" + Math.random()), body: el("body") },
  navigator: { clipboard: { writeText: async () => {} } },
  Option: function (t, v) { this.text = t; this.value = String(v); }, Image: function () {},
  setInterval: () => 0, clearInterval() {}, setTimeout: (f) => f(), console, Math, Date, Blob: function () {}, URL: { createObjectURL: () => "" } };
vm.createContext(sb);
for (const f of ["data.js", "scenarios.js", "app.js"]) vm.runInContext(fs.readFileSync(path.join(dir, f), "utf8"), sb, { filename: f });
let bad = 0;
for (const r of win.__runAll()) {
  const L = r[3];
  console.log(r[1] ? "PASS" : "FAIL", r[0], r[2] || "", L ? `| ${L.claim} ${L.role} | ${L.meaning}` : "");
  if (!r[1]) bad++;
}
for (const fmt of ["Md", "Tex"]) {             // report-table export
  el("sc" + "Copy" + fmt).onclick();
  if (!win.__lastReportTable || win.__lastReportTable.split(String.fromCharCode(10)).length < 5) { console.log("FAIL copy", fmt); bad++; }
}
process.exit(bad ? 1 : 0);
