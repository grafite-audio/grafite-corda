"""Loopback tests for the browser bridge and a dedicated real daemon."""

import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from test_daemon import ROOT, make_bank
import perform
import performance


class PerformanceTests(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory(dir=ROOT / 'develop/output')
        self.addCleanup(folder.cleanup)
        session = perform.instrument(make_bank(Path(folder.name)), 'null', 0)
        self.server, self.host = session.__enter__()
        self.addCleanup(session.__exit__, None, None, None)
        self.bridge = self.server.RequestHandlerClass.performance
        thread = threading.Thread(target=self.server.serve_forever,
                                  args=(0.02,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def send(self, action=None, expected=200, origin=None, **data):
        headers = {'X-Corda': '1', 'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = origin
        connection = http.client.HTTPConnection(
            '127.0.0.1', self.server.server_port, timeout=5)
        try:
            if action:
                payload = json.dumps(dict(action=action, **data))
                connection.request('POST', '/api/performance', payload,
                                   headers)
            else:
                connection.request('GET', '/api/schema')
            response = connection.getresponse()
            result = json.loads(response.read())
            self.assertEqual(response.status, expected, result)
            return result
        finally:
            connection.close()

    def test_owner_release_and_idle_rotation(self):
        info = self.send()['performance']
        self.assertEqual(set(info), {'backend', 'rate', 'bank'})
        self.assertEqual(info['backend'], 'null')
        self.send('connect', 403, origin='https://invalid.example')
        owner = self.send('connect')['owner']
        self.send('connect', 400)
        self.send('panic', 400, owner='other', sequence=1)
        self.send('play', owner=owner, sequence=1,
                  messages=[[144, 60, 86], [176, 64, 127]])
        stream = self.bridge.stream
        self.bridge.renew_at = 0
        self.send('heartbeat', owner=owner, sequence=2)
        self.assertIsNot(self.bridge.stream, stream)
        self.send('play', owner=owner, sequence=3,
                  messages=[[128, 60, 0], [176, 64, 0]])
        self.send('panic', owner=owner, sequence=4)
        client = self.bridge.client
        self.assertEqual(client.cancel_state('midi').completed_id, 1)
        state = client.panic_state('instrument', 'player')
        self.assertEqual(state.completed_id, 1)
        self.send('disconnect', owner=owner)
        self.assertNotEqual(self.send('connect')['owner'], owner)

    def test_abandoned_tab_and_invalid_input(self):
        owner = self.send('connect')['owner']
        self.send('play', owner=owner, sequence=1, messages=[[144, 60, 86]])
        with self.bridge.lock:
            self.bridge.deadline = time.monotonic() - 1
        deadline = time.monotonic() + 2
        while self.bridge.owner and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertIsNone(self.bridge.owner)
        self.send('heartbeat', 400, owner=owner, sequence=2)
        for message in ([145, 60, 86], [176, 7, 42], [144, 60, True]):
            owner = self.send('connect')['owner']
            self.send('play', 400, owner=owner, sequence=1, messages=[message])
        owner = self.send('connect')['owner']
        self.send('play', 400, owner=owner, sequence=2,
                  messages=[[144, 60, 1]])
        state = self.bridge.client.panic_state('instrument', 'player')
        self.assertEqual(state.completed_id, 5)

    def test_live_volume_and_reconnect(self):
        session = self.send('connect')
        self.assertAlmostEqual(session['gain'], 0.5)
        owner = session['owner']
        for seq, gain in enumerate((0, 1, 3.98), 1):
            self.send('volume', owner=owner, sequence=seq, gain=gain)
            deadline = time.monotonic() + 2
            while True:
                param = performance.volume_parameter(self.bridge.client)
                if param.applied == gain or time.monotonic() >= deadline:
                    break
                time.sleep(0.01)
            self.assertAlmostEqual(param.applied, gain, places=5)
        self.send('disconnect', owner=owner)
        new = self.send('connect')
        self.assertAlmostEqual(new['gain'], 3.98, places=5)
        for gain in (-1, 4.1, True, '1'):
            self.send('volume', 400, owner=new['owner'], sequence=1, gain=gain)
            new = self.send('connect')
            self.assertAlmostEqual(new['gain'], 3.98, places=5)

    def test_native_or_read_only_queues_are_rejected(self):
        from dataclasses import replace

        client = self.bridge.client
        page = next(client.queues())
        for fields in (dict(native_indices=(0,)), dict(midi_writable=False),
                       dict(cancel_supported=False)):
            items = tuple(replace(q, **fields) if q.id == 'midi' else q
                          for q in page.items)
            with patch.object(client, 'queues',
                              return_value=[replace(page, items=items)]):
                with self.assertRaises(ValueError):
                    performance.check_session(client)

    def test_failed_reset_stops_only_the_child(self):
        owner = self.send('connect')['owner']
        with patch.object(self.bridge.stream, 'submit',
                          side_effect=RuntimeError('private detail')):
            reply = self.send('panic', 400, owner=owner, sequence=1)
        self.assertNotIn('private detail', reply['error'])
        self.host.wait(timeout=5)
        self.send('connect', 400)


if __name__ == '__main__':
    unittest.main()
