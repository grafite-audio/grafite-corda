"""Characterize the unchanged Corda Lab v2 engine. Run from repository root."""
import argparse
import json
from pathlib import Path
import platform

import numpy as np

from candidate import dense

import engine as m


def check(ok, message):
    if not ok:
        raise ValueError(message)


def db(diff, ref):
    """Relative L2 level with a reporting floor at -300 dB."""
    power = np.sum(ref ** 2)
    check(power > 0, 'silent reference')
    return round(float(10 * np.log10(max(np.sum(diff ** 2) / power,
                                         1e-30))), 3)


def exact(w, c):
    """Solve the implicit loss equation on the propagating branch."""
    a = c['T'] + 2j * w * c['mu'] * c['b2']
    b = c['mu'] * w * (w - 2j * c['b1'])
    q = 2 * b / (a + np.sqrt(a * a + 4 * c['EI'] * b))
    check(np.max(abs((c['EI'] * q + a) * q / b - 1)) < 1e-11,
          'dispersion residual')
    k = np.sqrt(q)
    k[0] = -1j * np.sqrt(-q[0].real)  # Negative imaginary axis at DC.
    check(np.all(k.imag <= 0), 'growing wave')
    return k, (c['T'] + c['EI'] * q) * k


def compare(params):
    """Vary one numerical choice at a time on the same time interval."""
    s = m.Instrument(dict(params, duration=2))
    n, sigma, w, c, _, band = s._grid(2)
    full = dense(s.soundboard, w)
    out = {'compliance_db': db_complex(c, full)}
    # Isolate finite-window effects from both the taper and early cutoff.
    s._trim = lambda y, threshold: y
    longer = m.Instrument(dict(params, duration=4))
    longer._trim = s._trim
    s.duration = lambda note: 2
    longer.duration = lambda note: 4
    shifted = m.Instrument(dict(params, duration=2))
    shifted._trim = s._trim
    shifted.duration = s.duration
    ws = w.real - 2j * sigma
    u = ws / m.BANDWIDTH
    bs = np.exp(-(u / (2 * np.pi)) ** 2 - 2j * u)
    cs = shifted.soundboard.compliance(ws)
    dense_shift = dense(s.soundboard, ws)
    taper = np.cos(np.pi / 2 * np.clip(
        (w.real / (2 * np.pi) - 18000) / 6000, 0, 1)) ** 2
    for note in (21, 60, 84, 108):
        def render(solver, compliance):
            s._wave = solver
            s._grids[2][1] = (n, sigma, w, compliance,
                                None, band)
            return s.string_response(note)

        base = render(m.Instrument._wave, c)
        implicit = render(exact, c)
        end = render(m.Instrument._wave, full)
        ref = longer.string_response(note)[:len(base)]
        def shift(grid, filt):
            shifted._grid = lambda d: (n, 2 * sigma, ws, grid, None, filt)
            return shifted.string_response(note)

        alt = shift(cs, bs)
        high = shift(dense_shift, bs)
        smooth = shift(dense_shift, bs * taper)
        s._grids[2][1] = (n, sigma, w, full, None, band * taper)
        low = s.string_response(note)
        s._grids[2][1] = (n, sigma, w, c, None, band * taper)
        standard = s.string_response(note)
        shifted_standard = shift(cs, bs * taper)
        audio = s.render(implicit, note, 0.5)
        diff = s.render(base, note, 0.5) - audio
        out[str(note)] = dict(
            taper_delta_db=db(standard - base, base),
            sparse_taper_shift_db=db(standard - shifted_standard,
                                     shifted_standard),
            dense_shift_db=db(end - high, high),
            tapered_shift_db=db(low - smooth, smooth),
            shift_db=db(base - alt, alt),
            loss_audio_db=db(diff, audio),
            loss_db=db(base - implicit, implicit),
            grid_db=db(base - end, end),
            window_db=db(base - ref, ref))
    return out


def db_complex(a, b):
    return db(np.abs(a - b), np.abs(b))


def board_test(s):
    board = s.soundboard
    poles, g, a1, a2 = board.coefficients()
    check(np.all(poles.real < 0), 'unstable modes')
    f, q = board.modes[:, :2].T
    z = np.exp(-2j * np.pi * f / s.fs)
    peak = g * (1 - z) ** 2 / (1 + a1 * z + a2 * z ** 2)
    check(max(abs(abs(peak) / q - 1)) < 1e-8, 'modal gain')
    # Evaluate the untruncated digital bank on the FFT bins of the FIR.
    h = s.board_impulse()
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(h.shape[1]))
    resp = np.zeros((2, len(z)), complex)
    for i, row in enumerate(board.modes):
        v = g[i] * (1 - z) ** 2 / (1 + a1[i] * z + a2[i] * z ** 2)
        resp += np.outer(row[3:] / row[2], v)
    folded = np.fft.irfft(resp, n=h.shape[1])
    return dict(modes=len(g), max_radius=float(max(np.exp(poles.real))),
                fir_vs_periodized_iir_db=db(h - folded, folded))


def keyboard(fs):
    s = m.Instrument({}, fs)
    rows = []
    for note in range(21, 109):
        c = s.string(note)
        w = 2 * np.pi * m.frequency(note)
        k, _ = s._wave(w, dict(c, b1=0, b2=0))
        check(abs(k * c['L'] - np.pi) < 1e-12, 'unloaded tuning')
        y = s.string_response(note)
        check(np.all(np.isfinite(y)) and np.any(y), 'invalid response')
        rows.append((len(y), db(y.astype('f4').astype(float) - y, y)))
    out = board_test(s)
    out.update(notes=len(rows), bytes_f32=sum(x for x, _ in rows) * 4,
               worst_storage_db=max(v for _, v in rows))
    return out


def bridge():
    """Rebuild the force with trigonometric ratios, including passive keys."""
    out = {}
    for sympathy in ('no', 'yes'):
        s = m.Instrument(dict(duration=2, sympathetic=sympathy))
        s._trim = lambda y, threshold: y
        n, sigma, w, compliance, _, band = s._grid(2)
        load = 0j
        if sympathy == 'yes':
            for key in range(21, 109):
                if key == 60:
                    continue
                c = s.string(key)
                k, z = s._wave(w, c)
                load += s.string_count(key) * z / np.tan(k * c['L'])
        force = 0j
        for weight, cents in zip((1, 0.93, 1.04), s.detunings(60)):
            c = s.string(60, cents)
            k, z = s._wave(w, c)
            phase = k * c['L']
            load += z / np.tan(phase)
            force += weight / 3 * np.sin(phase * (1 - s.strike_position(60))) / (
                np.sin(phase))
        ref = np.fft.irfft(force * band / (1 + compliance * load), n)
        ref = ref[:2 * s.fs] * np.exp(sigma * np.arange(2 * s.fs) / s.fs)
        out[sympathy] = db(s.string_response(60) - ref, ref)
        check(out[sympathy] < -140, 'bridge identity')
    return out


def reduction():
    """Isolated simply supported string, count modes below a fixed cutoff."""
    s = m.Instrument({})
    out = {}
    for note in (21, 60, 84, 108):
        c = s.string(note)
        k = np.arange(1, 400) * np.pi / c['L']
        decay = c['b1'] + c['b2'] * k ** 2
        w2 = (c['T'] + c['EI'] * k ** 2) * k ** 2 / c['mu']
        freq = np.sqrt(w2 - decay ** 2) / (2 * np.pi)
        check(freq[-1] > m.BANDWIDTH and np.all(np.diff(freq) > 0),
              'mode counting range')
        out[str(note)] = int(np.sum(freq <= m.BANDWIDTH))
    return out


def tail():
    s = m.Instrument({'duration': 2, 'board_q': 150})
    h = s.board_impulse()
    y = s.string_response(60)
    x = m.convolve(y, m.excitation(s.p, 60, 0.5, s.fs))
    full = np.array([m.convolve(x, channel) for channel in h])
    z = s.render(y, 60, 0.5)
    check(np.allclose(z, full[:, :len(x)]), 'offline prefix')
    return db(full[:, len(x):], full)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = dict(python=platform.python_version(), numpy=np.__version__,
                machine=platform.machine(), engine=m.VERSION,
                default=compare({}), stress=compare(dict(
                    treble_losses=50, losses=50, board_q=150)),
                tail_db=tail(), bridge_db=bridge(),
                isolated_modes=reduction(),
                keyboard={str(fs): keyboard(fs) for fs in m.SAMPLE_RATES})
    print(json.dumps(data, indent=2, allow_nan=False))

    if args.check:
        ref = json.loads(Path(__file__).with_name('results.json').read_text())

        def verify(actual, expected, key=''):
            if isinstance(expected, dict):
                check(actual.keys() == expected.keys(), key)
                for name, value in expected.items():
                    verify(actual[name], value, key + '/' + name)
            elif isinstance(expected, float):
                level = key.endswith("_db") or "/bridge_db/" in key
                tol = 0.1 if level else 1e-10
                check(abs(max(actual, -140) - max(expected, -140)) < tol, key)
            elif isinstance(expected, int):
                check(actual == expected, key)

        verify(data, ref)
