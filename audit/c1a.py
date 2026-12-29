"""Convergence of untrimmed bridge responses, without changing engine v2."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

import motore as m
from c0 import check, db, dense

NOTES = (21, 60, 84, 108)
SECONDS = 2
PERIOD = 2.5
SHIFT = np.log(1000) / PERIOD
CASES = {'grand': {}, 'stress': dict(perdite=50, perdite_acute=50,
                                     q_tavola=150)}


def cubic(board, w, step=6):
    """Four-point Lagrange interpolation on v2's six-bin upper grid."""
    start = np.searchsorted(w.real, 2 * np.pi * 3000)
    knots = np.arange(start, len(w), step)
    stop = knots[-1]
    result = np.empty_like(w)
    result[:start] = dense(board, w[:start])
    result[stop:] = dense(board, w[stop:])
    values = dense(board, w[knots])
    i = np.arange(stop - start)
    j = np.clip(i // step, 1, len(knots) - 3)
    x = i / step - j
    result[start:stop] = (
        -x * (x - 1) * (x - 2) * values[j - 1] / 6
        + (x + 1) * (x - 1) * (x - 2) * values[j] / 2
        - (x + 1) * x * (x - 2) * values[j + 1] / 2
        + (x + 1) * x * (x - 1) * values[j + 2] / 6)
    return result


def responses(params, fs, period=PERIOD, sigma=SHIFT, grid='dense',
              factor=1, taper=True, notes=NOTES, seconds=SECONDS,
              model=m.Strumento):
    """Return target-rate samples with discrete impulse normalization."""
    s = model(dict(params, durata=seconds), fs)
    # Keep physical parameters identical even above the lab's rate range.
    s.fs = fs * factor
    n = round(s.fs * period)
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / s.fs) - 1j * sigma
    if grid == 'linear':
        c = s.tavola.cedevolezza(w)
    elif grid in ('cubic', 'cubic3'):
        c = cubic(s.tavola, w, 3 if grid == 'cubic3' else 6)
    else:
        check(grid == 'dense', 'unknown grid')
        c = dense(s.tavola, w)
    u = w / m.BANDA
    band = np.exp(-(u / (2 * np.pi)) ** 2 - 2j * u)
    if taper:
        upper = fs / 2 if taper == 'edge' else 21000
        width = 1000 if taper == 'edge' else 3000
        x = (w.real / (2 * np.pi) - upper + width) / width
        band *= np.cos(np.pi / 2 * np.clip(x, 0, 1)) ** 2
        band[x >= 1] = 0
    s._griglia = lambda duration: (n, sigma, w, c, None, band)
    s.durata = lambda note: seconds
    s._taglia = lambda y, threshold: y
    out = []
    for key in notes:
        y = factor * s.risposta_corda(key)[::factor]
        check(len(y) == seconds * fs and np.isfinite(y).all(), 'response')
        out.append(y)
    return np.array(out)


def errors(a, b):
    return [db(x - y, y) for x, y in zip(a, b)]


def study(params, fs):
    def run(**kwargs):
        return responses(params, fs, **kwargs)

    ref = run(period=5, factor=2)
    finer = run(period=7.5, factor=3)
    short = run()
    linear = run(grid='linear')
    interp = run(grid='cubic')
    cubic3 = run(grid='cubic3')
    raw = run(grid='linear', taper=False)
    direct = run(taper=False)
    original = m.Strumento(dict(params, durata=SECONDS), fs)
    original.durata = lambda note: SECONDS
    original._taglia = lambda y, threshold: y
    for note, y in zip(NOTES, raw):
        check(db(original.risposta_corda(note) - y, y) < -125,
              'v2 reconstruction')
    edge = run(taper='edge')
    candidate = run(grid='cubic', taper='edge')
    edge_ref = run(period=5, taper='edge')
    result = {
        'candidate_vs_ref': errors(candidate, edge_ref),
        'candidate_vs_v2': errors(candidate, raw),
        'edge_delta': errors(edge, direct),
        'edge_period': errors(edge, edge_ref),
        'reference_refinement': errors(ref, finer),
        'rate_only': errors(run(factor=2), short),
        'period_only': errors(short, ref),
        'linear_vs_dense': errors(linear, short),
        'cubic_vs_dense': errors(interp, short),
        'cubic_vs_ref': errors(interp, ref),
        'cubic3_vs_ref': errors(cubic3, ref),
        'cubic3_shift': errors(cubic3, run(grid='cubic3', sigma=2 * SHIFT)),
        'native_period': errors(direct, run(period=5, taper=False)),
        'native_cubic': errors(run(grid='cubic', taper=False), direct),
        'linear_vs_ref': errors(linear, ref),
        'band_change': errors(linear, raw),
        'v2_shift': errors(raw, run(grid='linear', taper=False,
                                    sigma=2 * SHIFT)),
        'untapered_grid': errors(raw, direct),
        'dense_shift': errors(short, run(sigma=2 * SHIFT)),
        'cubic_shift': errors(interp, run(grid='cubic', sigma=2 * SHIFT)),
        'half_shift': errors(run(sigma=SHIFT / 2), ref),
    }
    check(max(result['rate_only']) < -135, 'rate scaling')
    check(max(result['reference_refinement']) < -85, 'reference drift')
    return result


def ideal_string():
    """Independent image solution for the first two ideal-string arrivals."""
    fs = 96000
    note = 21
    s = m.Strumento(dict(corde='1', tavola='nessuna', rigidita=0,
                         durata=2), fs)
    string = dict(s.corda(note), b1=0, b2=0)
    s.corda = lambda *args: string
    s._taglia = lambda y, threshold: y
    # Strong shift suppresses late periodic images in the initial interval.
    sigma = 10
    n = 2 * fs
    w = 2 * np.pi * np.fft.rfftfreq(n, 1 / fs) - 1j * sigma
    band = np.exp(-(w / (2 * np.pi * m.BANDA)) ** 2 - 2j * w / m.BANDA)
    s._griglia = lambda duration: (n, sigma, w, 0, None, band)
    y = s.risposta_corda(note)[:int(0.035 * fs)]
    t = np.arange(len(y)) / fs - 2 / m.BANDA
    travel = 1 / (2 * m.frequenza(note))
    b = s.battuta(note)

    def pulse(distance):
        x = np.pi * m.BANDA * (t - distance * travel)
        return np.sqrt(np.pi) * m.BANDA / fs * np.exp(-x * x)

    ref = pulse(b) - pulse(2 - b)
    level = db(y - ref, ref)
    check(level < -140, 'ideal string reflection and normalization')
    return level


def bass():
    """Use the actual default eight-second duration for the lower register."""
    def run(period=8.5, grid='dense', taper=True):
        return responses({}, 48000, period, np.log(1000) / 8.5, grid,
                         notes=(21, 33, 45, 60), seconds=8, taper=taper)

    ref = run(17)
    direct = run()
    raw = run(taper=False)
    edge = run(taper='edge')
    candidate = run(grid='cubic', taper='edge')
    edge_ref = run(17, taper='edge')
    original = run(grid='linear', taper=False)
    s = m.Strumento({})

    def audio(signals):
        return [s.completo(s._taglia(y.copy(), -80), note, 0.5)
                for note, y in zip((21, 33, 45, 60), signals)]

    def audio_errors(a, b):
        levels = []
        for x, y in zip(audio(a), audio(b)):
            n = max(x.shape[1], y.shape[1])
            x = np.pad(x, ((0, 0), (0, n - x.shape[1])))
            y = np.pad(y, ((0, 0), (0, n - y.shape[1])))
            levels.append(db(x - y, y))
        return levels

    return {
        'candidate_vs_ref': errors(candidate, edge_ref),
        'candidate_vs_v2': errors(candidate, original),
        'audio_vs_v2': audio_errors(candidate, original),
        'audio_vs_ref': audio_errors(candidate, edge_ref),
        'edge_delta': errors(edge, raw),
        'edge_period': errors(edge, edge_ref),
        'dense_vs_ref': errors(direct, ref),
        'linear_vs_ref': errors(run(grid='linear'), ref),
        'cubic_vs_ref': errors(run(grid='cubic'), ref),
        'native_period': errors(raw, run(17, taper=False)),
        'native_grid': errors(run(grid='linear', taper=False), raw),
    }


def compare(actual, expected):
    check(actual.keys() == expected.keys(), 'case coverage')
    for case, metrics in actual.items():
        check(metrics.keys() == expected[case].keys(), case)
        for key, values in metrics.items():
            ref = expected[case][key]
            check(len(values) == len(ref) == len(NOTES), key)
            for x, y in zip(values, ref):
                check(abs(max(x, -125) - max(y, -125)) < 0.2, case + key)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print('Ideal string error (dB)', ideal_string(), file=sys.stderr)
    data = {f'{name}_{fs}': study(params, fs)
            for name, params in CASES.items() for fs in m.FREQUENZE}
    data['bass_48000'] = bass()
    print('{')
    for i, (case, rows) in enumerate(data.items()):
        print('  ' + json.dumps(case) + ': {')
        print(',\n'.join('    ' + json.dumps(k) + ': ' + json.dumps(v)
                          for k, v in rows.items()))
        print('  }' + (',' if i + 1 < len(data) else ''))
    print('}')
    if args.check:
        path = Path(__file__).with_name('c1a.json')
        compare(data, json.loads(path.read_text()))
