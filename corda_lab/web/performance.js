"use strict";

function bankSummary(item) {
  const range = noteName(item.low) + (item.high === item.low ? "" : "–" + noteName(item.high));
  const keys = item.keys === 1 ? "1 key" : item.keys + " keys";
  const regions = item.regions === 1 ? "1 region" : item.regions + " regions";
  return [range, keys, regions, "48 kHz"].join("  ·  ");
}

function chooseBank(info) {
  document.body.classList.add("performance", "choosing");
  document.title = "Corda | Instruments";
  document.querySelector(".identity h1 span").textContent = "Performance";
  $("bank-picker").hidden = false;
  $("picker-engine").textContent = info.backend === "null" ? "Silent test" : info.backend;
  setStatus("Stopped", "waiting");
  const list = $("bank-list"), load = $("load-bank"), refresh = $("refresh-banks");
  for (const item of info.banks) list.append(new Option(item.name + " · " + item.source, item.id));
  list.value = info.selected;
  list.onchange = () => {
    const item = info.banks.find(row => row.id === list.value);
    $("bank-summary").textContent = bankSummary(item);
    $("bank-hint").textContent = item.prepare
      ? "First use prepares this instrument locally. This may take a moment."
      : "The bank will be verified before playback starts.";
    notify();
  };
  list.onchange();
  $("bank-warning").textContent = [
    info.missing ? "Previous bank unavailable. Warm Grand selected." : "",
    info.skipped ? info.skipped + " incompatible or unreadable file(s) skipped. Export 48 kHz impulse banks from Lab." : ""
  ].filter(Boolean).join(" ");
  refresh.onclick = () => location.reload();
  load.onclick = async () => {
    load.disabled = list.disabled = refresh.disabled = true;
    setStatus("Loading…", "waiting");
    notify("Preparing instrument…");
    try {
      await apiJson("/api/performance", {action: "load", id: list.value});
      location.reload();
    } catch (e) {
      load.disabled = list.disabled = refresh.disabled = false;
      setStatus("Stopped", "error");
      notify(e.message, "error");
    }
  };
}

// Meter reads have no control sequence and cannot renew a keyboard lease.
function outputMeter(endpoint, currentOwner) {
  const panel = $("output-peaks");
  const rows = {
    left: [$("peak-left"), $("now-left"), $("max-left")],
    right: [$("peak-right"), $("now-right"), $("max-right")],
    reduction: [$("peak-reduction"), $("now-reduction"), $("max-reduction")]
  };
  const fields = Object.keys(rows);
  let maxima = {}, pending = false, last = 0, timer = null, generation = 0;

  function reset() {
    generation++;  // Ignore any read started before Reset peaks.
    maxima = {};
    for (const key of fields) rows[key][2].textContent = "—";
  }
  function blank(label) {
    $("peak-state").textContent = label;
    for (const key of fields) {
      rows[key][0].style.width = "0%";
      rows[key][1].textContent = "—";
    }
  }
  function draw(levels) {
    const format = value => value === -Infinity ? "−∞" : value.toFixed(1);
    $("peak-state").textContent = levels.reduction > 0 ? "Limiting" : "Live";
    for (const key of fields) {
      const value = levels[key] ?? -Infinity;
      const ratio = key === "reduction" ? value / 12 : (60 + value) / 60;
      rows[key][0].style.width = 100 * Math.max(0, Math.min(1, ratio)) + "%";
      rows[key][1].textContent = format(value);
      maxima[key] = Math.max(maxima[key] ?? -Infinity, value);
      rows[key][2].textContent = format(maxima[key]);
    }
  }
  async function poll() {
    const owner = currentOwner(), epoch = generation;
    if (!owner || pending) return;
    pending = true;
    try {
      const result = await apiJson(endpoint, {action: "meter", owner}, AbortSignal.timeout(600));
      if (epoch !== generation || owner !== currentOwner()) return;
      if (result.levels) {
        last = performance.now();
        draw(result.levels);
      } else if (performance.now() - last > 500) blank("Unavailable");
    } catch {
      if (epoch === generation) blank("Unavailable");
    } finally { pending = false; }
  }
  function stop() {
    if (timer !== null) clearInterval(timer);
    timer = null;
    reset();
    blank("Offline");
  }
  function start() {
    stop();
    panel.hidden = false;
    last = performance.now();
    blank("Waiting");
    timer = setInterval(poll, 100);
  }
  $("reset-peaks").onclick = reset;
  return {start, stop};
}

// Keep one control request in flight. Batch chords and never replay uncertain notes.
function performanceKeyboard(info) {
  const endpoint = "/api/performance";
  let owner = null, sequence, busy = false, pending = [], reset = false;
  let meter = null;
  const connect = $("connect-player");
  const level = $("output-level");
  const stop = $("stop-bank");
  if (info.instance) {
    stop.hidden = false;
    $("active-bank").hidden = false;
    $("active-bank").textContent = bankSummary(info.details);
    stop.onclick = async () => {
      if (!owner) return;
      const session = owner;
      owner = null;
      meter?.stop();
      pending = [];
      clear();
      stop.disabled = true;
      setStatus("Stopping…", "waiting");
      try {
        await apiJson(endpoint, {action: "stop", owner: session});
        location.reload();
      } catch (e) {
        disconnect(e.message);
      }
    };
  }
  let nextGain = null;
  const probes = {bass: [36], middle: [60], high: [84],
    chord: [36, 43, 48, 52, 55, 60]};
  let trial = null;
  function finishTrial() {
    if (!trial) return;
    clearTimeout(trial.timer);
    trial.button.classList.remove("sounding");
    // A real key may already have retriggered the same pitch.
    for (const [m, token] of trial.tokens) {
      if (token && held.get(m) === token) releaseKey(m);
    }
    trial = null;
  }
  function enableTrials(enabled) {
    for (const name of Object.keys(probes)) $(name + "-test").disabled = !enabled;
  }
  for (const [name, pitches] of Object.entries(probes)) {
    const button = $(name + "-test");
    button.onclick = () => {
      if (!owner) return;
      finishTrial();
      const tokens = new Map();
      for (const m of pitches) {
        if (held.has(m)) continue;
        press(m, Number($("velocity").value) / 127, true);
        tokens.set(m, held.get(m));
      }
      if (!tokens.size) return;
      button.classList.add("sounding");
      trial = {button, tokens, timer: setTimeout(finishTrial, 700)};
    };
  }
  for (const [name, velocity] of Object.entries({soft: 40, medium: 86, hard: 127})) {
    $(name + "-test").onclick = () => {
      $("velocity").value = velocity;
      $("velocity").oninput();
    };
  }
  function showLevel(db) {
    level.value = db;
    const label = db < -48 ? "Mute" : (db > 0 ? "+" : "") + db + " dB";
    $("level-db").textContent = label;
    level.setAttribute("aria-valuetext", label);
  }
  function volume(db) {
    if (!owner) return;
    showLevel(db);
    nextGain = db < -48 ? 0 : 10 ** (db / 20);
    queueMicrotask(() => flush());
  }
  level.oninput = () => volume(Number(level.value));
  $("unity").onclick = () => volume(0);
  const clear = () => {
    held.clear();
    finishTrial();
    pressed.clear();
    midi.note.clear();
    $("pedal").checked = false;
    for (const key of keys.values()) key.classList.remove("held");
    display();
  };
  function display() {
    $("notes").textContent = [...held.keys()].map(noteName).join("  ") || "—";
    $("readyCount").textContent = held.size ? held.size + " held" : "";
  }
  function disconnect(message) {
    if (owner) {
      fetch(endpoint, {method: "POST", keepalive: true,
        headers: {"X-Corda": "1", "Content-Type": "application/json"},
        body: JSON.stringify({action: "disconnect", owner})}).catch(() => {});
    }
    owner = null;
    meter?.stop();
    nextGain = null;
    stop.disabled = true;
    enableTrials(false);
    level.disabled = $("unity").disabled = true;
    clear();
    pending = [];
    reset = false;
    connect.hidden = false;
    setStatus("Disconnected", "error");
    notify(message, "error");
  }
  async function flush(heartbeat = false) {
    if (!owner || busy || !(reset || nextGain !== null || pending.length || heartbeat)) return;
    busy = true;
    const session = owner;
    const action = reset ? "panic" : pending.length ? "play" :
      nextGain !== null ? "volume" : "heartbeat";
    const body = {action, owner, sequence: sequence++};
    if (reset) reset = false;
    else if (pending.length) body.messages = pending.splice(0, 64);
    else if (action === "volume") {
      body.gain = nextGain;
      nextGain = null;
    }
    try {
      await apiJson(endpoint, body, AbortSignal.timeout(2000));
    } catch (e) {
      if (session === owner) disconnect(e.message);
    } finally {
      busy = false;
      flush();
    }
  }
  function send(message) {
    if (!owner) return;
    if (pending.length >= 128) return panic();
    pending.push(message);
    queueMicrotask(flush);
    display();
  }
  function panic() {
    clear();
    pending = [];
    reset = !!owner;
    flush();
  }
  async function open() {
    connect.disabled = true;
    try {
      const result = await apiJson(endpoint, {action: "connect", instance: info.instance}, AbortSignal.timeout(2500));
      owner = result.owner;
      if (result.meter) {
        meter ??= outputMeter(endpoint, () => owner);
        meter.start();
      }
      showLevel(result.gain > 0 ? Math.round(20 * Math.log10(result.gain)) : -49);
      stop.disabled = false;
      enableTrials(true);
      level.disabled = $("unity").disabled = false;
      sequence = 1;
      connect.hidden = true;
      setStatus("Connected", "ready");
      notify(info.details?.unsaved ? "Could not remember the selected bank." : "");
      clear();
    } catch (e) {
      disconnect(e.message);
    } finally { connect.disabled = false; }
  }
  document.body.classList.add("performance");
  document.title = "Corda | Performance";
  document.querySelector(".identity h1 span").textContent = "Performance";
  $("player").hidden = false;
  $("bank-name").textContent = info.bank;
  $("backend").textContent = (info.backend === "null" ? "Silent test" : info.backend)
    + "  ·  " + (info.rate / 1000) + " kHz  ·  Stereo";
  $("preview").parentElement.hidden = true;
  $("velocity").oninput = () => {
    P.force = Number($("velocity").value) * 100 / 127;
    $("strength").textContent = $("velocity").value;
  };
  $("velocity").oninput();
  $("mute").onclick = panic;
  $("pedal").onchange = changePedal;
  $("oct-down").onclick = () => changeOctave(-1);
  $("oct-up").onclick = () => changeOctave(1);
  connect.onclick = info.instance ? () => location.reload() : open;
  for (const key of keys.values()) key.classList.remove("waiting");
  addEventListener("pagehide", () => disconnect("Reconnect to play."));
  addEventListener("blur", panic);
  setInterval(() => flush(true), 750);
  open();
  return {send, panic, volume, connected: () => !!owner};
}
