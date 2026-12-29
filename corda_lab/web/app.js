"use strict";
// Corda: interfaccia. La fisica e' in motore.py; qui restano controlli,
// audio e grafici. La forma del colpo e' calcolata in entrambi i posti:
// eccitazione() deve restare identica a quella di motore.py.
const $ = id => document.getElementById(id);
const FS = 48000, NMIN = 21, NMAX = 108, RIF = 60;
const NOMI = ["Do", "Do#", "Re", "Re#", "Mi", "Fa", "Fa#", "Sol", "Sol#", "La", "La#", "Si"];
const nomeNota = m => NOMI[m % 12] + (Math.floor(m / 12) - 1);
const posNota = m => (m - NMIN) / (NMAX - NMIN);
const limita = (v, a, b) => Math.min(b, Math.max(a, v));
const el = (tag, testo, classe) => {
  const e = document.createElement(tag);
  if (testo !== undefined) e.textContent = testo;
  if (classe) e.className = classe;
  return e;
};
const ritarda = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };
const numero = (v, cifre = 3) => {
  const d = v === 0 ? 0 : limita(cifre - 1 - Math.floor(Math.log10(Math.abs(v))), 0, 3);
  return Number(v.toFixed(d)).toLocaleString("it-IT", {maximumFractionDigits: 3, useGrouping: false});
};

let schema = {}, fabbrica = [], LIVELLO, CENTRI, engine = 2;
let P = {};                                  // parametri attivi
const memorie = [null, null], nomi = ["Gran coda", "Gran coda"], modificate = [false, false];
let ab = 0;
const controlli = new Map();

async function api(via, corpo, segnale) {
  const r = await fetch(via, corpo === undefined ? {signal: segnale} : {
    method: "POST", signal: segnale, body: JSON.stringify(corpo),
    headers: {"Content-Type": "application/json", "X-Corda": "1"}});
  if (!r.ok) {
    const e = await r.json().catch(() => ({errore: "Errore " + r.status}));
    throw Object.assign(new Error(e.errore), {stato: r.status, esiste: e.esiste});
  }
  return r;
}
const apiJson = async (...a) => (await api(...a)).json();

function avvisa(testo = "", tipo = "") {
  $("avviso").textContent = testo;
  $("avviso").dataset.tipo = tipo;
}
function stato(testo, modo) {
  $("stato").textContent = testo;
  $("stato").parentElement.dataset.modo = modo;
}

/* ---------- Audio ---------- */
let ctx, uscita, volume = 0.6;
const strumenti = new Map();                 // id -> {note, corpo, nodo, ...}
let attivo = null, voci = [], ultima = null, ultimaForza = null;

function avviaAudio() {
  ctx = new AudioContext({sampleRate: FS, latencyHint: "interactive"});
  for (const t of ["pointerdown", "keydown"]) addEventListener(t, () => {
    if (ctx.state === "running") return;
    ctx.resume();
    if ($("avviso").textContent.startsWith("Fai un clic")) avvisa();
  }, true);
  uscita = ctx.createGain();
  uscita.gain.value = volume;
  // Protezione: lineare fino a 0,8, poi satura dolcemente. Solo in ascolto.
  const pre = ctx.createGain(), curva = ctx.createWaveShaper(), n = 16385;
  pre.gain.value = 1 / 8;
  curva.curve = Float32Array.from({length: n}, (_, i) => {
    const x = 8 * (2 * i / (n - 1) - 1), a = Math.abs(x);
    return Math.sign(x) * (a <= 0.8 ? a : 0.8 + 0.2 * Math.tanh((a - 0.8) / 0.2));
  });
  const an = ctx.createAnalyser();
  an.fftSize = 2048;
  uscita.connect(pre).connect(curva).connect(ctx.destination);
  uscita.connect(an);
  const dati = new Float32Array(an.fftSize), m = $("meter");
  let pieno = 0;
  (function misura() {
    an.getFloatTimeDomainData(dati);
    let picco = 0;
    for (const v of dati) picco = Math.max(picco, Math.abs(v));
    if (picco > 0.8) pieno = performance.now();
    m.style.height = limita(100 + 20 * Math.log10(picco + 1e-6) * 100 / 50, 0, 100) + "%";
    m.toggleAttribute("data-alto", performance.now() - pieno < 900);
    requestAnimationFrame(misura);
  })();
}

// Vedi motore.eccitazione
function eccitazione(p, midi, forza) {
  const x = posNota(midi);
  const durata = p.contatto_bassi ** (1 - x) * p.contatto_acuti ** x * 1e-3 * p.dinamica ** (1 - 2 * forza);
  let n = Math.max(4, Math.floor(durata * FS + 0.5));
  let h;
  if (p.ecc_tipo === "impulso") h = [0.6];
  else if (p.ecc_tipo === "martelletto")
    h = Array.from({length: n}, (_, i) => Math.sin(Math.PI * i / n) ** p.forma / n);
  else {
    const tau = 0.02 * FS, w = 2 * Math.PI * p.la4 * 2 ** ((midi - 69) / 12) / FS;
    if (engine === 3) {
      const cycles = durata * (p.la4 * 2 ** ((midi - 69) / 12));
      n = Math.max(4, durata * FS / (1 + (2 * cycles) ** 4) ** 0.25);
    }
    h = Array.from({length: Math.ceil(n) + Math.floor(6 * tau)}, (_, i) =>
      (i < n ? (1 - Math.cos(Math.PI * i / n)) / 2 : 1) * Math.exp(-i / tau));
    let re = 0, im = 0;
    h.forEach((v, i) => { re += v * Math.cos(w * i); im -= v * Math.sin(w * i); });
    const floor = engine === 3 ? 0.25 / Math.abs(Math.sin(w / 2)) : 0;
    const g = 0.6 / Math.max(Math.hypot(re, im), floor);
    h = h.map(v => v * g);
  }
  if (p.taglio < 20000) {
    const s = Math.SQRT2 / (2 * Math.PI * p.taglio) * FS, m = Math.ceil(4 * s);
    const g = Array.from({length: 2 * m + 1}, (_, i) => Math.exp(-0.5 * ((i - m) / s) ** 2));
    const somma = g.reduce((a, b) => a + b, 0), y = new Float64Array(h.length + 2 * m);
    h.forEach((v, i) => { for (let j = 0; j < g.length; j++) y[i + j] += v * g[j] / somma; });
    h = y;
  }
  return Float32Array.from(h, v => v * (0.3 + 0.7 * forza));
}

// Volume percepito con l'eccitazione attuale: vedi motore.volume
const vociVolume = new Map();
function volumePercepito(p, midi, bande) {
  const chiave = [midi, p.ecc_tipo, p.contatto_bassi, p.contatto_acuti, p.forma, p.taglio, p.la4].join();
  let q = vociVolume.get(chiave);            // |K(f)|^2 nelle bande
  if (!q) {
    const k = eccitazione(p, midi, 0.5);
    q = CENTRI.map(f => {
      const c = Math.cos(2 * Math.PI * f / FS), s = Math.sin(2 * Math.PI * f / FS);
      let re = 0, im = 0, x = 1, y = 0;
      for (const v of k) {
        re += v * x; im += v * y;
        const t = x * c - y * s; y = x * s + y * c; x = t;
      }
      return re * re + im * im;
    });
    if (vociVolume.size > 500) vociVolume.clear();
    vociVolume.set(chiave, q);
  }
  let e = 0;
  bande.forEach((b, i) => { e += b * q[i]; });
  return Math.sqrt(e);
}
function guadagno(p, midi, nota) {           // vedi motore.guadagno
  const v = volumePercepito(p, midi, nota.bande), v0 = volumePercepito(p, RIF, nota.riferimento);
  const x = posNota(midi) - posNota(RIF);
  return LIVELLO / v0 * (v0 / v) ** (p.uniforma / 100) * 10 ** (p.pendenza * x / 20);
}

let piega = 0;                               // pitch bend, in centesimi
function piegaNote(ct) {
  piega = ct;
  for (const v of voci) v.src.detune.setTargetAtTime(ct, ctx.currentTime, .005);
}

function suona(midi, forza, s = attivo) {
  const nota = s?.note.get(midi);
  if (!nota || !s.nodo) return null;
  if (ctx.state !== "running") {
    // Il MIDI da solo non basta al browser per concedere l'audio
    if (navigator.userActivation && !navigator.userActivation.hasBeenActive) {
      avvisa("Fai un clic sulla pagina per attivare l'audio.");
      return null;
    }
    ctx.resume();
  }
  for (const v of voci) if (v.midi === midi && !v.spenta) spegni(v, 0.12);
  const src = ctx.createBufferSource(), colpo = ctx.createConvolver(), g = ctx.createGain();
  src.buffer = nota.buffer;
  src.detune.value = piega;
  const k = eccitazione(P, midi, forza), kb = ctx.createBuffer(1, k.length, FS);
  kb.copyToChannel(k, 0);
  colpo.normalize = false;
  colpo.buffer = kb;
  g.gain.value = guadagno(P, midi, nota);
  src.connect(colpo).connect(g).connect(s.nodo);
  src.start();
  const v = {midi, src, g, colpo, spenta: false};
  src.onended = () => {
    voci = voci.filter(x => x !== v);
    setTimeout(() => { colpo.disconnect(); g.disconnect(); }, 400);
  };
  voci.push(v);
  if (voci.length > 40) spegni(voci.find(x => !x.spenta) ?? voci[0], 0.05);
  return v;
}
function spegni(v, t60 = P.rilascio) {
  if (v.spenta) return;
  v.spenta = true;
  const t = ctx.currentTime;
  v.g.gain.setTargetAtTime(0, t, t60 / 6.91);
  v.src.stop(t + 1.6 * t60 + 0.02);
}
function silenzio() {
  tenute.clear();
  for (const v of voci) { v.spenta = false; spegni(v, 0.02); }
  // Interrompe anche la risonanza della tavola
  for (const s of strumenti.values()) if (s.corpo) collegaCorpo(s);
  document.querySelectorAll(".key.held").forEach(k => k.classList.remove("held"));
}
function collegaCorpo(s) {
  s.nodo?.disconnect();
  if (s.corpo.attiva) {
    s.nodo = ctx.createConvolver();
    s.nodo.normalize = false;
    s.nodo.buffer = s.corpo.buffer;
  } else s.nodo = ctx.createGain();
  s.nodo.connect(uscita);
}

/* ---------- Calcolo delle note ---------- */
let giro = 0, interrompi = null, centro = RIF;
const attese = new Map();                    // midi -> funzioni in attesa

async function leggiAudio(risposta) {
  const b = await risposta.arrayBuffer(), n = new DataView(b).getUint32(0, true);
  const info = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n)));
  return [info, new Float32Array(b, 4 + n)];
}

async function ricalcola() {
  const mio = ++giro;
  interrompi?.abort();
  interrompi = new AbortController();
  const segnale = interrompi.signal;
  stato("Calcolo…", "attesa");
  try {
    const r = await apiJson("/api/prepara", {parametri: P, fs: FS}, segnale);
    if (mio !== giro) return;
    let s = strumenti.get(r.id);
    if (!s) {
      s = {id: r.id, note: new Map(), corde: r.corde};
      strumenti.set(r.id, s);
    } else { strumenti.delete(r.id); strumenti.set(r.id, s); }
    attivo = s;
    disegnaCorda();
    if (s.note.get(ultima ?? RIF)) chiediAnalisi();
    for (const [id, x] of strumenti) {       // conserva gli ultimi tre
      if (strumenti.size <= 3) break;
      strumenti.delete(id);
      setTimeout(() => x.nodo?.disconnect(), 8000);
    }
    aggiornaTasti();
    if (!s.corpo) {
      const [info, dati] = await leggiAudio(await api("/api/tavola?id=" + s.id, undefined, segnale));
      if (mio !== giro) return;
      const buffer = ctx.createBuffer(2, info.frame, FS);
      buffer.copyToChannel(dati.subarray(0, info.frame), 0);
      buffer.copyToChannel(dati.subarray(info.frame), 1);
      s.corpo = {...info, buffer};
      collegaCorpo(s);
    }
    disegnaTavola();
    const lavoratori = Array.from({length: 3}, async () => {
      while (mio === giro) {
        const m = prossima(s);
        if (m === null) return;
        s.note.set(m, null);
        try {
          const [info, dati] = await leggiAudio(await api(`/api/nota?id=${s.id}&m=${m}`, undefined, segnale));
          const buffer = ctx.createBuffer(1, dati.length, FS);
          buffer.copyToChannel(dati, 0);
          s.note.set(m, {buffer, ...info});
        } catch (e) { s.note.delete(m); throw e; }
        if (mio === giro) notaPronta(m);
      }
    });
    await Promise.all(lavoratori);
    if (mio === giro) stato("Pronto · 88 note", "pronto");
  } catch (e) {
    if (e.name === "AbortError" || mio !== giro || e.stato === 409) return;
    stato("Errore", "errore");
    avvisa(e instanceof TypeError ? "Il programma non risponde: controlla che sia ancora attivo nel terminale." : e.message);
  }
}
function prossima(s) {
  for (const m of attese.keys()) if (!s.note.has(m)) return m;
  for (let d = 0; d <= 88; d++)
    for (const m of [centro + d, centro - d])
      if (m >= NMIN && m <= NMAX && !s.note.has(m)) return m;
  return null;
}
function notaPronta(m) {
  tasti.get(m).classList.remove("attesa");
  const n = [...attivo.note.values()].filter(Boolean).length;
  stato(`Calcolo ${n} / 88`, "attesa");
  const coda = attese.get(m);
  attese.delete(m);
  coda?.forEach(f => f());
  if (m === (ultima ?? RIF)) chiediAnalisi();
}
function quandoPronta(m) {
  if (attivo?.note.get(m)) return Promise.resolve();
  return new Promise(ok => attese.set(m, [...(attese.get(m) ?? []), ok]));
}
function aggiornaTasti() {
  for (const [m, k] of tasti) k.classList.toggle("attesa", !attivo?.note.get(m));
}
const ricalcolaPresto = ritarda(ricalcola, 200);

/* ---------- Esecuzione ---------- */
const tenute = new Map();                    // midi -> {voce, giu}
const pedale = () => $("pedale").checked;

async function premi(m, forza = P.forza / 100) {
  if (tenute.get(m)?.giu) return;
  const t = {giu: true, voce: null};
  tenute.set(m, t);
  tasti.get(m).classList.add("held");
  ultima = centro = m;
  ultimaForza = forza;
  ctx.resume();
  const pronta = attivo?.note.get(m);
  if (!pronta) await quandoPronta(m);
  fermaRiascolto();
  t.voce = suona(m, forza);
  if (!t.giu && !pedale() && t.voce) setTimeout(() => smorza(m, t), 150);
  requestAnimationFrame(() => { disegnaColpo(); disegnaCorda(); });
  if (pronta) chiediAnalisi();
}
function rilascia(m) {
  const t = tenute.get(m);
  if (!t?.giu) return;
  t.giu = false;
  tasti.get(m).classList.remove("held");
  if (!pedale()) smorza(m, t);
}
function smorza(m, t) {
  if (t.giu || !t.voce) return;
  if (m < P.senza_smorzatore) spegni(t.voce);
  if (tenute.get(m) === t) tenute.delete(m);
}
function cambiaPedale() {
  if (!pedale()) for (const [m, t] of [...tenute]) smorza(m, t);
}

let vociRiascolto = null, timerRiascolto;
function fermaRiascolto() {
  clearTimeout(timerRiascolto);
  if (vociRiascolto) spegni(vociRiascolto, 0.1);
  vociRiascolto = null;
}
const riascolta = ritarda(async () => {
  if (!$("riascolta").checked || ultima === null || [...tenute.values()].some(t => t.giu)) return;
  const m = ultima, g = giro;
  await quandoPronta(m);
  if (g !== giro) return;
  fermaRiascolto();
  vociRiascolto = suona(m, P.forza / 100);
  timerRiascolto = setTimeout(fermaRiascolto, 2600);
}, 260);

/* ---------- Parametri e controlli ---------- */
const versoPos = (s, v) => s.log ? Math.log(v / s.min) / Math.log(s.max / s.min)
  : ((v - s.min) / (s.max - s.min)) ** (1 / (s.esponente ?? 1));
const daPos = (s, x) => {
  let v = s.log ? s.min * (s.max / s.min) ** x : s.min + (s.max - s.min) * x ** (s.esponente ?? 1);
  if (s.passo === 1) v = Math.round(v);
  return limita(Number(v.toPrecision(4)), s.min, s.max);
};

function manopola(s, leggi, scrivi) {
  const riga = el("div", undefined, "control numeric"), id = "c-" + s.id;
  const etichetta = el("label", s.nome), w = el("div", undefined, "knob"), sl = el("input");
  const testo = el("input"), valore = el("div", undefined, "value");
  etichetta.htmlFor = id;
  sl.type = "range"; sl.min = 0; sl.max = 1000; sl.step = "any"; sl.id = id;
  riga.title = s.aiuto || "";
  testo.type = "text"; testo.inputMode = "decimal"; testo.autocomplete = "off";
  testo.setAttribute("aria-label", s.nome + ", valore" + (s.unita ? " in " + s.unita : ""));
  const unita = el("span", s.unita, "unit");
  function mostra() {
    const v = leggi(), x = limita(versoPos(s, v), 0, 1);
    sl.value = x * 1000;
    w.style.setProperty("--sweep", x * 270 + "deg");
    w.style.setProperty("--angle", -135 + x * 270 + "deg");
    testo.value = numero(v, v >= 1000 ? 5 : 3);
    testo.style.setProperty("--ch", testo.value.length + 1 + "ch");
    if (s.unita === "nota") unita.textContent = v > NMAX ? "mai" : nomeNota(v);
    sl.setAttribute("aria-valuetext", testo.value + " " + unita.textContent);
  }
  const imposta = x => { const v = daPos(s, limita(x, 0, 1)); if (v !== leggi()) scrivi(v); mostra(); };
  let trascina = null;
  sl.addEventListener("pointerdown", e => {
    if (e.button) return;
    e.preventDefault(); sl.focus(); sl.setPointerCapture(e.pointerId);
    trascina = {y: e.clientY, x: versoPos(s, leggi())};
  });
  sl.addEventListener("pointermove", e => {
    if (!trascina) return;
    trascina.x = limita(trascina.x - (e.clientY - trascina.y) / (e.shiftKey ? 1600 : 190), 0, 1);
    trascina.y = e.clientY;
    imposta(trascina.x);
  });
  for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) sl.addEventListener(t, () => { trascina = null; });
  sl.addEventListener("input", () => { if (!trascina) imposta(sl.value / 1000); });
  sl.addEventListener("keydown", e => {
    const verso = {ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1}[e.key];
    if (!verso) return;
    e.preventDefault();
    if (s.passo === 1) scrivi(limita(leggi() + verso, s.min, s.max));
    else imposta(versoPos(s, leggi()) + verso * (e.shiftKey ? .002 : .02));
    mostra();
  });
  sl.addEventListener("dblclick", () => { scrivi(s.valore); mostra(); });
  testo.addEventListener("focus", () => testo.select());
  testo.addEventListener("keydown", e => { if (e.key === "Enter") testo.blur(); });
  testo.addEventListener("change", () => {
    const v = Number(testo.value.trim().replace(",", "."));
    if (testo.value.trim() && Number.isFinite(v)) {
      if (v < s.min || v > s.max) avvisa(`${s.nome}: valori tra ${numero(s.min)} e ${numero(s.max, 5)}.`);
      else avvisa();
      scrivi(limita(s.passo === 1 ? Math.round(v) : v, s.min, s.max));
    }
    mostra();
  });
  w.append(sl);
  valore.append(testo);
  if (s.unita) valore.append(unita);
  riga.append(etichetta, w, valore);
  mostra();
  return {riga, mostra};
}

function segmenti(s) {
  const riga = el("div", undefined, "control scelte"), gruppo = el("div", undefined, "segments");
  riga.title = s.aiuto || "";
  gruppo.setAttribute("role", "group");
  gruppo.setAttribute("aria-label", s.nome);
  const radio = s.scelte.map(([v, nome]) => {
    const l = el("label", undefined, "segment"), i = el("input");
    i.type = "radio"; i.name = "r-" + s.id; i.value = v;
    i.addEventListener("change", () => cambia(s.id, v));
    l.append(i, el("span", nome));
    gruppo.append(l);
    return i;
  });
  if (!["ecc_tipo", "tavola"].includes(s.id)) riga.append(el("label", s.nome));
  riga.append(gruppo);
  return {riga, mostra: () => radio.forEach(i => { i.checked = i.value === P[s.id]; })};
}

let storia = [[], []], futuro = [[], []], ultimoCambio = {};
function cambia(id, v) {
  if (P[id] === v) return;
  const ora = performance.now();
  // Un trascinamento conta come una sola modifica
  if (ultimoCambio.id !== id || ora - ultimoCambio.t > 700 || ultimoCambio.ab !== ab) ricorda();
  ultimoCambio = {id, t: ora, ab};
  P[id] = v;
  segnaModificata(true);
  dopoCambio(!schema[id].vivo);
}
function ricorda() {
  storia[ab].push({p: {...P}, nome: nomi[ab], mod: modificate[ab]});
  if (storia[ab].length > 100) storia[ab].shift();
  futuro[ab] = [];
}
function dopoCambio(ricalcolo) {
  disegnaColpo(); disegnaCorda();
  $("annulla").disabled = !storia[ab].length;
  $("ripeti").disabled = !futuro[ab].length;
  if (ricalcolo) ricalcolaPresto(); else chiediAnalisi();
  riascolta();
}
function viaggia(da, a) {
  const x = da[ab].pop();
  if (!x) return;
  a[ab].push({p: {...P}, nome: nomi[ab], mod: modificate[ab]});
  ultimoCambio = {};
  nomi[ab] = x.nome;
  mostraTutto(x.p);
  segnaModificata(x.mod);
  dopoCambio(true);
}
function mostraTutto(p) {
  P = memorie[ab] = {...p};
  for (const c of controlli.values()) c.mostra();
}
function segnaModificata(si) {
  modificate[ab] = si;
  const s = $("preset"), libera = s.querySelector("option[value='']");
  libera.textContent = nomi[ab] + (si ? " · modificata" : "");
  const v = [...s.options].find(o => o.value && o.textContent === nomi[ab]);
  s.value = !si && v ? v.value : "";
}
function carica(nome, p) {
  ricorda();
  ultimoCambio = {};
  nomi[ab] = nome;
  mostraTutto({...Object.fromEntries(Object.values(schema).map(s => [s.id, s.valore])), ...p});
  segnaModificata(false);
  dopoCambio(true);
}

/* ---------- Grafici ---------- */
const colore = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function tela(id) {
  const c = $(id), r = window.devicePixelRatio || 1, l = c.clientWidth, a = c.clientHeight;
  if (c.width !== Math.round(l * r) || c.height !== Math.round(a * r)) { c.width = Math.round(l * r); c.height = Math.round(a * r); }
  const g = c.getContext("2d");
  g.setTransform(r, 0, 0, r, 0, 0);
  g.clearRect(0, 0, l, a);
  g.font = "10px system-ui, sans-serif";
  g.lineWidth = 1;
  return [g, l, a];
}
function linea(g, punti, col, base) {
  if (!punti.length) return;
  g.beginPath();
  punti.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y));
  g.strokeStyle = col; g.lineWidth = 1.5; g.stroke();
  if (base !== undefined) {
    g.lineTo(punti.at(-1)[0], base); g.lineTo(punti[0][0], base); g.closePath();
    g.globalAlpha = .15; g.fillStyle = col; g.fill(); g.globalAlpha = 1;
  }
  g.lineWidth = 1;
}
function griglia(g, l, a, sx, basso, tacche, y, nomeX) {
  g.strokeStyle = "#2a3035"; g.fillStyle = colore("--muted");
  g.textAlign = "right"; g.textBaseline = "middle";
  for (const v of y.valori) {
    const q = y.f(v);
    g.beginPath(); g.moveTo(sx, q); g.lineTo(l - 8, q); g.stroke();
    g.fillText(v, sx - 5, q);
  }
  g.textBaseline = "alphabetic";
  tacche.forEach(([x, nome], i) => {
    g.beginPath(); g.moveTo(x, 20); g.lineTo(x, basso); g.stroke();
    g.textAlign = i === tacche.length - 1 ? "right" : i ? "center" : "left";
    g.fillText(nome, x, a - 4);
  });
}
const FREQ = [[20, "20"], [100, "100"], [1000, "1k"], [10000, "10k"]];

function disegnaColpo() {
  const m = ultima ?? RIF, f = P.forza / 100, [g, l, a] = tela("g-colpo");
  const k = eccitazione(P, m, f), ms = k.length / FS * 1000;
  let max = 0;
  for (const v of k) max = Math.max(max, v);
  // Scala in ms fissata dal contatto piu' lungo in vista, a potenze di 2
  const scala = 2 ** Math.ceil(Math.log2(Math.max(ms, 0.25)));
  const X = t => 10 + t / scala * (l - 20), base = a - 17;
  griglia(g, l, a, 10, base, [0, .25, .5, .75, 1].map(v => [X(v * scala), numero(v * scala) + (v === 1 ? " ms" : "")]), {valori: []});
  const punti = [[X(0), base]];
  const passo = Math.max(1, Math.floor(k.length / 600));
  for (let i = 0; i < k.length; i += passo) punti.push([X(i / FS * 1000), base - k[i] / max * (a - 42)]);
  punti.push([X(ms), base]);
  linea(g, punti, colore("--amber"), base);
  $("c-colpo").textContent = `Colpo su ${nomeNota(m)} · forza ${Math.round(P.forza)}%`;
}
function disegnaCorda() {
  const m = ultima ?? RIF, [g, l, a] = tela("g-corda"), x = posNota(m);
  const b = P.battuta_bassi + (P.battuta_acuti - P.battuta_bassi) * x * x;
  const sx = 24, dx = l - 24, n = attivo?.corde[m - NMIN] ?? 3, mezzo = a / 2 + 6;
  g.fillStyle = "#49525a";
  g.fillRect(sx - 5, 26, 5, a - 40); g.fillRect(dx, 26, 5, a - 40);
  const alt = Math.min(22, a * .2);
  // Sagoma iniziale della corda spinta nel punto di battuta
  for (let i = 0; i < n; i++) {
    const y = mezzo + (i - (n - 1) / 2) * 9;
    g.globalAlpha = .35;
    linea(g, [[sx, y], [dx, y]], colore("--muted"));
    g.globalAlpha = 1;
    linea(g, [[sx, y], [sx + b * (dx - sx), y - alt], [dx, y]], colore("--blue"));
  }
  const px = sx + b * (dx - sx);
  g.fillStyle = colore("--amber");
  g.beginPath(); g.arc(px, a - 12, 4, 0, 7); g.fill();
  g.textAlign = "left"; g.textBaseline = "middle";
  g.fillText(`battuta a ${numero(b)} L`, px + 9, a - 12);
  $("c-corda").textContent = `${nomeNota(m)} · ${n} ${n === 1 ? "corda" : "corde"}`;
}
function asseF(l, sx, max) { return f => sx + Math.log(f / 20) / Math.log(max / 20) * (l - sx - 8); }
function disegnaTavola() {
  const [g, l, a] = tela("g-tavola"), c = attivo?.corpo;
  $("n-modi").textContent = c ? (c.attiva ? c.modi + " modi" : "ponticello rigido") : "";
  if (!c) return;
  const X = asseF(l, 32, 12000), base = a - 17, Y = v => 22 + limita(-v, 0, 60) / 60 * (base - 22);
  griglia(g, l, a, 32, base, FREQ.map(([f, n]) => [X(f), n]), {valori: [0, -20, -40], f: Y});
  linea(g, c.f.map((f, i) => [X(f), Y(c.db[i])]), colore("--blue"), base);
}
let analisi = null;
function disegnaAnalisi() {
  const [g, l, a] = tela("g-spettro"), [h, l2, a2] = tela("g-inviluppo");
  if (!analisi) return;
  const base = a - 17, X = asseF(l, 32, 16000), Y = v => 22 + limita(-v, 0, 90) / 90 * (base - 22);
  griglia(g, l, a, 32, base, FREQ.map(([f, n]) => [X(f), n]), {valori: [0, -30, -60, -90], f: Y});
  linea(g, analisi.spettro.f.map((f, i) => [X(f), Y(analisi.spettro.db[i])]), colore("--amber"), base);
  g.fillStyle = colore("--blue"); g.textAlign = "center"; g.textBaseline = "alphabetic";
  let ultimaX = -99;
  for (const p of analisi.parziali) {
    const x = X(p.f), y = Y(p.db);
    g.beginPath(); g.arc(x, y, 2.4, 0, 7); g.fill();
    if (x - ultimaX > 14 && y - 7 > 18) { g.fillText(p.n, x, y - 6); ultimaX = x; }
  }
  const {t, db} = analisi.inviluppo, fine = Math.ceil(analisi.durata), base2 = a2 - 17;
  const X2 = v => 32 + v / fine * (l2 - 40), Y2 = v => 22 + limita(-v, 0, 90) / 90 * (base2 - 22);
  const passo = fine > 10 ? 4 : fine > 4 ? 2 : fine > 2 ? 1 : .5, tac = [];
  for (let v = 0; v <= fine; v += passo) tac.push([X2(v), numero(v) + (v + passo > fine ? " s" : "")]);
  griglia(h, l2, a2, 32, base2, tac, {valori: [0, -30, -60, -90], f: Y2});
  linea(h, t.map((v, i) => [X2(v), Y2(db[i])]), colore("--amber"), base2);
}
function mostraMisure() {
  const d = $("misure"), r = analisi;
  $("dati").textContent = `${nomeNota(r.nota)} · ${numero(r.f0, 5)} Hz`;
  const ultimaP = r.parziali.at(-1), voci = [
    ["Decadimento iniziale", r.iniziale === null ? "—" : numero(-r.iniziale) + " dB/s"],
    ["finale", r.finale === null ? "—" : numero(-r.finale) + " dB/s"],
    ["Inarmonicità B", r.B === 0 ? "0" : r.B.toExponential(1).replace(".", ",")],
    [`Parziale ${ultimaP.n}`, (ultimaP.cent > 0 ? "+" : "") + numero(ultimaP.cent) + " ct"],
    ["Lunghezza corda", numero(r.lunghezza) + " m"], ["Durata", numero(r.durata) + " s"]];
  d.replaceChildren(...voci.map(([k, v]) => { const x = el("div"); x.append(el("dt", k), el("dd", v)); return x; }));
}
let giroAnalisi = 0;
const chiediAnalisi = ritarda(async () => {
  const m = ultima ?? RIF, mio = ++giroAnalisi, s = attivo;
  if (!s?.note.get(m)) return;
  try {
    const r = await apiJson("/api/analisi", {id: s.id, nota: m, parametri: P});
    if (mio !== giroAnalisi) return;
    analisi = r;
    disegnaAnalisi(); mostraMisure();
  } catch (e) { if (e.stato !== 409 && !(e instanceof TypeError)) avvisa(e.message); }
}, 120);
const ridisegna = () => { disegnaColpo(); disegnaCorda(); disegnaTavola(); disegnaAnalisi(); };

/* ---------- Tastiera ---------- */
const tasti = new Map();
let ottava = 60;
const PC = ["KeyA", "KeyW", "KeyS", "KeyE", "KeyD", "KeyF", "KeyT", "KeyG", "KeyY", "KeyH", "KeyU", "KeyJ", "KeyK", "KeyO", "KeyL", "KeyP"];
function costruisciTastiera() {
  let bianchi = 0;
  for (let m = NMIN; m <= NMAX; m++) {
    const nero = NOMI[m % 12].includes("#"), k = el("div", undefined, "key attesa" + (nero ? " black" : ""));
    k.dataset.m = m;
    k.title = nomeNota(m);
    if (nero) k.style.setProperty("--left", `calc(100% / 52 * ${bianchi - .31})`);
    else { bianchi++; if (m % 12 === 0 || m === NMIN) k.append(el("span", nomeNota(m))); }
    tasti.set(m, k);
    $("tastiera").append(k);
  }
  const giu = new Map(), t = $("tastiera");
  const sotto = e => document.elementFromPoint(e.clientX, e.clientY)?.closest(".key");
  const forzaDa = (e, k) => {
    if (!$("tocco").checked) return P.forza / 100;
    const r = k.getBoundingClientRect();
    return limita((e.clientY - r.top) / r.height, .05, 1);
  };
  t.addEventListener("pointerdown", e => {
    const k = sotto(e);
    if (!k || e.button) return;
    e.preventDefault();
    document.activeElement?.blur();
    t.setPointerCapture(e.pointerId);
    giu.set(e.pointerId, +k.dataset.m);
    premi(+k.dataset.m, forzaDa(e, k));
  });
  t.addEventListener("pointermove", e => {
    if (!giu.has(e.pointerId)) return;
    const k = sotto(e), prima = giu.get(e.pointerId), m = k ? +k.dataset.m : null;
    if (m === prima) return;
    if (prima !== null) rilascia(prima);
    giu.set(e.pointerId, m);
    if (m !== null) premi(m, forzaDa(e, k));
  });
  const su = e => { const m = giu.get(e.pointerId); giu.delete(e.pointerId); if (m != null) rilascia(m); };
  t.addEventListener("pointerup", su);
  t.addEventListener("pointercancel", su);
}
function cambiaOttava(d) {
  ottava = limita(ottava + 12 * d, 24, 96);
  for (const [m, k] of tasti) k.classList.toggle("pc", m >= ottava && m < ottava + PC.length);
}
const premuti = new Map();
const scrive = e => e.target.closest?.("input[type=text], select, dialog, textarea");
addEventListener("keydown", e => {
  if ((e.metaKey || e.ctrlKey) && e.code === "KeyZ" && !scrive(e)) {
    e.preventDefault();
    return e.shiftKey ? viaggia(futuro, storia) : viaggia(storia, futuro);
  }
  if (e.metaKey || e.ctrlKey || e.altKey || scrive(e)) return;
  if (e.code === "Space" && !e.target.closest?.("button, summary, input[type=checkbox]")) {
    e.preventDefault();
    if (!e.repeat) { $("pedale").checked = true; }
    return;
  }
  if (e.repeat) return;
  if (e.code === "KeyZ") return cambiaOttava(-1);
  if (e.code === "KeyX") return cambiaOttava(1);
  const i = PC.indexOf(e.code), m = ottava + i;
  if (i < 0 || m > NMAX) return;
  premuti.set(e.code, m);
  premi(m);
});
addEventListener("keyup", e => {
  if (premuti.has(e.code)) { rilascia(premuti.get(e.code)); premuti.delete(e.code); }
  else if (e.code === "Space" && !scrive(e) && !e.target.closest?.("button, summary, input[type=checkbox]")) {
    $("pedale").checked = false; cambiaPedale();
  }
});
addEventListener("blur", () => { for (const m of premuti.values()) rilascia(m); premuti.clear(); });

/* ---------- MIDI ---------- */
const midi = {accesso: null, note: new Map(), spia: 0};   // note: porta -> tasti premuti
const memorizza = (k, v) => { try { localStorage.setItem("corda." + k, v); } catch { /* facoltativo */ } };
const ricordato = k => { try { return localStorage.getItem("corda." + k); } catch { return null; } };

function lasciaNote(porta) {
  for (const [p, note] of midi.note) if (porta === undefined || p === porta) {
    for (const m of note) rilascia(m);
    midi.note.delete(p);
  }
}
function forzaMidi(v) {
  const c = Number($("midi-curva").value);
  return c ? limita((v / 127) ** c, .02, 1) : P.forza / 100;
}
function messaggioMidi(porta, [s, a, b]) {
  if (s >= 0xf0) return;                     // orologio e messaggi di sistema
  const canale = $("midi-canale").value, tipo = s & 0xf0;
  if (canale && Number(canale) !== (s & 0x0f)) return;
  clearTimeout(midi.spia);
  $("midi").toggleAttribute("data-attivo", true);
  midi.spia = setTimeout(() => $("midi").toggleAttribute("data-attivo", false), 120);
  if (tipo === 0x90 && b) {
    if (a < NMIN || a > NMAX) return;
    if (!midi.note.has(porta)) midi.note.set(porta, new Set());
    midi.note.get(porta).add(a);
    rilascia(a);                             // stessa nota da due sorgenti
    premi(a, forzaMidi(b));
  } else if (tipo === 0x80 || tipo === 0x90) {
    if (midi.note.get(porta)?.delete(a)) rilascia(a);
  } else if (tipo === 0xb0) {
    if (a === 64 && pedale() !== b >= 64) { $("pedale").checked = b >= 64; cambiaPedale(); }
    else if (a === 120) { lasciaNote(); silenzio(); }
    else if (a === 123) lasciaNote();
  } else if (tipo === 0xe0) piegaNote(((b << 7 | a) - 8192) / 8192 * 200);
}
function aggiornaMidi() {
  const porte = [...midi.accesso.inputs.values()].filter(p => p.state === "connected");
  const s = $("midi-porta"), voluta = ricordato("midi.porta") ?? "";
  s.replaceChildren(new Option("Tutti", ""), ...porte.map(p => new Option(p.name || "Senza nome", p.name)));
  // Un dispositivo scelto ma scollegato resta la scelta: torna da solo
  if (voluta && !porte.some(p => p.name === voluta)) s.append(new Option(voluta + " (scollegato)", voluta));
  s.value = voluta;
  const attive = porte.filter(p => !voluta || p.name === voluta);
  for (const p of midi.accesso.inputs.values()) {
    const usa = attive.includes(p);
    p.onmidimessage = usa ? e => messaggioMidi(p.id, e.data) : null;
    if (!usa) lasciaNote(p.id);
  }
  $("midi").dataset.modo = attive.length ? "collegato" : "attesa";
  $("midi-stato").textContent = attive.length ? attive.map(p => p.name).join(", ") : "MIDI: nessuno strumento";
  $("midi-info").textContent = attive.length ? "Pronto. Tasti, pedale e pitch bend sono attivi."
    : "Collega uno strumento: verrà riconosciuto da solo.";
  $("midi-collega").hidden = true;
  $("midi-opzioni").hidden = false;
}
async function collegaMidi() {
  try {
    $("midi-info").textContent = "In attesa del permesso del browser…";
    midi.accesso = await navigator.requestMIDIAccess();
    midi.accesso.onstatechange = aggiornaMidi;
    aggiornaMidi();
  } catch {
    $("midi-info").textContent = "Il browser non ha dato il permesso. Puoi cambiarlo dall'icona accanto all'indirizzo, poi riprova.";
  }
}
async function avviaMidi() {
  $("midi-canale").append(new Option("Tutti", ""), ...Array.from({length: 16}, (_, i) => new Option(i + 1, i)));
  $("midi-canale").value = ricordato("midi.canale") ?? "";
  $("midi-curva").value = ricordato("midi.curva") ?? "1";
  if (!$("midi-curva").value) $("midi-curva").value = "1";
  $("midi-porta").onchange = e => { memorizza("midi.porta", e.target.value); aggiornaMidi(); };
  $("midi-canale").onchange = e => { memorizza("midi.canale", e.target.value); lasciaNote(); };
  $("midi-curva").onchange = e => memorizza("midi.curva", e.target.value);
  $("midi-collega").onclick = collegaMidi;
  if (!navigator.requestMIDIAccess) {
    $("midi-info").textContent = "Questo browser non supporta il MIDI: usa Chrome, Edge o Firefox.";
    $("midi-collega").hidden = true;
    return;
  }
  $("midi-info").textContent = "Al primo uso il browser chiede il permesso; poi il collegamento è automatico.";
  try {
    if ((await navigator.permissions.query({name: "midi"})).state === "granted") collegaMidi();
  } catch { /* permesso non interrogabile: resta il pulsante */ }
}

/* ---------- File ---------- */
async function elencoPreset() {
  const salvate = await apiJson("/api/configurazioni"), s = $("preset");
  const gruppo = (titolo, voci, pre) => {
    const g = el("optgroup"); g.label = titolo;
    voci.forEach((n, i) => g.append(new Option(n, pre + (pre === "s:" ? n : i))));
    return g;
  };
  const libera = new Option("", "");
  libera.hidden = true;
  s.replaceChildren(libera, gruppo("Di fabbrica", fabbrica.map(f => f.nome), "f:"));
  if (salvate.length) s.append(gruppo("Salvate", salvate, "s:"));
  return salvate;
}
async function scegliPreset() {
  const v = $("preset").value;
  if (!v) return;
  try {
    avvisa();
    if (v.startsWith("f:")) { const f = fabbrica[+v.slice(2)]; carica(f.nome, f.parametri); }
    else { const n = v.slice(2), d = await apiJson("/api/carica", {nome: n}); carica(n, d.parametri); }
  } catch (e) { avvisa(e.message); segnaModificata(modificate[ab]); }
}
async function apriFile(file) {
  try {
    let doc;
    if (file.name.endsWith(".gbk")) {        // configurazione dentro il banco
      const v = new DataView(await file.slice(0, 32).arrayBuffer());
      const firma = v.byteLength === 32 && String.fromCharCode(...new Uint8Array(v.buffer, 0, 8));
      if (firma !== "GRAFBANK") throw new Error("Il file non è un banco di note.");
      const da = Number(v.getBigUint64(16, true)), n = Number(v.getBigUint64(24, true));
      if (da + n > file.size) throw new Error("Il banco è incompleto.");
      doc = JSON.parse(await file.slice(da, da + n).text()).configuration;
    } else {
      if (file.size > 1e5) throw new Error("Il file non è una configurazione di Corda.");
      try { doc = JSON.parse(await file.text()); } catch { throw new Error("Il file non è un JSON valido."); }
    }
    const d = await apiJson("/api/importa", {documento: doc});
    carica(d.nome || file.name.replace(/\.\w+$/, ""), d.parametri);
    avvisa(`Aperta da ${file.name}.`, "ok");
  } catch (e) { avvisa(e.message); }
}
let daSovrascrivere = null;
async function salva(e) {
  e.preventDefault();
  const d = $("d-salva"), err = d.querySelector(".errore"), nome = $("s-nome").value.trim();
  try {
    const r = await apiJson("/api/salva", {nome, parametri: P, sovrascrivi: daSovrascrivere === nome});
    d.close();
    nomi[ab] = r.nome;
    await elencoPreset();
    segnaModificata(false);
    avvisa("Salvata in " + r.file, "ok");
  } catch (x) {
    if (x.esiste) { daSovrascrivere = nome; $("s-ok").textContent = "Sovrascrivi"; }
    err.textContent = x.message;
  }
}

/* ---------- Esportazione ---------- */
let sovrascrivi = null, inCorso = false;
const contenuto = () => document.querySelector("[name=e-contenuto]:checked").value;
function stima() {
  const da = +$("e-da").value, a = +$("e-a").value, passo = +$("e-passo").value, fs = +$("e-fs").value;
  const completo = contenuto() === "final_audio";
  $("e-livelli").disabled = !completo;
  $("e-ok").textContent = "Esporta"; sovrascrivi = null;
  $("d-esporta").querySelector(".errore").textContent = "";
  let sec = 0, n = 0, mancano = false;
  for (let m = da; m <= a; m += passo) {
    const b = attivo?.note.get(m)?.buffer;
    if (b) sec += b.duration; else mancano = true;
    n++;
  }
  if (a < da) { $("e-stima").textContent = "La seconda nota deve essere uguale o più alta della prima."; return; }
  const liv = completo ? +$("e-livelli").value : 1, mb = sec * fs * 4 * (completo ? 2 : 1) * liv / 1048576;
  $("e-stima").textContent = `${n * liv} ${n * liv === 1 ? "suono" : "suoni"}` +
    (mancano ? "" : `, circa ${numero(mb)} MB`) + ". In float a 32 bit.";
}
async function esporta() {
  const d = $("d-esporta"), err = d.querySelector(".errore"), esito = d.querySelector(".esito"), barra = $("e-avanzamento");
  if (inCorso) { api("/api/annulla", {}); return; }
  err.textContent = esito.textContent = "";
  const nome = $("e-nome").value.trim();
  try {
    await api("/api/esporta", {nome, contenuto: contenuto(), da: +$("e-da").value, a: +$("e-a").value,
      passo: +$("e-passo").value, livelli: +$("e-livelli").value, fs: +$("e-fs").value,
      soglia: +$("e-soglia").value, parametri: P, sovrascrivi: sovrascrivi === nome});
    inCorso = true;
    barra.hidden = false; barra.value = 0;
    $("e-ok").textContent = "Interrompi";
    let r;
    do {
      await new Promise(ok => setTimeout(ok, 250));
      r = await apiJson("/api/esportazione");
      if (r.totale) barra.value = r.fatte / r.totale;
    } while (r.stato === "in corso");
    if (r.stato === "finita") esito.textContent = `Fatto: ${r.regioni} suoni, ${numero(r.mib)} MB. Salvato in ${r.file}`;
    else if (r.stato === "annullata") err.textContent = "Esportazione interrotta: nessun file creato.";
    else err.textContent = r.messaggio;
    $("e-ok").textContent = "Esporta"; sovrascrivi = null;
  } catch (e) {
    err.textContent = e instanceof TypeError ? "Il programma non risponde." : e.message;
    $("e-ok").textContent = "Esporta";
    if (e.esiste) { sovrascrivi = nome; $("e-ok").textContent = "Sovrascrivi"; }
  }
  inCorso = false;
  barra.hidden = true;
}

/* ---------- Avvio ---------- */
async function avvia() {
  costruisciTastiera();
  cambiaOttava(0);
  const d = await apiJson("/api/schema");
  schema = Object.fromEntries(d.parametri.map(p => [p.id, p]));
  fabbrica = d.fabbrica;
  LIVELLO = d.livello; CENTRI = d.centri;
  engine = d.engine ?? 2;
  if (engine === 3) {
    document.title = "Corda | Anteprima v3";
    document.querySelector(".identity h1 span").textContent = "Anteprima v3";
  }
  P = Object.fromEntries(d.parametri.map(p => [p.id, p.valore]));
  memorie[0] = P; memorie[1] = {...P};
  avviaAudio();
  for (const s of d.parametri) {
    const c = s.scelte ? segmenti(s) : manopola(s, () => P[s.id], v => cambia(s.id, v));
    document.querySelector(`[data-slot="${s.id}"]`).append(c.riga);
    c.mostra();
    controlli.set(s.id, c);
  }
  $("master").append(manopola({id: "volume", nome: "Volume", min: 0, max: 100, valore: 60, unita: "%",
    aiuto: "Solo per l'ascolto: non cambia i file esportati."},
    () => volume * 100, v => { volume = v / 100; uscita.gain.setTargetAtTime(volume, ctx.currentTime, .02); }).riga);
  await elencoPreset();
  segnaModificata(false);
  $("annulla").disabled = $("ripeti").disabled = true;

  $("preset").addEventListener("change", scegliPreset);
  $("annulla").onclick = () => viaggia(storia, futuro);
  $("ripeti").onclick = () => viaggia(futuro, storia);
  document.querySelectorAll("[name=ab]").forEach(r => r.addEventListener("change", () => {
    ab = +r.value;
    ultimoCambio = {};
    mostraTutto(memorie[ab]);
    segnaModificata(modificate[ab]);
    $("copia").textContent = ab ? "B → A" : "A → B";
    dopoCambio(true);
  }));
  $("copia").onclick = () => {
    const altra = 1 - ab;
    storia[altra].push({p: {...memorie[altra]}, nome: nomi[altra], mod: modificate[altra]});
    memorie[altra] = {...P}; nomi[altra] = nomi[ab]; modificate[altra] = modificate[ab];
    avvisa(`Copiata in ${altra ? "B" : "A"}. Ora puoi modificare ${ab ? "B" : "A"} e confrontarle.`, "ok");
  };
  $("zitto").onclick = () => { fermaRiascolto(); silenzio(); };
  $("pedale").onchange = cambiaPedale;
  $("ott-giu").onclick = () => cambiaOttava(-1);
  $("ott-su").onclick = () => cambiaOttava(1);
  avviaMidi();
  $("apri").onclick = () => $("file").click();
  $("file").onchange = e => { const f = e.target.files[0]; e.target.value = ""; if (f) apriFile(f); };

  $("salva").onclick = () => {
    daSovrascrivere = null;
    $("s-ok").textContent = "Salva";
    $("d-salva").querySelector(".errore").textContent = "";
    $("s-nome").value = nomi[ab];
    $("d-salva").showModal(); $("s-nome").select();
  };
  $("s-nome").oninput = () => { $("s-ok").textContent = "Salva"; daSovrascrivere = null; };
  $("d-salva").querySelector("form").addEventListener("submit", salva);
  document.querySelector("[data-chiudi]").onclick = () => $("d-salva").close();
  for (const s of ["e-da", "e-a"]) for (let m = NMIN; m <= NMAX; m++) $(s).append(new Option(nomeNota(m), m));
  $("e-a").value = NMAX;
  $("d-esporta").addEventListener("input", stima);
  $("d-esporta").querySelector("form").addEventListener("submit", e => { e.preventDefault(); if (!inCorso) esporta(); });
  $("esporta").onclick = () => {
    if (!inCorso) { $("e-nome").value = nomi[ab]; $("d-esporta").querySelector(".esito").textContent = ""; stima(); }
    $("d-esporta").showModal();
  };
  $("e-chiudi").onclick = () => $("d-esporta").close();
  $("e-ok").onclick = esporta;
  addEventListener("beforeunload", e => { if (modificate.some(Boolean)) e.preventDefault(); });
  new ResizeObserver(ritarda(ridisegna, 60)).observe(document.querySelector("main"));
  ridisegna();
  ricalcola();
}
avvia().catch(e => { stato("Errore", "errore"); avvisa(e.message); });
