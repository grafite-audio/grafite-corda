"""Measure excitation, bridge convolution and independent board tails."""

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'corda_lab'), str(ROOT / 'audit')]

import bank
from candidate import Candidate
import corda_app as app
import engine
import legacy
import reference
from test_rendered_voice import resample


def relative(actual, expected):
    return np.linalg.norm(actual - expected) / np.linalg.norm(expected)


class ImpulseVoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'impulse.gbk'
        self.output = self.root / 'out.bin'

    def export(self, model, params, key, rate=48000, width=0):
        lab = app.Lab(model)
        with patch.object(app, 'BANKS', self.root):
            lab._export(engine.validate(params), rate, 'Test', 'string_impulse',
                        key, key + width, 4, 1, -80, self.path)
        self.assertEqual(lab.export_status['status'], 'complete')

    def render(self, key, velocity, rate=48000, block=257, reject=False):
        result = subprocess.run(
            [DRIVER, self.path, str(rate), str(key), str(velocity),
             str(block), self.output], capture_output=True, text=True,
            timeout=90)
        self.assertEqual(result.returncode, int(reject), result.stderr)
        if reject:
            return
        k, b, m, n = map(int, result.stdout.split())
        with self.output.open('rb') as stream:
            kernel = np.fromfile(stream, 'f8', k)
            bridge = np.fromfile(stream, 'f4', b)
            mix = np.fromfile(stream, 'f8', m)
            audio = np.fromfile(stream, 'f4').reshape(2, n)
        self.assertEqual(m, k + b - 1)
        self.assertTrue(np.isfinite(audio).all())
        return kernel, bridge, mix, audio

    def compare(self, model, key, velocity, rate, folder=None):
        reader = bank.Bank(self.path)
        region = reader.region(key, velocity)
        raw = reader.read(region)[0]
        if key != region['root_note']:
            raw = resample(raw[None, :], key - region['root_note'])[0]
        p = app.read_document(reader.info['configuration'])['parameters']
        s = model(p, rate)
        force = velocity / 127
        kernel, bridge, mix, audio = self.render(key, velocity, rate)
        expected = s.excite(p, key, force, rate)
        self.assertLess(relative(kernel, expected), 1e-10)
        if folder:
            np.testing.assert_array_equal(
                bridge, np.fromfile(folder / 'bridge.f32', '<f4'))
            np.testing.assert_array_equal(
                kernel.astype('f4'),
                np.fromfile(folder / 'excitation.f32', '<f4'))
        if key == region['root_note']:
            np.testing.assert_array_equal(bridge, raw)
        else:
            self.assertLess(relative(bridge, raw), 2e-6)
        # Match double accumulation even on NumPy versions with float32 FFT.
        signal = engine.convolve(bridge.astype(float), expected)
        signal *= region['gain']
        error = relative(mix, signal)
        self.assertLess(error, 1e-9)
        if folder:
            target = np.fromfile(folder / 'stereo.f32', '<f4').reshape(2, -1)
        else:
            target = s.render(bridge, key, force) * region['gain']
        stereo_error = relative(audio[:, :len(mix)], target)
        print(f'{rate} Hz key {key} v{velocity} mix {20*np.log10(error):.2f}'
              f' dB stereo {20*np.log10(stereo_error):.2f} dB', flush=True)
        self.assertLess(stereo_error, 1e-4)
        if s.soundboard.enabled:
            self.assertGreater(audio.shape[1], len(mix))
            self.assertTrue(np.any(audio[:, len(mix):]))
            self.assertFalse(audio[:, -1].any())
        else:
            np.testing.assert_array_equal(audio[0], mix.astype('f4'))
            np.testing.assert_array_equal(audio[0], audio[1])
        return audio

    def test_reference_stages(self):
        data = reference.generate(self.root)
        reference.compare(data, json.loads(reference.BASELINE.read_text()))
        for index, key, velocity, rate in reference.CASES:
            with self.subTest(index=index, key=key, velocity=velocity):
                params = engine.FACTORY_PRESETS[index]['parameters']
                self.export(Candidate, params, key, rate)
                folder = self.root / f'p{index}-k{key}-v{velocity}-{rate}'
                self.compare(Candidate, key, velocity, rate, folder)

    def test_legacy_pick_and_partitioning(self):
        params = dict(engine._GUITAR, duration=2, a4=442)
        self.export(engine.Instrument, params, 108)
        reader = bank.Bank(self.path)
        doc = reader.info
        config = doc['configuration']
        config['format'] = legacy.FORMAT
        values = {v: k for k, v in legacy._VALUES.items()}
        p = config['parameters']
        config['parameters'] = {
            k: values.get(p[v], p[v]) for k, v in legacy._KEYS.items()}
        self.rewrite(doc)
        expected = self.compare(engine.Instrument, 108, 13, 48000)
        actual = self.render(108, 13, block=4096)[-1]
        np.testing.assert_array_equal(actual, expected)

    def test_rigid_bridge_and_shift(self):
        params = dict(excitation_type='impulse', soundboard='none',
                      cutoff=4500, duration=2)
        self.export(Candidate, params, 60, width=2)
        self.compare(Candidate, 62, 1, 48000)

    def rewrite(self, doc):
        data = self.path.read_bytes()
        offset = struct.unpack_from('<Q', data, 16)[0]
        text = json.dumps(doc).encode()
        self.path.write_bytes(data[:24] + struct.pack('<Q', len(text))
                              + data[32:offset] + text)

    def test_invalid_parameters(self):
        self.export(Candidate, {'duration': 2}, 60)
        doc = bank.Bank(self.path).info
        p = doc['configuration']['parameters']
        for field, value in [('shape', 0), ('cutoff', True),
                             ('excitation_type', 'unknown'), ('a4', 100),
                             ('dynamics', 5), ('bass_contact', -1),
                             ('treble_contact', 12), ('la4', 440),
                             ('release', 0), ('undamped_from', 70.5),
                             ('rilascio', 0.3)]:
            doc['configuration']['parameters'] = dict(p, **{field: value})
            self.rewrite(doc)
            self.render(60, 127, reject=True)

    def test_isolated_mode_tail(self):
        # A one-frame force makes every later sample a board-only response.
        rate = 48000
        frequency, q = 500, 12
        angle = 2 * np.pi * frequency / rate
        pole = np.exp(-angle / (2 * q) + 1j * angle)
        mode = dict(frequency=frequency, q=q, gain=[0.5, -0.25],
                    g=0.25, a1=-2 * pole.real, a2=abs(pole)**2)
        writer = bank.BankWriter(self.path)
        writer.add(np.ones(1), notes=[60, 60], velocities=[1, 127],
                   gain=0.5, root_note=60, root_frequency=261.63)
        config = app.configuration_document('Mode', dict(
            excitation_type='impulse'))
        writer.close(dict(
            format='grafite.sample_bank', schema_version=1, name='Mode',
            layout='planar', sample_type='float32le', sample_rate=rate,
            content='string_impulse', created='2026-12-30',
            generator=dict(name='corda_lab', engine=2), configuration=config,
            body=dict(type='modal', modes=[mode])))
        audio = self.render(60, 127, block=1)[-1]
        length = int(np.ceil(11 * q * rate / (np.pi * frequency))) + 2
        n = np.arange(length)
        response = abs(pole)**n * np.sin(angle * (n + 1)) / np.sin(angle)
        expected = np.convolve(response, [1, -2, 1])[:length]
        fade = (length - 1) // 10
        expected[-fade:] *= np.arange(fade - 1, -1, -1) / fade
        expected *= 0.6 * 0.5 * mode['g']
        stereo = np.outer(mode['gain'], expected)
        np.testing.assert_allclose(audio, stereo, rtol=2e-6, atol=1e-10)

    def test_wav_includes_tail(self):
        self.export(Candidate, {'duration': 2}, 84)
        audio = self.render(84, 100)[-1]
        path = self.root / 'note.wav'
        subprocess.run([os.environ['CORDA_RENDER'], self.path, '48000',
                        '84', '100', path], check=True, capture_output=True)
        with wave.open(str(path)) as wav:
            samples = np.frombuffer(wav.readframes(wav.getnframes()), '<i2')
        np.testing.assert_allclose(samples.reshape(-1, 2).T,
                                   32767 * np.clip(audio, -1, 1),
                                   atol=0.51, rtol=0)


if __name__ == '__main__':
    DRIVER = sys.argv.pop(1)
    unittest.main(verbosity=2)
