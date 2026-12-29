"""Characterize the unchanged Corda Lab v2 engine. Run from repository root."""
import argparse
import json
from pathlib import Path
import platform

import numpy as np

import motore as m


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


def dense(board, w):
    result = np.zeros_like(w)
    for f, q, mass, _, _ in board.modi:
        r = 2 * np.pi * f
        result += 1 / (mass * (r * r - w * w + 1j * w * r / q))
    return result


def compare(params):
    """Vary one numerical choice at a time on the same time interval."""
    s = m.Strumento(dict(params, durata=2))
    n, sigma, w, c, _, band = s._griglia(2)
    full = dense(s.tavola, w)
    out = {'compliance_db': db_complex(c, full)}
    # Isolate finite-window effects from both the taper and early cutoff.
    s._taglia = lambda y, threshold: y
    longer = m.Strumento(dict(params, durata=4))
    longer._taglia = s._taglia
    s.durata = lambda note: 2
    longer.durata = lambda note: 4
    shifted = m.Strumento(dict(params, durata=2))
    shifted._taglia = s._taglia
    shifted.durata = s.durata
    ws = w.real - 2j * sigma
    u = ws / m.BANDA
    bs = np.exp(-(u / (2 * np.pi)) ** 2 - 2j * u)
    cs = shifted.tavola.cedevolezza(ws)
    dense_shift = dense(s.tavola, ws)
    taper = np.cos(np.pi / 2 * np.clip(
        (w.real / (2 * np.pi) - 18000) / 6000, 0, 1)) ** 2
    for note in (21, 60, 84, 108):
        def render(solver, compliance):
            s._onda = solver
            s._griglie[2][1] = (n, sigma, w, compliance,
                                None, band)
            return s.risposta_corda(note)

        base = render(m.Strumento._onda, c)
        implicit = render(exact, c)
        fine = render(m.Strumento._onda, full)
        ref = longer.risposta_corda(note)[:len(base)]
        def shift(grid, filt):
            shifted._griglia = lambda d: (n, 2 * sigma, ws, grid, None, filt)
            return shifted.risposta_corda(note)

        alt = shift(cs, bs)
        high = shift(dense_shift, bs)
        smooth = shift(dense_shift, bs * taper)
        s._griglie[2][1] = (n, sigma, w, full, None, band * taper)
        low = s.risposta_corda(note)
        s._griglie[2][1] = (n, sigma, w, c, None, band * taper)
        standard = s.risposta_corda(note)
        shifted_standard = shift(cs, bs * taper)
        audio = s.completo(implicit, note, 0.5)
        diff = s.completo(base, note, 0.5) - audio
        out[str(note)] = dict(
            taper_delta_db=db(standard - base, base),
            sparse_taper_shift_db=db(standard - shifted_standard,
                                     shifted_standard),
            dense_shift_db=db(fine - high, high),
            tapered_shift_db=db(low - smooth, smooth),
            shift_db=db(base - alt, alt),
            loss_audio_db=db(diff, audio),
            loss_db=db(base - implicit, implicit),
            grid_db=db(base - fine, fine),
            window_db=db(base - ref, ref))
    return out


def db_complex(a, b):
    return db(np.abs(a - b), np.abs(b))


def board_test(s):
    board = s.tavola
    poles, g, a1, a2 = board.coefficienti()
    check(np.all(poles.real < 0), 'unstable modes')
    f, q = board.modi[:, :2].T
    z = np.exp(-2j * np.pi * f / s.fs)
    peak = g * (1 - z) ** 2 / (1 + a1 * z + a2 * z ** 2)
    check(max(abs(abs(peak) / q - 1)) < 1e-8, 'modal gain')
    # Evaluate the untruncated digital bank on the FFT bins of the FIR.
    h = s.impulso_tavola()
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(h.shape[1]))
    resp = np.zeros((2, len(z)), complex)
    for i, row in enumerate(board.modi):
        v = g[i] * (1 - z) ** 2 / (1 + a1[i] * z + a2[i] * z ** 2)
        resp += np.outer(row[3:] / row[2], v)
    folded = np.fft.irfft(resp, n=h.shape[1])
    return dict(modes=len(g), max_radius=float(max(np.exp(poles.real))),
                fir_vs_periodized_iir_db=db(h - folded, folded))


def keyboard(fs):
    s = m.Strumento({}, fs)
    rows = []
    for note in range(21, 109):
        c = s.corda(note)
        w = 2 * np.pi * m.frequenza(note)
        k, _ = s._onda(w, dict(c, b1=0, b2=0))
        check(abs(k * c['L'] - np.pi) < 1e-12, 'unloaded tuning')
        y = s.risposta_corda(note)
        check(np.all(np.isfinite(y)) and np.any(y), 'invalid response')
        rows.append((len(y), db(y.astype('f4').astype(float) - y, y)))
    out = board_test(s)
    out.update(notes=len(rows), bytes_f32=sum(x for x, _ in rows) * 4,
               worst_storage_db=max(v for _, v in rows))
    return out


def bridge():
    """Rebuild the force with trigonometric ratios, including passive keys."""
    out = {}
    for sympathy in ('no', 'si'):
        s = m.Strumento(dict(durata=2, simpatia=sympathy))
        s._taglia = lambda y, threshold: y
        n, sigma, w, compliance, _, band = s._griglia(2)
        load = 0j
        if sympathy == 'si':
            for key in range(21, 109):
                if key == 60:
                    continue
                c = s.corda(key)
                k, z = s._onda(w, c)
                load += s.numero_corde(key) * z / np.tan(k * c['L'])
        force = 0j
        for weight, cents in zip((1, 0.93, 1.04), s.scordature(60)):
            c = s.corda(60, cents)
            k, z = s._onda(w, c)
            phase = k * c['L']
            load += z / np.tan(phase)
            force += weight / 3 * np.sin(phase * (1 - s.battuta(60))) / (
                np.sin(phase))
        ref = np.fft.irfft(force * band / (1 + compliance * load), n)
        ref = ref[:2 * s.fs] * np.exp(sigma * np.arange(2 * s.fs) / s.fs)
        out[sympathy] = db(s.risposta_corda(60) - ref, ref)
        check(out[sympathy] < -140, 'bridge identity')
    return out


def reduction():
    """Isolated simply supported string, count modes below a fixed cutoff."""
    s = m.Strumento({})
    out = {}
    for note in (21, 60, 84, 108):
        c = s.corda(note)
        k = np.arange(1, 400) * np.pi / c['L']
        decay = c['b1'] + c['b2'] * k ** 2
        w2 = (c['T'] + c['EI'] * k ** 2) * k ** 2 / c['mu']
        freq = np.sqrt(w2 - decay ** 2) / (2 * np.pi)
        check(freq[-1] > m.BANDA and np.all(np.diff(freq) > 0),
              'mode counting range')
        out[str(note)] = int(np.sum(freq <= m.BANDA))
    return out


def tail():
    s = m.Strumento({'durata': 2, 'q_tavola': 150})
    h = s.impulso_tavola()
    y = s.risposta_corda(60)
    x = m.convolvi(y, m.eccitazione(s.p, 60, 0.5, s.fs))
    full = np.array([m.convolvi(x, channel) for channel in h])
    z = s.completo(y, 60, 0.5)
    check(np.allclose(z, full[:, :len(x)]), 'offline prefix')
    return db(full[:, len(x):], full)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = dict(python=platform.python_version(), numpy=np.__version__,
                machine=platform.machine(), engine=m.VERSIONE,
                default=compare({}), stress=compare(dict(
                    perdite_acute=50, perdite=50, q_tavola=150)),
                tail_db=tail(), bridge_db=bridge(),
                isolated_modes=reduction(),
                keyboard={str(fs): keyboard(fs) for fs in m.FREQUENZE})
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
