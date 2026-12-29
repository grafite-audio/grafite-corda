"""Measure the engine 3 preview before output protection, without devices."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json

import numpy as np

import motore as m
from candidate import Candidate
from c0 import check
from c1c import CHORD, FORCES, attack, level


class Probe(Candidate):
    """Observe the normal trim decision without changing its output."""

    def _taglia(self, y, soglia):
        out = super()._taglia(y, soglia)
        self.short = len(out) < len(y)
        if self.short:
            err = np.sum((y[:len(out)] - out) ** 2) + np.sum(y[len(out):] ** 2)
            self.error = level(max(1e-15, np.sqrt(err / np.sum(y ** 2))))
            check(self.error <= soglia + 1e-6, 'tail budget')
        return out


def scan(job):
    """Check all factory keys and a synchronous eight-note chord."""
    preset, fs = job
    s = Probe(preset['parametri'], fs)
    ref = s.bande_riferimento()
    peak = 0
    chord = np.zeros((2, 9 * fs))
    short, error, reversals = 0, [], []
    for key in range(21, 109):
        x = s.risposta_corda(key)
        if s.short:
            short += 1
            error.append(s.error)
        gain = s.gain(s.p, key, s.bande(x), ref, fs)
        levels = []
        for force in FORCES:
            y = gain * s.completo(x, key, force)
            levels.append(attack(y, fs))
            value = float(abs(y).max())
            if value > peak:
                peak, peak_key, peak_force = value, key, force
            if key in CHORD and force == 1:
                chord[:, :y.shape[1]] += y
        if min(np.diff(levels)) < -1e-6:
            reversals.append(key)
    chord_peak = level(abs(chord).max())
    check(not reversals, f"{preset['nome']} {fs} reversals {reversals}")
    check(max(level(peak), chord_peak) < -3, 'factory headroom')
    return dict(preset=preset['nome'], fs=fs, peak_dbfs=round(level(peak), 4),
                key=peak_key, force=peak_force,
                chord_dbfs=round(chord_peak, 4),
                shortened=short, max_trim_error_db=round(max(error), 4)
                if error else None)


def pluck(fs):
    """Render the full high-register velocity series on the live mapping."""
    s = Candidate(m._CHITARRA, fs)
    worst_step = 100
    peak = 0
    for key in range(104, 109):
        x = s.risposta_corda(key)
        gain = s.gain(s.p, key, s.bande(x), s.bande_riferimento(), fs)
        levels = []
        for v in range(1, 128):
            y = gain * s.completo(x, key, max(0.02, v / 127))
            peak = max(peak, abs(y).max())
            levels.append(attack(y, fs))
        check(min(np.diff(levels)) >= -1e-6, 'guitar velocity reversal')
        worst_step = min(worst_step, min(np.diff(levels)[1:]))
        if key == 108:
            step = levels[13] - levels[12]
    check(level(peak) < -3, 'guitar headroom')
    return dict(fs=fs, peak_dbfs=round(level(peak), 4),
                step_13_14_db=round(step, 5), min_step_db=round(worst_step, 5))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    jobs = [(p, fs) for fs in m.FREQUENZE for p in m.DI_FABBRICA]
    with ProcessPoolExecutor(args.jobs) as pool:
        data = dict(factory=list(pool.map(scan, jobs)),
                    pluck=list(pool.map(pluck, m.FREQUENZE)))
    print(json.dumps(data, indent=2, allow_nan=False))
