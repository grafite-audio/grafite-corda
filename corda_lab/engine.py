"""Compute bridge forces, excitation, radiation and calibrated levels."""

import hashlib
import json
import threading

import numpy as np

VERSION = 2
MIN_NOTE, MAX_NOTE = 21, 108
REFERENCE_NOTE = 60
LEVEL = 0.05
STEEL_MODULUS, STEEL_DENSITY = 2.0e11, 7850.0
BANDWIDTH = 10000.0
SAMPLE_RATES = (44100, 48000, 96000)
BANDS = np.geomspace(25, 16000, 73)
CENTERS = np.sqrt(BANDS[1:] * BANDS[:-1])
ATTACK = 0.05


def _p(id, group, name, minimum, maximum, value, unit='', log=False,
       live=False, step=None, help_text=''):
    return dict(id=id, group=group, name=name, min=minimum, max=maximum,
                value=value, unit=unit, log=log, live=live, step=step,
                help_text=help_text)


def _s(id, group, name, choices, value, live=False, help_text=''):
    return dict(id=id, group=group, name=name, choices=choices, value=value,
                live=live, help_text=help_text)


PARAMETERS = [
    _s('excitation_type', 'excitation', 'Source',
       [['hammer', 'Hammer'], ['pick', 'Pick'],
        ['impulse', 'Impulse']], 'hammer', live=True,
       help_text='Hammer, pick or ideal impulse.'),
    _p('force', 'excitation', 'Force', 0, 100, 50, '%', live=True,
       help_text='A harder strike produces a brighter attack.'),
    _p('bass_contact', 'excitation', 'Bass contact', 0.2, 12, 3.0, 'ms',
       log=True, live=True, help_text='Contact time at A0.'),
    _p('treble_contact', 'excitation', 'Treble contact', 0.05, 4, 0.3, 'ms',
       log=True, live=True, help_text='Contact time at C8.'),
    _p('shape', 'excitation', 'Shape', 0.5, 4, 1.2, '', live=True,
       help_text='Higher values round the hammer pulse.'),
    _p('dynamics', 'excitation', 'Dynamics', 1, 4, 1.5, 'x', log=True,
       live=True, help_text='Set how much harder strikes shorten contact.'),
    _p('cutoff', 'excitation', 'Cutoff', 200, 20000, 20000, 'Hz', log=True,
       live=True, help_text='Low-pass cutoff in Hz. Select 20000 to bypass.'),
    _s('scale', 'strings', 'Scale',
       [['piano', 'Piano'], ['fixed', 'Fixed']],
       'piano',
       help_text='Choose a piano scale or equal string lengths.'),
    _s('strings', 'strings', 'Strings per key',
       [['auto', 'Auto'], ['1', '1'], ['2', '2'], ['3', '3']], 'auto',
       help_text='Auto assigns one, two or three strings by register.'),
    _p('length', 'strings', 'Length', 0.4, 3.0, 2.1, 'm', log=True,
       help_text='Maximum bass length or the common length on a fixed scale.'),
    _p('tension', 'strings', 'Tension', 0.05, 4, 1, 'x', log=True,
       help_text='Change energy transfer while preserving nominal pitch.'),
    _p('stiffness', 'strings', 'Stiffness', 0, 40, 1, 'x',
       help_text='Higher values increase inharmonicity. Zero gives an ideal string.'),
    _p('detuning', 'strings', 'Detuning', 0, 12, 0.5, 'ct',
       help_text='Pitch difference between strings on one key.'),
    _p('bass_position', 'strings', 'Bass strike', 0.02, 0.5, 0.122, 'L',
       help_text='Distance from the bridge at A0 as a fraction of length.'),
    _p('treble_position', 'strings', 'Treble strike', 0.02, 0.5, 0.072, 'L',
       help_text='Distance from the bridge at C8 as a fraction of length.'),
    _p('a4', 'strings', 'A4', 400, 480, 440, 'Hz',
       help_text='Reference tuning.'),
    _p('losses', 'damping', 'String loss', 0.1, 50, 1, 'x', log=True,
       help_text='Internal damping at all frequencies.'),
    _p('treble_losses', 'damping', 'Treble loss', 0.1, 50, 1, 'x',
       log=True, help_text='Additional loss at high frequencies.'),
    _p('release', 'damping', 'Damper', 0.03, 5, 0.35, 's', log=True,
       live=True, help_text='Time to drop 60 dB after key release.'),
    _p('undamped_from', 'damping', 'Undamped from', 60, 109, 90, 'note',
       live=True, step=1,
       help_text='First key without a damper. 109 damps every key.'),
    _s('sympathetic', 'damping', 'Free strings',
       [['no', 'No'], ['yes', 'Yes']], 'no',
       help_text='Include sympathetic loading from all other strings.'),
    _s('soundboard', 'soundboard', 'Body',
       [['piano', 'Board'], ['guitar', 'Body'],
        ['none', 'None']], 'piano',
       help_text='None gives the force at a rigid bridge.'),
    _p('mobility', 'soundboard', 'Mobility', 0.05, 10, 1, 'x', log=True,
       help_text='Higher bridge compliance shortens the sound.'),
    _p('board_q', 'soundboard', 'Resonance Q', 5, 150, 35, '', log=True,
       help_text='Higher Q narrows resonances and extends their decay.'),
    _p('first_resonance', 'soundboard', 'First mode', 30, 300, 55, 'Hz',
       log=True, help_text='Lowest resonance frequency.'),
    _p('spacing', 'soundboard', 'Mode spacing', 12, 150, 25, 'Hz', log=True,
       help_text='Larger spacing represents a smaller board.'),
    _p('width', 'soundboard', 'Stereo width', 0, 100, 60, '%',
       help_text='Difference between the two radiation channels.'),
    _p('seed', 'soundboard', 'Seed', 1, 99, 3, '', step=1,
       help_text='Select a reproducible distribution of modes.'),
    _p('leveling', 'levels', 'Leveling', 0, 100, 100, '%', live=True,
       help_text='Equalize perceived levels. Zero preserves natural levels.'),
    _p('tilt', 'levels', 'Bass / treble', -24, 24, -6, 'dB', live=True,
       help_text='Negative values boost bass and positive values boost treble.'),
    _p('duration', 'levels', 'Max duration', 2, 20, 8, 's', step=1,
       help_text='Bass duration limit. Higher notes use shorter responses.'),
]
SCHEMA = {p['id']: p for p in PARAMETERS}

SCHEMA['stiffness']['exponent'] = 3
SCHEMA['detuning']['exponent'] = 2
DEFAULTS = {p['id']: p['value'] for p in PARAMETERS}

_GUITAR = dict(
    excitation_type='pick', bass_contact=0.6, treble_contact=0.25, cutoff=7000,
    scale='fixed', strings='1', length=0.65, tension=0.093,
    bass_position=0.2, treble_position=0.2, losses=1.5, treble_losses=1.5,
    release=0.2, undamped_from=109, soundboard='guitar', first_resonance=100,
    spacing=60, width=40, seed=1)

FACTORY_PRESETS = [
    {'name': 'Grand Piano', 'parameters': {}},
    {'name': 'Upright Piano', 'parameters': dict(
        length=1.15, stiffness=1.4, bass_contact=2.4, mobility=1.5,
        first_resonance=85, spacing=38, width=40, seed=7)},
    {'name': 'Honky-tonk', 'parameters': dict(
        length=1.2, detuning=7, bass_contact=1.8, treble_contact=0.35,
        mobility=1.3, first_resonance=90, spacing=40, seed=12)},
    {'name': 'Soft Felt', 'parameters': dict(
        bass_contact=5, treble_contact=1.4, shape=2, cutoff=2500, force=35,
        mobility=0.7)},
    {'name': 'Guitar', 'parameters': _GUITAR},
    {'name': 'Steel Strings', 'parameters': dict(
        stiffness=30, strings='1', bass_contact=0.8, treble_contact=0.2,
        mobility=0.4, losses=0.6, board_q=70)},
]


# Keep the C1 factory measurement set and preset indices stable.
PIANO_VOICINGS = [
    {'name': 'Concert Grand', 'parameters': dict(
        bass_contact=4.5, treble_contact=0.25, shape=1.35, dynamics=1.35,
        bass_position=0.165, treble_position=0.09)},
    {'name': 'Warm Grand', 'parameters': dict(
        bass_contact=6, treble_contact=0.24, shape=1.5, dynamics=1.28,
        bass_position=0.215, treble_position=0.115)},
]
# C9 combines the two selected resonance settings with each grand.
# Copy parameter overrides so the original voicings stay independent.
PIANO_RESONANCE_PRESETS = [
    dict(name=f"{voice['name']} - {label}",
         parameters=dict(voice['parameters'], detuning=0.35, board_q=q))
    for voice in (FACTORY_PRESETS[0], *PIANO_VOICINGS)
    for label, q in (('Close Unison', 35), ('Damped Board', 24))
]
LAB_PRESETS = FACTORY_PRESETS + PIANO_VOICINGS + PIANO_RESONANCE_PRESETS


def validate(parameters):
    """Validate input and fill missing parameters with their defaults."""
    if not isinstance(parameters, dict):
        raise ValueError('Invalid parameters')
    unknown = set(parameters) - set(SCHEMA)
    if unknown:
        raise ValueError('Unknown parameters: ' + ', '.join(sorted(unknown)))
    result = {}
    for p in PARAMETERS:
        v = parameters.get(p['id'], p['value'])
        if 'choices' in p:
            if v not in [s[0] for s in p['choices']]:
                raise ValueError('{}: Invalid choice'.format(p['name']))
        else:
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise ValueError('{}: Expected a number'.format(p['name']))
            if not p['min'] <= v <= p['max']:
                raise ValueError('{}: Out of range'.format(p['name']))
            v = float(v)
            if p['step'] == 1:
                v = int(round(v))
        result[p['id']] = v
    return result


def fingerprint(parameters, fs, engine=VERSION):
    """Identify parameters that require a new bridge response."""
    d = {k: v for k, v in parameters.items() if not SCHEMA[k]['live']}
    text = json.dumps([engine, fs, d], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _position(midi):
    return (midi - MIN_NOTE) / (MAX_NOTE - MIN_NOTE)


def frequency(midi, a4=440.0):
    return a4 * 2.0 ** ((midi - 69) / 12)


def excitation(p, midi, force, fs, *, bounded=False):
    """Build a force pulse for an intensity between zero and one."""
    x = _position(midi)
    duration = (p['bass_contact'] ** (1 - x) * p['treble_contact'] ** x *
              1e-3 * p['dynamics'] ** (1 - 2 * force))
    n = max(4, int(np.floor(duration * fs + 0.5)))
    i = np.arange(n)
    if p['excitation_type'] == 'impulse':
        h = np.array([0.6])
    elif p['excitation_type'] == 'hammer':
        h = np.sin(np.pi * i / n) ** p['shape'] / n
    else:
        tau = 0.02 * fs
        fundamental = frequency(midi, p['a4'])
        if bounded:
            # Keep the fractional ramp away from the first spectral null.
            cycles = duration * fundamental
            n = max(4.0, duration * fs / (1 + (2 * cycles) ** 4) ** 0.25)
        j = np.arange(int(np.ceil(n)) + int(6 * tau))
        h = np.where(j < n, (1 - np.cos(np.pi * np.minimum(j, n) / n)) / 2, 1.0)
        h = h * np.exp(-j / tau)
        w = 2 * np.pi * fundamental / fs
        denominator = abs(np.sum(h * np.exp(-1j * w * j)))
        if bounded:
            denominator = max(denominator, 0.5 / abs(1 - np.exp(-1j * w)))
        h = 0.6 * h / denominator
    if p['cutoff'] < 20000:
        s = np.sqrt(2) / (2 * np.pi * p['cutoff']) * fs
        m = int(np.ceil(4 * s))
        g = np.exp(-0.5 * (np.arange(-m, m + 1) / s) ** 2)
        h = np.convolve(h, g / g.sum())
    return h * (0.3 + 0.7 * force)


_BODY_MODES = [(100, 25, 0.40, 1.0), (200, 30, 0.12, 1.0),
               (235, 30, 0.30, -0.6), (380, 35, 0.25, 0.4),
               (460, 35, 0.25, -0.5)]


class Board:
    """Store frequency, Q, mass and stereo radiation for each mode."""

    def __init__(self, p, fs):
        self.fs = fs
        self.enabled = p['soundboard'] != 'none'
        if not self.enabled:
            self.modes = np.zeros((0, 5))
            return
        rng = np.random.default_rng(p['seed'])
        q = p['board_q'] / 35
        a = p['width'] / 100
        com = np.sqrt(1 - a * a)
        f1, sp, mob = p['first_resonance'], p['spacing'], p['mobility']
        f_max = min(12000.0, 0.42 * fs)
        modes = []
        if p['soundboard'] == 'piano':
            f = f1
            while f < f_max:
                step = max(sp, f / 50)
                c, s, d = rng.normal(size=3)
                irr = f * f / (f * f + 90.0 ** 2)
                modes.append((f, q * rng.uniform(25, 45), 600 / step / mob,
                             irr * (com * c + a * s), irr * (com * c + a * d)))
                f += step * rng.uniform(0.6, 1.4)
        else:
            for f, qm, m, r in _BODY_MODES:
                modes.append((f * f1 / 100, qm * q, m / mob, r, r))
            f = modes[-1][0] + sp
            while f < f_max:
                c, s, d = 0.5 * rng.normal(size=3)
                modes.append((f, q * rng.uniform(25, 50), 15 / sp / mob,
                             com * c + a * s, com * c + a * d))
                f += sp * rng.uniform(0.5, 1.5)
        self.modes = np.array(modes)

    def compliance(self, w):
        """Compute modal compliance on a uniform complex frequency grid."""
        if not self.enabled:
            return 0.0
        k = int(np.searchsorted(w.real, 2 * np.pi * 3000))
        sparse = np.append(w[k:-1:6], w[-1])
        points = np.concatenate([w[:k], sparse])
        w2 = points * points
        c = np.zeros(len(points), dtype=complex)
        for f, q, m, _, _ in self.modes:
            wm = 2 * np.pi * f
            c += 1 / (m * (wm * wm - w2 + (1j * wm / q) * points))
        high = np.interp(w.real[k:], sparse.real, c[k:])
        return np.concatenate([c[:k], high])

    def coefficients(self):
        """Return log poles, gains and denominator coefficients.
        Each mode has a double DC zero and magnitude Q at resonance.
        """
        f, q = self.modes[:, 0], self.modes[:, 1]
        wm = 2 * np.pi * f / self.fs
        sig = wm / (2 * q)
        pole = -sig + 1j * np.sqrt(wm ** 2 - sig ** 2)
        a1, a2 = -2 * np.exp(pole).real, np.exp(-2 * sig)
        z = np.exp(-1j * wm)
        g = q / abs((1 - z) ** 2 / (1 + a1 * z + a2 * z * z))
        return pole, g, a1, a2

    def impulse(self):
        """Return the two-channel impulse response."""
        if not self.enabled:
            return np.ones((2, 1))
        pole, g, a1, a2 = self.coefficients()
        mode_lengths = np.ceil(np.minimum(11 / -pole.real, 4 * self.fs)).astype(int) + 2
        h = np.zeros((2, mode_lengths.max()))
        for i in range(len(g)):
            p = np.exp(pole[i])
            d = g[i] / a2[i]
            cr = g[i] - d
            ci = (-2 * g[i] - d * a1[i] + cr * p.real) / -p.imag
            n = mode_lengths[i]
            y = ((cr + 1j * ci) * np.exp(pole[i] * np.arange(n))).real
            y[0] += d
            for can in (0, 1):
                h[can, :n] += self.modes[i, 3 + can] / self.modes[i, 2] * y
        m = min(len(h[0]) // 10, int(0.1 * self.fs))
        h[:, -m:] *= np.linspace(1, 0, m)
        return h

    def curve(self, points=360):
        """Return the radiation magnitude in dB for the response plot."""
        f = np.geomspace(20, 12000, points)
        if not self.enabled:
            return f, np.zeros(points)
        w = 2 * np.pi * f
        r = np.zeros((2, points), dtype=complex)
        for fm, q, m, s, d in self.modes:
            wm = 2 * np.pi * fm
            c = -w * w / (m * (wm * wm - w * w + 1j * wm * w / q))
            r[0] += s * c
            r[1] += d * c
        e = np.sqrt((abs(r) ** 2).mean(axis=0))
        return f, 20 * np.log10(e / e.max() + 1e-9)


def convolve(a, b):
    n = len(a) + len(b) - 1
    m = 1 << int(np.ceil(np.log2(max(n, 2))))
    return np.fft.irfft(np.fft.rfft(a, m) * np.fft.rfft(b, m), m)[:n]


class Instrument:
    """Share prepared grids and board responses across the instrument."""
    engine = VERSION
    level = LEVEL
    excite = staticmethod(excitation)

    @classmethod
    def fingerprint(cls, params, fs):
        return fingerprint(params, fs, cls.engine)

    @classmethod
    def gain(cls, params, key, bands, reference, fs):
        return gain(params, key, bands, reference, fs,
                    excite=cls.excite, level=cls.level)

    def __init__(self, parameters, fs=48000):
        if fs not in SAMPLE_RATES:
            raise ValueError('Unsupported sample rate')
        self.p = validate(parameters)
        self.fs = fs
        self.id = self.fingerprint(self.p, fs)
        self.soundboard = Board(self.p, fs)
        self._lock = threading.Lock()
        self._grids = {}
        self._impulse = None
        self._reference = None

    def string_count(self, midi):
        if self.p['strings'] != 'auto':
            return int(self.p['strings'])
        return 1 if midi < 33 else 2 if midi < 45 else 3

    def detunings(self, midi):
        s = self.p['detuning']
        return (0.0, -s, 1.2 * s)[:self.string_count(midi)]

    def strike_position(self, midi):
        a, b = self.p['bass_position'], self.p['treble_position']
        return a + (b - a) * _position(midi) ** 2

    def string(self, midi, cent=0.0):
        p, x = self.p, _position(midi)
        f0 = frequency(midi, p['a4']) * 2 ** (cent / 1200)
        if p['scale'] == 'fixed':
            L, T = p['length'], 750.0
        else:
            L = 0.052 * 1.88 ** ((MAX_NOTE - midi) / 12)
            L = (L ** -4 + p['length'] ** -4) ** -0.25
            T = 1400.0 if midi < 33 else 900.0 if midi < 45 else 750.0
        T *= p['tension']
        mu = T / (2 * L * f0) ** 2
        d = min(np.sqrt(4 * mu / (np.pi * STEEL_DENSITY)),
                max(1.0e-3, 1.6e-3 - 2.0e-3 * x))
        EI = STEEL_MODULUS * np.pi * d ** 4 / 64 * p['stiffness']
        B = np.pi ** 2 * EI / (T * L * L)
        return {'L': L, 'T': T, 'EI': EI, 'B': B, 'mu': mu * (1 + B),
                'b1': p['losses'] * 0.12 * 30 ** x,
                'b2': p['treble_losses'] * 6e-5 * 12 ** x}
    @staticmethod
    def _wave(w, c):
        """Return wave number and transverse force factor with losses."""
        def k2(w2):
            r = 4 * c['EI'] * c['mu']
            return 2 * c['mu'] * w2 / (c['T'] + np.sqrt(c['T'] ** 2 + r * w2))
        w2 = w * w
        q = k2(w2 - 2j * w * (c['b1'] + c['b2'] * k2(w2)))
        k = np.sqrt(q)
        return k, (c['T'] + c['EI'] * q) * k

    def duration(self, midi):
        """Halve the duration every 14 semitones above F sharp 4."""
        d = self.p['duration']
        group_index = max(0, int(np.ceil((midi - 66) / 14)))
        return max(d / 2 ** group_index, 1.5)

    def _grid(self, duration):
        with self._lock:
            voice = self._grids.setdefault(duration, [threading.Lock(), None])
        with voice[0]:
            if voice[1] is None:
                n = int(self.fs * (duration + 0.5))
                n += n % 2
                sigma = np.log(1e3) * self.fs / n
                w = 2 * np.pi * np.fft.rfftfreq(n, 1 / self.fs) - 1j * sigma
                C = self.soundboard.compliance(w)
                others = None
                if self.p['sympathetic'] == 'yes' and self.soundboard.enabled:
                    others = np.zeros(len(w), dtype=complex)
                    for m in range(MIN_NOTE, MAX_NOTE + 1):
                        others += self._note_stiffness(w, m)
                band = np.exp(-(w / (2 * np.pi * BANDWIDTH)) ** 2 -
                               2j * w / BANDWIDTH)
                voice[1] = (n, sigma, w, C, others, self._band(w, band))
            return voice[1]

    def _band(self, w, band):
        return band

    def _note_stiffness(self, w, midi):
        """Sum the dynamic stiffness of unstruck strings in unison."""
        c = self.string(midi)
        k, Zk = self._wave(w, c)
        e = np.exp(-2j * k * c['L'])
        return self.string_count(midi) * Zk * 1j * (1 + e) / (1 - e)

    def string_response(self, midi, threshold=-80.0):
        """Return the trimmed mono bridge force for a unit impulse.
        Use decaying exponentials to avoid overflow in the sine ratios.
        The bridge compliance already includes the board loading.
        """
        duration = self.duration(midi)
        n, sigma, w, C, others, band = self._grid(duration)
        F = np.zeros(len(w), dtype=complex)
        A = np.zeros(len(w), dtype=complex)
        strike = (1.0, 0.93, 1.04)
        cent = self.detunings(midi)
        b = self.strike_position(midi)
        for j, s in enumerate(cent):
            c = self.string(midi, s)
            k, Zk = self._wave(w, c)
            kL = k * c['L']
            e = np.exp(-2j * kL)
            F += (strike[j] / len(cent) * np.exp(-1j * kL * b) *
                  (1 - np.exp(-2j * kL * (1 - b))) / (1 - e))
            A += Zk * 1j * (1 + e) / (1 - e)
        if others is not None:
            A += others - self._note_stiffness(w, midi)
        Y = F / (1 + C * A) * band
        y = np.fft.irfft(Y, n)[:int(self.fs * duration)]
        y *= np.exp(sigma / self.fs * np.arange(len(y)))
        return self._trim(y, threshold)

    def _trim(self, y, threshold):
        block = self.fs // 20
        m = len(y) // block
        e = np.sqrt((y[:m * block].reshape(m, block) ** 2).mean(axis=1))
        above = np.nonzero(e > e.max() * 10 ** (threshold / 20))[0]
        y = y[:min(len(y), (above[-1] + 2) * block)].copy()
        d = min(len(y) // 4, int(0.5 * self.fs))
        y[-d:] *= np.cos(np.linspace(0, np.pi / 2, d)) ** 2
        return y

    def board_impulse(self):
        with self._lock:
            if self._impulse is None:
                self._impulse = self.soundboard.impulse()
            return self._impulse

    def render(self, string, midi, force, p=None):
        """Convolve the excitation, string and stereo board before gain."""
        x = convolve(string, self.excite(p or self.p, midi, force, self.fs))
        if not self.soundboard.enabled:
            return np.array([x, x])
        h = self.board_impulse()
        return np.array([convolve(x, h[0]), convolve(x, h[1])])[:, :len(x)]

    def bands(self, string):
        """Measure weighted attack energy per band for a unit impulse.
        The power floor limits low-frequency gain compensation.
        """
        m = min(len(string), int(0.5 * self.fs))
        x = string[:m]
        if self.soundboard.enabled:
            h = self.board_impulse()
            y = np.array([convolve(x, h[0][:m]), convolve(x, h[1][:m])])[:, :m]
        else:
            y = x[None]
        y = y * np.exp(-np.arange(m) / (2 * ATTACK * self.fs))
        S = (abs(np.fft.rfft(y, axis=1)) ** 2).mean(axis=0) * 2 / m
        f = np.fft.rfftfreq(m, 1 / self.fs)
        e, _ = np.histogram(f, BANDS, weights=S * (_a_weights(f) ** 2 + 0.01))
        return e / (ATTACK * self.fs)

    def reference_bands(self):
        with self._lock:
            if self._reference is not None:
                return self._reference
        v = self.bands(self.string_response(REFERENCE_NOTE))
        with self._lock:
            self._reference = v
        return v


def _a_weights(f):
    q = f * f + 1e-9
    return (1.2589 * 12194.0 ** 2 * q * q /
            ((q + 20.6 ** 2) * (q + 12194.0 ** 2) *
             np.sqrt((q + 107.7 ** 2) * (q + 737.9 ** 2))))


def volume(p, bands, midi, fs, excite=excitation):
    """Estimate perceived level at medium force for the selected excitation."""
    k = excite(p, midi, 0.5, fs)
    phase = np.exp(-2j * np.pi / fs * np.outer(CENTERS, np.arange(len(k))))
    return float(np.sqrt(np.sum(bands * abs(phase @ k) ** 2)))


def gain(p, midi, bands, reference, fs, *,
         excite=excitation, level=LEVEL):
    """Calibrate note gain against C4. Keep browser playback in sync."""
    v = volume(p, bands, midi, fs, excite)
    v0 = volume(p, reference, REFERENCE_NOTE, fs, excite)
    x = _position(midi) - _position(REFERENCE_NOTE)
    return (level / v0 * (v0 / v) ** (p['leveling'] / 100) *
            10 ** (p['tilt'] * x / 20))


def analyze(instrument, string, midi, p):
    fs = instrument.fs
    y = instrument.render(string, midi, p['force'] / 100, p)
    mono = y.mean(axis=0) if instrument.soundboard.enabled else y[0]
    block = max(1, len(mono) // 400)
    m = len(mono) // block
    e = np.sqrt((y[:, :m * block].reshape(2, m, block) ** 2).mean(axis=(0, 2)))
    db = 20 * np.log10(e / e.max() + 1e-7)
    t = (np.arange(m) + 0.5) * block / fs

    def slope(a, b):
        q = (t >= a) & (t <= b) & (db > -90)
        return float(np.polyfit(t[q], db[q], 1)[0]) if q.sum() > 4 else None
    end = t[-1] - 0.55
    q = min(len(mono), fs)
    S = abs(np.fft.rfft(mono[:q] * np.hanning(q), 4 * fs))
    f = np.arange(len(S)) / 4.0
    S = 20 * np.log10(S / S.max() + 1e-7)
    edges = np.geomspace(20, 16000, 481)
    idx = np.searchsorted(f, edges)
    curve = [float(S[a:max(b, a + 1)].max()) for a, b in zip(idx, idx[1:])]
    c = instrument.string(midi)
    f0 = frequency(midi, p['a4'])
    partials = []
    for k in range(1, 25):
        predicted = k * f0 * np.sqrt((1 + c['B'] * k * k) / (1 + c['B']))
        if predicted > 11000:
            break
        window = np.abs(f - predicted) < 0.3 * f0
        i = np.argmax(np.where(window, S, -999))
        partials.append({'n': k, 'f': round(float(f[i]), 2),
                         'db': round(float(S[i]), 1),
                         'cent': round(1200 * np.log2(f[i] / (k * f0)), 1)})
    return {
        'note': midi, 'f0': round(f0, 2), 'B': c['B'], 'duration': len(string) / fs,
        'strings': instrument.string_count(midi), 'length': c['L'],
        'envelope': {'t': np.round(t, 3).tolist(),
                      'db': np.round(db, 1).tolist()},
        'early': slope(0.05, min(0.6, end)),
        'late': slope(max(0.6, end * 0.6), end) if end > 1.2 else None,
        'spectrum': {'f': np.round(np.sqrt(edges[1:] * edges[:-1]), 1).tolist(),
                    'db': np.round(curve, 1).tolist()},
        'partials': partials}
