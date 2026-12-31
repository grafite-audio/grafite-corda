"""Verify C8 measurements and the order of the four-way comparisons."""

import json
import unittest
import wave

import numpy as np

import voicing as v
from voicing import ac


DATA = ac.ROOT / 'examples/voicing'


def read(name):
    with wave.open(str(DATA / name)) as audio:
        frames = 4 * v.PERIOD - ac.GAP
        if audio.getparams()[:4] != (2, 2, ac.RATE, frames):
            raise ValueError(name)
        raw = np.frombuffer(audio.readframes(frames), '<i2')
    return raw.reshape(frames, 2) / 32767


class VoicingTests(unittest.TestCase):
    def test_partial_decay_and_stereo(self):
        time = np.arange(ac.LENGTH) / ac.RATE
        tone = np.sin(2 * np.pi * 880 * time)
        tone[ac.PRE + 400 * ac.MS:] *= 0.1
        bands = np.array(v.partials(np.column_stack((tone, -tone)), 69))
        self.assertEqual(bands.shape, (3, 6))
        self.assertEqual(bands[0].argmax(), 1)
        np.testing.assert_allclose(bands[:, 1], [0, -20, -20], atol=0.01)

    def test_rendered_body_and_controls(self):
        report = json.loads((DATA / 'metrics.json').read_text())
        rows = report['notes']
        self.assertEqual(len(rows), 15)
        for preset in v.PRESETS:
            model = v.Candidate(preset['parameters'])
            self.assertEqual(model.p['cutoff'], 20000)
            string = model.string_response(60)
            clip = v.render(model, string, 60, 76)
            result = v.describe(clip, 60)
            stored = rows['C4-076'][preset['name']]
            self.assertAlmostEqual(result['centroid_hz'],
                                   stored['centroid_hz'], delta=0.1)
            np.testing.assert_allclose(result['partial_db'],
                                       stored['partial_db'], atol=0.05)
        for label, row in rows.items():
            ref, original, _, warm = [row[k]['centroid_hz'] for k in v.NAMES]
            self.assertLess(abs(warm - ref), abs(original - ref), label)

    def test_published_sequences(self):
        rows = json.loads((DATA / 'metrics.json').read_text())['notes']
        for label, row in rows.items():
            if not (label.endswith('076') or label.startswith('C4-')):
                continue
            with self.subTest(label=label):
                data = read(label + '.wav')
                self.assertLessEqual(abs(data).max(), 10 ** -0.15 + 1 / 32767)
                levels = []
                for i, key in enumerate(v.NAMES):
                    start = i * v.PERIOD
                    end = start + ac.LENGTH
                    clip = data[start:end]
                    self.assertFalse(data[end:start + v.PERIOD].any())
                    body = ac.measure(clip)['100-300']
                    levels.append(body['rms_db'])
                    self.assertAlmostEqual(body['centroid_hz'],
                                           row[key]['centroid_hz'], delta=1)
                self.assertLess(np.ptp(levels), 0.002)

    def test_masked_sequence(self):
        full = read('C4-076.wav')
        masked = read('C4-076-body.wav')
        for i in range(4):
            start = i * v.PERIOD
            cut = start + ac.PRE + 100 * ac.MS
            self.assertFalse(masked[start:cut].any())
            body = slice(cut + 5 * ac.MS, start + ac.LENGTH)
            np.testing.assert_array_equal(masked[body], full[body])


if __name__ == '__main__':
    unittest.main()
