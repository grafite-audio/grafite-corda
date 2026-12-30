"""Verify C++ rendered playback against full Python signals."""

import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'corda_lab'), str(ROOT / 'audit')]

import bank
from candidate import Candidate
import corda_app as app
import engine
import reference


def resample(samples, interval):
    """Evaluate the continuous kernel directly without C++ phase tables."""
    step = 2 ** (interval / 12)
    cutoff = 0.94 / step if interval > 0 else 1.0
    count = math.ceil(samples.shape[1] / step)
    output = np.empty((2, count))
    padded = np.pad(samples, ((0, 0), (31, 32)))
    for start in range(0, count, 2048):
        stop = min(start + 2048, count)
        time = np.arange(start, stop) * step
        index = time.astype(int)[:, None] + np.arange(64)
        x = index - 31 - time[:, None]
        angle = np.pi * x / 32
        window = 0.42 + 0.5 * np.cos(angle) + 0.08 * np.cos(2 * angle)
        weights = window * np.sinc(cutoff * x)
        weights /= weights.sum(axis=1, keepdims=True)
        output[:, start:stop] = np.einsum('cij,ij->ci', padded[:, index],
                                          weights)
    return output


class RenderedVoiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'voice.gbk'
        self.output = self.root / 'voice.f32'

    def render(self, note, velocity, frames, rate=48000, reject=False):
        result = subprocess.run(
            [DRIVER, self.path, str(rate), str(note), str(velocity),
             str(frames), self.output], capture_output=True, text=True,
            timeout=30)
        self.assertEqual(result.returncode, int(reject), result.stderr)
        if not reject:
            return np.fromfile(self.output, np.float32).reshape(2, frames)

    def write(self, layers, notes=(59, 63), gain=0.375):
        writer = bank.BankWriter(self.path)
        for i, stereo in enumerate(layers):
            velocities = [1 + i * 127 // len(layers),
                          (i + 1) * 127 // len(layers)]
            writer.add(stereo, root_note=60, root_frequency=256.0,
                       gain=gain, force=(i + 0.5) / len(layers),
                       notes=notes, velocities=velocities)
        writer.close(dict(
            format='grafite.sample_bank', schema_version=1, name='Probe',
            layout='planar', sample_type='float32le', sample_rate=48000,
            content='final_audio', created='2026-12-30',
            generator=dict(name='corda_lab', engine=2),
            configuration=app.configuration_document('Probe', {})))

    def test_c1d_root_signals(self):
        for index, key, velocity, rate in reference.CASES:
            with self.subTest(preset=index, key=key, velocity=velocity):
                params = engine.validate(dict(
                    engine.FACTORY_PRESETS[index]['parameters'],
                    force=100 * velocity / 127))
                lab = app.Lab(Candidate)
                with patch.object(app, 'BANKS', self.root):
                    lab._export(params, rate, 'Test', 'final_audio', key,
                                key, 1, 1, -80, self.path)
                self.assertEqual(lab.export_status['status'], 'complete')
                reader = bank.Bank(self.path)
                raw = reader.read(reader.region(key, velocity))
                actual = self.render(key, velocity, raw.shape[1], rate)
                np.testing.assert_array_equal(actual, raw)

    def test_velocity_gain_and_transposition(self):
        rng = np.random.default_rng(42)
        layers = rng.uniform(-1, 1, (2, 2, 8191)).astype('f4')
        self.write(layers)
        for velocity in (1, 63, 64, 127):
            raw = layers[int(velocity >= 64)]
            actual = self.render(60, velocity, raw.shape[1])
            np.testing.assert_array_equal(
                actual, (raw.astype(float) * 0.375).astype('f4'))
        for offset in (-1, 1, 2, 3):
            expected = resample(layers[1], offset) * 0.375
            actual = self.render(60 + offset, 90, expected.shape[1])
            error = np.linalg.norm(actual - expected) / np.linalg.norm(expected)
            print(f'Interval {offset:+d}, error {20*np.log10(error):.2f} dB')
            self.assertLess(error, 2e-6)
            self.assertLess(np.max(np.abs(actual - expected)), 3e-6)

    def test_lab_stretched_region(self):
        lab = app.Lab(Candidate)
        params = engine.validate({'duration': 2, 'a4': 442})
        with patch.object(app, 'BANKS', self.root):
            lab._export(params, 48000, 'Test', 'final_audio', 60, 64, 4,
                        2, -80, self.path)
        self.assertEqual(lab.export_status['status'], 'complete')
        reader = bank.Bank(self.path)
        for key, velocity, root in ((62, 63, 60), (63, 64, 64)):
            region = reader.region(key, velocity)
            self.assertEqual(region['root_note'], root)
            expected = resample(reader.read(region), key - root)
            actual = self.render(key, velocity, expected.shape[1])
            error = np.linalg.norm(actual - expected) / np.linalg.norm(expected)
            self.assertLess(error, 2e-6)

    def test_pitch_and_alias_rejection(self):
        # The right channel crosses output Nyquist after a three-semitone lift.
        n = np.arange(48000)
        stereo = np.sin(2 * np.pi * np.array([[256], [23000]]) * n / 48000)
        self.write([stereo], gain=1)
        ratio = 2 ** (3 / 12)
        actual = self.render(63, 64, math.ceil(len(n) / ratio))
        t = np.arange(actual.shape[1])[64:-64]
        expected = np.sin(2 * np.pi * 256 * ratio * t / 48000)
        self.assertLess(np.max(np.abs(actual[0, t] - expected)), 1e-4)
        rejection = 20 * np.log10(np.linalg.norm(actual[1, t]) /
                                   np.linalg.norm(expected))
        print(f'23 kHz alias relative to 256 Hz: {rejection:.2f} dB')
        self.assertLess(rejection, -65)

    def test_one_frame_and_zero_extension(self):
        raw = np.array([[0.5], [-0.75]], dtype='f4')
        self.write([raw], gain=1)
        for offset in (-1, 0, 3):
            expected = resample(raw, offset)
            actual = self.render(60 + offset, 1, expected.shape[1])
            np.testing.assert_allclose(actual, expected, atol=2e-6)

    def test_audition_wav(self):
        raw = np.linspace(-1.25, 1.25, 2074, dtype='f4').reshape(2, -1)
        self.write([raw], gain=1)
        path = self.root / 'note.wav'
        args = [os.environ['CORDA_RENDER'], self.path, '48000', '61', '90',
                path]
        result = subprocess.run(args, capture_output=True, text=True,
                                check=True)
        frames = math.ceil(raw.shape[1] / 2**(1 / 12))
        expected = self.render(61, 90, frames)
        clipped = np.count_nonzero(np.abs(expected) > 1)
        self.assertGreater(clipped, 0)
        self.assertIn(f'{clipped} clipped samples', result.stdout)
        before = path.read_bytes()
        self.assertNotEqual(subprocess.run(args, capture_output=True).returncode,
                            0)
        self.assertEqual(path.read_bytes(), before)
        with wave.open(str(path)) as wav:
            self.assertEqual(wav.getparams()[:4], (2, 2, 48000, frames))
            pcm = np.frombuffer(wav.readframes(frames), '<i2')
        np.testing.assert_allclose(pcm.reshape(-1, 2).T,
                                   32767 * np.clip(expected, -1, 1),
                                   atol=0.51, rtol=0)

    def test_reject_impulse_bank(self):
        lab = app.Lab(engine.Instrument)
        with patch.object(app, 'BANKS', self.root):
            lab._export(engine.validate({'duration': 2}), 48000, 'Test',
                        'string_impulse', 60, 60, 1, 1, -80, self.path)
        self.assertEqual(lab.export_status['status'], 'complete')
        self.render(60, 64, 1, reject=True)


if __name__ == '__main__':
    DRIVER = sys.argv.pop(1)
    unittest.main(verbosity=2)
