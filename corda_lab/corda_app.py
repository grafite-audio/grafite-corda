#!/usr/bin/env python3
"""Corda: laboratorio di modelli fisici nel browser.

    python3 corda_app.py                 avvia e apre il browser
    python3 corda_app.py --porta 9000    usa un'altra porta
    python3 corda_app.py --no-browser    stampa solo l'indirizzo

Richiede Python 3.8+ e numpy. Il programma risponde solo a questo computer.
Per chiuderlo: Ctrl+C nel terminale.
"""

import argparse
from collections import OrderedDict
import datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import threading
import webbrowser

try:
    import numpy as np
except ImportError:
    sys.exit('Serve numpy:  python3 -m pip install numpy')

import banco
import motore

QUI = Path(__file__).resolve().parent
WEB = QUI / 'web'
CONFIG = QUI / 'configurazioni'
BANCHI = QUI / 'banchi'
TIPI = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
        '.js': 'text/javascript; charset=utf-8', '.svg': 'image/svg+xml'}
FORMATO = 'corda.configurazione'
MAX_CORPO = 1 << 18
MAX_CACHE = 500 << 20                   # byte di note tenuti in memoria


class Superata(Exception):
    """La configurazione richiesta non e' piu' quella attiva."""


def nome_file(testo):
    """Nome sicuro, senza percorsi: ValueError se non valido."""
    testo = testo.strip() if isinstance(testo, str) else ''
    if not re.fullmatch(r"[\w][\w .()'-]{0,59}", testo) or testo.endswith('.'):
        raise ValueError('Nome non valido: usa lettere, cifre, spazi, - e _')
    return testo


def scrivi_atomico(percorso, testo):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    fd, nome = tempfile.mkstemp(dir=str(percorso.parent), prefix='.tmp_')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(testo)
        os.replace(nome, str(percorso))
    except BaseException:
        os.unlink(nome)
        raise


class Laboratorio:
    """Strumenti e note calcolate, condivisi tra le richieste."""

    def __init__(self, model=motore.Strumento):
        self.model = model
        self.lock = threading.Lock()
        self.strumenti = OrderedDict()
        self.note = OrderedDict()
        self.byte = 0
        self.attivo = None
        self.lucchetti = {}
        self.posti = threading.Semaphore(max(1, min(4, (os.cpu_count() or 2))))
        self.esportazione = {'stato': 'ferma'}
        self.annulla = threading.Event()

    def prepara(self, parametri, fs):
        p = motore.valida(parametri)
        id = self.model.fingerprint(p, fs)
        with self.lock:
            s = self.strumenti.get(id)
            if s is None:
                s = self.strumenti[id] = self.model(p, fs)
                while len(self.strumenti) > 6:
                    vecchio, _ = self.strumenti.popitem(last=False)
                    for k in [k for k in self.note if k[0] == vecchio]:
                        self.byte -= self.note.pop(k)[0].nbytes
            self.strumenti.move_to_end(id)
            self.attivo = id
        return s

    def strumento(self, id):
        with self.lock:
            s = self.strumenti.get(id)
        if s is None:
            raise Superata()
        return s

    def nota(self, id, midi, solo_attivo=True):
        """Restituisce (risposta float32, bande, bande di riferimento)."""
        s = self.strumento(id)
        chiave = (id, midi)
        with self.lock:
            lucchetto = self.lucchetti.setdefault(chiave, threading.Lock())
        try:
            with lucchetto:
                with self.lock:
                    voce = self.note.get(chiave)
                    if voce:
                        self.note.move_to_end(chiave)
                if not voce:
                    with self.posti:
                        if solo_attivo and self.attivo != id:
                            raise Superata()
                        y = s.risposta_corda(midi)
                        voce = (y.astype('<f4'), s.bande(y))
                    with self.lock:
                        if id in self.strumenti:
                            self.note[chiave] = voce
                            self.byte += voce[0].nbytes
                        while self.byte > MAX_CACHE and len(self.note) > 1:
                            _, v = self.note.popitem(last=False)
                            self.byte -= v[0].nbytes
        finally:
            with self.lock:
                self.lucchetti.pop(chiave, None)
        return voce[0], voce[1], s.bande_riferimento()

    # Esportazione

    def esporta(self, richiesta):
        r = richiesta
        p = motore.valida(r.get('parametri'))
        fs = r.get('fs')
        if fs not in motore.FREQUENZE:
            raise ValueError('Frequenza di campionamento non valida')
        nome = nome_file(r.get('nome'))
        modo = r.get('contenuto')
        if modo not in ('final_audio', 'string_impulse'):
            raise ValueError('Contenuto non valido')
        da, a, passo = r.get('da'), r.get('a'), r.get('passo')
        livelli, soglia = r.get('livelli'), r.get('soglia')
        if (not all(type(v) is int for v in (da, a, passo, livelli, soglia)) or
                not motore.NOTA_MIN <= da <= a <= motore.NOTA_MAX or
                passo not in (1, 2, 3, 4) or livelli not in (1, 2, 3, 4, 5) or
                not -120 <= soglia <= -30):
            raise ValueError('Opzioni di esportazione non valide')
        percorso = BANCHI / (nome + '.gbk')
        if percorso.exists() and not r.get('sovrascrivi'):
            raise FileExistsError('Esiste già un banco con questo nome')
        with self.lock:
            if self.esportazione['stato'] == 'in corso':
                raise ValueError('Un\'esportazione è già in corso')
            self.annulla.clear()
            self.esportazione = {'stato': 'in corso', 'fatte': 0, 'totale': 1}
        threading.Thread(target=self._esporta, daemon=True, args=(
            p, fs, nome, modo, da, a, passo, livelli, soglia,
            percorso)).start()

    def _esporta(self, p, fs, nome, modo, da, a, passo, livelli, soglia,
                 percorso):
        scrittore = None
        try:
            BANCHI.mkdir(parents=True, exist_ok=True)
            s = self.model(p, fs)
            scrittore = banco.Scrittore(percorso)
            radici = list(range(da, a + 1, passo))
            rif = s.bande_riferimento()
            if modo == 'string_impulse':
                livelli = 1
            # Una regione copre le note vicine alla propria radice
            for i, midi in enumerate(radici):
                if self.annulla.is_set():
                    raise InterruptedError()
                y = s.risposta_corda(midi, soglia)
                g = s.gain(p, midi, s.bande(y), rif, fs)
                basso = da if i == 0 else midi - (passo - 1) // 2
                alto = (a if i == len(radici) - 1
                        else radici[i + 1] - (passo - 1) // 2 - 1)
                comune = dict(root_note=midi, notes=[basso, alto],
                              root_frequency=motore.frequenza(midi, p['la4']))
                for k in range(livelli):
                    vel = [1 + 127 * k // livelli, 127 * (k + 1) // livelli]
                    if modo == 'string_impulse':
                        scrittore.aggiungi(y, velocities=[1, 127], gain=g,
                                           **comune)
                    else:
                        forza = (p['forza'] / 100 if livelli == 1
                                 else (k + 0.5) / livelli)
                        scrittore.aggiungi(
                            g * s.completo(y, midi, forza),
                            velocities=vel, gain=1.0, force=forza, **comune)
                with self.lock:
                    self.esportazione = {'stato': 'in corso', 'fatte': i + 1,
                                         'totale': len(radici)}
            info = {
                'format': 'grafite.sample_bank', 'schema_version': 1,
                'name': nome, 'content': modo, 'sample_rate': fs,
                'sample_type': 'float32le', 'layout': 'planar',
                'created': dt.datetime.now(dt.timezone.utc).isoformat(
                    timespec='seconds'),
                'generator': {'name': 'corda_lab', 'engine': s.engine},
                'configuration': documento(nome, p, s.engine)}
            if modo == 'string_impulse':
                info['body'] = corpo(s)
            scrittore.chiudi(info)
            scrittore = None
            esito = {'stato': 'finita', 'file': str(percorso),
                     'mib': round(percorso.stat().st_size / 1048576, 1),
                     'regioni': len(radici) * livelli}
        except InterruptedError:
            esito = {'stato': 'annullata'}
        except Exception as exc:                # riportato nell'interfaccia
            esito = {'stato': 'errore', 'messaggio': str(exc) or repr(exc)}
        finally:
            if scrittore:
                scrittore.annulla()
        with self.lock:
            self.esportazione = esito


def corpo(s):
    """Tavola come risonatori pronti all'uso, per la modalita' a impulso.

    y = somma di gain[c] * g (1 - z^-1)^2 / (1 + a1 z^-1 + a2 z^-2) * x
    """
    if not s.tavola.attiva:
        return {'type': 'none', 'modes': []}
    _, g, a1, a2 = s.tavola.coefficienti()
    return {'type': 'modal', 'modes': [
        {'frequency': m[0], 'q': m[1], 'g': float(g[i]), 'a1': float(a1[i]),
         'a2': float(a2[i]), 'gain': [m[3] / m[2], m[4] / m[2]]}
        for i, m in enumerate(s.tavola.modi.tolist())]}


def documento(nome, parametri, engine=motore.VERSIONE):
    return {'format': FORMATO, 'version': 1, 'engine': engine,
            'name': nome, 'parameters': parametri}


def leggi_documento(dati):
    """Accetta una configurazione salvata; completa i parametri mancanti."""
    if not isinstance(dati, dict) or dati.get('format') != FORMATO:
        raise ValueError('Il file non è una configurazione di Corda')
    if dati.get('version') != 1:
        raise ValueError('Versione della configurazione non supportata')
    p = motore.valida(dati.get('parameters'))
    if dati.get('engine') == 1:
        # Il motore 1 misurava il volume in un altro modo: i valori iniziali
        # di allora vanno sostituiti con quelli attuali.
        for id, vecchio in (('uniforma', 50), ('pendenza', 0)):
            if p[id] == vecchio:
                p[id] = float(motore.PREDEFINITI[id])
    return {'nome': str(dati.get('name', ''))[:60], 'parametri': p}


class Richiesta(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    lab = None

    def log_message(self, *args):
        pass

    # Risposte

    def _invia(self, codice, tipo, dati):
        self.send_response(codice)
        self.send_header('Content-Type', tipo)
        self.send_header('Content-Length', str(len(dati)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; style-src 'self' 'unsafe-inline';"
                         " frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(dati)

    def _json(self, dati, codice=200):
        self._invia(codice, 'application/json; charset=utf-8',
                    json.dumps(dati, ensure_ascii=False).encode())

    def _audio(self, info, campioni):
        testo = json.dumps(info).encode()
        testo += b' ' * (-(len(testo) + 4) % 4)
        self._invia(200, 'application/octet-stream',
                    struct.pack('<I', len(testo)) + testo +
                    np.ascontiguousarray(campioni).tobytes())

    def _locale(self):
        """Rifiuta richieste da altri siti o nomi (DNS rebinding, CSRF)."""
        porta = self.server.server_address[1]
        host = {'127.0.0.1:%d' % porta, 'localhost:%d' % porta}
        origine = self.headers.get('Origin')
        return (self.headers.get('Host') in host and
                (origine is None or origine in {'http://' + h for h in host}))

    def _gestisci(self, azione):
        try:
            if not self._locale():
                self.close_connection = True
                return self._json({'errore': 'Richiesta non consentita'}, 403)
            azione()
        except Superata:
            self._json({'errore': 'superata'}, 409)
        except FileExistsError as exc:
            self._json({'errore': str(exc), 'esiste': True}, 409)
        except (ValueError, KeyError, TypeError) as exc:
            self._json({'errore': str(exc)}, 400)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except OSError as exc:
            self._json({'errore': str(exc)}, 500)

    def do_GET(self):
        self._gestisci(self._get)

    def do_POST(self):
        self._gestisci(self._post)

    def _get(self):
        via, _, coda = self.path.partition('?')
        q = dict(v.split('=', 1) for v in coda.split('&') if '=' in v)
        if via == '/api/schema':
            return self._json({'parametri': motore.PARAMETRI,
                               'fabbrica': motore.DI_FABBRICA,
                               'livello': self.lab.model.level,
                               'engine': self.lab.model.engine,
                               'centri': motore.CENTRI.tolist(),
                               'cartella': str(BANCHI)})
        if via == '/api/nota':
            midi = int(q['m'])
            if not motore.NOTA_MIN <= midi <= motore.NOTA_MAX:
                raise ValueError('nota fuori dalla tastiera')
            y, bande, rif = self.lab.nota(q['id'], midi)
            return self._audio({'bande': bande.tolist(),
                                'riferimento': rif.tolist()}, y)
        if via == '/api/tavola':
            s = self.lab.strumento(q['id'])
            h = s.impulso_tavola().astype('<f4')
            f, db = s.tavola.curva()
            return self._audio({'frame': h.shape[1], 'attiva': s.tavola.attiva,
                                'modi': len(s.tavola.modi), 'f': f.tolist(),
                                'db': np.round(db, 2).tolist()}, h)
        if via == '/api/configurazioni':
            nomi = sorted((f.stem for f in CONFIG.glob('*.json')),
                          key=str.casefold) if CONFIG.is_dir() else []
            return self._json(nomi)
        if via == '/api/esportazione':
            with self.lab.lock:
                return self._json(self.lab.esportazione)
        nome = 'index.html' if via == '/' else via[1:]
        file = WEB / nome
        if '/' in nome or file.suffix not in TIPI or not file.is_file():
            return self._json({'errore': 'non trovato'}, 404)
        self._invia(200, TIPI[file.suffix], file.read_bytes())

    def _post(self):
        lung = int(self.headers.get('Content-Length') or 0)
        if self.headers.get('X-Corda') != '1' or not 0 < lung <= MAX_CORPO:
            self.close_connection = True
            return self._json({'errore': 'Richiesta non valida'}, 400)
        r = json.loads(self.rfile.read(lung).decode())
        if not isinstance(r, dict):
            raise ValueError('Richiesta non valida')
        if self.path == '/api/prepara':
            s = self.lab.prepara(r.get('parametri'), r.get('fs'))
            return self._json({'id': s.id, 'corde': [
                s.numero_corde(m) for m in
                range(motore.NOTA_MIN, motore.NOTA_MAX + 1)]})
        if self.path == '/api/analisi':
            p = motore.valida(r.get('parametri'))
            midi = r.get('nota')
            if type(midi) is not int or not 21 <= midi <= 108:
                raise ValueError('nota non valida')
            y, _, _ = self.lab.nota(r.get('id'), midi)
            return self._json(motore.analizza(
                self.lab.strumento(r.get('id')), y, midi, p))
        if self.path == '/api/salva':
            nome = nome_file(r.get('nome'))
            file = CONFIG / (nome + '.json')
            if file.exists() and not r.get('sovrascrivi'):
                raise FileExistsError('Esiste già una configurazione con '
                                      'questo nome')
            doc = documento(nome, motore.valida(r.get('parametri')),
                            self.lab.model.engine)
            scrivi_atomico(file, json.dumps(doc, indent=2, ensure_ascii=False))
            return self._json({'nome': nome, 'file': str(file)})
        if self.path == '/api/carica':
            file = CONFIG / (nome_file(r.get('nome')) + '.json')
            if not file.is_file():
                raise ValueError('Configurazione non trovata')
            return self._json(leggi_documento(
                json.loads(file.read_text(encoding='utf-8'))))
        if self.path == '/api/importa':
            return self._json(leggi_documento(r.get('documento')))
        if self.path == '/api/esporta':
            self.lab.esporta(r)
            return self._json({'stato': 'in corso'})
        if self.path == '/api/annulla':
            self.lab.annulla.set()
            return self._json({})
        return self._json({'errore': 'non trovato'}, 404)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def crea_server(porta, model=motore.Strumento):
    class Handler(Richiesta):
        lab = Laboratorio(model)

    return Server(('127.0.0.1', porta), Handler)


def main():
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--porta', type=int, default=8765)
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--candidate', action='store_true',
                   help='Anteprima del motore 3, anche per le esportazioni')
    a = p.parse_args()
    model = motore.Strumento
    if a.candidate:
        from candidate import Candidate
        model = Candidate
    try:
        server = crea_server(a.porta, model)
    except OSError:
        server = crea_server(0, model)             # porta occupata: una libera
    indirizzo = 'http://127.0.0.1:%d/' % server.server_address[1]
    print('Corda è attivo su {}\nCtrl+C per chiudere.'.format(indirizzo),
          flush=True)
    if not a.no_browser:
        webbrowser.open(indirizzo)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nChiuso.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
