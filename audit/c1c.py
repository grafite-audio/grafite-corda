"""Offline keyboard measurements for the unchanged lab and C1 candidate."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

import motore as m
from c0 import check
from c1a import cubic
from c1b import propagation_only

FORCES = (0.1, 0.5, 1.0)
CHORD = (48, 52, 55, 60, 64, 67, 72, 76)
PROBES = (21, 33, 45, 60, 84, 108)
OUTPUT = Path('develop/output')


class Candidate(m.Strumento):
    """C1a cubic and edge taper with C1b implicit propagation only."""

    _onda = staticmethod(propagation_only)

    def __init__(self, params, fs):
        super().__init__(params, fs)
        self.tavola.cedevolezza = lambda w: cubic(self.tavola, w)
        self.grids = {}

    def _griglia(self, duration):
        if duration not in self.grids:
            n, sigma, w, c, others, band = super()._griglia(duration)
            x = (w.real / (2 * np.pi) - self.fs / 2 + 1000) / 1000
            band = band * np.cos(np.pi / 2 * np.clip(x, 0, 1)) ** 2
            band[-1] = 0
            self.grids[duration] = n, sigma, w, c, others, band
        return self.grids[duration]


def level(value):
    """Convert a positive linear ratio to dB."""
    check(np.isfinite(value) and value > 0, 'nonpositive or invalid level')
    return float(20 * np.log10(value))


def attack(y, fs):
    """Measure the stereo attack with the lab's A-weighting and floor."""
    n = fs // 4
    x = y[:, :n] * np.exp(-np.arange(n) / (2 * m.ATTACCO * fs))
    power = (abs(np.fft.rfft(x)) ** 2).mean(axis=0) * 2 / n
    weight = m._pesi_a(np.fft.rfftfreq(n, 1 / fs)) ** 2 + 0.01
    return level(np.sqrt(np.sum(power * weight) / (m.ATTACCO * fs)))


def partials(x, fs, f0, b):
    """Track local bridge peaks around the first four predicted modes."""
    n = min(len(x), fs * 2)
    bins = 4 * fs
    a = abs(np.fft.rfft(x[:n] * np.hanning(n), bins))
    peaks = []
    for order in range(1, 5):
        target = order * f0 * np.sqrt((1 + b * order ** 2) / (1 + b))
        width = min(0.25 * f0, 0.025 * target + 1)
        if target + width > 11000:
            break
        lo, hi = round(4 * (target - width)), round(4 * (target + width))
        i = lo + int(a[lo:hi + 1].argmax())
        if i in (lo, hi) or a[i] < a.max() * 1e-4:
            peaks.append(None)
            continue
        lft, mid, rgt = np.log(np.maximum(a[i - 1:i + 2], 1e-30))
        curvature = lft + rgt - 2 * mid
        if curvature >= 0:
            peaks.append(None)
            continue
        freq = (i + 0.5 * (lft - rgt) / curvature) * fs / bins
        peaks.append(float(freq))
    return peaks


def slopes(y, fs):
    """Fit early and late stereo RMS levels before the final fade."""
    block = fs // 50
    count = y.shape[1] // block
    x = y[:, :count * block].reshape(2, count, block)
    rms = np.sqrt((x * x).mean(axis=(0, 2)))
    db = 20 * np.log10(np.maximum(rms / rms.max(), 1e-12))
    t = (np.arange(count) + 0.5) / 50
    end = count / 50 - 0.55

    def fit(start, stop):
        mask = (t >= start) & (t < stop) & (db > -90)
        if mask.sum() < 8:
            return None
        return float(np.polyfit(t[mask], db[mask], 1)[0])

    return [fit(0.05, min(0.6, end)), fit(max(0.6, 0.6 * end), end)]


def measure(s, key):
    """Render a key with its own path's calibration and normal trimming."""
    # Compare frequencies before the path-dependent tail cut and fade.
    trim = s._taglia
    s._taglia = lambda signal, threshold: signal
    try:
        raw = s.risposta_corda(key)
    finally:
        s._taglia = trim
    x = trim(raw.copy(), -80)
    gain = m.guadagno(s.p, key, s.bande(x), s.bande_riferimento(), s.fs)
    f0 = m.frequenza(key, s.p['la4'])
    b = s.corda(key)['B']
    peaks = partials(raw, s.fs, f0, b)
    target = level(m.LIVELLO) + s.p['pendenza'] * (key - 60) / 87
    row = dict(peaks=peaks, f0=f0, B=b, levels=[], peak_dbfs=[])
    row['frames'] = len(x)
    row['trimmed_f1'] = partials(x, s.fs, f0, b)[0]
    audio = []
    for force in FORCES:
        y = gain * s.completo(x, key, force)
        row['peak_dbfs'].append(level(abs(y).max()))
        row['levels'].append(attack(y, s.fs) - target)
        audio.append(y)
    return row, audio


def scan(job):
    """Keep only one key pair and two summed chords in memory."""
    index, fs = job
    preset = m.DI_FABBRICA[index]
    models = [cls(preset['parametri'], fs) for cls in (m.Strumento, Candidate)]
    full = fs == 48000
    keys = range(21, 109) if full else PROBES
    chord = np.zeros((2, 2, fs * 9))
    rows = {}
    for key in keys:
        (a, x), (b, y) = [measure(s, key) for s in models]
        stop = min(a['frames'], b['frames'])
        for row, signal in ((a, x[1]), (b, y[1])):
            row['slopes'] = slopes(signal[:, :stop], fs)
        delta = []
        for before, after in zip(x, y):
            n = min(before.shape[1], after.shape[1])
            err = np.sum((after[:, :n] - before[:, :n]) ** 2)
            err += np.sum(after[:, n:] ** 2) + np.sum(before[:, n:] ** 2)
            delta.append(level(max(1e-15, np.sqrt(err / np.sum(before ** 2)))))
        rows[key] = dict(v2=a, candidate=b, delta=delta)
        if full and key in CHORD:
            for i, samples in enumerate((x[-1], y[-1])):
                chord[i, :, :samples.shape[1]] += samples
    result = dict(name=preset['nome'], rate=fs, rows=rows)
    if full:
        result['chord_dbfs'] = [level(abs(z).max()) for z in chord]
    path = OUTPUT / f'c1c-{index}-{fs}.json'
    path.write_text(json.dumps(result, allow_nan=False))
    print(path, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=2)
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    jobs = [(i, fs) for fs in (48000, 44100, 96000)
            for i in range(len(m.DI_FABBRICA))]
    with ProcessPoolExecutor(args.jobs) as pool:
        list(pool.map(scan, jobs))
