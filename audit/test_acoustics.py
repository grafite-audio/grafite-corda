"""Check the C7 measurements and the published listening set."""

import json
import unittest
import wave

import numpy as np

import acoustics as ac


DATA = ac.ROOT / 'examples/acoustics'


def read_pair(name):
    with wave.open(str(DATA / name)) as audio:
        frames = 2 * ac.LENGTH + ac.GAP
        if audio.getparams()[:4] != (2, 2, ac.RATE, frames):
            raise ValueError(name)
        raw = np.frombuffer(audio.readframes(frames), '<i2')
    return raw.reshape(frames, 2) / 32767


class AcousticTests(unittest.TestCase):
    def test_alignment_and_stereo_power(self):
        time = np.arange(ac.RATE) / ac.RATE
        tone = np.sin(2 * np.pi * 500 * time)
        samples = np.column_stack((tone, -tone))
        samples[:17 * ac.MS] = 0
        clip, onset = ac.align(samples)
        self.assertEqual(onset, 17)
        self.assertFalse(clip[:ac.PRE].any())
        body = ac.measure(clip)['100-300']
        self.assertAlmostEqual(body['centroid_hz'], 500, places=3)
        self.assertAlmostEqual(body['rms_db'], -3.0103, places=4)

    def test_invalid_signal(self):
        for value in (0, np.nan, np.inf):
            with self.assertRaises(ValueError):
                ac.align(np.full((ac.RATE, 2), value))

    def test_listening_set(self):
        rows = json.loads((DATA / 'metrics.json').read_text())
        self.assertEqual(len(rows), 15)
        expected = {(f'{note}v{layer}.flac', key, velocity)
                    for note, key in ac.NOTES.items()
                    for layer, velocity in ac.LAYERS}
        self.assertEqual({(r['source'], r['midi'], r['velocity'])
                          for r in rows}, expected)
        for row in rows:
            with self.subTest(file=row['file']):
                pair = read_pair(row['file'])
                self.assertLessEqual(abs(pair).max(), 10 ** -0.15 + 1 / 32767)
                self.assertFalse(pair[ac.LENGTH:-ac.LENGTH].any())
                levels = []
                for key, clip in zip(('recorded', 'model'),
                                     (pair[:ac.LENGTH], pair[-ac.LENGTH:])):
                    actual = ac.measure(clip)
                    levels.append(actual['100-300']['rms_db'])
                    gain = 20 * np.log10(row[key]['listening_gain'])
                    for window in ('0-20', '100-300', '300-1000'):
                        raw = row[key]['windows'][window]['rms_db']
                        self.assertAlmostEqual(actual[window]['rms_db'],
                                               raw + gain, delta=0.01)
                self.assertAlmostEqual(*levels, delta=0.001)

    def test_mask_only_changes_onsets(self):
        original = read_pair('C4-076.wav')
        masked = read_pair('C4-076-body.wav')
        for start in (0, ac.LENGTH + ac.GAP):
            cut = start + ac.PRE + 100 * ac.MS
            self.assertFalse(masked[start:cut].any())
            body = slice(cut + 5 * ac.MS, start + ac.LENGTH)
            np.testing.assert_array_equal(original[body], masked[body])


if __name__ == '__main__':
    unittest.main()
