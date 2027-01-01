"use strict";

// Keep one request in flight. Batch chords and never replay uncertain notes.
function performanceKeyboard(info) {
  const endpoint = "/api/performance";
  let owner = null, sequence, busy = false, pending = [], reset = false;
  const connect = $("connect-player");
  const level = $("output-level");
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
        press(m, Number($("velocity").value) / 127);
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
    nextGain = null;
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
      const result = await apiJson(endpoint, {action: "connect"}, AbortSignal.timeout(2500));
      owner = result.owner;
      showLevel(result.gain > 0 ? Math.round(20 * Math.log10(result.gain)) : -49);
      enableTrials(true);
      level.disabled = $("unity").disabled = false;
      sequence = 1;
      connect.hidden = true;
      setStatus("Connected", "ready");
      notify();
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
  connect.onclick = open;
  for (const key of keys.values()) key.classList.remove("waiting");
  addEventListener("pagehide", () => disconnect("Reconnect to play."));
  addEventListener("blur", panic);
  setInterval(() => flush(true), 750);
  open();
  return {send, panic, volume, connected: () => !!owner};
}
