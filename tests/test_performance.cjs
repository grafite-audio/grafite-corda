"use strict";

// Test the browser's command ordering without a device or an audio context.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const code = fs.readFileSync(path.join(__dirname, "../corda_lab/web/performance.js"), "utf8");

const elements = new Map(), events = new Map(), sent = [];
function $(id) {
  if (!elements.has(id)) elements.set(id, {parentElement: {}, value: "86", setAttribute() {}});
  return elements.get(id);
}
let respond, heartbeat;
const tick = () => new Promise(resolve => setImmediate(resolve));
const env = {
  $, document: {body: {classList: {add() {}}}, querySelector: $},
  held: new Map(), pressed: new Map(), keys: new Map(), midi: {note: new Map()},
  P: {}, noteName: String, AbortSignal, queueMicrotask,
  addEventListener: (type, callback) => events.set(type, callback),
  setInterval: callback => { heartbeat = callback; },
  setStatus() {}, notify() {}, changePedal() {},
  apiJson: async (route, body) => {
    assert.equal(route, "/api/performance");
    if (body.action === "connect") return {owner: "test", gain: 0.5};
    sent.push(JSON.parse(JSON.stringify(body)));
    return new Promise(resolve => { respond = resolve; });
  },
  fetch: async (route, options) => { sent.push(JSON.parse(options.body)); },
};
async function check() {
  const player = vm.runInNewContext(code + "\nperformanceKeyboard({rate: 48000, backend: 'null'})", env);
  await tick();
  assert.ok(player.connected());
  player.send([144, 60, 86]);
  player.send([144, 64, 86]);
  await tick();
  assert.deepEqual(sent[0].messages, [[144, 60, 86], [144, 64, 86]]);
  player.send([128, 60, 0]);
  heartbeat();
  await tick();
  assert.equal(sent.length, 1);
  respond();
  await tick();
  assert.deepEqual(sent[1].messages, [[128, 60, 0]]);
  player.send([144, 67, 86]);
  events.get("blur")();
  player.send([144, 72, 86]);
  respond();
  await tick();
  assert.equal(sent[2].action, "panic");
  respond();
  await tick();
  assert.deepEqual(sent[3].messages, [[144, 72, 86]]);
  assert.deepEqual(sent.map(x => x.sequence), [1, 2, 3, 4]);
  respond();
  await tick();
  assert.equal($("output-level").value, -6);
  player.volume(-10);
  player.volume(12);
  await tick();
  assert.equal(sent[4].action, "volume");
  assert.equal(sent[4].gain, 10 ** 0.6);
  player.volume(-49);
  respond();
  await tick();
  assert.equal(sent[5].gain, 0);
  respond();
  await tick();
  events.get("pagehide")();
  assert.equal(sent[6].action, "disconnect");
  assert.ok(!player.connected());
  console.log("Browser batching, note release, panic and disconnect passed");
}
check().catch(error => { console.error(error); process.exitCode = 1; });
