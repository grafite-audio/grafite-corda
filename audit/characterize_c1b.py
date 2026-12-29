"""Reproduce the dispersion, bridge and energy measurements for C1b."""
import argparse
import json
from pathlib import Path

import numpy as np

import c1b
import engine as m
from c0 import check, db
from c1a import CASES, NOTES, SHIFT, responses


def sweep(params):
    """Scan 88 nominal strings, including real and shifted frequencies."""
    s = m.Instrument(params)
    w = 2 * np.pi * np.geomspace(20, 20000, 1024)
    metrics = {}
    solvers = {'v2': s._wave, 'implicit': c1b.propagation_only,
               'traction': c1b.wave}

    def update(key, value, choose=max):
        value = float(value)
        check(np.isfinite(value), key)
        metrics[key] = choose(metrics.get(key, value), value)

    for note in range(21, 109):
        c = s.string(note)
        for key, solve in solvers.items():
            r = c1b.resistance(w, c, solve)
            update(key + '_min_resistance', r.min(), min)
        for z in (w, w - 1j * SHIFT):
            for key, solve in (('v2', s._wave), ('implicit', c1b.wave)):
                k, _ = solve(z, c)
                check(np.all(k.imag <= 0), 'spatial growth')
                update(key + '_residual', c1b.residual(z, c, k).max())
        shear, moment, bulk = c1b.energy(w, c)
        check(np.all(bulk > 0), 'bulk loss')
        update('balance_error', abs((shear + moment) / bulk - 1).max())
        update('moment_fraction', abs(moment / bulk).max())
        hinged = c1b.hinged_load(w, c)
        update('hinged_min_resistance', (hinged.imag / w).min(), min)
    check(metrics['implicit_residual'] < 1e-12, 'dispersion')
    check(metrics['balance_error'] < 1e-8, 'energy balance')
    for key in (*solvers, 'hinged'):
        check(metrics[key + '_min_resistance'] >= 0, key)
    return metrics


def renders(params, fs):
    """Hold C1a settings fixed while changing each physical term."""
    class Implicit(m.Instrument):
        _wave = staticmethod(c1b.propagation_only)

    class Traction(m.Instrument):
        _wave = staticmethod(c1b.wave)

    def render(model):
        return responses(params, fs, grid='cubic', taper='edge',
                         model=model)

    base, implicit, traction = map(render, (m.Instrument, Implicit, Traction))
    s = m.Instrument(dict(params, duration=2), fs)
    result = {}
    for key, before, after in (('dispersion', base, implicit),
                               ('traction', implicit, traction),
                               ('combined', base, traction)):
        raw, audio = [], []
        for note, x, y in zip(NOTES, before, after):
            raw.append(db(y - x, x))
            ref = s.render(x, note, 0.5)
            audio.append(db(s.render(y, note, 0.5) - ref, ref))
        result[key + '_bridge_db'] = raw
        result[key + '_audio_db'] = audio
    return result


def characterize():
    """Collect scalar extrema and per-key differences in fixed order."""
    cases = dict(CASES, flexible=dict(stiffness=0, losses=0.1,
                                      treble_losses=50),
                 stiff=dict(stiffness=40, losses=50, treble_losses=0.1))
    return {
        'sweep': {name: sweep(p) for name, p in cases.items()},
        'renders': {f'{name}_{fs}': renders(p, fs)
                    for name, p in CASES.items() for fs in m.SAMPLE_RATES},
    }


def compare(actual, expected):
    """Reject missing cases, physical drift and spectral regressions."""
    check(actual.keys() == expected.keys(), 'coverage')
    for group, cases in actual.items():
        check(cases.keys() == expected[group].keys(), group)
        for name, metrics in cases.items():
            ref = expected[group][name]
            check(metrics.keys() == ref.keys(), name)
            for key, value in metrics.items():
                target = ref[key]
                if group == 'renders':
                    check(len(value) == len(target) == len(NOTES), key)
                    check(np.max(abs(np.subtract(value, target))) < 0.2, key)
                elif key not in ('balance_error', 'implicit_residual'):
                    check(np.isclose(value, target, rtol=1e-6, atol=1e-12),
                          key)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = characterize()
    print(json.dumps(data, indent=2, allow_nan=False))
    if args.check:
        compare(data, json.loads(Path(__file__).with_name(
            'c1b.json').read_text()))
