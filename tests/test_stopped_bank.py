"""Verify bank replacement across real grafited starts without sockets."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from test_daemon import ROOT, engine, make_bank


def run_host(daemon, session, bank, saved, reject=False):
    args = [daemon, '--backend=null', '--no-listen', '--no-midi',
            '--seconds=1', f'--session={session}', f'--corda-bank={bank}',
            f'--save-session={saved}']
    result = subprocess.run(args, capture_output=True, text=True, timeout=30)
    log = result.stdout + result.stderr
    if reject:
        if result.returncode <= 0 or saved.exists():
            raise AssertionError(log)
    elif result.returncode or 'healthy=1' not in log or not saved.is_file():
        raise AssertionError(log)


def check(root, daemon, tool):
    warm = make_bank(root)
    guitar = make_bank(root, 'guitar.gbk', engine.FACTORY_PRESETS[4])
    source = root / 'source.json'
    first = root / 'piano.json'
    changed = root / 'guitar.json'
    saved = root / 'saved.json'
    restored = root / 'restored.json'

    def session(*args):
        subprocess.run([tool, *args], check=True, timeout=30)

    session('performance', source, warm, '48000')
    spec = json.loads(source.read_text())
    spec['parameter_state'] = [dict(graph='instrument', input='level',
                                    parameter='gain', value=0.375)]
    source.write_text(json.dumps(spec))
    run_host(daemon, source, warm, first)
    before = first.read_bytes()
    if json.loads(before) != spec:
        raise AssertionError('Host did not retain the initial gain')
    session('rebind', first, changed, warm, guitar)
    run_host(daemon, changed, warm, saved, reject=True)
    moved = guitar.rename(root / 'moved.gbk')
    run_host(daemon, changed, moved, saved)
    session('check', saved, moved)
    if json.loads(saved.read_text()) != json.loads(changed.read_text()):
        raise AssertionError('Restart changed the replacement session')
    session('rebind', saved, restored, moved, warm)
    if json.loads(restored.read_text()) != spec or first.read_bytes() != before:
        raise AssertionError('Bank round trip lost settings')
    print('Stopped host bank replacement, gain and relocation passed')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(dir=ROOT / 'develop/output') as folder:
        check(Path(folder), *sys.argv[1:])
