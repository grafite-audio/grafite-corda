"""Exercise the local Performance picker through in-memory HTTP."""

from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request

import numpy as np

from bank import BankWriter
from bank_picker import Picker
import corda_app as app
from offline import dispatch


def fixture(path, rate=48000, content='string_impulse'):
    writer = BankWriter(path)
    writer.add(np.ones(64), notes=[60, 72])
    writer.close(dict(name='Local', content=content, sample_rate=rate))


class PickerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='develop/output')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exports = self.root / 'exports'
        self.exports.mkdir()
        self.bank = self.exports / 'custom.gbk'
        fixture(self.bank)
        self.events = []
        self.failure = False
        self.exit_code = None
        self.picker = Picker(self.root, 'null', self.launch)
        self.addCleanup(self.picker.close)
        for obj, name, value in ((app, 'BANKS', self.exports),
                                 (app.RequestHandler, 'performance',
                                  self.picker)):
            change = patch.object(obj, name, value)
            change.start()
            self.addCleanup(change.stop)

    @contextmanager
    def launch(self, path, backend):
        if self.failure:
            raise RuntimeError('Test rejection')
        self.events.append(path)
        bridge = SimpleNamespace(info=dict(bank='Local', backend=backend),
                                 request=self.control)
        try:
            yield bridge, SimpleNamespace(poll=lambda: self.exit_code)
        finally:
            self.events.append('closed')

    def control(self, data):
        if data['action'] == 'disconnect' and data['owner'] != 'owner':
            raise ValueError('Wrong owner')
        return {}

    def send(self, **body):
        url = 'http://127.0.0.1:8765/api/'
        request = Request(url + 'schema')
        if body:
            request = Request(url + 'performance', json.dumps(body).encode(),
                              headers={'X-Corda': '1'})
        try:
            with dispatch(request) as response:
                result = json.load(response)
        except HTTPError as error:
            error.close()
            raise
        self.assertNotIn(str(self.root), json.dumps(result))
        return result if body else result['performance']

    def test_discovery_and_invalid_selection(self):
        fixture(self.exports / 'wrong.gbk', rate=44100)
        fixture(self.exports / 'rendered.gbk', content='final_audio')
        (self.exports / 'broken.gbk').write_bytes(b'bad')
        (self.exports / 'link.gbk').symlink_to(self.bank)
        info = self.send()
        self.assertEqual(info['skipped'], 4)
        self.assertEqual(len(info['banks']), 3)
        self.assertEqual(info['banks'][-1]['keys'], 13)
        for key in ('../outside.gbk', str(self.bank), None, []):
            with self.assertRaises(HTTPError):
                self.send(action='load', id=key)
        self.assertFalse(self.events)

    def test_retry_stop_and_memory(self):
        key = self.send()['banks'][-1]['id']
        self.failure = True
        with self.assertRaises(HTTPError):
            self.send(action='load', id=key)
        self.assertFalse(self.picker.preference.exists())
        self.failure = False
        self.send(action='load', id=key)
        instance = self.send()['instance']
        self.send(action='connect', instance=instance)
        with self.assertRaises(HTTPError):
            self.send(action='load', id=key)
        with self.assertRaises(HTTPError):
            self.send(action='stop', owner='other')
        self.assertEqual(self.events, [self.bank])
        self.send(action='stop', owner='owner')
        self.assertEqual(self.events[-1], 'closed')
        self.assertEqual(self.send()['selected'], key)
        self.send(action='load', id=key)
        with self.assertRaises(HTTPError):
            self.send(action='connect', instance=instance)
        self.exit_code = 1
        self.bank.unlink()
        self.assertTrue(self.send()['missing'])
        self.assertEqual(self.send()['selected'], 'piano')
        self.assertEqual(self.events.count('closed'), 2)

    def test_no_active_bank_on_shutdown(self):
        key = self.send()['banks'][-1]['id']
        self.send(action='load', id=key)
        self.picker.close()
        self.assertEqual(self.events, [self.bank, 'closed'])
        with self.assertRaises(HTTPError):
            self.send(action='load', id=key)

    def test_removed_after_listing(self):
        key = self.send()['banks'][-1]['id']
        self.bank.unlink()
        with self.assertRaises(HTTPError):
            self.send(action='load', id=key)
        self.assertFalse(self.events)


if __name__ == '__main__':
    unittest.main()
