"""Summarize C1c scans and probe the pluck normalization at high keys."""
import argparse
import json
from pathlib import Path

import numpy as np

import engine as m
from c0 import check
from c1c import FORCES, OUTPUT, PROBES, attack, level


def pluck():
    """Probe the v2 guitar using the linear browser velocity curve."""
    s = m.Instrument(next(p['parameters'] for p in m.FACTORY_PRESETS
                         if p['name'] == 'Guitar'), 48000)
    out = {}
    for key in range(104, 109):
        x = s.string_response(key)
        g = m.gain(s.p, key, s.bands(x), s.reference_bands(), s.fs)
        levels, peaks = [], []
        for v in range(1, 128):
            y = g * s.render(x, key, max(0.02, v / 127))
            levels.append(attack(y, s.fs))
            peaks.append(level(abs(y).max()))
        out[str(key)] = dict(max_peak_dbfs=max(peaks),
                             peak_velocity=int(np.argmax(peaks)) + 1,
                             worst_step_db=float(min(np.diff(levels))),
                             step_to=int(np.argmin(np.diff(levels))) + 2)
    return out


def cents(ratio):
    return float(1200 * np.log2(ratio))


def features(row):
    """Report partial stretch relative to the measured first peak."""
    fundamental = row['peaks'][0]
    if fundamental is None:
        return None, []
    stretch = []
    for order, peak in enumerate(row['peaks'][1:], 2):
        if peak is not None:
            measured = cents(peak / (order * fundamental))
            expected = 600 * np.log2((1 + row['B'] * order ** 2) /
                                     (1 + row['B']))
            stretch.append((order, measured, measured - expected))
    return cents(fundamental / row['f0']), stretch


def summary(data, variant):
    rows = {int(k): v[variant] for k, v in data['rows'].items()}
    keys = list(rows)
    peaks = np.array([r['peak_dbfs'] for r in rows.values()])
    i, j = np.unravel_index(peaks.argmax(), peaks.shape)
    levels = np.array([r['levels'] for r in rows.values()])
    pitch, errors, seconds = [], [], []
    for key, row in rows.items():
        offset, harmonics = features(row)
        if offset is not None:
            pitch.append((abs(offset), key, offset))
        for order, value, error in harmonics:
            errors.append(abs(error))
            if order == 2:
                seconds.append(value)
    slopes = [[r['slopes'][i] for r in rows.values()
               if r['slopes'][i] is not None] for i in (0, 1)]
    check(pitch and errors and seconds and all(slopes), 'feature coverage')
    worst = max(pitch)
    return dict(pitch_count=len(pitch), worst_pitch_key=worst[1],
                worst_pitch_cent=worst[2],
                median_abs_pitch_cent=np.median([p[0] for p in pitch]),
                partial_count=len(errors), second_cent=np.median(seconds),
                partial_residual_p95_cent=np.percentile(errors, 95),
                slope_count=[len(x) for x in slopes],
                median_db_s=[np.median(x) for x in slopes],
                rising=[sum(v > 0 for v in x) for x in slopes],
                target_max_db=max(abs(levels[:, 1])),
                median_dynamic_db=np.median(levels[:, 2] - levels[:, 0]),
                inversions=[k for k, x in zip(keys, levels)
                            if min(np.diff(x)) < 0],
                peak_dbfs=peaks.max(), peak_key=keys[i], force=FORCES[j],
                over_fs=[int(x) for x in (peaks > 0).sum(axis=0)])


def collect(index, fs):
    data = json.loads((OUTPUT / f'c1c-{index}-{fs}.json').read_text())
    rows = data['rows']
    keys = range(21, 109) if fs == 48000 else PROBES
    check(list(map(int, rows)) == list(keys), 'missing notes')
    check(data['name'] == m.FACTORY_PRESETS[index]['name'] and
          data['rate'] == fs, 'wrong preset or rate')
    a = summary(data, 'v2')
    b = summary(data, 'candidate')
    deltas = [v['delta'] for v in rows.values()]
    pitch, trimmed, lengths, changes = [], [], [], []
    for row in rows.values():
        u, v = (row[path]['peaks'][0] for path in ('v2', 'candidate'))
        before, after = row['v2'], row['candidate']
        lengths.append((after['frames'] - before['frames']) / fs)
        changes.extend(np.subtract(after['levels'], before['levels']))
        if before['trimmed_f1'] and after['trimmed_f1']:
            trimmed.append(abs(cents(after['trimmed_f1'] /
                                     before['trimmed_f1'])))
        if u and v:
            pitch.append(abs(cents(v / u)))
    check(pitch, 'no paired fundamentals')
    out = dict(worst_change_db=np.max(deltas), pitch_change_cent=max(pitch),
               trimmed_change_cent=max(trimmed),
               shortened=sum(x < 0 for x in lengths),
               extended=sum(x > 0 for x in lengths),
               max_duration_change_s=max(map(abs, lengths)),
               max_level_change_db=max(map(abs, changes)))
    if fs == 48000:
        out.update(v2=a, candidate=b, chord_dbfs=data['chord_dbfs'])
    else:
        out.update(peak_dbfs=[a['peak_dbfs'], b['peak_dbfs']],
                   inversions=b['inversions'])
    return out


def compare(x, y, path=''):
    """Compare summary structure, counts and continuous values separately."""
    if isinstance(y, dict):
        check(x.keys() == y.keys(), path)
        for k, v in y.items():
            compare(x[k], v, path + '/' + k)
    elif isinstance(y, list):
        check(len(x) == len(y), path)
        for a, b in zip(x, y):
            compare(a, b, path)
    elif isinstance(y, float):
        sensitive = path.endswith(('level_change_db', 'pitch_change_cent'))
        tol = 5e-5 if sensitive else 0.02
        check(abs(x - y) < tol, path)
    else:
        check(x == y, path)


def rounded(x):
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [rounded(v) for v in x]
    return round(float(x), 6) if isinstance(x, (float, np.floating)) else x


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    result = {p['name']: {str(fs): collect(i, fs) for fs in m.SAMPLE_RATES}
              for i, p in enumerate(m.FACTORY_PRESETS)}
    result['pluck_48000'] = pluck()
    print(json.dumps(rounded(result), indent=2, allow_nan=False))
    if args.check:
        compare(result, json.loads(Path(__file__).with_name(
            'c1c.json').read_text()))
