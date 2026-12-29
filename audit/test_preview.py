"""Integration and numerical tests for the opt-in lab engine."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request

import numpy as np

import banco
import corda_app as app
import motore as m
from candidate import Candidate
from offline import dispatch


class PreviewTests(unittest.TestCase):
    def test_identity_and_http(self):
        for model in (m.Strumento, Candidate):
            lab = app.Laboratorio(model)
            with patch.object(app.Richiesta, 'lab', lab):
                request = Request('http://127.0.0.1:8765/api/schema')
                with dispatch(request) as r:
                    schema = json.load(r)
            self.assertEqual(schema['engine'], model.engine)
            self.assertEqual(schema['livello'], model.level)
            s = lab.prepara({}, 48000)
            self.assertIs(lab.strumento(s.id), s)
            self.assertEqual(s.id, model.fingerprint(s.p, 48000))
        self.assertNotEqual(s.id, m.impronta(s.p, 48000))
        self.assertEqual(app.Laboratorio().model.engine, 2)

    def test_tail_and_late_return(self):
        s = Candidate({})
        block = s.fs // 20
        x = np.zeros(40 * block + 1)
        x[:block] = 1
        x[20 * block:21 * block] = 0.1
        x[21 * block:] = 0.00005
        y = s._taglia(x, -80)
        self.assertGreater(len(y), 23 * block)
        self.assertLess(len(y), len(x))
        self.assertEqual(y[-1], 0)
        np.testing.assert_array_equal(y[:21 * block], x[:21 * block])
        diff = x - np.pad(y, (0, len(x) - len(y)))
        self.assertLessEqual(np.sum(diff ** 2), 1e-8 * np.sum(x ** 2))
        self.assertEqual(len(s._taglia(x, -120)), len(x))
        active = s._taglia(np.ones_like(x), -80)
        self.assertEqual(active[-1], 0)
        self.assertAlmostEqual(active[-5 * block], 0.5, places=3)
        self.assertFalse(s._taglia(x * 0, -80).any())

    def test_headroom_once(self):
        for model in (m.Strumento, Candidate):
            s = model({})
            bands = np.ones_like(m.CENTRI)
            gain = s.gain(s.p, 60, bands, bands, s.fs)
            original = m.guadagno(s.p, 60, bands, bands, s.fs)
            self.assertAlmostEqual(gain / original, model.level / m.LIVELLO)

    def test_guitar_bank_roundtrip(self):
        lab = app.Laboratorio(Candidate)
        params = m.valida(dict(m._CHITARRA, durata=2, forza=10))
        with tempfile.TemporaryDirectory() as directory:
            files = {}
            for mode in ('string_impulse', 'final_audio'):
                path = Path(directory) / (mode + '.gbk')
                with patch.object(app, 'BANCHI', Path(directory)):
                    lab._esporta(params, 48000, mode, mode, 108, 108, 1, 1,
                                 -80, path)
                self.assertEqual(lab.esportazione['stato'], 'finita')
                bank = banco.Banco(path)
                self.assertEqual(bank.info['generator']['engine'], 3)
                self.assertEqual(bank.info['configuration']['engine'], 3)
                region = bank.regione(108)
                files[mode] = bank.leggi(region) * region['gain']
        s = Candidate(params)
        ref = s.completo(files['string_impulse'][0], 108, 0.1)
        actual = files['final_audio']
        self.assertLess(np.linalg.norm(actual - ref) / np.linalg.norm(ref),
                        1e-5)

    def test_browser_parity(self):
        # Load the actual browser functions without starting a DOM session.
        code = (app.WEB / 'app.js').read_text()
        code = code[:code.index('let piega =')]
        js = code + """
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
for (const test of cases) {
  engine = test.engine;
  LIVELLO = test.level;
  CENTRI = test.centers;
  vociVolume.clear();
  const h = eccitazione(test.params, test.key, test.force);
  const gain = guadagno(test.params, test.key, test.note);
  console.log(JSON.stringify([gain, Array.from(h)]));
}
"""
        tests, refs = [], []
        for model in (m.Strumento, Candidate):
            for key, v in ((21, 127), (60, 64), (107, 5), (108, 13),
                           (108, 14), (108, 1)):
                p = m.valida(m._CHITARRA)
                force = max(0.02, v / 127)
                bands = np.linspace(0.1, 2, len(m.CENTRI))
                note = dict(bande=bands.tolist(), riferimento=bands.tolist())
                tests.append(dict(engine=model.engine, params=p, key=key,
                                  level=model.level, force=force, note=note,
                                  centers=m.CENTRI.tolist()))
                refs.append((model.gain(p, key, bands, bands, 48000),
                             model.excite(p, key, force, 48000)))
        result = subprocess.run(['node', '-e', js], input=json.dumps(tests),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(refs))
        for line, (gain, samples) in zip(lines, refs):
            g, h = json.loads(line)
            np.testing.assert_allclose(g, gain, rtol=2e-5)
            np.testing.assert_allclose(h, samples, rtol=1e-6, atol=1e-8)


if __name__ == '__main__':
    unittest.main()
