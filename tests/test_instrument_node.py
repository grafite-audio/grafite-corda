"""Exercise the optional GRAFITE node with C6 schedules and C9 banks."""

from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import corda_app as app
import engine


def write_score(path, name, rate):
    """Provide the original schedule times as integer sample positions."""
    source = ROOT / 'examples/sequences' / (name + '.events')
    rows = []
    for line in source.read_text().splitlines():
        fields = line.partition('#')[0].split()
        if not fields or fields == ['ms']:
            continue
        time, action, *args = fields
        offset = (int(time) * rate + 500) // 1000
        if action == 'sustain':
            args.insert(0, '64')
        elif action == 'off':
            args.append('0')
        rows.append(' '.join([str(offset), action, *args]))
    path.write_text('\n'.join(rows) + '\n')


def check(folder, rate):
    model = app.Lab(Candidate)
    preset = engine.PIANO_RESONANCE_PRESETS[-1]
    params = engine.validate(dict(preset['parameters'], duration=2))
    bank = folder / 'warm.gbk'
    with patch.object(app, 'BANKS', folder):
        model._export(params, rate, preset['name'], 'string_impulse',
                      21, 72, 4, 1, -80, bank)
    if model.export_status['status'] != 'complete':
        raise RuntimeError(model.export_status)
    schedules = []
    for name in ('touch', 'steals', 'headroom'):
        path = folder / name
        write_score(path, name, rate)
        schedules.append(path)
    subprocess.run([sys.argv[1], bank, str(rate), *schedules],
                   check=True, timeout=420)


if __name__ == '__main__':
    for sample_rate in engine.SAMPLE_RATES:
        with tempfile.TemporaryDirectory() as directory:
            check(Path(directory), sample_rate)
