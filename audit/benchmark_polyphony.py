"""Generate and measure C5 instrument banks, one process per bank."""

from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import corda_app as app
import engine


def main():
    directory = ROOT / 'develop/output/c5'
    directory.mkdir(parents=True, exist_ok=True)
    binary = ROOT / 'develop/output/native/benchmark_polyphony'
    if len(sys.argv) > 1:
        binary = Path(sys.argv[1]).resolve()
    rows = ['preset,rate,first,voices,scenario,prepare_ms,cache_bytes,peak_rss_bytes,'
            'budget_us,median_us,p99_us,max_us,over_budget']
    for name, params in [('hammer', {}), ('pick', engine._GUITAR)]:
        for rate in (48000, 96000):
            path = directory / f'full-{name}-{rate}.gbk'
            lab = app.Lab(Candidate)
            with patch.object(app, 'BANKS', directory):
                lab._export(engine.validate(params), rate,
                            name, 'string_impulse', 21, 108, 4, 1, -80, path)
            if lab.export_status['status'] != 'complete':
                raise RuntimeError(lab.export_status)
            result = subprocess.check_output([binary, path, str(rate)],
                                             text=True)
            rows.extend(name + ',' + line for line in result.splitlines())
    report = '\n'.join(rows) + '\n'
    (directory / 'timing.csv').write_text(report)
    print(report, end='')


if __name__ == '__main__':
    main()
