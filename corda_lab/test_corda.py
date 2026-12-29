"""Verifiche del motore, dei file e del server:  python3 -m unittest"""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import numpy as np

import banco
import corda_app
import motore


class Motore(unittest.TestCase):
    def test_accordatura_e_decadimento(self):
        s = motore.Strumento({})
        for midi in (33, 48, 60, 72, 84):
            y = s.risposta_corda(midi)
            a = motore.analizza(s, y, midi, s.p)
            self.assertLess(abs(a['parziali'][0]['cent']), 5)
            self.assertLess(a['iniziale'], 0)

    def test_doppio_decadimento(self):
        a = {}
        for corde in ('auto', '1'):
            s = motore.Strumento({'corde': corde})
            a[corde] = motore.analizza(s, s.risposta_corda(60), 60, s.p)
        self.assertLess(a['auto']['iniziale'], 2.5 * a['auto']['finale'])
        self.assertGreater(a['1']['iniziale'], 1.5 * a['1']['finale'])

    def test_volume_uniforme(self):
        # Volume percepito entro 4 dB dalla pendenza richiesta, picchi
        # sotto il fondo scala a forza media.
        for f in motore.DI_FABBRICA:
            s = motore.Strumento(f['parametri'])
            rif = s.bande_riferimento()
            for midi in (24, 45, 60, 80, 100):
                y = s.risposta_corda(midi)
                g = motore.guadagno(s.p, midi, s.bande(y), rif, s.fs)
                z = g * s.completo(y, midi, 0.5)
                self.assertLess(abs(z).max(), 1, (f['nome'], midi))
                n = int(0.25 * s.fs)
                z = z[:, :n] * np.exp(-np.arange(n) / (0.1 * s.fs))
                q = np.fft.rfftfreq(n, 1 / s.fs)
                e = (abs(np.fft.rfft(z, axis=1)) ** 2).mean(axis=0) * 2 / n
                v = np.sqrt(np.sum(e * (motore._pesi_a(q) ** 2 + 0.01)) /
                            (0.05 * s.fs))
                atteso = motore.LIVELLO * 10 ** (
                    s.p['pendenza'] * (midi - 60) / 87 / 20)
                self.assertLess(abs(20 * np.log10(v / atteso)), 4,
                                (f['nome'], midi))

    def test_estremi_stabili(self):
        rng = np.random.default_rng(1)
        for _ in range(25):
            p = {}
            for d in motore.PARAMETRI:
                if 'scelte' in d:
                    p[d['id']] = str(rng.choice([s[0] for s in d['scelte']]))
                else:
                    p[d['id']] = float(rng.choice([d['min'], d['max'],
                                                   d['valore']]))
            p['durata'], p['simpatia'] = 2, 'no'
            s = motore.Strumento(p)
            for midi in (21, 60, 108):
                y = s.risposta_corda(midi)
                self.assertTrue(np.isfinite(y).all(), p)
                self.assertGreater(motore.volume(
                    s.p, s.bande(y), midi, s.fs), 0)
                f = s.completo(y, midi, 0.5)
                self.assertTrue(np.isfinite(f).all(), p)
                # il suono non deve crescere verso la fine
                self.assertLessEqual(abs(f[:, -2000:]).max(),
                                     abs(f).max() * 1.0001)
                json.dumps(motore.analizza(s, y, midi, s.p), allow_nan=False)

    def test_parametri_vivi_non_cambiano_impronta(self):
        base = motore.valida({})
        for d in motore.PARAMETRI:
            altro = dict(base)
            altro[d['id']] = (d['scelte'][-1][0] if 'scelte' in d
                              and d['scelte'][-1][0] != d['valore']
                              else d['scelte'][0][0] if 'scelte' in d
                              else d['max'] if d['valore'] != d['max']
                              else d['min'])
            altro = motore.valida(altro)
            uguale = (motore.impronta(base, 48000) ==
                      motore.impronta(altro, 48000))
            self.assertEqual(uguale, d['vivo'], d['id'])

    def test_rifiuta_valori_errati(self):
        for p in ({'x': 1}, {'forza': 101}, {'forza': float('nan')},
                  {'forza': '5'}, {'tavola': 'x'}, None):
            with self.assertRaises(ValueError):
                motore.valida(p)


class Banchi(unittest.TestCase):
    def test_andata_e_ritorno_e_danni(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'a.gbk'
            s = banco.Scrittore(f)
            x = np.random.default_rng(0).normal(size=(2, 1001)).astype('f4')
            s.aggiungi(x, root_note=60, notes=[60, 60], velocities=[1, 127],
                       gain=1.0)
            s.chiudi({'name': 'a', 'content': 'x', 'sample_rate': 48000})
            b = banco.Banco(f)
            np.testing.assert_array_equal(b.leggi(b.regione(60)), x)
            dati = bytearray(f.read_bytes())
            dati[100] ^= 1
            f.write_bytes(dati)
            with self.assertRaises(ValueError):
                banco.Banco(f).leggi(banco.Banco(f).info['regions'][0])
            f.write_bytes(dati[:-3])
            with self.assertRaises(ValueError):
                banco.Banco(f)


class Applicazione(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        corda_app.CONFIG = Path(self.dir.name) / 'c'
        corda_app.BANCHI = Path(self.dir.name) / 'b'
        self.server = corda_app.crea_server(0)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def chiama(self, via, corpo=None, **testate):
        dati = None if corpo is None else json.dumps(corpo).encode()
        r = urllib.request.Request(self.url + via, dati,
                                   dict({'X-Corda': '1'}, **testate))
        with urllib.request.urlopen(r) as x:
            return json.loads(x.read())

    def errore(self, codice, *a, **k):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.chiama(*a, **k)
        self.assertEqual(c.exception.code, codice)
        c.exception.close()

    def test_salva_e_ricarica(self):
        p = {'rigidita': 7.5, 'tavola': 'chitarra'}
        self.chiama('/api/salva', {'nome': 'Prova è 1', 'parametri': p})
        self.assertEqual(self.chiama('/api/configurazioni'), ['Prova è 1'])
        r = self.chiama('/api/carica', {'nome': 'Prova è 1'})['parametri']
        self.assertEqual(r, motore.valida(p))
        self.errore(409, '/api/salva', {'nome': 'Prova è 1', 'parametri': p})
        for nome in ('../x', '', 'a/b', '.x'):
            self.errore(400, '/api/salva', {'nome': nome, 'parametri': p})

    def test_configurazione_del_motore_1(self):
        doc = corda_app.documento('v', motore.valida(
            {'uniforma': 50, 'pendenza': 3}))
        self.assertEqual(self.chiama('/api/importa', {'documento': doc})
                         ['parametri']['uniforma'], 50)
        doc['engine'] = 1
        p = self.chiama('/api/importa', {'documento': doc})['parametri']
        self.assertEqual((p['uniforma'], p['pendenza']), (100, 3))

    def test_accesso_solo_locale(self):
        self.errore(403, '/api/schema', Host='altro.example')
        self.errore(403, '/api/salva', {}, Origin='http://altro.example')
        self.errore(400, '/api/salva', {}, **{'X-Corda': '0'})
        self.errore(404, '/..%2fmotore.py')
        self.errore(404, '/../motore.py')

    def esporta(self, **extra):
        r = dict(nome='b', contenuto='final_audio', da=60, a=66, passo=3,
                 livelli=2, fs=44100, soglia=-60, parametri={'durata': 2})
        r.update(extra)
        self.chiama('/api/esporta', r)
        while True:
            e = self.chiama('/api/esportazione')
            if e['stato'] != 'in corso':
                return e
            time.sleep(0.05)

    def test_esporta_completo(self):
        e = self.esporta()
        self.assertEqual(e['stato'], 'finita', e)
        b = banco.Banco(e['file'])
        self.assertEqual(len(b.info['regions']), 6)
        for nota in range(60, 67):
            for vel in (1, 64, 65, 127):
                b.leggi(b.regione(nota, vel))
        self.errore(409, '/api/esporta', dict(
            nome='b', contenuto='final_audio', da=60, a=60, passo=1, livelli=1,
            fs=48000, soglia=-60, parametri={}))

    def test_impulso_ricostruisce_il_suono_completo(self):
        comuni = dict(da=60, a=60, passo=1, livelli=1, fs=48000)
        a = banco.Banco(self.esporta(nome='x', **comuni)['file'])
        b = banco.Banco(self.esporta(nome='y', contenuto='string_impulse',
                                     **comuni)['file'])
        ra, rb = a.regione(60), b.regione(60)
        p = b.info['configuration']['parameters']
        x = motore.convolvi(b.leggi(rb)[0] * rb['gain'], motore.eccitazione(
            p, 60, p['forza'] / 100, 48000))[:12000]
        y = np.zeros((2, len(x)))
        for m in b.info['body']['modes']:       # come farebbe GRAFITE
            s1 = s2 = 0.0
            u = np.empty(len(x))
            for i, v in enumerate(x * m['g']):
                o = v + s1
                s1 = -2 * v - m['a1'] * o + s2
                s2 = v - m['a2'] * o
                u[i] = o
            y += np.outer(m['gain'], u)
        z = a.leggi(ra)[:, :len(x)]
        self.assertLess(np.sqrt(((y - z) ** 2).mean() / (z ** 2).mean()), 1e-3)


if __name__ == '__main__':
    unittest.main()
