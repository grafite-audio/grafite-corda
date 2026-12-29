#!/usr/bin/env python3
"""Banco di note in un unico file binario (.gbk): scrittura e lettura.

Struttura (little-endian):

    0   8 byte   firma  b"GRAFBANK"
    8   uint32   versione del formato (1)
    12  uint32   riservato (0)
    16  uint64   posizione della descrizione JSON
    24  uint64   lunghezza della descrizione JSON
    32  ...      zeri fino al byte 64
    64  ...      campioni float32, un canale dopo l'altro (planari);
                 ogni regione inizia a un multiplo di 64 byte
    ...          descrizione JSON (UTF-8), in fondo al file

Uso da terminale:
    python3 banco.py banco.gbk                       descrive e verifica
    python3 banco.py banco.gbk --estrai 60 do4.wav   estrae una nota in WAV
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import wave

import numpy as np

FIRMA = b'GRAFBANK'
VERSIONE = 1
ALLINEA = 64
_TESTA = struct.Struct('<8sIIQQ')


class Scrittore:
    """Scrive su un file temporaneo e lo pubblica solo se completo."""

    def __init__(self, percorso):
        self.percorso = Path(percorso)
        fd, nome = tempfile.mkstemp(prefix='.banco_', suffix='.tmp',
                                    dir=str(self.percorso.parent))
        self._temp = Path(nome)
        self._f = os.fdopen(fd, 'wb')
        self._f.write(bytes(ALLINEA))
        self.regioni = []

    def aggiungi(self, campioni, **descrizione):
        """campioni: array (canali, frame)."""
        dati = np.atleast_2d(np.asarray(campioni)).astype('<f4')
        if not np.isfinite(dati).all():
            raise ValueError('campioni non finiti')
        grezzi = dati.tobytes()
        self._allinea()
        self.regioni.append(dict(
            descrizione, offset=self._f.tell(), frames=int(dati.shape[1]),
            channels=int(dati.shape[0]),
            sha256=hashlib.sha256(grezzi).hexdigest()))
        self._f.write(grezzi)

    def _allinea(self):
        resto = -self._f.tell() % ALLINEA
        self._f.write(bytes(resto))

    def chiudi(self, descrizione):
        self._allinea()
        testo = json.dumps(dict(descrizione, regions=self.regioni),
                           ensure_ascii=False, allow_nan=False).encode()
        inizio = self._f.tell()
        self._f.write(testo)
        self._f.seek(0)
        self._f.write(_TESTA.pack(FIRMA, VERSIONE, 0, inizio, len(testo)))
        self._f.close()
        os.replace(str(self._temp), str(self.percorso))

    def annulla(self):
        self._f.close()
        if self._temp.exists():
            self._temp.unlink()


class Banco:
    """Lettura di un banco; i campioni si leggono una regione alla volta."""

    def __init__(self, percorso):
        self.percorso = Path(percorso)
        self.dimensione = self.percorso.stat().st_size
        with open(str(self.percorso), 'rb') as f:
            testa = f.read(_TESTA.size)
            if len(testa) < _TESTA.size:
                raise ValueError('file troppo corto')
            firma, versione, _, inizio, lung = _TESTA.unpack(testa)
            if firma != FIRMA:
                raise ValueError('non e\' un banco di note')
            if versione != VERSIONE:
                raise ValueError('versione non supportata: %d' % versione)
            if inizio + lung != self.dimensione or lung > 64 << 20:
                raise ValueError('file incompleto o danneggiato')
            f.seek(inizio)
            self.info = json.loads(f.read(lung).decode())
        for r in self.info['regions']:
            fine = r['offset'] + 4 * r['frames'] * r['channels']
            if r['offset'] < ALLINEA or r['offset'] % ALLINEA or fine > inizio:
                raise ValueError('regione fuori dai limiti')

    def leggi(self, regione, verifica=True):
        r = regione
        with open(str(self.percorso), 'rb') as f:
            f.seek(r['offset'])
            grezzi = f.read(4 * r['frames'] * r['channels'])
        if verifica and hashlib.sha256(grezzi).hexdigest() != r['sha256']:
            raise ValueError('campioni alterati, nota %d' % r['root_note'])
        return np.frombuffer(grezzi, '<f4').reshape(r['channels'], r['frames'])

    def regione(self, nota, velocity=64):
        for r in self.info['regions']:
            if (r['notes'][0] <= nota <= r['notes'][1] and
                    r['velocities'][0] <= velocity <= r['velocities'][1]):
                return r
        raise KeyError('nota %d non presente' % nota)


def scrivi_wav(percorso, campioni, fs):
    """WAV a 16 bit, normalizzato se supera il fondo scala."""
    y = np.atleast_2d(campioni)
    picco = abs(y).max()
    y = y / picco if picco > 1 else y
    with wave.open(str(percorso), 'wb') as f:
        f.setnchannels(y.shape[0])
        f.setsampwidth(2)
        f.setframerate(fs)
        f.writeframes((y.T * 32767).astype('<i2').tobytes())


def main():
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('file')
    p.add_argument('--estrai', nargs=2, metavar=('NOTA', 'WAV'),
                   help='estrae una nota MIDI in un file WAV')
    p.add_argument('--velocity', type=int, default=64)
    a = p.parse_args()
    try:
        b = Banco(a.file)
        if a.estrai:
            r = b.regione(int(a.estrai[0]), a.velocity)
            scrivi_wav(a.estrai[1], b.leggi(r) * r['gain'],
                       b.info['sample_rate'])
            print('Salvato:', a.estrai[1])
            return
        for r in b.info['regions']:
            b.leggi(r)
    except (OSError, ValueError, KeyError) as exc:
        p.exit(1, 'Errore: {}\n'.format(exc))
    i = b.info
    print('{} | {} | {} Hz | {} regioni | {:.1f} MiB | integro'.format(
        i['name'], i['content'], i['sample_rate'], len(i['regions']),
        b.dimensione / 1048576))


if __name__ == '__main__':
    main()
