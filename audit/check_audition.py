"""Measure the C15 audition strikes with the native offline renderer."""

import argparse
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np


OUTPUT = Path('develop/output')
PROBES = {'C2': [36], 'C4': [60], 'C6': [84],
          'Chord': [36, 43, 48, 52, 55, 60]}
VELOCITIES = (40, 86, 127)


def measure(bank, binary, root):
    """Render one file so all strikes share the same output scale."""
    events = ['ms']
    start = 0
    for keys in PROBES.values():
        for velocity in VELOCITIES:
            events.extend(f'{start} on {m} {velocity}' for m in keys)
            events.extend(f'{start + 700} off {m}' for m in keys)
            start += 1000
            events.append(f'{start} panic')
    score = root / 'strike.events'
    score.write_text('\n'.join(events) + '\n', encoding='ascii')
    wav = root / 'strike.wav'
    subprocess.run([binary, bank, '48000', score, wav], check=True,
                   stdout=subprocess.DEVNULL, timeout=90)
    with wave.open(str(wav)) as source:
        if source.getparams()[:4] != (2, 2, 48000, start * 48):
            raise ValueError('Unexpected render format or duration')
        pcm = np.frombuffer(source.readframes(source.getnframes()), '<i2')
    audio = pcm.astype(float).reshape(len(PROBES), len(VELOCITIES),
                                      48000, 2) / 32768
    return np.sqrt(np.mean(audio[:, :, :16000] ** 2, axis=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank', type=Path,
                        default=OUTPUT / 'warm-damped.gbk')
    parser.add_argument('--binary', type=Path,
                        default=OUTPUT / 'native/corda_sequence')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=OUTPUT) as folder:
        levels = measure(args.bank, args.binary, Path(folder))
    if not np.all(levels > 0):
        raise ValueError('Missing attack in at least one stereo channel')
    print('Stereo RMS in dB relative to velocity 86 at each pitch')
    for label, stereo in zip(PROBES, levels):
        rms = np.sqrt(np.mean(stereo ** 2, axis=1))
        print(label, dict(zip(VELOCITIES, (20 * np.log10(rms / rms[1]))
                              .round(2).tolist())))
        if not np.all(np.diff(rms) > 0):
            raise ValueError(f'{label}: expected increasing strike RMS')


if __name__ == '__main__':
    main()
