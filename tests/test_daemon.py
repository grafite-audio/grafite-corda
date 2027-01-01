"""Run a real Corda session through authenticated grafited and null audio."""

import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import corda_app as app
import engine


def wait_for(predicate):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.01)
    raise AssertionError('Daemon timeout')


def exercise(port, token):
    def request(path, fields=None, expected=200):
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try:
            headers = {'Authorization': 'Bearer ' + token}
            body = None
            if fields is not None:
                headers['Content-Type'] = 'application/json'
                body = json.dumps({**envelope, **fields})
            connection.request('GET' if body is None else 'POST',
                               '/v2/' + path, body, headers)
            response = connection.getresponse()
            data = json.loads(response.read())
            if response.status != expected:
                raise AssertionError((path, response.status, data))
            return data
        finally:
            connection.close()

    caps = request('capabilities')
    envelope = dict(protocol_version='1.0', generation=caps['generation'])
    stream = request('streams/open', {})['stream_id']
    sequence = 0

    def send(command, status=202):
        nonlocal sequence
        sequence += 1
        fields = dict(stream_id=stream, sequence=str(sequence),
                      command=command)
        return request('commands', fields, status)['outcome']

    def midi(frame, message, status=202):
        schedule = dict(clock_epoch=caps['clock_epoch'], frame=str(frame))
        return send(dict(type='midi', queue='midi', bytes=message,
                         schedule=schedule), status)

    def anchor():
        return int(request('capabilities')['clock_anchor_frame'])

    start = anchor() + 12037
    stop = start + 12000
    midi(start, [144, 60, 86])
    midi(stop, [176, 120, 0])
    rejected = midi(stop, [128, 60, 0], 200)
    if rejected != dict(kind='rejected', error='queue_full'):
        raise AssertionError(rejected)
    wait_for(lambda: anchor() > stop + 2048)
    second = anchor() + 10007
    midi(second, [144, 60, 86])
    midi(second + 24000, [144, 60, 86])
    wait_for(lambda: anchor() > second + 4096)
    for command, path in [
            (dict(type='cancel', queue='midi'), 'queues/midi/cancel'),
            (dict(type='panic', graph='instrument', module='player'),
             'graphs/instrument/modules/player/panic')]:
        ident = send(command)['request_id']
        url = path + '?generation=' + caps['generation']
        wait_for(lambda: request(url)['completed_id'] == ident)
    wait_for(lambda: anchor() > second + 30000)
    return start, stop, second


def make_bank(root, name='warm.gbk', preset=None):
    bank = root / name
    if preset is None:
        preset = engine.PIANO_RESONANCE_PRESETS[-1]
    params = engine.validate(dict(preset['parameters'], duration=2))
    with patch.object(app, 'BANKS', root):
        lab = app.Lab(Candidate)
        lab._export(params, 48000, preset['name'], 'string_impulse',
                    60, 60, 1, 1, -80, bank)
        if lab.export_status['status'] != 'complete':
            raise RuntimeError(lab.export_status)
    return bank


def check(root, daemon, session_tool, mode):
    bank = make_bank(root)
    session = root / 'session.json'
    saved = root / 'saved.json'
    capture = root / 'capture'
    create = [session_tool, mode, session, bank, '48000']
    subprocess.run(create, check=True)
    spec = json.loads(session.read_text())
    for queue in spec['event_inputs']:
        if queue['id'] == 'midi':
            queue['capacity'] = 2
    session.write_text(json.dumps(spec))
    args = [daemon, '--backend=null', '--no-midi', f'--session={session}']
    bind = f'--corda-bank={bank}'
    original = bank.read_bytes()
    alias = root / 'alias.gbk'
    alias.symlink_to(bank)
    for options in ([], [f'--corda-bank={root / "missing.gbk"}'],
                    ['--corda-bank='], [bind, bind],
                    [bind, f'--save-session={bank}'],
                    [bind, f'--save-session={alias}']):
        command = [*args, '--no-listen', '--seconds=1', *options]
        failed = subprocess.run(command, capture_output=True, timeout=10)
        if failed.returncode <= 0 or bank.read_bytes() != original:
            raise AssertionError((options, failed.stderr))
    token = secrets.token_hex(32)
    command = [*args, bind, '--listen=0', f'--save-session={saved}',
               f'--capture-dir={capture}', '--capture-frames=192000']
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                                env=dict(os.environ, GRAFITED_TOKEN=token))

        def ready():
            data = os.pread(log.fileno(), 65536, 0)
            if proc.poll() is not None:
                raise AssertionError(data)
            match = re.search(rb'grafited http=127\.0\.0\.1:(\d+)', data)
            return int(match.group(1)) if match else None

        try:
            start, stop, second = exercise(wait_for(ready), token)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        report = os.pread(log.fileno(), 65536, 0)
        if proc.returncode or b'healthy=1' not in report:
            raise AssertionError(report)
    meta = json.loads((capture / 'capture.json').read_text())
    audio = np.fromfile(capture / 'samples.f32le', dtype='<f4').reshape(-1, 2)
    if (meta['invalid_blocks'] or meta['first_frame'] != 0
            or meta['sample_rate'] != 48000
            or meta['buses'] != [dict(id='main', channels=2)]
            or len(audio) != meta['captured_frames']
            or len(audio) < second + 28000 or not np.isfinite(audio).all()
            or np.any(audio[:start]) or np.any(audio[stop:second])
            or np.any(audio[second + 23000:])
            or not np.any(audio[second:second + 4096])
            or not np.all(np.any(audio[start:start + 512], axis=0))):
        raise AssertionError((meta, report, start, stop, second))
    if str(root) in saved.read_text():
        raise AssertionError('Daemon saved a local asset path')
    moved = bank.rename(root / 'relocated.gbk')
    subprocess.run([session_tool, 'check', saved, moved], check=True)
    print('Daemon stereo, scheduling, rejection, recovery and save passed')
    return audio[start:stop]


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT / 'develop/output') as folder:
        captures = []
        for mode in ('create', 'performance'):
            root = Path(folder) / mode
            root.mkdir()
            captures.append(check(root, *sys.argv[1:], mode=mode))
        np.testing.assert_allclose(captures[1], 10 * captures[0],
                                   rtol=2e-6, atol=1e-8)
        print('Performance stereo output verified at +20 dB')
