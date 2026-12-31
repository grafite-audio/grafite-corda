"""Test the physical model, bank format and local application."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

import numpy as np

import bank
import corda_app
import engine


class EngineTests(unittest.TestCase):

    def test_tuning_and_decay(self):
        s = engine.Instrument({})
        for midi in (33, 48, 60, 72, 84):
            y = s.string_response(midi)
            a = engine.analyze(s, y, midi, s.p)
            self.assertLess(abs(a['partials'][0]['cent']), 5)
            self.assertLess(a['early'], 0)

    def test_double_decay(self):
        a = {}
        for strings in ('auto', '1'):
            s = engine.Instrument({'strings': strings})
            a[strings] = engine.analyze(s, s.string_response(60), 60, s.p)
        self.assertLess(a['auto']['early'], 2.5 * a['auto']['late'])
        self.assertGreater(a['1']['early'], 1.5 * a['1']['late'])

    def test_uniform_level(self):
        for f in engine.LAB_PRESETS:
            s = engine.Instrument(f['parameters'])
            ref = s.reference_bands()
            for midi in (24, 45, 60, 80, 100):
                y = s.string_response(midi)
                g = engine.gain(s.p, midi, s.bands(y), ref, s.fs)
                z = g * s.render(y, midi, 0.5)
                self.assertLess(abs(z).max(), 1, (f['name'], midi))
                n = int(0.25 * s.fs)
                z = z[:, :n] * np.exp(-np.arange(n) / (0.1 * s.fs))
                q = np.fft.rfftfreq(n, 1 / s.fs)
                e = (abs(np.fft.rfft(z, axis=1)) ** 2).mean(axis=0) * 2 / n
                v = np.sqrt(np.sum(e * (engine._a_weights(q) ** 2 + 0.01)) /
                            (0.05 * s.fs))
                expected = engine.LEVEL * 10 ** (
                    s.p['tilt'] * (midi - 60) / 87 / 20)
                self.assertLess(abs(20 * np.log10(v / expected)), 4,
                                (f['name'], midi))

    def test_stable_extremes(self):
        rng = np.random.default_rng(1)
        for _ in range(25):
            p = {}
            for d in engine.PARAMETERS:
                if 'choices' in d:
                    p[d['id']] = str(rng.choice([s[0] for s in d['choices']]))
                else:
                    p[d['id']] = float(rng.choice([d['min'], d['max'],
                                                   d['value']]))
            p['duration'], p['sympathetic'] = 2, 'no'
            s = engine.Instrument(p)
            for midi in (21, 60, 108):
                y = s.string_response(midi)
                self.assertTrue(np.isfinite(y).all(), p)
                self.assertGreater(engine.volume(
                    s.p, s.bands(y), midi, s.fs), 0)
                f = s.render(y, midi, 0.5)
                self.assertTrue(np.isfinite(f).all(), p)
                self.assertLessEqual(abs(f[:, -2000:]).max(),
                                     abs(f).max() * 1.0001)
                json.dumps(engine.analyze(s, y, midi, s.p), allow_nan=False)

    def test_live_parameters_preserve_fingerprint(self):
        base = engine.validate({})
        for d in engine.PARAMETERS:
            other = dict(base)
            other[d['id']] = (d['choices'][-1][0] if 'choices' in d
                              and d['choices'][-1][0] != d['value']
                              else d['choices'][0][0] if 'choices' in d
                              else d['max'] if d['value'] != d['max']
                              else d['min'])
            other = engine.validate(other)
            equal = (engine.fingerprint(base, 48000) ==
                      engine.fingerprint(other, 48000))
            self.assertEqual(equal, d['live'], d['id'])

    def test_invalid_values_rejected(self):
        for p in ({'x': 1}, {'force': 101}, {'force': float('nan')},
                  {'force': '5'}, {'soundboard': 'x'}, None):
            with self.assertRaises(ValueError):
                engine.validate(p)


class BankTests(unittest.TestCase):

    def test_bank_round_trip_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'a.gbk'
            s = bank.BankWriter(f)
            x = np.random.default_rng(0).normal(size=(2, 1001)).astype('f4')
            s.add(x, root_note=60, notes=[60, 60], velocities=[1, 127],
                       gain=1.0)
            s.close({'name': 'a', 'content': 'x', 'sample_rate': 48000})
            b = bank.Bank(f)
            np.testing.assert_array_equal(b.read(b.region(60)), x)
            data = bytearray(f.read_bytes())
            data[100] ^= 1
            f.write_bytes(data)
            with self.assertRaises(ValueError):
                bank.Bank(f).read(bank.Bank(f).info['regions'][0])
            f.write_bytes(data[:-3])
            with self.assertRaises(ValueError):
                bank.Bank(f)


class ApplicationTests(unittest.TestCase):

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        corda_app.CONFIG = Path(self.dir.name) / 'c'
        corda_app.BANKS = Path(self.dir.name) / 'b'
        self.server = corda_app.create_server(0)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def call(self, route, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.url + route, data,
                                   dict({'X-Corda': '1'}, **headers))
        with urllib.request.urlopen(r) as x:
            return json.loads(x.read())

    def error(self, code, *a, **k):
        with self.assertRaises(urllib.error.HTTPError) as c:
            self.call(*a, **k)
        self.assertEqual(c.exception.code, code)
        c.exception.close()

    def test_piano_voicings(self):
        presets = self.call('/api/schema')['factory']
        original = engine.FACTORY_PRESETS + engine.PIANO_VOICINGS
        self.assertEqual(presets[:len(original)], original)
        variants = presets[len(original):]
        self.assertEqual(len(variants), 6)
        for i, variant in enumerate(variants):
            base = [original[0], original[6], original[7]][i // 2]
            label, q = [('Close Unison', 35), ('Damped Board', 24)][i % 2]
            self.assertEqual(variant['name'], base['name'] + ' - ' + label)
            expected = engine.validate(base['parameters'])
            expected.update(detuning=0.35, board_q=q)
            self.assertEqual(engine.validate(variant['parameters']), expected)

    def test_prepare_play_and_analyze(self):
        params = {'duration': 2}
        prepared = self.call('/api/prepare', dict(parameters=params, fs=48000))
        self.assertEqual(len(prepared['strings']), 88)
        instrument = prepared['id']
        for route in ('soundboard', 'note'):
            url = f'{self.url}/api/{route}?id={instrument}&m=60'
            with urllib.request.urlopen(urllib.request.Request(url)) as reply:
                data = reply.read()
            start = 4 + int.from_bytes(data[:4], 'little')
            info = json.loads(data[4:start])
            samples = np.frombuffer(data[start:], '<f4')
            self.assertTrue(np.isfinite(samples).all())
            self.assertGreater(abs(samples).max(), 0)
            if route == 'soundboard':
                self.assertEqual(samples.size, 2 * info['frame'])
            else:
                self.assertEqual(len(info['bands']), len(engine.CENTERS))
        analysis = self.call('/api/analysis', dict(
            id=instrument, note=60, parameters=params))
        self.assertEqual(analysis['note'], 60)
        self.assertTrue(analysis['partials'])

    def test_save_and_reload(self):
        p = {'stiffness': 7.5, 'soundboard': 'guitar'}
        self.call('/api/save', {'name': 'Test é 1', 'parameters': p})
        self.assertEqual(self.call('/api/configurations'), ['Test é 1'])
        r = self.call('/api/load', {'name': 'Test é 1'})['parameters']
        self.assertEqual(r, engine.validate(p))
        self.error(409, '/api/save', {'name': 'Test é 1', 'parameters': p})
        for name in ('../x', '', 'a/b', '.x'):
            self.error(400, '/api/save', {'name': name, 'parameters': p})

    def test_engine_1_migration(self):
        doc = corda_app.configuration_document('v', engine.validate(
            {'leveling': 50, 'tilt': 3}))
        self.assertEqual(self.call('/api/import_config', {'configuration_document': doc})
                         ['parameters']['leveling'], 50)
        doc['engine'] = 1
        p = self.call('/api/import_config', {'configuration_document': doc})['parameters']
        self.assertEqual((p['leveling'], p['tilt']), (100, 3))

    def test_local_access_only(self):
        self.error(403, '/api/schema', Host='other.example')
        self.error(403, '/api/save', {}, Origin='http://other.example')
        self.error(400, '/api/save', {}, **{'X-Corda': '0'})
        self.error(404, '/..%2fengine.py')
        self.error(404, '/../engine.py')

    def export_bank(self, **extra):
        r = dict(name='b', content='final_audio', first=60, last=66, step=3,
                 levels=2, fs=44100, threshold=-60, parameters={'duration': 2})
        r.update(extra)
        self.call('/api/export_bank', r)
        while True:
            e = self.call('/api/export_status')
            if e['status'] != 'running':
                return e
            time.sleep(0.05)

    def test_full_audio_export(self):
        e = self.export_bank()
        self.assertEqual(e['status'], 'complete', e)
        b = bank.Bank(e['file'])
        self.assertEqual(len(b.info['regions']), 6)
        for note in range(60, 67):
            for vel in (1, 64, 65, 127):
                b.read(b.region(note, vel))
        self.error(409, '/api/export_bank', dict(
            name='b', content='final_audio', first=60, last=60, step=1, levels=1,
            fs=48000, threshold=-60, parameters={}))

    def test_impulse_reconstructs_full_audio(self):
        shared = dict(first=60, last=60, step=1, levels=1, fs=48000)
        a = bank.Bank(self.export_bank(name='x', **shared)['file'])
        b = bank.Bank(self.export_bank(name='y', content='string_impulse',
                                     **shared)['file'])
        ra, rb = a.region(60), b.region(60)
        p = b.info['configuration']['parameters']
        x = engine.convolve(b.read(rb)[0] * rb['gain'], engine.excitation(
            p, 60, p['force'] / 100, 48000))[:12000]
        y = np.zeros((2, len(x)))
        for m in b.info['body']['modes']:
            s1 = s2 = 0.0
            u = np.empty(len(x))
            for i, v in enumerate(x * m['g']):
                o = v + s1
                s1 = -2 * v - m['a1'] * o + s2
                s2 = v - m['a2'] * o
                u[i] = o
            y += np.outer(m['gain'], u)
        z = a.read(ra)[:, :len(x)]
        self.assertLess(np.sqrt(((y - z) ** 2).mean() / (z ** 2).mean()), 1e-3)


if __name__ == '__main__':
    unittest.main()
