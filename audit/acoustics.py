"""Compare isolated Salamander tones with the engine 3 Grand Piano."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'corda_lab'))

from candidate import Candidate
import engine


RATE = 48000
MS = RATE // 1000
NOTES = dict(A1=33, C3=48, C4=60, A4=69, C6=84)
LAYERS = ((4, 32), (10, 76), (15, 116))
WINDOWS = ((0, 20), (20, 50), (50, 100), (100, 300), (300, 1000),
           (1000, 2000))
PRE = 40 * MS
LENGTH = 2500 * MS
GAP = 500 * MS


def level(samples):
    return float(10 * np.log10(max(1e-16, np.mean(samples ** 2))))


def align(samples):
    """Locate the first active millisecond and keep a short pre-roll."""
    if (samples.ndim != 2 or samples.shape[1] != 2 or
            len(samples) < RATE // 2 or not np.isfinite(samples).all()):
        raise ValueError('Expected finite stereo audio')
    power = np.mean(samples[:RATE // 2].reshape(-1, MS, 2) ** 2,
                    axis=(1, 2))
    if power.max() <= 1e-16:
        raise ValueError('Silent attack')
    onset = int(np.argmax(power >= power.max() * 10 ** -3.5))
    start = onset * MS - PRE
    clip = samples[max(0, start):start + LENGTH]
    left = max(0, -start)
    return np.pad(clip, ((left, LENGTH - len(clip) - left), (0, 0))), onset


def measure(clip):
    """Measure unscaled stereo power without phase cancellation."""
    result = {}
    for start, stop in WINDOWS:
        part = clip[PRE + start * MS:PRE + stop * MS]
        taper = np.hanning(len(part))[:, None]
        spectrum = np.fft.rfft(part * taper, axis=0)
        power = np.sum(abs(spectrum) ** 2, axis=1)
        hz = np.fft.rfftfreq(len(part), 1 / RATE)
        total = power.sum()
        result[f'{start}-{stop}'] = dict(
            rms_db=level(part),
            peak_hz=float(hz[power.argmax()]) if total else None,
            centroid_hz=float(hz @ power / total) if total else None,
            above_3khz=float(power[hz >= 3000].sum() / total)
            if total else None)
    return result


def match(clips):
    """Match body RMS then apply a shared peak ceiling."""
    gains = []
    for clip in clips:
        body = level(clip[PRE + 100 * MS:PRE + 300 * MS])
        if body <= -150:
            raise ValueError('Silent matching window')
        gains.append(10 ** ((-22 - body) / 20))
    peak = max(abs(x).max() * g for x, g in zip(clips, gains))
    scale = min(1, 10 ** (-3 / 20) / peak)
    return [float(g * scale) for g in gains]


def write_pair(path, clips, gains):
    """Write reference, pause and simulation with a short end fade."""
    pair = np.zeros((2 * LENGTH + GAP, 2))
    for offset, clip, gain in zip((0, LENGTH + GAP), clips, gains):
        target = pair[offset:offset + LENGTH]
        target[:] = clip * gain
        target[-50 * MS:] *= np.linspace(1, 0, 50 * MS)[:, None]
    with wave.open(str(path), 'wb') as out:
        out.setparams((2, 2, RATE, 0, 'NONE', ''))
        out.writeframes(np.rint(pair * 32767).astype('<i2').tobytes())


def compare(source, output, midi, velocity, simulated):
    import soundfile as sf

    recorded, rate = sf.read(source)
    if rate != RATE:
        raise ValueError(f'Expected {RATE} Hz in {source}')
    clips, onsets = zip(align(recorded), align(simulated))
    gains = match(clips)
    write_pair(output, clips, gains)
    if midi == 60 and velocity == 76:
        masked = [clip.copy() for clip in clips]
        start = PRE + 100 * MS
        for clip in masked:
            clip[:start] = 0
            clip[start:start + 5 * MS] *= np.linspace(0, 1, 5 * MS)[:, None]
        write_pair(output.with_name('C4-076-body.wav'), masked, gains)
    row = dict(file=output.name, source=source.name, midi=midi,
               velocity=velocity,
               sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    for name, clip, onset, gain in zip(('recorded', 'model'), clips,
                                       onsets, gains):
        row[name] = dict(onset_ms=onset, listening_gain=gain,
                         windows=measure(clip))
    return row


def plot(rows, output):
    """Show attack and body separately for each register."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout='constrained')
    for key, title, color in [('recorded', 'Salamander', '#00685e'),
                              ('model', 'Corda', '#aa4818')]:
        windows = [r[key]['windows'] for r in rows if r['velocity'] == 76]
        body = [w['100-300'] for w in windows]
        attack = [w['0-20']['rms_db'] - b['rms_db']
                  for w, b in zip(windows, body)]
        for ax, values in zip(axes, [attack, [b['centroid_hz']
                                              for b in body]]):
            ax.plot(list(NOTES), values, 'o-', color=color, label=title)
    for ax in axes:
        ax.grid(axis='y', alpha=0.25)
        ax.legend()
    axes[0].set_title('First 20 ms relative to body (dB)')
    axes[1].set_title('Body spectral centroid (Hz)')
    fig.suptitle('Salamander layer 10 and Corda velocity 76 | Body 100–300 ms')
    fig.savefig(output / 'comparison.png', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Salamander FLAC folder')
    parser.add_argument('--plot', action='store_true')
    args = parser.parse_args()
    output = ROOT / 'develop/output/c7'
    output.mkdir(parents=True, exist_ok=True)
    params = engine.validate(engine.FACTORY_PRESETS[0]['parameters'])
    piano = Candidate(params, RATE)
    reference = piano.reference_bands()
    rows = []
    for note, midi in NOTES.items():
        string = piano.string_response(midi)
        gain = piano.gain(params, midi, piano.bands(string), reference, RATE)
        for layer, velocity in LAYERS:
            source = args.source / f'{note}v{layer}.flac'
            path = output / f'{note}-{velocity:03}.wav'
            model = gain * piano.render(string, midi, velocity / 127).T
            rows.append(compare(source, path, midi, velocity, model))
    report = json.dumps(rows, indent=2, allow_nan=False)
    (output / 'metrics.json').write_text(report + '\n')
    if args.plot:
        plot(rows, output)
    print(f'Wrote {len(rows)} pairs and metrics to {output}')


if __name__ == '__main__':
    main()
