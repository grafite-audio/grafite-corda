"""Exercise the catalog, session codec and CLI with real GBK files."""

import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import corda_app as app
import engine


def invoke(*args, reject=False):
    result = subprocess.run([sys.argv[2], *args], text=True,
                            capture_output=True, timeout=60)
    if result.returncode != int(reject):
        raise AssertionError((args, result.stderr, result.stdout))


def check(root):
    lab = app.Lab(Candidate)
    warm = root / 'warm.gbk'
    guitar = root / 'guitar.gbk'
    rendered = root / 'rendered.gbk'
    with patch.object(app, 'BANKS', root):
        for path, preset, mode in (
                (warm, engine.PIANO_RESONANCE_PRESETS[-1], 'string_impulse'),
                (guitar, engine.FACTORY_PRESETS[4], 'string_impulse'),
                (rendered, engine.FACTORY_PRESETS[0], 'final_audio')):
            params = engine.validate(dict(preset['parameters'], duration=2))
            lab._export(params, 48000, preset['name'], mode,
                        60, 60, 1, 1, -80, path)
            if lab.export_status['status'] != 'complete':
                raise RuntimeError(lab.export_status)
    target = root / 'session.json'
    for bank, rate in ((warm, '44100'), (warm, '48000x'), (rendered, '48000')):
        invoke('create', target, bank, rate, reject=True)
        if target.exists():
            raise AssertionError('Failed creation wrote a session')
    invoke('create', target, warm, '48000')
    saved = target.read_text()
    raw = bytearray(warm.read_bytes())
    offset = struct.unpack_from('<Q', raw, 16)[0]
    asset = 'gbk1_' + hashlib.sha256(raw[offset:]).hexdigest()
    if asset not in saved or str(root) in saved or warm.name in saved:
        raise AssertionError('Expected portable bank identity')
    invoke('create', target, guitar, '48000', reject=True)
    invoke('check', target, guitar, reject=True)
    invoke('check', target, guitar, warm)
    corrupt = root / 'corrupt.gbk'
    raw[64] ^= 1
    corrupt.write_bytes(raw)
    invoke('check', target, corrupt, reject=True)
    if target.read_text() != saved:
        raise AssertionError('Session changed during validation')
    subprocess.run([sys.argv[1], warm, guitar, root / 'custom.json'],
                   check=True, timeout=90)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as directory:
        check(Path(directory))
