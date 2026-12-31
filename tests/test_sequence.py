"""Validate the public sequence CLI on deterministic rigid-bridge fixtures."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

import bank
import corda_app as app


class SequenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.bank = self.root / 'source.gbk'
        self.score = self.root / 'score.events'
        self.output = self.root / 'result.wav'
        self.write_bank()

    def write_bank(self, rate=48000, gain=1):
        writer = bank.BankWriter(self.bank)
        for key in range(60, 63):
            writer.add(np.ones(5000), root_note=key, root_frequency=256.0,
                       gain=gain, velocities=[1, 127], notes=[key, key])
        params = dict(excitation_type='impulse', release=0.03)
        writer.close(dict(
            format='grafite.sample_bank', schema_version=1, name='Test',
            layout='planar', sample_type='float32le', sample_rate=rate,
            content='string_impulse', created='2026-12-30',
            generator=dict(name='corda_lab', engine=3),
            configuration=app.configuration_document('Test', params, 3),
            body=dict(type='none', modes=[])))

    def invoke(self, score, rate=48000, voices=16, reject=False):
        self.score.write_text(score)
        result = subprocess.run(
            [DRIVER, self.bank, str(rate), self.score, self.output, str(voices)],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, int(reject), result.stderr)
        if reject:
            return
        stats = json.loads(result.stdout)
        with wave.open(str(self.output)) as wav:
            self.assertEqual(wav.getparams()[:4], (2, 2, rate, stats['frames']))
            pcm = np.frombuffer(wav.readframes(wav.getnframes()), '<i2')
        audio = pcm.astype(float).reshape(-1, 2) / 32767
        np.testing.assert_array_equal(audio[:, 0], audio[:, 1])
        return stats, audio[:, 0]

    def test_offsets_and_sustain(self):
        stats, audio = self.invoke("""# exact sample offsets
frames
513 on 60 127
520 sustain 64
520 off 60
1023 sustain 63
""")
        expected = np.zeros(len(audio))
        time = np.arange(len(audio))
        gain = 0.001 ** (np.maximum(time - 1023, 0) / 1440)
        indices = (time >= 513) & (gain > 1e-5)
        expected[indices] = 0.6 * gain[indices]
        np.testing.assert_allclose(audio, expected, atol=1.6e-5)
        self.assertEqual(stats['gain'], 1)
        self.assertAlmostEqual(stats['rms'], np.sqrt(np.mean(expected**2)), 6)

    def test_level_control_and_no_overwrite(self):
        stats, audio = self.invoke("""frames
0 on 60 127
128 on 61 127
256 panic
""")
        self.assertEqual(stats['overloads'], 256)
        self.assertAlmostEqual(stats['peak'], 1.2, 6)
        self.assertAlmostEqual(stats['gain'] * stats['peak'], 10**(-3/20), 8)
        np.testing.assert_allclose(audio[:128], 0.5 * 10**(-3/20), atol=1.6e-5)
        np.testing.assert_allclose(audio[128:], 10**(-3/20), atol=1.6e-5)
        before = self.output.read_bytes()
        self.invoke('ms\n0 on 60 100', reject=True)
        self.assertEqual(self.output.read_bytes(), before)

    def test_milliseconds_steals_and_silence(self):
        self.write_bank(rate=44100)
        stats, audio = self.invoke("""ms
5 on 60 127 # nearest frame is 221
10 on 61 127
20 panic
30 on 62 127
35 on 60 127
50 panic
""", rate=44100, voices=1)
        self.assertEqual(stats['steals'], 2)
        self.assertEqual(len(audio), 2205)
        self.assertFalse(audio[:221].any())
        self.assertGreater(audio[221], 0)
        self.assertFalse(audio[882:1323].any())

    def test_channel_controls(self):
        stats, audio = self.invoke("""frames
0 cc 64 127
0 on 60 127
100 on 61 127
200 cc 120 0
300 on 60 127
400 cc 123 0
900 cc 121 0
1500 panic
""", voices=1)
        self.assertEqual(stats['steals'], 1)
        self.assertFalse(audio[200:300].any())
        level = 0.6 * stats['gain']
        np.testing.assert_allclose(audio[300:900], level, atol=1.6e-5)
        expected = level * 0.001 ** (np.arange(600) / 1440)
        np.testing.assert_allclose(audio[900:], expected, atol=1.6e-5)

    def test_invalid_input_never_creates_output(self):
        for text in ('ms\n0 cc 1 0', 'ms\n0 cc 120', 'ms\n0 cc 121 128',
                     'ms\n0 cc 123 0 x', '', 'frames', '0 on 60 127', 'ms\n-1 panic',
                     'frames\n1 panic\n0 panic', 'ms\n0 on 60',
                     'ms\n0 on 60 128', 'ms\n0 off 65', 'ms\n0 unknown',
                     'ms\n0 on 60 1 x', 'ms\n0 panic', 'ms\n600001 off 60'):
            with self.subTest(text=text):
                self.invoke(text, reject=True)
                self.assertFalse(self.output.exists())


if __name__ == '__main__':
    DRIVER = sys.argv.pop(1)
    unittest.main(verbosity=2)
