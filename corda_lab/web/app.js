"use strict";

const $ = id => document.getElementById(id);
const FS = 48000, NMIN = 21, NMAX = 108, REFERENCE = 60;
const NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const noteName = m => NAMES[m % 12] + (Math.floor(m / 12) - 1);
const notePosition = m => (m - NMIN) / (NMAX - NMIN);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const el = (tag, text, className) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (className) e.className = className;
  return e;
};
const debounce = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };
const formatNumber = (v, digits = 3) => {
  const d = v === 0 ? 0 : clamp(digits - 1 - Math.floor(Math.log10(Math.abs(v))), 0, 3);
  return Number(v.toFixed(d)).toLocaleString("en-US", {maximumFractionDigits: 3, useGrouping: false});
};

let schema = {}, factory = [], LEVEL, CENTERS, engine = 2;
let P = {};
const memories = [null, null], names = ["Grand Piano", "Grand Piano"], modified = [false, false];
let ab = 0;
const controls = new Map();

async function api(route, body, signal) {
  const r = await fetch(route, body === undefined ? {signal} : {
    method: "POST", signal, body: JSON.stringify(body),
    headers: {"Content-Type": "application/json", "X-Corda": "1"}});
  if (!r.ok) {
    const e = await r.json().catch(() => ({error: "Error " + r.status}));
    throw Object.assign(new Error(e.error), {status: r.status, exists: e.exists});
  }
  return r;
}
const apiJson = async (...a) => (await api(...a)).json();

function notify(text = "", kind = "") {
  $("notice").textContent = text;
  $("notice").dataset.kind = kind;
}
function setStatus(text, mode) {
  $("status").textContent = text;
  $("status").parentElement.dataset.mode = mode;
}

let player = null;
let ctx, output, volume = 0.6;
const instruments = new Map();
let active = null, voices = [], last = null, lastForce = null;

function startAudio() {
  ctx = new AudioContext({sampleRate: FS, latencyHint: "interactive"});
  for (const t of ["pointerdown", "keydown"]) addEventListener(t, () => {
    if (ctx.state === "running") return;
    ctx.resume();
    if ($("notice").textContent.startsWith("Click the page")) notify();
  }, true);
  output = ctx.createGain();
  output.gain.value = volume;

  const pre = ctx.createGain(), curve = ctx.createWaveShaper(), n = 16385;
  pre.gain.value = 1 / 8;
  curve.curve = Float32Array.from({length: n}, (_, i) => {
    const x = 8 * (2 * i / (n - 1) - 1), a = Math.abs(x);
    return Math.sign(x) * (a <= 0.8 ? a : 0.8 + 0.2 * Math.tanh((a - 0.8) / 0.2));
  });
  const an = ctx.createAnalyser();
  an.fftSize = 2048;
  output.connect(pre).connect(curve).connect(ctx.destination);
  output.connect(an);
  const data = new Float32Array(an.fftSize), m = $("meter");
  let full = 0;
  (function measure() {
    an.getFloatTimeDomainData(data);
    let peak = 0;
    for (const v of data) peak = Math.max(peak, Math.abs(v));
    if (peak > 0.8) full = performance.now();
    m.style.height = clamp(100 + 20 * Math.log10(peak + 1e-6) * 100 / 50, 0, 100) + "%";
    m.toggleAttribute("data-upper", performance.now() - full < 900);
    requestAnimationFrame(measure);
  })();
}

function excitation(p, midi, force) {
  const x = notePosition(midi);
  const duration = p.bass_contact ** (1 - x) * p.treble_contact ** x * 1e-3 * p.dynamics ** (1 - 2 * force);
  let n = Math.max(4, Math.floor(duration * FS + 0.5));
  let h;
  if (p.excitation_type === "impulse") h = [0.6];
  else if (p.excitation_type === "hammer")
    h = Array.from({length: n}, (_, i) => Math.sin(Math.PI * i / n) ** p.shape / n);
  else {
    const tau = 0.02 * FS, w = 2 * Math.PI * p.a4 * 2 ** ((midi - 69) / 12) / FS;
    if (engine === 3) {
      const cycles = duration * (p.a4 * 2 ** ((midi - 69) / 12));
      n = Math.max(4, duration * FS / (1 + (2 * cycles) ** 4) ** 0.25);
    }
    h = Array.from({length: Math.ceil(n) + Math.floor(6 * tau)}, (_, i) =>
      (i < n ? (1 - Math.cos(Math.PI * i / n)) / 2 : 1) * Math.exp(-i / tau));
    let re = 0, im = 0;
    h.forEach((v, i) => { re += v * Math.cos(w * i); im -= v * Math.sin(w * i); });
    const floor = engine === 3 ? 0.25 / Math.abs(Math.sin(w / 2)) : 0;
    const g = 0.6 / Math.max(Math.hypot(re, im), floor);
    h = h.map(v => v * g);
  }
  if (p.cutoff < 20000) {
    const s = Math.SQRT2 / (2 * Math.PI * p.cutoff) * FS, m = Math.ceil(4 * s);
    const g = Array.from({length: 2 * m + 1}, (_, i) => Math.exp(-0.5 * ((i - m) / s) ** 2));
    const sum = g.reduce((a, b) => a + b, 0), y = new Float64Array(h.length + 2 * m);
    h.forEach((v, i) => { for (let j = 0; j < g.length; j++) y[i + j] += v * g[j] / sum; });
    h = y;
  }
  return Float32Array.from(h, v => v * (0.3 + 0.7 * force));
}

const volumeCache = new Map();
function perceivedVolume(p, midi, bands) {
  const key = [midi, p.excitation_type, p.bass_contact, p.treble_contact, p.shape, p.cutoff, p.a4].join();
  let q = volumeCache.get(key);
  if (!q) {
    const k = excitation(p, midi, 0.5);
    q = CENTERS.map(f => {
      const c = Math.cos(2 * Math.PI * f / FS), s = Math.sin(2 * Math.PI * f / FS);
      let re = 0, im = 0, x = 1, y = 0;
      for (const v of k) {
        re += v * x; im += v * y;
        const t = x * c - y * s; y = x * s + y * c; x = t;
      }
      return re * re + im * im;
    });
    if (volumeCache.size > 500) volumeCache.clear();
    volumeCache.set(key, q);
  }
  let e = 0;
  bands.forEach((b, i) => { e += b * q[i]; });
  return Math.sqrt(e);
}
function gain(p, midi, note) {
  const v = perceivedVolume(p, midi, note.bands), v0 = perceivedVolume(p, REFERENCE, note.reference);
  const x = notePosition(midi) - notePosition(REFERENCE);
  return LEVEL / v0 * (v0 / v) ** (p.leveling / 100) * 10 ** (p.tilt * x / 20);
}

let bend = 0;
function bendNotes(ct) {
  bend = ct;
  for (const v of voices) v.src.detune.setTargetAtTime(ct, ctx.currentTime, .005);
}

function play(midi, force, s = active) {
  const note = s?.note.get(midi);
  if (!note || !s.node) return null;
  if (ctx.state !== "running") {

    if (navigator.userActivation && !navigator.userActivation.hasBeenActive) {
      notify("Click the page to enable audio.");
      return null;
    }
    ctx.resume();
  }
  for (const v of voices) if (v.midi === midi && !v.stopped) fadeOut(v, 0.12);
  const src = ctx.createBufferSource(), strike = ctx.createConvolver(), g = ctx.createGain();
  src.buffer = note.buffer;
  src.detune.value = bend;
  const k = excitation(P, midi, force), kb = ctx.createBuffer(1, k.length, FS);
  kb.copyToChannel(k, 0);
  strike.normalize = false;
  strike.buffer = kb;
  g.gain.value = gain(P, midi, note);
  src.connect(strike).connect(g).connect(s.node);
  src.start();
  const v = {midi, src, g, strike, stopped: false};
  src.onended = () => {
    voices = voices.filter(x => x !== v);
    setTimeout(() => { strike.disconnect(); g.disconnect(); }, 400);
  };
  voices.push(v);
  if (voices.length > 40) fadeOut(voices.find(x => !x.stopped) ?? voices[0], 0.05);
  return v;
}
function fadeOut(v, t60 = P.release) {
  if (v.stopped) return;
  v.stopped = true;
  const t = ctx.currentTime;
  v.g.gain.setTargetAtTime(0, t, t60 / 6.91);
  v.src.stop(t + 1.6 * t60 + 0.02);
}
function silence() {
  held.clear();
  for (const v of voices) { v.stopped = false; fadeOut(v, 0.02); }

  for (const s of instruments.values()) if (s.body) connectBody(s);
  document.querySelectorAll(".key.held").forEach(k => k.classList.remove("held"));
}
function connectBody(s) {
  s.node?.disconnect();
  if (s.body.enabled) {
    s.node = ctx.createConvolver();
    s.node.normalize = false;
    s.node.buffer = s.body.buffer;
  } else s.node = ctx.createGain();
  s.node.connect(output);
}

let generation = 0, abort = null, center = REFERENCE;
const pending = new Map();

async function readAudio(response) {
  const b = await response.arrayBuffer(), n = new DataView(b).getUint32(0, true);
  const info = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n)));
  return [info, new Float32Array(b, 4 + n)];
}

async function recalculate() {
  const currentToken = ++generation;
  abort?.abort();
  abort = new AbortController();
  const signal = abort.signal;
  setStatus("Building…", "waiting");
  try {
    const r = await apiJson("/api/prepare", {parameters: P, fs: FS}, signal);
    if (currentToken !== generation) return;
    let s = instruments.get(r.id);
    if (!s) {
      s = {id: r.id, note: new Map(), strings: r.strings};
      instruments.set(r.id, s);
    } else { instruments.delete(r.id); instruments.set(r.id, s); }
    active = s;
    drawString();
    if (s.note.get(last ?? REFERENCE)) requestAnalysis();
    for (const [id, x] of instruments) {
      if (instruments.size <= 3) break;
      instruments.delete(id);
      setTimeout(() => x.node?.disconnect(), 8000);
    }
    updateKeys();
    if (!s.body) {
      const [info, data] = await readAudio(await api("/api/soundboard?id=" + s.id, undefined, signal));
      if (currentToken !== generation) return;
      const buffer = ctx.createBuffer(2, info.frame, FS);
      buffer.copyToChannel(data.subarray(0, info.frame), 0);
      buffer.copyToChannel(data.subarray(info.frame), 1);
      s.body = {...info, buffer};
      connectBody(s);
    }
    drawBoard();
    const workers = Array.from({length: 3}, async () => {
      while (currentToken === generation) {
        const m = next(s);
        if (m === null) return;
        s.note.set(m, null);
        try {
          const [info, data] = await readAudio(await api(`/api/note?id=${s.id}&m=${m}`, undefined, signal));
          const buffer = ctx.createBuffer(1, data.length, FS);
          buffer.copyToChannel(data, 0);
          s.note.set(m, {buffer, ...info});
        } catch (e) { s.note.delete(m); throw e; }
        if (currentToken === generation) noteReady(m);
      }
    });
    await Promise.all(workers);
    if (currentToken === generation) setStatus("Ready · 88 keys", "ready");
  } catch (e) {
    if (e.name === "AbortError" || currentToken !== generation || e.status === 409) return;
    setStatus("Error", "error");
    notify(e instanceof TypeError ? "No response. Check that the lab is running." : e.message);
  }
}
function next(s) {
  for (const m of pending.keys()) if (!s.note.has(m)) return m;
  for (let d = 0; d <= 88; d++)
    for (const m of [center + d, center - d])
      if (m >= NMIN && m <= NMAX && !s.note.has(m)) return m;
  return null;
}
function noteReady(m) {
  keys.get(m).classList.remove("waiting");
  const n = [...active.note.values()].filter(Boolean).length;
  setStatus(`Building ${n} / 88`, "waiting");
  const waiters = pending.get(m);
  pending.delete(m);
  waiters?.forEach(f => f());
  if (m === (last ?? REFERENCE)) requestAnalysis();
}
function whenReady(m) {
  if (active?.note.get(m)) return Promise.resolve();
  return new Promise(ok => pending.set(m, [...(pending.get(m) ?? []), ok]));
}
function updateKeys() {
  for (const [m, k] of keys) k.classList.toggle("waiting", !active?.note.get(m));
}
const scheduleRecalculation = debounce(recalculate, 200);

const held = new Map();
const pedal = () => $("pedal").checked;

async function press(m, force = P.force / 100, audition = false) {
  if ((!player && !ctx) || (player && !player.connected())) return;
  // A manual strike takes ownership from a timed audition of the same key.
  if (!audition && held.get(m)?.audition) releaseKey(m);
  if (held.get(m)?.down) return;
  const t = {down: true, voice: null, audition};
  held.set(m, t);
  keys.get(m).classList.add("held");
  if (player) return player.send([144, m, clamp(Math.round(force * 127), 1, 127)]);
  last = center = m;
  lastForce = force;
  ctx.resume();
  const ready = active?.note.get(m);
  if (!ready) await whenReady(m);
  stopPreview();
  t.voice = play(m, force);
  if (!t.down && !pedal() && t.voice) setTimeout(() => damp(m, t), 150);
  requestAnimationFrame(() => { drawStrike(); drawString(); });
  if (ready) requestAnalysis();
}
function releaseKey(m) {
  const t = held.get(m);
  if (!t?.down) return;
  t.down = false;
  keys.get(m).classList.remove("held");
  if (player) {
    held.delete(m);
    return player.send([128, m, 0]);
  }
  if (!pedal()) damp(m, t);
}
function damp(m, t) {
  if (t.down || !t.voice) return;
  if (m < P.undamped_from) fadeOut(t.voice);
  if (held.get(m) === t) held.delete(m);
}
function changePedal() {
  if (player) return player.send([176, 64, pedal() ? 127 : 0]);
  if (!pedal()) for (const [m, t] of [...held]) damp(m, t);
}

let previewVoices = null, previewTimer;
function stopPreview() {
  clearTimeout(previewTimer);
  if (previewVoices) fadeOut(previewVoices, 0.1);
  previewVoices = null;
}
const preview = debounce(async () => {
  if (!$("preview").checked || last === null || [...held.values()].some(t => t.down)) return;
  const m = last, g = generation;
  await whenReady(m);
  if (g !== generation) return;
  stopPreview();
  previewVoices = play(m, P.force / 100);
  previewTimer = setTimeout(stopPreview, 2600);
}, 260);

const toPosition = (s, v) => s.log ? Math.log(v / s.min) / Math.log(s.max / s.min)
  : ((v - s.min) / (s.max - s.min)) ** (1 / (s.exponent ?? 1));
const fromPosition = (s, x) => {
  let v = s.log ? s.min * (s.max / s.min) ** x : s.min + (s.max - s.min) * x ** (s.exponent ?? 1);
  if (s.step === 1) v = Math.round(v);
  return clamp(Number(v.toPrecision(4)), s.min, s.max);
};

function knob(s, read, write) {
  const row = el("div", undefined, "control numeric"), id = "c-" + s.id;
  const label = el("label", s.name), w = el("div", undefined, "knob"), sl = el("input");
  const text = el("input"), value = el("div", undefined, "value");
  label.htmlFor = id;
  sl.type = "range"; sl.min = 0; sl.max = 1000; sl.step = "any"; sl.id = id;
  row.title = s.help_text || "";
  text.type = "text"; text.inputMode = "decimal"; text.autocomplete = "off";
  text.setAttribute("aria-label", s.name + ", value" + (s.unit ? " in " + s.unit : ""));
  const unit = el("span", s.unit, "unit");
  function show() {
    const v = read(), x = clamp(toPosition(s, v), 0, 1);
    sl.value = x * 1000;
    w.style.setProperty("--sweep", x * 270 + "deg");
    w.style.setProperty("--angle", -135 + x * 270 + "deg");
    text.value = formatNumber(v, v >= 1000 ? 5 : 3);
    text.style.setProperty("--ch", text.value.length + 1 + "ch");
    if (s.unit === "note") unit.textContent = v > NMAX ? "never" : noteName(v);
    sl.setAttribute("aria-valuetext", text.value + " " + unit.textContent);
  }
  const setValue = x => { const v = fromPosition(s, clamp(x, 0, 1)); if (v !== read()) write(v); show(); };
  let drag = null;
  sl.addEventListener("pointerdown", e => {
    if (e.button) return;
    e.preventDefault(); sl.focus(); sl.setPointerCapture(e.pointerId);
    drag = {y: e.clientY, x: toPosition(s, read())};
  });
  sl.addEventListener("pointermove", e => {
    if (!drag) return;
    drag.x = clamp(drag.x - (e.clientY - drag.y) / (e.shiftKey ? 1600 : 190), 0, 1);
    drag.y = e.clientY;
    setValue(drag.x);
  });
  for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) sl.addEventListener(t, () => { drag = null; });
  sl.addEventListener("input", () => { if (!drag) setValue(sl.value / 1000); });
  sl.addEventListener("keydown", e => {
    const direction = {ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1}[e.key];
    if (!direction) return;
    e.preventDefault();
    if (s.step === 1) write(clamp(read() + direction, s.min, s.max));
    else setValue(toPosition(s, read()) + direction * (e.shiftKey ? .002 : .02));
    show();
  });
  sl.addEventListener("dblclick", () => { write(s.value); show(); });
  text.addEventListener("focus", () => text.select());
  text.addEventListener("keydown", e => { if (e.key === "Enter") text.blur(); });
  text.addEventListener("change", () => {
    const v = Number(text.value.trim().replace(",", "."));
    if (text.value.trim() && Number.isFinite(v)) {
      if (v < s.min || v > s.max) notify(`${s.name}: range ${formatNumber(s.min)} to ${formatNumber(s.max, 5)}.`);
      else notify();
      write(clamp(s.step === 1 ? Math.round(v) : v, s.min, s.max));
    }
    show();
  });
  w.append(sl);
  value.append(text);
  if (s.unit) value.append(unit);
  row.append(label, w, value);
  show();
  return {row, show};
}

function segments(s) {
  const row = el("div", undefined, "control choices"), group = el("div", undefined, "segments");
  row.title = s.help_text || "";
  group.setAttribute("role", "group");
  group.setAttribute("aria-label", s.name);
  const radio = s.choices.map(([v, name]) => {
    const l = el("label", undefined, "segment"), i = el("input");
    i.type = "radio"; i.name = "r-" + s.id; i.value = v;
    i.addEventListener("change", () => change(s.id, v));
    l.append(i, el("span", name));
    group.append(l);
    return i;
  });
  if (!["excitation_type", "soundboard"].includes(s.id)) row.append(el("label", s.name));
  row.append(group);
  return {row, show: () => radio.forEach(i => { i.checked = i.value === P[s.id]; })};
}

let undoStack = [[], []], redoStack = [[], []], lastChange = {};
function change(id, v) {
  if (P[id] === v) return;
  const now = performance.now();

  if (lastChange.id !== id || now - lastChange.t > 700 || lastChange.ab !== ab) pushHistory();
  lastChange = {id, t: now, ab};
  P[id] = v;
  markModified(true);
  afterChange(!schema[id].live);
}
function pushHistory() {
  undoStack[ab].push({p: {...P}, name: names[ab], mod: modified[ab]});
  if (undoStack[ab].length > 100) undoStack[ab].shift();
  redoStack[ab] = [];
}
function afterChange(recalculateNotes) {
  drawStrike(); drawString();
  $("cancel").disabled = !undoStack[ab].length;
  $("redo").disabled = !redoStack[ab].length;
  if (recalculateNotes) scheduleRecalculation(); else requestAnalysis();
  preview();
}
function navigate(first, a) {
  const x = first[ab].pop();
  if (!x) return;
  a[ab].push({p: {...P}, name: names[ab], mod: modified[ab]});
  lastChange = {};
  names[ab] = x.name;
  showAll(x.p);
  markModified(x.mod);
  afterChange(true);
}
function showAll(p) {
  P = memories[ab] = {...p};
  for (const c of controls.values()) c.show();
}
function markModified(yes) {
  modified[ab] = yes;
  const s = $("preset"), blank = s.querySelector("option[value='']");
  blank.textContent = names[ab] + (yes ? " · edited" : "");
  const v = [...s.options].find(o => o.value && o.textContent === names[ab]);
  s.value = !yes && v ? v.value : "";
}
function load(name, p) {
  pushHistory();
  lastChange = {};
  names[ab] = name;
  showAll({...Object.fromEntries(Object.values(schema).map(s => [s.id, s.value])), ...p});
  markModified(false);
  afterChange(true);
}

const color = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function canvas(id) {
  const c = $(id), r = window.devicePixelRatio || 1, l = c.clientWidth, a = c.clientHeight;
  if (c.width !== Math.round(l * r) || c.height !== Math.round(a * r)) { c.width = Math.round(l * r); c.height = Math.round(a * r); }
  const g = c.getContext("2d");
  g.setTransform(r, 0, 0, r, 0, 0);
  g.clearRect(0, 0, l, a);
  g.font = "10px system-ui, sans-serif";
  g.lineWidth = 1;
  return [g, l, a];
}
function line(g, points, col, base) {
  if (!points.length) return;
  g.beginPath();
  points.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
  g.strokeStyle = col; g.lineWidth = 1.5; g.stroke();
  if (base !== undefined) {
    g.lineTo(points.at(-1)[0], base); g.lineTo(points[0][0], base); g.closePath();
    g.globalAlpha = .15; g.fillStyle = col; g.fill(); g.globalAlpha = 1;
  }
  g.lineWidth = 1;
}
function grid(g, l, a, left, lower, ticks, y, xLabel) {
  g.strokeStyle = "#2a3035"; g.fillStyle = color("--muted");
  g.textAlign = "right"; g.textBaseline = "middle";
  for (const v of y.values) {
    const q = y.f(v);
    g.beginPath(); g.moveTo(left, q); g.lineTo(l - 8, q); g.stroke();
    g.fillText(v, left - 5, q);
  }
  g.textBaseline = "alphabetic";
  ticks.forEach(([x, name], i) => {
    g.beginPath(); g.moveTo(x, 20); g.lineTo(x, lower); g.stroke();
    g.textAlign = i === ticks.length - 1 ? "right" : i ? "center" : "left";
    g.fillText(name, x, a - 4);
  });
}
const FREQ = [[20, "20"], [100, "100"], [1000, "1k"], [10000, "10k"]];

function drawStrike() {
  const m = last ?? REFERENCE, f = P.force / 100, [g, l, a] = canvas("g-strike");
  const k = excitation(P, m, f), ms = k.length / FS * 1000;
  let max = 0;
  for (const v of k) max = Math.max(max, v);

  const scale = 2 ** Math.ceil(Math.log2(Math.max(ms, 0.25)));
  const X = t => 10 + t / scale * (l - 20), base = a - 17;
  grid(g, l, a, 10, base, [0, .25, .5, .75, 1].map(v => [X(v * scale), formatNumber(v * scale) + (v === 1 ? " ms" : "")]), {values: []});
  const points = [[X(0), base]];
  const step = Math.max(1, Math.floor(k.length / 600));
  for (let i = 0; i < k.length; i += step) points.push([X(i / FS * 1000), base - k[i] / max * (a - 42)]);
  points.push([X(ms), base]);
  line(g, points, color("--amber"), base);
  $("c-strike").textContent = `Strike on ${noteName(m)} · force ${Math.round(P.force)}%`;
}
function drawString() {
  const m = last ?? REFERENCE, [g, l, a] = canvas("g-string"), x = notePosition(m);
  const b = P.bass_position + (P.treble_position - P.bass_position) * x * x;
  const left = 24, dx = l - 24, n = active?.strings[m - NMIN] ?? 3, half = a / 2 + 6;
  g.fillStyle = "#49525a";
  g.fillRect(left - 5, 26, 5, a - 40); g.fillRect(dx, 26, 5, a - 40);
  const alt = Math.min(22, a * .2);

  for (let i = 0; i < n; i++) {
    const y = half + (i - (n - 1) / 2) * 9;
    g.globalAlpha = .35;
    line(g, [[left, y], [dx, y]], color("--muted"));
    g.globalAlpha = 1;
    line(g, [[left, y], [left + b * (dx - left), y - alt], [dx, y]], color("--blue"));
  }
  const px = left + b * (dx - left);
  g.fillStyle = color("--amber");
  g.beginPath(); g.arc(px, a - 12, 4, 0, 7); g.fill();
  g.textAlign = "left"; g.textBaseline = "middle";
  g.fillText(`Strike at ${formatNumber(b)} L`, px + 9, a - 12);
  $("c-string").textContent = `${noteName(m)} · ${n} ${n === 1 ? "string" : "strings"}`;
}
function frequencyAxis(l, left, max) { return f => left + Math.log(f / 20) / Math.log(max / 20) * (l - left - 8); }
function drawBoard() {
  const [g, l, a] = canvas("g-soundboard"), c = active?.body;
  $("n-modes").textContent = c ? (c.enabled ? c.modes + " modes" : "rigid bridge") : "";
  if (!c) return;
  const X = frequencyAxis(l, 32, 12000), base = a - 17, Y = v => 22 + clamp(-v, 0, 60) / 60 * (base - 22);
  grid(g, l, a, 32, base, FREQ.map(([f, n]) => [X(f), n]), {values: [0, -20, -40], f: Y});
  line(g, c.f.map((f, i) => [X(f), Y(c.db[i])]), color("--blue"), base);
}
let analysis = null;
function drawAnalysis() {
  const [g, l, a] = canvas("g-spectrum"), [h, l2, a2] = canvas("g-envelope");
  if (!analysis) return;
  const base = a - 17, X = frequencyAxis(l, 32, 16000), Y = v => 22 + clamp(-v, 0, 90) / 90 * (base - 22);
  grid(g, l, a, 32, base, FREQ.map(([f, n]) => [X(f), n]), {values: [0, -30, -60, -90], f: Y});
  line(g, analysis.spectrum.f.map((f, i) => [X(f), Y(analysis.spectrum.db[i])]), color("--amber"), base);
  g.fillStyle = color("--blue"); g.textAlign = "center"; g.textBaseline = "alphabetic";
  let lastX = -99;
  for (const p of analysis.partials) {
    const x = X(p.f), y = Y(p.db);
    g.beginPath(); g.arc(x, y, 2.4, 0, 7); g.fill();
    if (x - lastX > 14 && y - 7 > 18) { g.fillText(p.n, x, y - 6); lastX = x; }
  }
  const {t, db} = analysis.envelope, end = Math.ceil(analysis.duration), base2 = a2 - 17;
  const X2 = v => 32 + v / end * (l2 - 40), Y2 = v => 22 + clamp(-v, 0, 90) / 90 * (base2 - 22);
  const step = end > 10 ? 4 : end > 4 ? 2 : end > 2 ? 1 : .5, tick = [];
  for (let v = 0; v <= end; v += step) tick.push([X2(v), formatNumber(v) + (v + step > end ? " s" : "")]);
  grid(h, l2, a2, 32, base2, tick, {values: [0, -30, -60, -90], f: Y2});
  line(h, t.map((v, i) => [X2(v), Y2(db[i])]), color("--amber"), base2);
}
function showMeasurements() {
  const d = $("measurements"), r = analysis;
  $("data").textContent = `${noteName(r.note)} · ${formatNumber(r.f0, 5)} Hz`;
  const lastPartial = r.partials.at(-1), voices = [
    ["Early decay", r.early === null ? "—" : formatNumber(-r.early) + " dB/s"],
    ["Late decay", r.late === null ? "—" : formatNumber(-r.late) + " dB/s"],
    ["Inharmonicity B", r.B === 0 ? "0" : r.B.toExponential(1)],
    [`Partial ${lastPartial.n}`, (lastPartial.cent > 0 ? "+" : "") + formatNumber(lastPartial.cent) + " ct"],
    ["String length", formatNumber(r.length) + " m"], ["Duration", formatNumber(r.duration) + " s"]];
  d.replaceChildren(...voices.map(([k, v]) => { const x = el("div"); x.append(el("dt", k), el("dd", v)); return x; }));
}
let analysisGeneration = 0;
const requestAnalysis = debounce(async () => {
  const m = last ?? REFERENCE, currentToken = ++analysisGeneration, s = active;
  if (!s?.note.get(m)) return;
  try {
    const r = await apiJson("/api/analysis", {id: s.id, note: m, parameters: P});
    if (currentToken !== analysisGeneration) return;
    analysis = r;
    drawAnalysis(); showMeasurements();
  } catch (e) { if (e.status !== 409 && !(e instanceof TypeError)) notify(e.message); }
}, 120);
const redraw = () => { drawStrike(); drawString(); drawBoard(); drawAnalysis(); };

const keys = new Map();
let octave = 60;
const PC = ["KeyA", "KeyW", "KeyS", "KeyE", "KeyD", "KeyF", "KeyT", "KeyG", "KeyY", "KeyH", "KeyU", "KeyJ", "KeyK", "KeyO", "KeyL", "KeyP"];
function buildKeyboard() {
  let whiteKeys = 0;
  for (let m = NMIN; m <= NMAX; m++) {
    const black = NAMES[m % 12].includes("#"), k = el("div", undefined, "key waiting" + (black ? " black" : ""));
    k.dataset.m = m;
    k.title = noteName(m);
    if (black) k.style.setProperty("--left", `calc(100% / 52 * ${whiteKeys - .31})`);
    else { whiteKeys++; if (m % 12 === 0 || m === NMIN) k.append(el("span", noteName(m))); }
    keys.set(m, k);
    $("keyboard").append(k);
  }
  const down = new Map(), t = $("keyboard");
  const below = e => document.elementFromPoint(e.clientX, e.clientY)?.closest(".key");
  const pointerForce = (e, k) => {
    if (!$("touch").checked) return P.force / 100;
    const r = k.getBoundingClientRect();
    return clamp((e.clientY - r.top) / r.height, .05, 1);
  };
  t.addEventListener("pointerdown", e => {
    const k = below(e);
    if (!k || e.button) return;
    e.preventDefault();
    document.activeElement?.blur();
    t.setPointerCapture(e.pointerId);
    down.set(e.pointerId, +k.dataset.m);
    press(+k.dataset.m, pointerForce(e, k));
  });
  t.addEventListener("pointermove", e => {
    if (!down.has(e.pointerId)) return;
    const k = below(e), before = down.get(e.pointerId), m = k ? +k.dataset.m : null;
    if (m === before) return;
    if (before !== null) releaseKey(before);
    down.set(e.pointerId, m);
    if (m !== null) press(m, pointerForce(e, k));
  });
  const up = e => { const m = down.get(e.pointerId); down.delete(e.pointerId); if (m != null) releaseKey(m); };
  t.addEventListener("pointerup", up);
  t.addEventListener("pointercancel", up);
}
function changeOctave(d) {
  octave = clamp(octave + 12 * d, 24, 96);
  for (const [m, k] of keys) k.classList.toggle("pc", m >= octave && m < octave + PC.length);
}
const pressed = new Map();
const editing = e => e.target.closest?.("input[type=text], select, dialog, textarea");
addEventListener("keydown", e => {
  if (!player && (e.metaKey || e.ctrlKey) && e.code === "KeyZ" && !editing(e)) {
    e.preventDefault();
    return e.shiftKey ? navigate(redoStack, undoStack) : navigate(undoStack, redoStack);
  }
  if (e.metaKey || e.ctrlKey || e.altKey || editing(e)) return;
  if (e.code === "Space" && !e.target.closest?.("button, summary, input[type=checkbox]")) {
    e.preventDefault();
    if (!e.repeat) { $("pedal").checked = true; changePedal(); }
    return;
  }
  if (e.repeat) return;
  if (e.code === "KeyZ") return changeOctave(-1);
  if (e.code === "KeyX") return changeOctave(1);
  const i = PC.indexOf(e.code), m = octave + i;
  if (i < 0 || m > NMAX) return;
  pressed.set(e.code, m);
  press(m);
});
addEventListener("keyup", e => {
  if (pressed.has(e.code)) { releaseKey(pressed.get(e.code)); pressed.delete(e.code); }
  else if (e.code === "Space" && !editing(e) && !e.target.closest?.("button, summary, input[type=checkbox]")) {
    $("pedal").checked = false; changePedal();
  }
});
addEventListener("blur", () => { for (const m of pressed.values()) releaseKey(m); pressed.clear(); });

const midi = {access: null, note: new Map(), indicator: 0};
const remember = (k, v) => { try { localStorage.setItem("corda." + k, v); } catch {  } };
const recalled = k => { try { return localStorage.getItem("corda." + k); } catch { return null; } };

function releaseNotes(port) {
  for (const [p, note] of midi.note) if (port === undefined || p === port) {
    for (const m of note) releaseKey(m);
    midi.note.delete(p);
  }
}
function midiForce(v) {
  const c = Number($("midi-curve").value);
  return c ? clamp((v / 127) ** c, .02, 1) : P.force / 100;
}
function midiMessage(port, [s, a, b]) {
  if (s >= 0xf0) return;
  const channel = $("midi-channel").value, kind = s & 0xf0;
  if (channel && Number(channel) !== (s & 0x0f)) return;
  clearTimeout(midi.indicator);
  $("midi").toggleAttribute("data-active", true);
  midi.indicator = setTimeout(() => $("midi").toggleAttribute("data-active", false), 120);
  if (midi.controller && kind === 0xb0 && [7, 120, 121, 123].includes(a)) {
    midi.controller(a, b);
    return;
  }
  if (kind === 0x90 && b) {
    if (a < NMIN || a > NMAX) return;
    if (!midi.note.has(port)) midi.note.set(port, new Set());
    midi.note.get(port).add(a);
    releaseKey(a);
    press(a, midiForce(b));
  } else if (kind === 0x80 || kind === 0x90) {
    if (midi.note.get(port)?.delete(a)) releaseKey(a);
  } else if (kind === 0xb0) {
    if (a === 64 && pedal() !== b >= 64) { $("pedal").checked = b >= 64; changePedal(); }
    else if (a === 120) { releaseNotes(); silence(); }
    else if (a === 121) {
      $("pedal").checked = false;
      changePedal();
      bendNotes(0);
    } else if (a === 123) releaseNotes();
  } else if (kind === 0xe0) bendNotes(((b << 7 | a) - 8192) / 8192 * 200);
}
function updateMidi() {
  const ports = [...midi.access.inputs.values()].filter(p => p.state === "connected");
  if (player && midi.ports?.some(p => !ports.includes(p))) player.panic();
  midi.ports = ports;
  const s = $("midi-port"), selected = recalled("midi.port") ?? recalled("midi.porta") ?? "";
  s.replaceChildren(new Option("All", ""), ...ports.map(p => new Option(p.name || "Unnamed", p.name)));

  if (selected && !ports.some(p => p.name === selected)) s.append(new Option(selected + " (disconnected)", selected));
  s.value = selected;
  const connected = ports.filter(p => !selected || p.name === selected);
  for (const p of midi.access.inputs.values()) {
    const use = connected.includes(p);
    p.onmidimessage = use ? e => midiMessage(p.id, e.data) : null;
    if (!use) releaseNotes(p.id);
  }
  $("midi").dataset.mode = connected.length ? "connected" : "waiting";
  $("midi-status").textContent = connected.length ? connected.map(p => p.name).join(", ") : "MIDI: no device";
  $("midi-info").textContent = connected.length ? (player ? "Keys, sustain and CC7 volume enabled." : "Ready. Keys, sustain and pitch bend are enabled.")
    : "Connect a MIDI device for automatic detection.";
  $("midi-connect").hidden = true;
  $("midi-options").hidden = false;
}
async function connectMidi() {
  try {
    $("midi-info").textContent = "Waiting for browser permission…";
    midi.access = await navigator.requestMIDIAccess();
    midi.access.onstatechange = updateMidi;
    updateMidi();
  } catch {
    $("midi-info").textContent = "MIDI access denied. Update site permissions and retry.";
  }
}
async function startMidi() {
  $("midi-channel").append(new Option("All", ""), ...Array.from({length: 16}, (_, i) => new Option(i + 1, i)));
  $("midi-channel").value = recalled("midi.channel") ?? recalled("midi.canale") ?? "";
  $("midi-curve").value = recalled("midi.curve") ?? recalled("midi.curva") ?? "1";
  if (!$("midi-curve").value) $("midi-curve").value = "1";
  $("midi-port").onchange = e => { remember("midi.port", e.target.value); player?.panic(); updateMidi(); };
  $("midi-channel").onchange = e => { remember("midi.channel", e.target.value); player?.panic(); releaseNotes(); };
  $("midi-curve").onchange = e => remember("midi.curve", e.target.value);
  $("midi-connect").onclick = connectMidi;
  if (!navigator.requestMIDIAccess) {
    $("midi-info").textContent = "Web MIDI is unavailable in this browser.";
    $("midi-connect").hidden = true;
    return;
  }
  $("midi-info").textContent = "Allow MIDI access once to reconnect automatically.";
  try {
    if ((await navigator.permissions.query({name: "midi"})).state === "granted") connectMidi();
  } catch {  }
}

async function listPresets() {
  const saved = await apiJson("/api/configurations"), s = $("preset");
  const group = (title, voices, pre) => {
    const g = el("optgroup"); g.label = title;
    voices.forEach((n, i) => g.append(new Option(n, pre + (pre === "s:" ? n : i))));
    return g;
  };
  const blank = new Option("", "");
  blank.hidden = true;
  s.replaceChildren(blank, group("Factory", factory.map(f => f.name), "f:"));
  if (saved.length) s.append(group("Saved", saved, "s:"));
  return saved;
}
async function choosePreset() {
  const v = $("preset").value;
  if (!v) return;
  try {
    notify();
    if (v.startsWith("f:")) { const f = factory[+v.slice(2)]; load(f.name, f.parameters); }
    else { const n = v.slice(2), d = await apiJson("/api/load", {name: n}); load(n, d.parameters); }
  } catch (e) { notify(e.message); markModified(modified[ab]); }
}
async function openFile(file) {
  try {
    let doc;
    if (file.name.endsWith(".gbk")) {
      const v = new DataView(await file.slice(0, 32).arrayBuffer());
      const magic = v.byteLength === 32 && String.fromCharCode(...new Uint8Array(v.buffer, 0, 8));
      if (magic !== "GRAFBANK") throw new Error("Invalid bank file.");
      const first = Number(v.getBigUint64(16, true)), n = Number(v.getBigUint64(24, true));
      if (first + n > file.size) throw new Error("Incomplete bank.");
      doc = JSON.parse(await file.slice(first, first + n).text()).configuration;
    } else {
      if (file.size > 1e5) throw new Error("Invalid Corda configuration.");
      try { doc = JSON.parse(await file.text()); } catch { throw new Error("Invalid JSON file."); }
    }
    const d = await apiJson("/api/import_config", {configuration_document: doc});
    load(d.name || file.name.replace(/\.\w+$/, ""), d.parameters);
    notify(`Opened from ${file.name}.`, "ok");
  } catch (e) { notify(e.message); }
}
let overwriteName = null;
async function save(e) {
  e.preventDefault();
  const d = $("d-save"), err = d.querySelector(".error"), name = $("s-name").value.trim();
  try {
    const r = await apiJson("/api/save", {name, parameters: P, overwrite: overwriteName === name});
    d.close();
    names[ab] = r.name;
    await listPresets();
    markModified(false);
    notify("Saved to " + r.file, "ok");
  } catch (x) {
    if (x.exists) { overwriteName = name; $("s-ok").textContent = "Overwrite"; }
    err.textContent = x.message;
  }
}

let overwrite = null, exporting = false;
const content = () => document.querySelector("[name=e-content]:checked").value;
function estimate() {
  const first = +$("e-first").value, a = +$("e-last").value, step = +$("e-step").value, fs = +$("e-fs").value;
  const render = content() === "final_audio";
  $("e-levels").disabled = !render;
  $("e-ok").textContent = "Export"; overwrite = null;
  $("d-export_bank").querySelector(".error").textContent = "";
  let sec = 0, n = 0, missing = false;
  for (let m = first; m <= a; m += step) {
    const b = active?.note.get(m)?.buffer;
    if (b) sec += b.duration; else missing = true;
    n++;
  }
  if (a < first) { $("e-estimate").textContent = "The last key must be at least as high as the first."; return; }
  const layers = render ? +$("e-levels").value : 1, mb = sec * fs * 4 * (render ? 2 : 1) * layers / 1048576;
  $("e-estimate").textContent = `${n * layers} ${n * layers === 1 ? "sound" : "sounds"}` +
    (missing ? "" : `, about ${formatNumber(mb)} MB`) + ". 32-bit floating point.";
}
async function exportBank() {
  const d = $("d-export_bank"), err = d.querySelector(".error"), result = d.querySelector(".result"), progress = $("e-progress");
  if (exporting) { api("/api/cancel", {}); return; }
  err.textContent = result.textContent = "";
  const name = $("e-name").value.trim();
  try {
    await api("/api/export_bank", {name, content: content(), first: +$("e-first").value, last: +$("e-last").value,
      step: +$("e-step").value, levels: +$("e-levels").value, fs: +$("e-fs").value,
      threshold: +$("e-threshold").value, parameters: P, overwrite: overwrite === name});
    exporting = true;
    progress.hidden = false; progress.value = 0;
    $("e-ok").textContent = "Stop";
    let r;
    do {
      await new Promise(ok => setTimeout(ok, 250));
      r = await apiJson("/api/export_status");
      if (r.total) progress.value = r.completed / r.total;
    } while (r.status === "running");
    if (r.status === "complete") result.textContent = `Exported ${r.regions} sounds, ${formatNumber(r.mib)} MB. Saved to ${r.file}`;
    else if (r.status === "cancelled") err.textContent = "Export cancelled. No file was created.";
    else err.textContent = r.message;
    $("e-ok").textContent = "Export"; overwrite = null;
  } catch (e) {
    err.textContent = e instanceof TypeError ? "The lab is not responding." : e.message;
    $("e-ok").textContent = "Export";
    if (e.exists) { overwrite = name; $("e-ok").textContent = "Overwrite"; }
  }
  exporting = false;
  progress.hidden = true;
}

async function start() {
  buildKeyboard();
  changeOctave(0);
  const d = await apiJson("/api/schema");
  if (d.performance?.banks) return chooseBank(d.performance);
  if (d.performance) {
    player = performanceKeyboard(d.performance);
    midi.controller = (cc, value) => {
      // CC7 reaches unity. Reserve positive boost for deliberate UI edits.
      if (cc === 7) return player.volume(value ? Math.round(-48 + 48 * value / 127) : -49);
      if (cc === 121) $("pedal").checked = false;
      else {
        releaseNotes();
        for (const m of held.keys()) releaseKey(m);
      }
      player.send([176, cc, value]);
    };
    startMidi();
    return;
  }
  schema = Object.fromEntries(d.parameters.map(p => [p.id, p]));
  factory = d.factory;
  LEVEL = d.level; CENTERS = d.centers;
  engine = d.engine ?? 2;
  if (engine === 3) {
    document.title = "Corda | Engine 3 preview";
    document.querySelector(".identity h1 span").textContent = "Engine 3 preview";
  }
  P = Object.fromEntries(d.parameters.map(p => [p.id, p.value]));
  memories[0] = P; memories[1] = {...P};
  startAudio();
  for (const s of d.parameters) {
    const c = s.choices ? segments(s) : knob(s, () => P[s.id], v => change(s.id, v));
    document.querySelector(`[data-slot="${s.id}"]`).append(c.row);
    c.show();
    controls.set(s.id, c);
  }
  $("master").append(knob({id: "volume", name: "Volume", min: 0, max: 100, value: 60, unit: "%",
    help_text: "Monitor gain only. Exports keep their calibrated levels."},
    () => volume * 100, v => { volume = v / 100; output.gain.setTargetAtTime(volume, ctx.currentTime, .02); }).row);
  await listPresets();
  markModified(false);
  $("cancel").disabled = $("redo").disabled = true;

  $("preset").addEventListener("change", choosePreset);
  $("cancel").onclick = () => navigate(undoStack, redoStack);
  $("redo").onclick = () => navigate(redoStack, undoStack);
  document.querySelectorAll("[name=ab]").forEach(r => r.addEventListener("change", () => {
    ab = +r.value;
    lastChange = {};
    showAll(memories[ab]);
    markModified(modified[ab]);
    $("copy").textContent = ab ? "B → A" : "A → B";
    afterChange(true);
  }));
  $("copy").onclick = () => {
    const other = 1 - ab;
    undoStack[other].push({p: {...memories[other]}, name: names[other], mod: modified[other]});
    memories[other] = {...P}; names[other] = names[ab]; modified[other] = modified[ab];
    notify(`Copied to ${other ? "B" : "A"}. Now edit ${ab ? "B" : "A"} to compare.`, "ok");
  };
  $("mute").onclick = () => { stopPreview(); silence(); };
  $("pedal").onchange = changePedal;
  $("oct-down").onclick = () => changeOctave(-1);
  $("oct-up").onclick = () => changeOctave(1);
  startMidi();
  $("open").onclick = () => $("file").click();
  $("file").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) openFile(f); };

  $("save").onclick = () => {
    overwriteName = null;
    $("s-ok").textContent = "Save";
    $("d-save").querySelector(".error").textContent = "";
    $("s-name").value = names[ab];
    $("d-save").showModal(); $("s-name").select();
  };
  $("s-name").oninput = () => { $("s-ok").textContent = "Save"; overwriteName = null; };
  $("d-save").querySelector("form").addEventListener("submit", save);
  document.querySelector("[data-close]").onclick = () => $("d-save").close();
  for (const s of ["e-first", "e-last"]) for (let m = NMIN; m <= NMAX; m++) $(s).append(new Option(noteName(m), m));
  $("e-last").value = NMAX;
  $("d-export_bank").addEventListener("input", estimate);
  $("d-export_bank").querySelector("form").addEventListener("submit", e => { e.preventDefault(); if (!exporting) exportBank(); });
  $("export_bank").onclick = () => {
    if (!exporting) { $("e-name").value = names[ab]; $("d-export_bank").querySelector(".result").textContent = ""; estimate(); }
    $("d-export_bank").showModal();
  };
  $("e-close").onclick = () => $("d-export_bank").close();
  $("e-ok").onclick = exportBank;
  addEventListener("beforeunload", e => { if (modified.some(Boolean)) e.preventDefault(); });
  new ResizeObserver(debounce(redraw, 60)).observe(document.querySelector("main"));
  redraw();
  recalculate();
}
start().catch(e => { setStatus("Error", "error"); notify(e.message); });
