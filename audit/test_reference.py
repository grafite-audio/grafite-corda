"""Check the migration boundary and the native reference fixtures."""

import json
from pathlib import Path
import re
import tempfile
import unittest

import numpy as np

import corda_app as app
import engine
import legacy
import reference


class ReferenceTests(unittest.TestCase):
    def test_configuration_migration(self):
        for preset in engine.FACTORY_PRESETS:
            params = engine.validate(preset['parameters'])
            old = {key: params[name] for key, name in legacy._KEYS.items()}
            values = {v: k for k, v in legacy._VALUES.items()}
            old = {k: values.get(v, v) for k, v in old.items()}
            doc = dict(format=legacy.FORMAT, version=1, engine=2,
                       name=preset['name'], parameters=old)
            migrated = app.read_document(doc)
            self.assertEqual(migrated['parameters'], params)
            saved = app.configuration_document(**migrated)
            self.assertEqual(saved['format'], 'corda.configuration')
            self.assertEqual(app.read_document(saved), migrated)
            old['force'] = 1
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                app.read_document(doc)

    def test_browser_bindings(self):
        html = (app.WEB / 'index.html').read_text()
        scripts = re.findall(r'<script defer src="/([\w.-]+)"', html)
        self.assertIn('app.js', scripts)
        self.assertIn('performance.js', scripts)
        js = '\n'.join((app.WEB / name).read_text() for name in scripts)
        ids = re.findall(r'\bid="([^"]+)"', html)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertCountEqual(re.findall(r'data-slot="([^"]+)"', html),
                              engine.SCHEMA)
        self.assertFalse(set(re.findall(r'\$\("([\w-]+)"', js)) - set(ids))
        self.assertFalse(set(re.findall(r'\bP\.(\w+)', js)) - engine.SCHEMA.keys())
        routes = r'/api/[a-z_]+'
        server = Path(app.__file__).read_text()
        self.assertEqual(set(re.findall(routes, js)),
                         set(re.findall(routes, server)))

    def test_planar_signals(self):
        expected = json.loads(reference.BASELINE.read_text())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = reference.generate(root)
            reference.compare(result, expected)
            for name, case in result['cases'].items():
                inputs = json.loads((root / name / 'inputs.json').read_text())
                self.assertEqual(set(inputs['parameters']), set(engine.SCHEMA))
                for label, signal in case['signals'].items():
                    data = np.fromfile(root / name / (label + '.f32'), '<f4')
                    data = data.reshape(signal['channels'], signal['frames'])
                    self.assertEqual(reference.describe(data), signal)

    def test_reference_detects_drift(self):
        reference.compare(1.000001, 1.0)
        with self.assertRaises(AssertionError):
            reference.compare(1.001, 1.0)
        with self.assertRaises(ValueError):
            reference.compare({'frames': 101}, {'frames': 100})


if __name__ == '__main__':
    unittest.main()
