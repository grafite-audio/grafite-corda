"""Integration and numerical tests for the opt-in lab engine."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import Request

import numpy as np

from bank import Bank
import corda_app as app
import engine as m
from candidate import Candidate
from offline import dispatch


class PreviewTests(unittest.TestCase):
    def test_identity_and_http(self):
        for model in (m.Instrument, Candidate):
            lab = app.Lab(model)
            with patch.object(app.RequestHandler, 'lab', lab):
                request = Request('http://127.0.0.1:8765/api/schema')
                with dispatch(request) as r:
                    schema = json.load(r)
            self.assertEqual(schema['engine'], model.engine)
            self.assertEqual(schema['level'], model.level)
            s = lab.prepare({}, 48000)
            self.assertIs(lab.instrument(s.id), s)
            self.assertEqual(s.id, model.fingerprint(s.p, 48000))
        self.assertNotEqual(s.id, m.fingerprint(s.p, 48000))
        self.assertEqual(app.Lab().model.engine, 2)

    def test_tail_and_late_return(self):
        s = Candidate({})
        block = s.fs // 20
        x = np.zeros(40 * block + 1)
        x[:block] = 1
        x[20 * block:21 * block] = 0.1
        x[21 * block:] = 0.00005
        y = s._trim(x, -80)
        self.assertGreater(len(y), 23 * block)
        self.assertLess(len(y), len(x))
        self.assertEqual(y[-1], 0)
        np.testing.assert_array_equal(y[:21 * block], x[:21 * block])
        diff = x - np.pad(y, (0, len(x) - len(y)))
        self.assertLessEqual(np.sum(diff ** 2), 1e-8 * np.sum(x ** 2))
        self.assertEqual(len(s._trim(x, -120)), len(x))
        active = s._trim(np.ones_like(x), -80)
        self.assertEqual(active[-1], 0)
        self.assertAlmostEqual(active[-5 * block], 0.5, places=3)
        self.assertFalse(s._trim(x * 0, -80).any())

    def test_headroom_once(self):
        for model in (m.Instrument, Candidate):
            s = model({})
            bands = np.ones_like(m.CENTERS)
            gain = s.gain(s.p, 60, bands, bands, s.fs)
            original = m.gain(s.p, 60, bands, bands, s.fs)
            self.assertAlmostEqual(gain / original, model.level / m.LEVEL)

    def test_piano_resonance_exports(self):
        lab = app.Lab(Candidate)
        with tempfile.TemporaryDirectory() as directory:
            for preset in m.PIANO_RESONANCE_PRESETS:
                name = app.file_name(preset['name'])
                params = m.validate(preset['parameters'])
                path = Path(directory) / (name + '.gbk')
                with self.subTest(name=name), patch.object(
                        app, 'BANKS', Path(directory)):
                    lab._export(params, 48000, name, 'string_impulse',
                                60, 60, 1, 1, -80, path)
                    self.assertEqual(lab.export_status['status'], 'complete')
                    bank = Bank(path)
                    saved = app.read_document(bank.info['configuration'])
                    self.assertEqual(saved, dict(name=name, parameters=params))
                    model = Candidate(params)
                    self.assertEqual(bank.info['body'], app.body(model))
                    np.testing.assert_array_equal(
                        bank.read(bank.region(60))[0],
                        model.string_response(60).astype(np.float32))

    def test_browser_controller_reset(self):
        code = (app.WEB / 'app.js').read_text()
        handler = code[code.index('function midiMessage('):
                       code.index('function updateMidi(')]
        js = handler + """
const assert = require("node:assert/strict");
const midi = {}, pedalBox = {checked: true}, calls = [];
const $ = id => ({"midi-channel": {value: "2"}, pedal: pedalBox,
                  midi: {toggleAttribute() {}}})[id];
function changePedal() { calls.push(pedalBox.checked); }
function bendNotes(value) { calls.push(value); }
midiMessage("test", [0xb1, 121, 0]);
assert.deepEqual(calls, []);
midiMessage("test", [0xb2, 121, 0]);
assert.deepEqual(calls, [false, 0]);
const player = {volume(db) { calls.push(db); }};
""" + code[code.index('    midi.controller = (cc, value)'):
           code.index('    startMidi();')] + """
midiMessage("test", [0xb1, 7, 127]);
for (const value of [0, 1, 64, 127]) midiMessage("test", [0xb2, 7, value]);
assert.deepEqual(calls, [false, 0, -49, -48, -24, 0]);
clearTimeout(midi.indicator);
"""
        subprocess.run(['node', '-e', js], check=True)

    def test_guitar_bank_roundtrip(self):
        lab = app.Lab(Candidate)
        params = m.validate(dict(m._GUITAR, duration=2, force=10))
        with tempfile.TemporaryDirectory() as directory:
            files = {}
            for mode in ('string_impulse', 'final_audio'):
                path = Path(directory) / (mode + '.gbk')
                with patch.object(app, 'BANKS', Path(directory)):
                    lab._export(params, 48000, mode, mode, 108, 108, 1, 1,
                                 -80, path)
                self.assertEqual(lab.export_status['status'], 'complete')
                bank = Bank(path)
                self.assertEqual(bank.info['generator']['engine'], 3)
                self.assertEqual(bank.info['configuration']['engine'], 3)
                region = bank.region(108)
                files[mode] = bank.read(region) * region['gain']
        s = Candidate(params)
        ref = s.render(files['string_impulse'][0], 108, 0.1)
        actual = files['final_audio']
        self.assertLess(np.linalg.norm(actual - ref) / np.linalg.norm(ref),
                        1e-5)

    def test_browser_parity(self):
        # Load the actual browser functions without starting a DOM session.
        code = (app.WEB / 'app.js').read_text()
        code = code[:code.index('let bend =')]
        js = code + """
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
for (const test of cases) {
  engine = test.engine;
  LEVEL = test.level;
  CENTERS = test.centers;
  volumeCache.clear();
  const h = excitation(test.params, test.key, test.force);
  const outputGain = gain(test.params, test.key, test.note);
  console.log(JSON.stringify([outputGain, Array.from(h)]));
}
"""
        tests, refs = [], []
        for model in (m.Instrument, Candidate):
            for key, v in ((21, 127), (60, 64), (107, 5), (108, 13),
                           (108, 14), (108, 1)):
                p = m.validate(m._GUITAR)
                force = max(0.02, v / 127)
                bands = np.linspace(0.1, 2, len(m.CENTERS))
                note = dict(bands=bands.tolist(), reference=bands.tolist())
                tests.append(dict(engine=model.engine, params=p, key=key,
                                  level=model.level, force=force, note=note,
                                  centers=m.CENTERS.tolist()))
                refs.append((model.gain(p, key, bands, bands, 48000),
                             model.excite(p, key, force, 48000)))
        result = subprocess.run(['node', '-e', js], input=json.dumps(tests),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), len(refs))
        for line, (gain, samples) in zip(lines, refs):
            g, h = json.loads(line)
            np.testing.assert_allclose(g, gain, rtol=2e-5)
            np.testing.assert_allclose(h, samples, rtol=1e-6, atol=1e-8)


if __name__ == '__main__':
    unittest.main()
