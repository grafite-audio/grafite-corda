"""Generate native polyphonic listening files and unscaled level reports."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import corda_app as app
import engine


def measure_touch(pcm, rate):
    """Compare equal attack and decay windows on both PCM channels."""
    samples = pcm.astype(float).reshape(-1, 2) / 32767

    def rms(start, length):
        window = samples[round(start * rate):round((start + length) * rate)]
        if len(window) != round(length * rate):
            raise ValueError('Missing listening window')
        power = float(np.mean(window**2))
        return 10 * math.log10(max(power, 1e-14))

    attacks = [rms(t, 0.1) for t in (0, 1, 2)]
    dry, sustained = rms(5.6, 0.4), rms(7.1, 0.4)
    if not attacks[0] < attacks[1] < attacks[2]:
        raise ValueError('Non-increasing attack levels')
    if sustained - dry < 12:
        raise ValueError('Insufficient pedal contrast')
    return dict(attack_dbfs=attacks, dry_dbfs=dry, sustained_dbfs=sustained)


def render(binary, directory, source, rate, name, voices):
    score = ROOT / 'examples/sequences' / (name + '.events')
    output = directory / f'{source.stem}-{name}.wav'
    run = subprocess.run([binary, source, str(rate), score, output, str(voices)],
                         text=True, capture_output=True)
    if run.returncode:
        raise RuntimeError(run.stderr.strip())
    result = json.loads(run.stdout)
    with wave.open(str(output)) as wav:
        if wav.getparams()[:4] != (2, 2, rate, result['frames']):
            raise ValueError(f'Unexpected WAV format in {output}')
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), '<i2')
    peak = result['peak']
    if not peak > 0 or len(pcm) != 2 * result['frames']:
        raise ValueError(f'Silent or truncated WAV in {output}')
    actual = np.abs(pcm.astype(float)).max() / 32767
    if abs(actual - peak * result['gain']) > 1 / 32767:
        raise ValueError(f'Peak mismatch in {output}')
    if actual > 10**(-3/20) + 1 / 32767:
        raise ValueError(f'Excessive WAV peak in {output}')
    if name == 'touch':
        result.update(measure_touch(pcm, rate))
    if result['steals'] != (4 if name == 'steals' else 0):
        raise ValueError(f'Unexpected steal count in {output}')
    result.update(file=output.name, voices=voices, rate=rate,
                  raw_dbfs=20 * math.log10(peak),
                  wav_dbfs=20 * math.log10(actual))
    print(f"{output.name}: {result['raw_dbfs']:+.2f} dBFS raw, "
          f"{result['wav_dbfs']:+.2f} dBFS WAV, {result['steals']} steals",
          flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path,
                        default=ROOT / 'develop/output/native/corda_sequence')
    parser.add_argument('--step', type=int, choices=range(1, 5), default=4,
                        help='Semitones between exported roots (default 4)')
    parser.add_argument('--full', action='store_true',
                        help='Also measure both engines at 44.1, 48 and 96 kHz')
    args = parser.parse_args()
    if not args.binary.is_file():
        parser.error('Build the native tools with ./audit/check_native.sh')
    base = ROOT / 'develop/output'
    base.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix='audition-', dir=base))
    print(directory, flush=True)
    results = []
    models = (Candidate, engine.Instrument) if args.full else (Candidate,)
    rates = (48000, 44100, 96000) if args.full else (48000,)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        for model in models:
            for rate in rates:
                for index in (0, 4, 3) if args.full else (0, 4):
                    preset = engine.FACTORY_PRESETS[index]
                    label = preset['name'].lower().replace(' ', '-')
                    path = Path(tmp) / f'v{model.engine}-{rate}-{label}.gbk'
                    lab = app.Lab(model)
                    with patch.object(app, 'BANKS', path.parent):
                        lab._export(engine.validate(preset['parameters']),
                                    rate, label, 'string_impulse',
                                    21, 72, args.step, 1, -80, path)
                    if lab.export_status['status'] != 'complete':
                        raise RuntimeError(lab.export_status)
                    cases = [('touch', 16), ('steals', 4)]
                    if args.full:
                        cases.append(('headroom', 16))
                    for name, voices in cases:
                        results.append(render(args.binary.resolve(), directory,
                                              path, rate, name, voices))
    for result in results:
        result['step'] = args.step
    (directory / 'levels.json').write_text(json.dumps(results, indent=2) + '\n')
    print(f'Listening files and levels.json saved in {directory}')


if __name__ == '__main__':
    main()
