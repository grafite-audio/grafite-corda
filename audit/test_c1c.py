"""Independent checks for C1c measurements and candidate integration."""
import unittest

import numpy as np

import engine as m
from c1a import responses
from c1b import propagation_only
from c1c import Candidate, attack, level, partials, slopes
from report_c1c import compare, features


class MeasurementTests(unittest.TestCase):
    def test_partial_estimator(self):
        fs = 48000
        t = np.arange(2 * fs) / fs
        f = 261.63
        b = 0.0007
        freq = [f * n * np.sqrt((1 + b * n ** 2) / (1 + b))
                for n in range(1, 5)]
        x = sum(np.sin(2 * np.pi * v * t) for v in freq)
        peaks = partials(x, fs, f, b)
        offset, harmonics = features(dict(peaks=peaks, f0=f, B=b))
        self.assertLess(abs(offset), 0.02)
        self.assertEqual(len(harmonics), 3)
        self.assertLess(max(abs(v[2]) for v in harmonics), 0.02)
        self.assertIsNone(partials(x * 0, fs, f, b)[0])

    def test_decay_and_gain(self):
        fs = 48000
        t = np.arange(4 * fs) / fs
        y = np.sin(2 * np.pi * 500 * t) * 10 ** (-12 * t / 20)
        stereo = np.stack((y, -y))
        np.testing.assert_allclose(slopes(stereo, fs), [-12, -12],
                                   atol=1e-8)
        self.assertAlmostEqual(attack(2 * stereo, fs) - attack(stereo, fs),
                               level(2))

    def test_candidate_against_fixed_grid(self):
        class Implicit(m.Instrument):
            _wave = staticmethod(propagation_only)

        s = Candidate(dict(duration=2), 48000)
        expected = responses({}, 48000, grid='cubic', taper='edge',
                             model=Implicit, notes=(60,))[0]
        np.testing.assert_allclose(s.string_response(60),
                                   s._trim(expected, -80),
                                   rtol=1e-9, atol=1e-12)

    def test_regression_rejects_missing_or_changed_values(self):
        for value in ([], [0.1], [float('nan')]):
            with self.assertRaises(ValueError):
                compare(value, [0.0])


if __name__ == '__main__':
    unittest.main()
