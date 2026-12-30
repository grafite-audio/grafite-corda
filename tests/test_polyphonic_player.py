"""Compare the C5 polyphonic mix with independent per-key convolutions."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'corda_lab'), str(ROOT / 'audit')]

import bank
from candidate import Candidate
import corda_app as app
import engine
from test_rendered_voice import resample


class PolyphonicPlayerTests(unittest.TestCase):
    def compare(self, root, params, step):
        rate = 48000
        p = engine.validate(dict(params, duration=2, release=0.03,
                                 undamped_from=61))
        path = root / 'chord.gbk'
        lab = app.Lab(Candidate)
        with patch.object(app, 'BANKS', root):
            lab._export(p, rate, 'Test', 'string_impulse',
                        60, 62, step, 1, -80, path)
        self.assertEqual(lab.export_status['status'], 'complete')
        reader = bank.Bank(path)
        model = Candidate(p, rate)
        # Key 60 releases at pedal-up. Key 61 has no damper.
        frames = 120000
        mix = np.zeros(frames)
        for key, velocity, onset in [(60, 32, 13), (61, 110, 45)]:
            region = reader.region(key, velocity)
            bridge = reader.read(region).astype(float)
            interval = key - region['root_note']
            if interval:
                bridge = resample(bridge, interval)
            kernel = model.excite(p, key, velocity / 127, rate)
            signal = engine.convolve(bridge[0], kernel) * region['gain']
            if key == 60:
                elapsed = np.maximum(0, np.arange(len(signal)) + onset - 512)
                gain = 0.001 ** (elapsed / (rate * p['release']))
                signal *= np.where(gain > 1e-5, gain, 0)
            mix[onset:onset + len(signal)] += signal
        expected = np.array([engine.convolve(mix, channel)[:frames]
                             for channel in model.board_impulse()])
        output = root / 'chord.bin'
        result = subprocess.run([DRIVER, path, output, str(frames)],
                                capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stderr)
        actual = np.fromfile(output, 'f4').reshape(2, frames)
        self.assertFalse(actual[:, :13].any())
        self.assertTrue(np.isfinite(actual).all())
        error = np.linalg.norm(actual - expected) / np.linalg.norm(expected)
        print(f'{p["excitation_type"]} relative error {20*np.log10(error):.2f} dB')
        self.assertLess(error, 1e-4 if model.soundboard.enabled else 2e-6)

    def test_modal_hammer(self):
        with tempfile.TemporaryDirectory() as temp:
            self.compare(Path(temp), {}, 1)

    def test_shifted_pick(self):
        with tempfile.TemporaryDirectory() as temp:
            self.compare(Path(temp), dict(engine._GUITAR, soundboard='none'), 4)


if __name__ == '__main__':
    DRIVER = sys.argv.pop(1)
    unittest.main(verbosity=2)
