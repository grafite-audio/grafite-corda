"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs"), vm = require("node:vm"), path = require("node:path");
const code = fs.readFileSync(path.join(__dirname, "../corda_lab/web/performance.js"), "utf8");
const fields = new Map();
function $(id) {
  if (!fields.has(id)) fields.set(id, {style: {}});
  return fields.get(id);
}
let tick, now = 0, levels, failure = false;
const meter = vm.runInNewContext(code + '\noutputMeter("/api/performance", () => "lease")', {
  $, AbortSignal, performance: {now: () => now},
  setInterval(fn, ms) { tick = fn; assert.equal(ms, 100); return 1; },
  clearInterval() { tick = null; },
  async apiJson(endpoint, body) {
    assert.equal(body.owner, "lease");
    assert.equal(body.action, "meter");
    assert.equal(body.sequence, undefined);
    if (failure) throw Error();
    return {levels};
  }
});
async function check() {
  meter.start();
  levels = {left: -30, right: -1, reduction: 14};
  await tick();
  assert.equal($("peak-left").style.width, "50%");
  assert.equal($("peak-reduction").style.width, "100%");
  assert.equal($("max-reduction").textContent, "14.0");
  assert.equal($("peak-state").textContent, "Limiting");
  levels = {left: null, right: null, reduction: 0};
  await tick();
  assert.equal($("now-left").textContent, "−∞");
  assert.equal($("max-right").textContent, "-1.0");
  levels = null;
  now = 750;
  await tick();
  assert.equal($("peak-state").textContent, "Unavailable");
  assert.equal($("now-right").textContent, "—");
  $("reset-peaks").onclick();
  assert.equal($("max-right").textContent, "—");
  levels = {left: -5, right: -7, reduction: 2};
  const previous = tick();
  $("reset-peaks").onclick();
  await previous;
  assert.equal($("max-left").textContent, "—");
  failure = true;
  await tick();
  meter.stop();
  assert.equal(tick, null);
  console.log("Meter display, hold, silence, timeout and reset passed");
}
check().catch(e => { console.error(e); process.exitCode = 1; });
