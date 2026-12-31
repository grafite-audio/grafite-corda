"""Measure C8 piano voicings and build matched stereo listening sequences."""

import argparse
import json
import wave

import numpy as np

import acoustics as ac
from candidate import Candidate
import engine


SOURCE = ac.ROOT / 'examples/acoustics'
OUTPUT = ac.ROOT / 'develop/output/c8'
PRESETS = [engine.FACTORY_PRESETS[0], *engine.PIANO_VOICINGS]
NAMES = ['Salamander'] + [p['name'] for p in PRESETS]
PERIOD = ac.LENGTH + ac.GAP


def recorded(note, velocity):
    """Reuse the licensed reference excerpt from C7, including pre-roll."""
    path = SOURCE / f'{note}-{velocity:03}.wav'
    with wave.open(str(path)) as audio:
        if audio.getparams()[:3] != (2, 2, ac.RATE):
            raise ValueError(path)
        raw = np.frombuffer(audio.readframes(ac.LENGTH), '<i2')
    return raw.reshape(ac.LENGTH, 2) / 32767


def partials(clip, midi):
    """Measure six nominal partial bands at three ages, in relative dB."""
    fundamental = engine.frequency(midi, 440)
    size = 200 * ac.MS
    freq = np.fft.rfftfreq(size, 1 / ac.RATE)
    centers = fundamental * np.arange(1, 7)
    masks = abs(centers[:, None] - freq) <= max(15, 0.2 * fundamental)
    levels = []
    for age in (100, 500, 1000):
        start = ac.PRE + age * ac.MS
        block = clip[start:start + size] * np.hanning(size)[:, None]
        energy = np.sum(abs(np.fft.rfft(block, axis=0)) ** 2, axis=1)
        levels.append([energy[mask].sum() for mask in masks])
    power = np.array(levels)
    scale = power[0].sum()
    if scale <= 0:
        raise ValueError('Silent partial bands')
    return (10 * np.log10(np.maximum(power / scale, 1e-10))).round(3).tolist()


def describe(clip, midi):
    windows = ac.measure(clip)
    body = windows['100-300']
    return dict(centroid_hz=round(body['centroid_hz'], 2),
                attack_db=round(windows['0-20']['rms_db'] - body['rms_db'], 3),
                partial_db=partials(clip, midi))


def stages(piano, string, midi):
    """Inspect the pulse and the coupled bridge before stereo radiation."""
    pulse = piano.excite(piano.p, midi, 76 / 127, ac.RATE)
    bridge = engine.convolve(string, pulse)
    clip, _ = ac.align(np.column_stack((bridge, bridge)))
    freq = np.fft.rfftfreq(ac.RATE, 1 / ac.RATE)
    power = abs(np.fft.rfft(pulse, ac.RATE)) ** 2
    return dict(pulse_frames=len(pulse),
                pulse_hz=round(float(freq @ power / power.sum()), 2),
                bridge_hz=round(ac.measure(clip)['100-300']['centroid_hz'], 2))


def render(piano, string, midi, velocity):
    gain = piano.gain(piano.p, midi, piano.bands(string),
                      piano.reference_bands(), ac.RATE)
    audio = piano.render(string, midi, velocity / 127).T
    return ac.align(gain * audio)[0]


def write_sequence(path, clips, masked=False):
    gains = ac.match(clips)
    data = np.zeros((len(clips) * PERIOD - ac.GAP, 2))
    for i, (clip, gain) in enumerate(zip(clips, gains)):
        block = data[i * PERIOD:i * PERIOD + ac.LENGTH]
        block[:] = gain * clip
        if i:
            # The C7 reference already contains the end fade.
            block[-50 * ac.MS:] *= np.linspace(1, 0, 50 * ac.MS)[:, None]
        if masked:
            cut = ac.PRE + 100 * ac.MS
            block[:cut] = 0
            block[cut:cut + 5 * ac.MS] *= np.linspace(0, 1, 5 * ac.MS)[:, None]
    with wave.open(str(path), 'wb') as audio:
        audio.setparams((2, 2, ac.RATE, 0, 'NONE', ''))
        audio.writeframes(np.rint(data * 32767).astype('<i2').tobytes())


def controls():
    """Isolate parameter groups at the middle C and A4 probes."""
    warm = PRESETS[-1]['parameters']
    variants = {
        'contact': {k: v for k, v in warm.items() if 'position' not in k},
        'position': {k: v for k, v in warm.items() if 'position' in k},
        'loss': dict(treble_losses=5),
        'board': dict(board_q=18),
    }
    result = {}
    for name, changes in variants.items():
        piano = Candidate(changes, ac.RATE)
        result[name] = {}
        for note in ('C4', 'A4'):
            midi = ac.NOTES[note]
            string = piano.string_response(midi)
            clip = render(piano, string, midi, 76)
            result[name][note] = describe(clip, midi)
    return result


def plot(results):
    """Compare partial balance and subsequent decay at middle C and A4."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(10, 6), sharex=True, sharey='row')
    colors = ['#127367', '#a54313', '#585692', '#1677b5']
    for col, note in enumerate(('C4', 'A4')):
        row = results[note + '-076']
        axes[0, col].set_title(note)
        for i, (name, color) in enumerate(zip(NAMES, colors)):
            initial, _, late = np.array(row[name]['partial_db'])
            x = np.arange(1, 7) + (i - 1.5) * 0.2
            for ax, values in zip(axes[:, col], (initial, late - initial)):
                ax.bar(x, values, width=0.18, color=color, label=name)
                ax.set_axisbelow(True)
                ax.grid(axis='y', alpha=0.2)
        axes[1, col].set_xlabel('Partial number')
    axes[0, 0].set_ylabel('Initial band share (dB)')
    axes[1, 0].set_ylabel('Change after 900 ms (dB)')
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc='upper center',
               ncol=4, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(OUTPUT / 'partials.png', dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plot', action='store_true')
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    models = [Candidate(p['parameters'], ac.RATE) for p in PRESETS]
    results = {}
    for note, midi in ac.NOTES.items():
        strings = [model.string_response(midi) for model in models]
        for _, velocity in ac.LAYERS:
            label = f'{note}-{velocity:03}'
            clips = [recorded(note, velocity)]
            for model, string in zip(models, strings):
                clips.append(render(model, string, midi, velocity))
            row = {k: describe(x, midi) for k, x in zip(NAMES, clips)}
            results[label] = row
            if velocity == 76:
                for key, model, string in zip(NAMES[1:], models, strings):
                    row[key].update(stages(model, string, midi))
            if velocity == 76 or note == 'C4':
                write_sequence(OUTPUT / f'{label}.wav', clips)
            if label == 'C4-076':
                write_sequence(OUTPUT / 'C4-076-body.wav', clips, masked=True)
    report = dict(notes=results, controls=controls())
    text = json.dumps(report, indent=2, allow_nan=False)
    (OUTPUT / 'metrics.json').write_text(text + '\n')
    if args.plot:
        plot(results)
    print(f'Wrote C8 measurements and listening files to {OUTPUT}')


if __name__ == '__main__':
    main()
