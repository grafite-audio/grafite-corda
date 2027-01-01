"use strict";

// Run the actual selector and keyboard handlers with a simulated launcher.
const fs = require("node:fs"), path = require("node:path"), vm = require("node:vm");
const assert = require("node:assert/strict");
const web = name => fs.readFileSync(path.join(__dirname, "../corda_lab/web", name), "utf8");
const ids = new Map(), sent = [];
for (const [, id] of web("index.html").matchAll(/\bid="([^"]+)"/g)) {
  ids.set(id, {parentElement: {}, append() {}, setAttribute() {}});
}
function $(id) {
  assert(ids.has(id), id);
  return ids.get(id);
}
let reloads = 0, rejectLoad = true;
const env = vm.createContext({
  $, document: {body: {classList: {add() {}}}, querySelector: () => ({})},
  Option: class {}, AbortSignal, queueMicrotask, location: {reload() { reloads++; }},
  held: new Map(), pressed: new Map(), keys: new Map(), midi: {note: new Map()},
  P: {}, noteName: String, setInterval() {}, addEventListener() {},
  setStatus() {}, notify() {}, changePedal() {},
  apiJson: async (route, body) => {
    assert.equal(route, "/api/performance");
    sent.push(JSON.parse(JSON.stringify(body)));
    if (rejectLoad) throw Error("Invalid bank");
    return {owner: "test", gain: 0.5};
  }
});
vm.runInContext(web("performance.js"), env);
async function run() {
  const item = {id: "piano", name: "Piano", source: "Factory", low: 21, high: 108, keys: 88, regions: 88};
  env.chooseBank({banks: [item, {...item, id: "guitar", prepare: true}], selected: "guitar"});
  assert.equal($("bank-list").value, "guitar");
  assert.match($("bank-hint").textContent, /First use/);
  await $("load-bank").onclick();
  assert.equal(reloads, 0);
  assert.equal($("bank-list").disabled, false);
  $("bank-list").value = "piano";
  $("bank-list").onchange();
  assert.match($("bank-summary").textContent, /88 keys/);
  rejectLoad = false;
  await $("load-bank").onclick();
  assert.deepEqual(sent[1], {action: "load", id: "piano"});
  assert.equal(reloads, 1);
  const player = env.performanceKeyboard({bank: item.name, instance: "A", details: item, rate: 48000});
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(sent[2], {action: "connect", instance: "A"});
  assert(player.connected());
  await $("stop-bank").onclick();
  assert.deepEqual(sent[3], {action: "stop", owner: "test"});
  assert(!player.connected());
  assert.equal(reloads, 2);
  console.log("Bank selection, retry, instance and stop passed");
}
run().catch(error => { console.error(error); process.exitCode = 1; });
