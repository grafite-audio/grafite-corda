"""Opt-in Corda engine 3 preview. No dependencies on audit scripts."""
from functools import partial

import numpy as np

import engine as m


def dense(board, w):
    result = np.zeros_like(w)
    for f, q, mass, _, _ in board.modes:
        r = 2 * np.pi * f
        result += 1 / (mass * (r * r - w * w + 1j * w * r / q))
    return result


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


def wave(omega, string, *, traction=True):
    """Solve the implicit dispersion relation for exp(i omega t - i k x).

    Args:
        omega: Nonnegative angular frequencies, optionally shifted down.
        string: Physical coefficients returned by Instrument.string.
        traction: Include the spatial damping term in the endpoint force.

    Returns:
        Wave number and force factor. The latter is not force / velocity.
    """
    w = np.asarray(omega, dtype=complex)
    mu = string['mu']
    ei = string['EI']
    viscous = 2j * w * mu * string['b2']
    a = string['T'] + viscous
    d = mu * w * (w - 2j * string['b1'])
    q = 2 * d / (a + np.sqrt(a * a + 4 * ei * d))
    k = np.sqrt(q)
    # Choose the decaying root on the shifted DC axis as well.
    k = np.where(k.imag > 0, -k, k)
    return k, k * ((a if traction else string['T']) + ei * q)


class Candidate(m.Instrument):
    """Use one calibrated gain for live playback and both bank types."""

    engine = 3
    headroom_db = 15.0
    level = m.LEVEL * 10 ** (-headroom_db / 20)
    excite = staticmethod(partial(m.excitation, bounded=True))
    _wave = staticmethod(partial(wave, traction=False))

    def __init__(self, parameters, fs=48000):
        super().__init__(parameters, fs)
        if self.soundboard.enabled:
            self.soundboard.compliance = partial(cubic, self.soundboard)

    def _band(self, w, band):
        x = (w.real / (2 * np.pi) - self.fs / 2 + 1000) / 1000
        band *= np.cos(np.pi / 2 * np.clip(x, 0, 1)) ** 2
        band[-1] = 0
        return band

    def _trim(self, y, threshold):
        """Guard both local level and residual energy before fading."""
        block = self.fs // 20
        starts = np.arange(0, len(y), block)
        power = np.add.reduceat(y * y, starts)
        if not np.isfinite(power).all():
            raise ValueError('Non-finite string response')
        lengths = np.minimum(block, len(y) - starts)
        mean = power / lengths
        remaining = np.cumsum(power[::-1])[::-1]
        ratio = 10 ** (threshold / 10)
        keep = (mean > mean.max() * ratio) | (remaining > remaining[0] * ratio)
        active = np.flatnonzero(keep)
        last = starts[active[-1]] + lengths[active[-1]] if active.size else 0
        # Reserve one quiet block and one fade block. At the hard duration
        # limit the fade is mandatory even if the energy is still high.
        end = min(len(y), max(4 * block, last + 2 * block))
        fade = min(block, end)
        if last == len(y):
            # Preserve v2's longer release for an active duration cap.
            fade = max(1, min(len(y) // 4, self.fs // 2))
        out = y[:end].copy()
        out[-fade:] *= np.cos(np.linspace(0, np.pi / 2, fade)) ** 2
        out[-1] = 0
        return out
