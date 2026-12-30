"""Compare the C++ loader with the lab exporter and the C1d oracle."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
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
import legacy
import reference


class SampleBankTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'test.gbk'
        self.output = self.root / 'samples.bin'

    def export(self, model, content, rate, key, params, width=0, layers=1):
        lab = app.Lab(model)
        with patch.object(app, 'BANKS', self.root):
            lab._export(engine.validate(params), rate, 'Test', content,
                        key, key + width, 3, layers, -80, self.path)
        self.assertEqual(lab.export_status['status'], 'complete',
                         lab.export_status)

    def invoke(self, rate, limit=512 << 20, reject=False):
        result = subprocess.run(
            [DRIVER, self.path, str(rate), str(limit), self.output],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, int(reject), result.stderr)
        return iter(result.stdout.splitlines())

    def check_bank(self):
        reader = bank.Bank(self.path)
        info = reader.info
        lines = self.invoke(info['sample_rate'])
        modes = info.get('body', {}).get('modes', [])
        self.assertEqual(list(map(int, next(lines).split())), [
            info['generator']['engine'], info['sample_rate'],
            int(info['content'] == 'string_impulse'), len(modes)])
        for mode in modes:
            self.assertEqual(list(map(float, next(lines).split())), [
                mode['frequency'], mode['q'], mode['g'], mode['a1'],
                mode['a2'], *mode['gain']])
        grid = np.fromstring(next(lines), sep=' ', dtype=int).reshape(88, 127)
        expected = np.full_like(grid, -1)
        data = np.fromfile(self.output, dtype=np.float32)
        pos = 0
        signals = []
        for i, region in enumerate(info['regions']):
            low, high = region['notes']
            soft, loud = region['velocities']
            expected[low-21:high-20, soft-1:loud] = i
            self.assertEqual(list(map(float, next(lines).split())), [
                region['root_note'], region['root_frequency'],
                region['frames'], region['channels'], region['gain'],
                region.get('force', 0)])
            raw = reader.read(region)
            end = pos + 2 * raw.size
            samples = data[pos:end].reshape(len(raw), 2, -1)
            np.testing.assert_array_equal(samples[:, 0], raw)
            gained = raw.astype(float) * region['gain']
            np.testing.assert_array_equal(samples[:, 1], gained.astype('f4'))
            signals.append(samples[:, 0])
            pos = end
        self.assertEqual(pos, data.size)
        np.testing.assert_array_equal(grid, expected)
        return signals

    def test_reference_banks(self):
        manifest = reference.generate(self.root)
        reference.compare(manifest, json.loads(reference.BASELINE.read_text()))
        for index, key, velocity, rate in reference.CASES:
            name = f'p{index}-k{key}-v{velocity}-{rate}'
            params = dict(engine.FACTORY_PRESETS[index]['parameters'],
                          force=100 * velocity / 127)
            for content, signal in [('final_audio', 'stereo'),
                                    ('string_impulse', 'bridge')]:
                with self.subTest(case=name, content=content):
                    self.export(Candidate, content, rate, key, params)
                    actual, = self.check_bank()
                    path = self.root / name / (signal + '.f32')
                    expected = np.fromfile(path, dtype='<f4')
                    np.testing.assert_array_equal(actual.ravel(), expected)

    def test_layers_and_non_unit_gain(self):
        for model in (engine.Instrument, Candidate):
            self.export(model, 'final_audio', 44100, 60, {'duration': 2},
                        width=6, layers=2)
            self.check_bank()
            payload, doc = self.split()
            doc['regions'][0]['gain'] = 0.375
            doc['configuration']['format'] = legacy.FORMAT
            doc['regions'].reverse()
            self.write(payload, doc)
            self.check_bank()

    def split(self):
        data = self.path.read_bytes()
        start = struct.unpack_from('<Q', data, 16)[0]
        return bytearray(data[:start]), json.loads(data[start:])

    def write(self, payload, doc):
        text = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
        struct.pack_into('<Q', payload, 24, len(text))
        self.path.write_bytes(payload + text)

    def test_rigid_bridge(self):
        self.export(Candidate, 'string_impulse', 48000, 108,
                    {'duration': 2, 'soundboard': 'none'})
        self.check_bank()

    def test_corruption(self):
        self.export(engine.Instrument, 'string_impulse', 48000, 60,
                    {'duration': 2}, width=3)
        self.check_bank()
        self.invoke(44100, reject=True)
        self.invoke(48000, self.path.stat().st_size - 1, reject=True)
        payload, original = self.split()
        valid = self.path.read_bytes()
        for data in (valid[:63], valid[:-1], valid + b'x'):
            self.path.write_bytes(data)
            self.invoke(48000, reject=True)
        self.path.write_bytes(valid)
        for offset in (0, 8, 12, 16, 24, 32, 63, 64):
            data = bytearray(self.path.read_bytes())
            data[offset] ^= 1
            self.path.write_bytes(data)
            self.invoke(48000, reject=True)
            self.write(payload, original)
        duplicate = b'{"layout":"planar",' + json.dumps(original).encode()[1:]
        for text in (b'{', duplicate, b'\xff'):
            self.write(payload, text)
            self.invoke(48000, reject=True)
        for path, value in [
            ('format', 'other'), ('layout', 'interleaved'),
            ('schema_version', 2), ('sample_type', 'float64le'),
            ('content', 'unknown'), ('configuration.engine', 3),
            ('generator.engine', 4), ('regions', []),
            ('regions.0.offset', 65), ('regions.1.offset', 64),
            ('regions.0.frames', 2**64 - 1), ('regions.0.frames', 0),
            ('regions.0.channels', 2), ('regions.0.root_frequency', 0),
            ('regions.0.gain', -1), ('regions.0.notes', [60, 62]),
            ('regions.0.velocities', [1, 126]), ('regions.0.root_note', 21),
            ('regions.1.sha256', '0' * 64), ('body.type', 'unknown'),
            ('body.modes.0.a2', 1), ('body.modes.0.a1', -2),
            ('body.modes.0.g', 1e300),
            ('body.modes.0.q', 0), ('body.modes.0.gain', [0]),
        ]:
            with self.subTest(field=path, value=value):
                doc = deepcopy(original)
                target = doc
                *parents, field = path.split('.')
                for name in parents:
                    target = target[int(name) if name.isdigit() else name]
                target[field] = value
                self.write(payload, doc)
                self.invoke(48000, reject=True)
        # A valid checksum cannot make a NaN playable.
        struct.pack_into('<f', payload, 64, float('nan'))
        region = original['regions'][0]
        raw = payload[64:64 + 4 * region['frames']]
        region['sha256'] = hashlib.sha256(raw).hexdigest()
        self.write(payload, original)
        self.invoke(48000, reject=True)


if __name__ == '__main__':
    DRIVER = sys.argv.pop(1)
    unittest.main(verbosity=2)
