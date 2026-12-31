"use strict";

// Keep one request in flight. Batch chords and never replay uncertain notes.
function performanceKeyboard(info) {
  const endpoint = "/api/performance";
  let owner = null, sequence, busy = false, pending = [], reset = false;
  const connect = $("connect-player");
  const clear = () => {
    held.clear();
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
    clear();
    pending = [];
    reset = false;
    connect.hidden = false;
    setStatus("Disconnected", "error");
    notify(message, "error");
  }
  async function flush(heartbeat = false) {
    if (!owner || busy || !(reset || pending.length || heartbeat)) return;
    busy = true;
    const session = owner;
    const action = reset ? "panic" : pending.length ? "play" : "heartbeat";
    const body = {action, owner, sequence: sequence++};
    if (reset) reset = false;
    else if (pending.length) body.messages = pending.splice(0, 64);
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
  return {send, panic, connected: () => !!owner};
}
