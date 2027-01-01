"use strict";
const fs = require("node:fs"), vm = require("node:vm"), assert = require("node:assert/strict");
// Exercise both production scripts against the page IDs, without sockets.
const path = require("node:path");
const web = name => fs.readFileSync(path.join(__dirname, "../corda_lab/web", name), "utf8");
const ids = new Map(), sent = [];
function element() {
  return {style: {setProperty() {}}, dataset: {}, parentElement: {dataset: {}},
    classList: {add() {}, remove() {}, toggle() {}}, append() {}, setAttribute() {}, toggleAttribute() {}, addEventListener() {}};
}
for (const [, id] of web("index.html").matchAll(/\bid="([^"]+)"/g)) {
  assert(!ids.has(id), id);
  ids.set(id, element());
}
const get = id => { assert(ids.has(id), id); return ids.get(id); };
let release;
const env = vm.createContext({
  navigator: {}, Option: class {}, AbortSignal, queueMicrotask,
  document: {body: element(), createElement: element, getElementById: get, querySelector: element},
  addEventListener() {}, setInterval() {}, setTimeout(fn, ms) { if (ms === 700) release = fn; }, clearTimeout() {},
  fetch: async (route, options) => {
    const body = JSON.parse(options.body || "{}");
    if (body.action) sent.push(body);
    return {ok: true, json: async () => route === "/api/schema"
      ? {performance: {backend: "null", bank: "Test", rate: 48000}}
      : {owner: "test", gain: 0.5}};
  },
});
const tick = () => new Promise(resolve => setImmediate(resolve));
async function run() {
  get("velocity").value = "86";
  for (const file of ["performance.js", "app.js"]) vm.runInContext(web(file), env);
  await tick();
  assert.equal(get("status").textContent, "Connected", get("notice").textContent);
  for (const [mode, velocity] of [["soft", 40], ["medium", 86], ["hard", 127]]) {
    get(mode + "-test").onclick();
    for (const [name, keys] of Object.entries({bass:[36], middle:[60], high:[84], chord:[36,43,48,52,55,60]})) {
      get(name + "-test").onclick();
      await tick();
      assert.deepEqual(sent.at(-1).messages, keys.map(m => [144, m, velocity]));
      release();
      await tick();
      assert.deepEqual(sent.at(-1).messages, keys.map(m => [128, m, 0]));
      assert.equal(get("notes").textContent, "—");
    }
  }
  for (const [value, gain] of [[0, 0], [64, 10 ** (-24 / 20)], [127, 1]]) {
    env.midiMessage("test", [176, 7, value]);
    await tick();
    assert.equal(sent.at(-1).action, "volume");
    assert.equal(sent.at(-1).gain, gain);
  }
  get("middle-test").onclick();
  await tick();
  env.midiMessage("test", [144, 60, 75]);
  await tick();
  assert.deepEqual(sent.at(-1).messages, [[128, 60, 0], [144, 60, 75]]);
  const count = sent.length;
  release();
  await tick();
  assert.equal(sent.length, count);
  assert.equal(get("notes").textContent, "C4");
  env.midiMessage("test", [128, 60, 0]);
  await tick();
  assert.deepEqual(sent.at(-1).messages, [[128, 60, 0]]);
  get("middle-test").onclick();
  await tick();
  await env.press(60, 0.5);
  await tick();
  assert.deepEqual(sent.at(-1).messages, [[128, 60, 0], [144, 60, 64]]);
  release();
  await tick();
  assert.equal(get("notes").textContent, "C4");
  env.releaseKey(60);
  await tick();
  assert.deepEqual(sent.at(-1).messages, [[128, 60, 0]]);
  console.log("All 12 UI strikes, releases, simulated CC7 and MIDI retrigger passed");
}
run().catch(e => { console.error(e); process.exitCode = 1; });
