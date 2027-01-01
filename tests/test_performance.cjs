"use strict";

// Test the browser's command ordering without a device or an audio context.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const code = fs.readFileSync(path.join(__dirname, "../corda_lab/web/performance.js"), "utf8");

const elements = new Map(), events = new Map(), sent = [];
function $(id) {
  if (!elements.has(id)) elements.set(id, {parentElement: {}, classList: {add() {}, remove() {}}, value: "86", setAttribute() {}});
  return elements.get(id);
}
let respond, heartbeat, timer;
const tick = () => new Promise(resolve => setImmediate(resolve));
const env = {
  $, document: {body: {classList: {add() {}}}, querySelector: $},
  held: new Map(), pressed: new Map(), keys: new Map(), midi: {note: new Map()},
  setTimeout(callback, ms) { assert.equal(ms, 700); timer = callback; return callback; },
  clearTimeout(id) { assert.equal(timer, id); timer = null; },
  press(m, force) {
    env.held.set(m, {down: true});
    env.player.send([144, m, Math.round(force * 127)]);
  },
  releaseKey(m) {
    env.held.delete(m);
    env.player.send([128, m, 0]);
  },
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
  env.player = player;
  const manual = {down: true};
  env.held.set(36, manual);
  $("hard-test").onclick();
  $("chord-test").onclick();
  await tick();
  assert.deepEqual(sent[6].messages, [43, 48, 52, 55, 60].map(m => [144, m, 127]));
  env.held.set(60, manual);
  timer();
  respond();
  await tick();
  assert.deepEqual(sent[7].messages, [43, 48, 52, 55].map(m => [128, m, 0]));
  assert.equal(env.held.get(60), manual);
  assert.equal(env.held.get(36), manual);
  respond();
  await tick();
  env.held.clear();
  $("soft-test").onclick();
  $("bass-test").onclick();
  $("medium-test").onclick();
  $("high-test").onclick();
  await tick();
  assert.deepEqual(sent[8].messages, [[144, 36, 40], [128, 36, 0], [144, 84, 86]]);
  events.get("blur")();
  assert.equal(timer, null);
  respond();
  await tick();
  assert.equal(sent[9].action, "panic");
  respond();
  await tick();
  $("middle-test").onclick();
  events.get("pagehide")();
  assert.equal(timer, null);
  assert.ok($("middle-test").disabled);
  assert.equal(sent[10].action, "disconnect");
  assert.ok(!player.connected());
  console.log("Browser batching, note release, panic and disconnect passed");
}
check().catch(error => { console.error(error); process.exitCode = 1; });
