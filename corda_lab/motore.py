"""Motore di calcolo: corde rigide accoppiate a una tavola armonica.

Il suono e' diviso in tre parti, unite da convoluzioni:

    eccitazione  *  corda (forza al ponticello)  *  tavola (radiazione)

- `risposta_corda` calcola, in frequenza, la forza al ponticello prodotta da
  un impulso ideale. L'accoppiamento con la tavola e' gia' incluso.
- `eccitazione` e' l'impulso del martelletto o del plettro.
- `Tavola.impulso` e' la risposta della tavola, stereo.

Solo la seconda parte dipende dai parametri "immediati": per questo
l'interfaccia puo' cambiarli senza ricalcolare le note.
"""

import hashlib
import json
import threading

import numpy as np

VERSIONE = 2                        # cambia se cambia il suono prodotto
NOTA_MIN, NOTA_MAX = 21, 108
RIFERIMENTO = 60                    # nota usata per fissare il livello
LIVELLO = 0.05                      # volume percepito della nota di riferimento
E_ACCIAIO, RHO_ACCIAIO = 2.0e11, 7850.0
BANDA = 10000.0                     # passa-basso delle risposte (Hz)
FREQUENZE = (44100, 48000, 96000)
BANDE = np.geomspace(25, 16000, 73)     # bordi delle bande per il volume
CENTRI = np.sqrt(BANDE[1:] * BANDE[:-1])
ATTACCO = 0.05                      # peso esponenziale dell'attacco (s)


def _p(id, gruppo, nome, minimo, massimo, valore, unita='', log=False,
       vivo=False, passo=None, aiuto=''):
    return dict(id=id, gruppo=gruppo, nome=nome, min=minimo, max=massimo,
                valore=valore, unita=unita, log=log, vivo=vivo, passo=passo,
                aiuto=aiuto)


def _s(id, gruppo, nome, scelte, valore, vivo=False, aiuto=''):
    return dict(id=id, gruppo=gruppo, nome=nome, scelte=scelte, valore=valore,
                vivo=vivo, aiuto=aiuto)


# Unica descrizione dei parametri: la usano calcolo, interfaccia e file.
# vivo=True: agisce subito; vivo=False: richiede il ricalcolo delle note.
PARAMETRI = [
    # Eccitazione
    _s('ecc_tipo', 'eccitazione', 'Tipo',
       [['martelletto', 'Martelletto'], ['plettro', 'Plettro'],
        ['impulso', 'Impulso']], 'martelletto', vivo=True,
       aiuto="Martelletto: colpo breve. Plettro: corda tirata e rilasciata. "
             "Impulso: eccitazione ideale, molto brillante."),
    _p('forza', 'eccitazione', 'Forza', 0, 100, 50, '%', vivo=True,
       aiuto='Intensità del tocco: più forte è anche più brillante.'),
    _p('contatto_bassi', 'eccitazione', 'Contatto bassi', 0.2, 12, 3.0, 'ms',
       log=True, vivo=True, aiuto='Durata del colpo sul La0.'),
    _p('contatto_acuti', 'eccitazione', 'Contatto acuti', 0.05, 4, 0.3, 'ms',
       log=True, vivo=True, aiuto='Durata del colpo sul Do8.'),
    _p('forma', 'eccitazione', 'Forma', 0.5, 4, 1.2, '', vivo=True,
       aiuto='Profilo del colpo: valori alti lo rendono più arrotondato.'),
    _p('dinamica', 'eccitazione', 'Dinamica', 1, 4, 1.5, 'x', log=True,
       vivo=True, aiuto='Quanto la forza accorcia il contatto.'),
    _p('taglio', 'eccitazione', 'Taglio', 200, 20000, 20000, 'Hz', log=True,
       vivo=True, aiuto='Passa-basso sull\'eccitazione. 20000 = escluso.'),
    # Corde
    _s('scala', 'corde', 'Scala',
       [['pianoforte', 'Pianoforte'], ['fissa', 'Lunghezza fissa']],
       'pianoforte',
       aiuto='Pianoforte: corde corte negli acuti. Fissa: tutte uguali, '
             'come in una chitarra.'),
    _s('corde', 'corde', 'Corde per nota',
       [['auto', 'Auto'], ['1', '1'], ['2', '2'], ['3', '3']], 'auto',
       aiuto='Auto: una nei bassi, due, poi tre.'),
    _p('lunghezza', 'corde', 'Lunghezza', 0.4, 3.0, 2.1, 'm', log=True,
       aiuto='Lunghezza massima dei bassi, o di tutte le corde se la scala '
             'è fissa.'),
    _p('tensione', 'corde', 'Tensione', 0.05, 4, 1, 'x', log=True,
       aiuto='L\'intonazione non cambia; cambia l\'energia ceduta alla '
             'tavola.'),
    _p('rigidita', 'corde', 'Rigidità', 0, 40, 1, 'x',
       aiuto='Inarmonicità: 0 = corda ideale, valori alti = metallico.'),
    _p('scordatura', 'corde', 'Scordatura', 0, 12, 0.5, 'ct',
       aiuto='Differenza tra le corde della stessa nota.'),
    _p('battuta_bassi', 'corde', 'Battuta bassi', 0.02, 0.5, 0.122, 'L',
       aiuto='Punto colpito sul La0, come frazione dal ponticello.'),
    _p('battuta_acuti', 'corde', 'Battuta acuti', 0.02, 0.5, 0.072, 'L',
       aiuto='Punto colpito sul Do8, come frazione dal ponticello.'),
    _p('la4', 'corde', 'La4', 400, 480, 440, 'Hz',
       aiuto='Accordatura generale.'),
    # Perdite
    _p('perdite', 'smorzamento', 'Perdite corde', 0.1, 50, 1, 'x', log=True,
       aiuto='Perdite interne a tutte le frequenze.'),
    _p('perdite_acute', 'smorzamento', 'Perdite acute', 0.1, 50, 1, 'x',
       log=True, aiuto='Perdite aggiuntive alle frequenze alte.'),
    _p('rilascio', 'smorzamento', 'Smorzatore', 0.03, 5, 0.35, 's', log=True,
       vivo=True, aiuto='Tempo per scendere di 60 dB al rilascio del tasto.'),
    _p('senza_smorzatore', 'smorzamento', 'Libere da', 60, 109, 90, 'nota',
       vivo=True, passo=1,
       aiuto='Dalla nota indicata le corde non hanno smorzatore. '
             '109 = tutte smorzate.'),
    _s('simpatia', 'smorzamento', 'Corde libere',
       [['no', 'No'], ['si', 'Sì']], 'no',
       aiuto='Fa risuonare anche tutte le altre corde, come con il pedale '
             'abbassato. Calcolo più lungo.'),
    # Tavola
    _s('tavola', 'tavola', 'Tipo',
       [['pianoforte', 'Tavola'], ['chitarra', 'Cassa'],
        ['nessuna', 'Nessuna']], 'pianoforte',
       aiuto='Nessuna: ponticello rigido, si ascolta la forza delle corde.'),
    _p('mobilita', 'tavola', 'Mobilità', 0.05, 10, 1, 'x', log=True,
       aiuto='Quanto cede il ponticello: valori alti = suono più corto.'),
    _p('q_tavola', 'tavola', 'Risonanza Q', 5, 150, 35, '', log=True,
       aiuto='Valori alti: risonanze strette e più lunghe.'),
    _p('prima_risonanza', 'tavola', 'Prima risonanza', 30, 300, 55, 'Hz',
       log=True, aiuto='Frequenza del modo più basso.'),
    _p('spaziatura', 'tavola', 'Spaziatura modi', 12, 150, 25, 'Hz', log=True,
       aiuto='Distanza media tra i modi: valori alti = tavola più piccola.'),
    _p('apertura', 'tavola', 'Apertura stereo', 0, 100, 60, '%',
       aiuto='Differenza tra i due canali.'),
    _p('variante', 'tavola', 'Variante', 1, 99, 3, '', passo=1,
       aiuto='Distribuzione casuale dei modi: ogni numero è una tavola '
             'diversa.'),
    # Livelli
    _p('uniforma', 'livelli', 'Uniforma', 0, 100, 100, '%', vivo=True,
       aiuto='Pareggia il volume percepito delle note. 0 = livelli '
             'naturali del modello.'),
    _p('pendenza', 'livelli', 'Bassi / acuti', -24, 24, -6, 'dB', vivo=True,
       aiuto='Differenza tra i due estremi della tastiera: valori negativi '
             'rinforzano i bassi, positivi gli acuti.'),
    _p('durata', 'livelli', 'Durata massima', 2, 20, 8, 's', passo=1,
       aiuto='Durata calcolata per i bassi; gli acuti sono più corti.'),
]
SCHEMA = {p['id']: p for p in PARAMETRI}
# Corsa non lineare della manopola: piu' precisione sui valori bassi
SCHEMA['rigidita']['esponente'] = 3
SCHEMA['scordatura']['esponente'] = 2
PREDEFINITI = {p['id']: p['valore'] for p in PARAMETRI}

_CHITARRA = dict(
    ecc_tipo='plettro', contatto_bassi=0.6, contatto_acuti=0.25, taglio=7000,
    scala='fissa', corde='1', lunghezza=0.65, tensione=0.093,
    battuta_bassi=0.2, battuta_acuti=0.2, perdite=1.5, perdite_acute=1.5,
    rilascio=0.2, senza_smorzatore=109, tavola='chitarra', prima_risonanza=100,
    spaziatura=60, apertura=40, variante=1)

DI_FABBRICA = [
    {'nome': 'Gran coda', 'parametri': {}},
    {'nome': 'Verticale', 'parametri': dict(
        lunghezza=1.15, rigidita=1.4, contatto_bassi=2.4, mobilita=1.5,
        prima_risonanza=85, spaziatura=38, apertura=40, variante=7)},
    {'nome': 'Honky-tonk', 'parametri': dict(
        lunghezza=1.2, scordatura=7, contatto_bassi=1.8, contatto_acuti=0.35,
        mobilita=1.3, prima_risonanza=90, spaziatura=40, variante=12)},
    {'nome': 'Feltro morbido', 'parametri': dict(
        contatto_bassi=5, contatto_acuti=1.4, forma=2, taglio=2500, forza=35,
        mobilita=0.7)},
    {'nome': 'Chitarra', 'parametri': _CHITARRA},
    {'nome': 'Corde metalliche', 'parametri': dict(
        rigidita=30, corde='1', contatto_bassi=0.8, contatto_acuti=0.2,
        mobilita=0.4, perdite=0.6, q_tavola=70)},
]


def valida(parametri):
    """Completa e controlla i parametri; ValueError se non validi."""
    if not isinstance(parametri, dict):
        raise ValueError('parametri non validi')
    ignoti = set(parametri) - set(SCHEMA)
    if ignoti:
        raise ValueError('parametri sconosciuti: ' + ', '.join(sorted(ignoti)))
    esito = {}
    for p in PARAMETRI:
        v = parametri.get(p['id'], p['valore'])
        if 'scelte' in p:
            if v not in [s[0] for s in p['scelte']]:
                raise ValueError('{}: scelta non valida'.format(p['nome']))
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError('{}: serve un numero'.format(p['nome']))
            if not p['min'] <= v <= p['max']:          # esclude anche NaN
                raise ValueError('{}: fuori intervallo'.format(p['nome']))
            v = float(v)
            if p['passo'] == 1:
                v = int(round(v))
        esito[p['id']] = v
    return esito


def impronta(parametri, fs, engine=VERSIONE):
    """Identifica i soli parametri che richiedono il ricalcolo."""
    d = {k: v for k, v in parametri.items() if not SCHEMA[k]['vivo']}
    testo = json.dumps([engine, fs, d], sort_keys=True)
    return hashlib.sha256(testo.encode()).hexdigest()[:16]


# --- Eccitazione ----------------------------------------------------------

def _posizione(midi):
    return (midi - NOTA_MIN) / (NOTA_MAX - NOTA_MIN)


def frequenza(midi, la4=440.0):
    return la4 * 2.0 ** ((midi - 69) / 12)


def eccitazione(p, midi, forza, fs, *, bounded=False):
    """Impulso di forza; forza tra 0 e 1. La stessa formula e' in app.js."""
    x = _posizione(midi)
    durata = (p['contatto_bassi'] ** (1 - x) * p['contatto_acuti'] ** x *
              1e-3 * p['dinamica'] ** (1 - 2 * forza))
    n = max(4, int(np.floor(durata * fs + 0.5)))
    i = np.arange(n)
    if p['ecc_tipo'] == 'impulso':
        h = np.array([0.6])
    elif p['ecc_tipo'] == 'martelletto':
        h = np.sin(np.pi * i / n) ** p['forma'] / n
    else:
        # Rilascio: gradino smussato, con una lenta perdita per evitare la
        # componente continua. Livello riportato a quello del martelletto.
        tau = 0.02 * fs
        frequency = frequenza(midi, p['la4'])
        if bounded:
            # Keep the fractional ramp away from the first spectral null.
            cycles = durata * frequency
            n = max(4.0, durata * fs / (1 + (2 * cycles) ** 4) ** 0.25)
        j = np.arange(int(np.ceil(n)) + int(6 * tau))
        h = np.where(j < n, (1 - np.cos(np.pi * np.minimum(j, n) / n)) / 2, 1.0)
        h = h * np.exp(-j / tau)
        w = 2 * np.pi * frequency / fs
        denominator = abs(np.sum(h * np.exp(-1j * w * j)))
        if bounded:
            denominator = max(denominator, 0.5 / abs(1 - np.exp(-1j * w)))
        h = 0.6 * h / denominator
    if p['taglio'] < 20000:
        s = np.sqrt(2) / (2 * np.pi * p['taglio']) * fs
        m = int(np.ceil(4 * s))
        g = np.exp(-0.5 * (np.arange(-m, m + 1) / s) ** 2)
        h = np.convolve(h, g / g.sum())
    return h * (0.3 + 0.7 * forza)


# --- Tavola ---------------------------------------------------------------

_MODI_CASSA = [(100, 25, 0.40, 1.0), (200, 30, 0.12, 1.0),
               (235, 30, 0.30, -0.6), (380, 35, 0.25, 0.4),
               (460, 35, 0.25, -0.5)]


class Tavola:
    """Modi della tavola: colonne f, Q, massa, radiazione sin., des."""

    def __init__(self, p, fs):
        self.fs = fs
        self.attiva = p['tavola'] != 'nessuna'
        if not self.attiva:
            self.modi = np.zeros((0, 5))
            return
        rng = np.random.default_rng(p['variante'])
        q = p['q_tavola'] / 35
        a = p['apertura'] / 100
        com = np.sqrt(1 - a * a)
        f1, sp, mob = p['prima_risonanza'], p['spaziatura'], p['mobilita']
        f_max = min(12000.0, 0.42 * fs)
        modi = []
        if p['tavola'] == 'pianoforte':
            f = f1
            while f < f_max:
                passo = max(sp, f / 50)
                c, s, d = rng.normal(size=3)
                irr = f * f / (f * f + 90.0 ** 2)
                modi.append((f, q * rng.uniform(25, 45), 600 / passo / mob,
                             irr * (com * c + a * s), irr * (com * c + a * d)))
                f += passo * rng.uniform(0.6, 1.4)
        else:
            for f, qm, m, r in _MODI_CASSA:
                modi.append((f * f1 / 100, qm * q, m / mob, r, r))
            f = modi[-1][0] + sp
            while f < f_max:
                c, s, d = 0.5 * rng.normal(size=3)
                modi.append((f, q * rng.uniform(25, 50), 15 / sp / mob,
                             com * c + a * s, com * c + a * d))
                f += sp * rng.uniform(0.5, 1.5)
        self.modi = np.array(modi)

    def cedevolezza(self, w):
        """C(w) = somma dei modi, su una griglia uniforme complessa."""
        if not self.attiva:
            return 0.0
        # Sopra 3 kHz i modi sono larghi: griglia rada e interpolazione.
        k = int(np.searchsorted(w.real, 2 * np.pi * 3000))
        rada = np.append(w[k:-1:6], w[-1])
        punti = np.concatenate([w[:k], rada])
        w2 = punti * punti
        c = np.zeros(len(punti), dtype=complex)
        for f, q, m, _, _ in self.modi:
            wm = 2 * np.pi * f
            c += 1 / (m * (wm * wm - w2 + (1j * wm / q) * punti))
        alta = np.interp(w.real[k:], rada.real, c[k:])
        return np.concatenate([c[:k], alta])

    def coefficienti(self):
        """Risonatori discreti: poli esatti e doppio zero in z = 1.

        H(z) = g (1 - z^-1)^2 / (1 - 2 r cos(t) z^-1 + r^2 z^-2), con g tale
        che |H| = Q alla risonanza. Restituisce log(polo), g, a1, a2.
        """
        f, q = self.modi[:, 0], self.modi[:, 1]
        wm = 2 * np.pi * f / self.fs
        sig = wm / (2 * q)
        polo = -sig + 1j * np.sqrt(wm ** 2 - sig ** 2)
        a1, a2 = -2 * np.exp(polo).real, np.exp(-2 * sig)
        z = np.exp(-1j * wm)
        g = q / abs((1 - z) ** 2 / (1 + a1 * z + a2 * z * z))
        return polo, g, a1, a2

    def impulso(self):
        """Risposta all'impulso stereo (2, n)."""
        if not self.attiva:
            return np.ones((2, 1))
        polo, g, a1, a2 = self.coefficienti()
        lung = np.ceil(np.minimum(11 / -polo.real, 4 * self.fs)).astype(int) + 2
        h = np.zeros((2, lung.max()))
        for i in range(len(g)):
            # H = d + Re(c / (1 - p z^-1)), equivalente al biquad
            p = np.exp(polo[i])
            d = g[i] / a2[i]
            cr = g[i] - d
            ci = (-2 * g[i] - d * a1[i] + cr * p.real) / -p.imag
            n = lung[i]
            y = ((cr + 1j * ci) * np.exp(polo[i] * np.arange(n))).real
            y[0] += d
            for can in (0, 1):
                h[can, :n] += self.modi[i, 3 + can] / self.modi[i, 2] * y
        m = min(len(h[0]) // 10, int(0.1 * self.fs))
        h[:, -m:] *= np.linspace(1, 0, m)
        return h

    def curva(self, punti=360):
        """Risposta di radiazione in dB, per il grafico."""
        f = np.geomspace(20, 12000, punti)
        if not self.attiva:
            return f, np.zeros(punti)
        w = 2 * np.pi * f
        r = np.zeros((2, punti), dtype=complex)
        for fm, q, m, s, d in self.modi:
            wm = 2 * np.pi * fm
            c = -w * w / (m * (wm * wm - w * w + 1j * wm * w / q))
            r[0] += s * c
            r[1] += d * c
        e = np.sqrt((abs(r) ** 2).mean(axis=0))
        return f, 20 * np.log10(e / e.max() + 1e-9)


# --- Strumento ------------------------------------------------------------

def convolvi(a, b):
    n = len(a) + len(b) - 1
    m = 1 << int(np.ceil(np.log2(max(n, 2))))
    return np.fft.irfft(np.fft.rfft(a, m) * np.fft.rfft(b, m), m)[:n]


class Strumento:
    """Una configurazione, con i risultati intermedi condivisi tra le note."""

    engine = VERSIONE
    level = LIVELLO
    excite = staticmethod(eccitazione)

    @classmethod
    def fingerprint(cls, params, fs):
        return impronta(params, fs, cls.engine)

    @classmethod
    def gain(cls, params, key, bands, reference, fs):
        return guadagno(params, key, bands, reference, fs,
                        excite=cls.excite, level=cls.level)

    def __init__(self, parametri, fs=48000):
        if fs not in FREQUENZE:
            raise ValueError('frequenza di campionamento non valida')
        self.p = valida(parametri)
        self.fs = fs
        self.id = self.fingerprint(self.p, fs)
        self.tavola = Tavola(self.p, fs)
        self._lock = threading.Lock()
        self._griglie = {}
        self._impulso = None
        self._riferimento = None

    # Parametri fisici

    def numero_corde(self, midi):
        if self.p['corde'] != 'auto':
            return int(self.p['corde'])
        return 1 if midi < 33 else 2 if midi < 45 else 3

    def scordature(self, midi):
        s = self.p['scordatura']
        return (0.0, -s, 1.2 * s)[:self.numero_corde(midi)]

    def battuta(self, midi):
        a, b = self.p['battuta_bassi'], self.p['battuta_acuti']
        return a + (b - a) * _posizione(midi) ** 2

    def corda(self, midi, cent=0.0):
        p, x = self.p, _posizione(midi)
        f0 = frequenza(midi, p['la4']) * 2 ** (cent / 1200)
        if p['scala'] == 'fissa':
            L, T = p['lunghezza'], 750.0
        else:
            L = 0.052 * 1.88 ** ((NOTA_MAX - midi) / 12)
            L = (L ** -4 + p['lunghezza'] ** -4) ** -0.25
            T = 1400.0 if midi < 33 else 900.0 if midi < 45 else 750.0
        T *= p['tensione']
        mu = T / (2 * L * f0) ** 2
        d = min(np.sqrt(4 * mu / (np.pi * RHO_ACCIAIO)),
                max(1.0e-3, 1.6e-3 - 2.0e-3 * x))
        EI = E_ACCIAIO * np.pi * d ** 4 / 64 * p['rigidita']
        B = np.pi ** 2 * EI / (T * L * L)
        return {'L': L, 'T': T, 'EI': EI, 'B': B, 'mu': mu * (1 + B),
                'b1': p['perdite'] * 0.12 * 30 ** x,
                'b2': p['perdite_acute'] * 6e-5 * 12 ** x}

    # Calcolo in frequenza

    @staticmethod
    def _onda(w, c):
        """Numero d'onda k e impedenza (T + EI k^2) k, perdite incluse."""
        def k2(w2):
            r = 4 * c['EI'] * c['mu']
            return 2 * c['mu'] * w2 / (c['T'] + np.sqrt(c['T'] ** 2 + r * w2))
        w2 = w * w
        q = k2(w2 - 2j * w * (c['b1'] + c['b2'] * k2(w2)))
        k = np.sqrt(q)
        return k, (c['T'] + c['EI'] * q) * k

    def durata(self, midi):
        """Durata calcolata: dimezza ogni 14 semitoni sopra il Fa#4."""
        d = self.p['durata']
        classe = max(0, int(np.ceil((midi - 66) / 14)))
        return max(d / 2 ** classe, 1.5)

    def _griglia(self, durata):
        with self._lock:
            voce = self._griglie.setdefault(durata, [threading.Lock(), None])
        with voce[0]:
            if voce[1] is None:
                n = int(self.fs * (durata + 0.5))
                n += n % 2
                sigma = np.log(1e3) * self.fs / n
                w = 2 * np.pi * np.fft.rfftfreq(n, 1 / self.fs) - 1j * sigma
                C = self.tavola.cedevolezza(w)
                altre = None
                if self.p['simpatia'] == 'si' and self.tavola.attiva:
                    altre = np.zeros(len(w), dtype=complex)
                    for m in range(NOTA_MIN, NOTA_MAX + 1):
                        altre += self._rigidezza_nota(w, m)
                banda = np.exp(-(w / (2 * np.pi * BANDA)) ** 2 -
                               2j * w / BANDA)
                voce[1] = (n, sigma, w, C, altre, self._band(w, banda))
            return voce[1]

    def _band(self, w, band):
        return band

    def _rigidezza_nota(self, w, midi):
        """P[0,0]/P[0,1] di una nota non suonata, corde all'unisono."""
        c = self.corda(midi)
        k, Zk = self._onda(w, c)
        e = np.exp(-2j * k * c['L'])
        return self.numero_corde(midi) * Zk * 1j * (1 + e) / (1 - e)

    def risposta_corda(self, midi, soglia=-80.0):
        """Forza al ponticello per un impulso; mono, tagliata a `soglia` dB.

        Per una corda omogenea il propagatore totale P = P2 P1 ha
        P[0,1] = sin(kL)/Z e P[0,0] = cos(kL); il tratto oltre la battuta ha
        P2[0,1] = sin(k(1-b)L)/Z. I rapporti sono scritti con esponenziali
        decrescenti: con perdite forti seni e coseni darebbero overflow.
        """
        durata = self.durata(midi)
        n, sigma, w, C, altre, banda = self._griglia(durata)
        F = np.zeros(len(w), dtype=complex)
        A = np.zeros(len(w), dtype=complex)
        colpo = (1.0, 0.93, 1.04)
        cent = self.scordature(midi)
        b = self.battuta(midi)
        for j, s in enumerate(cent):
            c = self.corda(midi, s)
            k, Zk = self._onda(w, c)
            kL = k * c['L']
            e = np.exp(-2j * kL)
            F += (colpo[j] / len(cent) * np.exp(-1j * kL * b) *
                  (1 - np.exp(-2j * kL * (1 - b))) / (1 - e))
            A += Zk * 1j * (1 + e) / (1 - e)
        if altre is not None:
            A += altre - self._rigidezza_nota(w, midi)
        Y = F / (1 + C * A) * banda
        y = np.fft.irfft(Y, n)[:int(self.fs * durata)]
        y *= np.exp(sigma / self.fs * np.arange(len(y)))
        return self._taglia(y, soglia)

    def _taglia(self, y, soglia):
        blocco = self.fs // 20
        m = len(y) // blocco
        e = np.sqrt((y[:m * blocco].reshape(m, blocco) ** 2).mean(axis=1))
        sopra = np.nonzero(e > e.max() * 10 ** (soglia / 20))[0]
        y = y[:min(len(y), (sopra[-1] + 2) * blocco)].copy()
        # Dissolvenza: breve se la nota e' gia' spenta, piu' lunga altrimenti
        d = min(len(y) // 4, int(0.5 * self.fs))
        y[-d:] *= np.cos(np.linspace(0, np.pi / 2, d)) ** 2
        return y

    # Suono completo e livelli

    def impulso_tavola(self):
        with self._lock:
            if self._impulso is None:
                self._impulso = self.tavola.impulso()
            return self._impulso

    def completo(self, corda, midi, forza, p=None):
        """Eccitazione * corda * tavola, stereo, senza guadagni."""
        x = convolvi(corda, self.excite(p or self.p, midi, forza, self.fs))
        if not self.tavola.attiva:
            return np.array([x, x])
        h = self.impulso_tavola()
        return np.array([convolvi(x, h[0]), convolvi(x, h[1])])[:, :len(x)]

    def bande(self, corda):
        """Energia percepita dell'attacco, per bande, con colpo ideale.

        L'energia e' pesata con la curva A (l'orecchio sente meno i bassi) e
        con un esponenziale breve (contano soprattutto i primi istanti). Il
        minimo di -20 dB evita di amplificare troppo le note con sola energia
        profonda, che saturerebbero senza sembrare piu' forti.
        """
        m = min(len(corda), int(0.5 * self.fs))
        x = corda[:m]
        if self.tavola.attiva:
            h = self.impulso_tavola()
            y = np.array([convolvi(x, h[0][:m]), convolvi(x, h[1][:m])])[:, :m]
        else:
            y = x[None]
        y = y * np.exp(-np.arange(m) / (2 * ATTACCO * self.fs))
        S = (abs(np.fft.rfft(y, axis=1)) ** 2).mean(axis=0) * 2 / m
        f = np.fft.rfftfreq(m, 1 / self.fs)
        e, _ = np.histogram(f, BANDE, weights=S * (_pesi_a(f) ** 2 + 0.01))
        return e / (ATTACCO * self.fs)

    def bande_riferimento(self):
        with self._lock:
            if self._riferimento is not None:
                return self._riferimento
        v = self.bande(self.risposta_corda(RIFERIMENTO))
        with self._lock:
            self._riferimento = v
        return v


def _pesi_a(f):
    q = f * f + 1e-9
    return (1.2589 * 12194.0 ** 2 * q * q /
            ((q + 20.6 ** 2) * (q + 12194.0 ** 2) *
             np.sqrt((q + 107.7 ** 2) * (q + 737.9 ** 2))))


def volume(p, bande, midi, fs, excite=eccitazione):
    """Volume percepito con l'eccitazione attuale, a forza media.

    La stessa formula e' in app.js.
    """
    k = excite(p, midi, 0.5, fs)
    fase = np.exp(-2j * np.pi / fs * np.outer(CENTRI, np.arange(len(k))))
    return float(np.sqrt(np.sum(bande * abs(fase @ k) ** 2)))


def guadagno(p, midi, bande, riferimento, fs, *,
             excite=eccitazione, level=LIVELLO):
    """Guadagno di una nota. La stessa formula e' in app.js."""
    v = volume(p, bande, midi, fs, excite)
    v0 = volume(p, riferimento, RIFERIMENTO, fs, excite)
    x = _posizione(midi) - _posizione(RIFERIMENTO)
    return (level / v0 * (v0 / v) ** (p['uniforma'] / 100) *
            10 ** (p['pendenza'] * x / 20))


# --- Analisi per i grafici ------------------------------------------------

def analizza(strumento, corda, midi, p):
    fs = strumento.fs
    y = strumento.completo(corda, midi, p['forza'] / 100, p)
    mono = y.mean(axis=0) if strumento.tavola.attiva else y[0]
    blocco = max(1, len(mono) // 400)
    m = len(mono) // blocco
    e = np.sqrt((y[:, :m * blocco].reshape(2, m, blocco) ** 2).mean(axis=(0, 2)))
    db = 20 * np.log10(e / e.max() + 1e-7)
    t = (np.arange(m) + 0.5) * blocco / fs

    def pendenza(a, b):
        q = (t >= a) & (t <= b) & (db > -90)
        return float(np.polyfit(t[q], db[q], 1)[0]) if q.sum() > 4 else None

    fine = t[-1] - 0.55                        # esclude la dissolvenza
    q = min(len(mono), fs)
    S = abs(np.fft.rfft(mono[:q] * np.hanning(q), 4 * fs))
    f = np.arange(len(S)) / 4.0
    S = 20 * np.log10(S / S.max() + 1e-7)
    bordi = np.geomspace(20, 16000, 481)
    idx = np.searchsorted(f, bordi)
    curva = [float(S[a:max(b, a + 1)].max()) for a, b in zip(idx, idx[1:])]
    c = strumento.corda(midi)
    f0 = frequenza(midi, p['la4'])
    parziali = []
    for k in range(1, 25):
        teorica = k * f0 * np.sqrt((1 + c['B'] * k * k) / (1 + c['B']))
        if teorica > 11000:
            break
        zona = np.abs(f - teorica) < 0.3 * f0
        i = np.argmax(np.where(zona, S, -999))
        parziali.append({'n': k, 'f': round(float(f[i]), 2),
                         'db': round(float(S[i]), 1),
                         'cent': round(1200 * np.log2(f[i] / (k * f0)), 1)})
    return {
        'nota': midi, 'f0': round(f0, 2), 'B': c['B'], 'durata': len(corda) / fs,
        'corde': strumento.numero_corde(midi), 'lunghezza': c['L'],
        'inviluppo': {'t': np.round(t, 3).tolist(),
                      'db': np.round(db, 1).tolist()},
        'iniziale': pendenza(0.05, min(0.6, fine)),
        'finale': pendenza(max(0.6, fine * 0.6), fine) if fine > 1.2 else None,
        'spettro': {'f': np.round(np.sqrt(bordi[1:] * bordi[:-1]), 1).tolist(),
                    'db': np.round(curva, 1).tolist()},
        'parziali': parziali}
