"""Generate and validate the engine 3 native playback reference."""

import argparse
import json
from pathlib import Path

import numpy as np

from candidate import Candidate
from corda_app import body
from engine import FACTORY_PRESETS

BASELINE = Path(__file__).with_suffix('.json')
# Factory index, key, velocity, sample rate.
CASES = (
    (0, 21, 127, 44100),
    (0, 60, 64, 48000),
    (1, 40, 100, 96000),
    (2, 84, 100, 44100),
    (3, 23, 127, 48000),
    (4, 108, 13, 48000),
    (4, 108, 14, 48000),
    (5, 103, 127, 96000),
)


def describe(samples, path=None):
    """Measure each channel after conversion to planar float32."""
    data = np.ascontiguousarray(np.atleast_2d(samples), dtype='<f4')
    if not np.isfinite(data).all():
        raise ValueError('Non-finite reference signal')
    if path:
        data.tofile(path)
    frames = data.shape[1]
    indices = sorted({0, frames // 4, frames // 2, frames - 1,
                      min(32, frames - 1), min(512, frames - 1)})
    return dict(frames=frames, channels=len(data), indices=indices,
                peak=np.abs(data).max(axis=1).tolist(),
                rms=np.sqrt(np.mean(data.astype(float)**2, axis=1)).tolist(),
                samples=data[:, indices].tolist())


def generate(output=None):
    """Keep the compact regression data separate from full playback inputs."""
    cases = {}
    for index, key, velocity, rate in CASES:
        preset = FACTORY_PRESETS[index]
        model = Candidate(preset['parameters'], rate)
        name = f'p{index}-k{key}-v{velocity}-{rate}'
        folder = output / name if output else None
        force = velocity / 127
        bridge = model.string_response(key, -80)
        gain = model.gain(model.p, key, model.bands(bridge),
                          model.reference_bands(), rate)
        signals = {
            'bridge': bridge,
            'excitation': model.excite(model.p, key, force, rate),
            'stereo': gain * model.render(bridge, key, force),
        }
        if folder:
            folder.mkdir(parents=True, exist_ok=True)
            inputs = dict(parameters=model.p, body=body(model))
            (folder / 'inputs.json').write_text(json.dumps(inputs) + '\n')
        cases[name] = dict(
            preset=preset['name'], key=key, velocity=velocity,
            sample_rate=rate, gain=float(gain),
            signals={label: describe(x, folder / (label + '.f32')
                                     if folder else None)
                     for label, x in signals.items()})
    return dict(engine=Candidate.engine, threshold_db=-80, cases=cases)


def compare(actual, expected, path='reference'):
    """Require exact structure and integer dimensions, tolerant amplitudes."""
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(path + ' fields differ')
        for key, value in expected.items():
            compare(actual[key], value, path + '/' + key)
    elif isinstance(expected, float) or path.endswith(('/peak', '/rms',
                                                      '/samples')):
        np.testing.assert_allclose(actual, expected, rtol=2e-5, atol=1e-8,
                                   equal_nan=False, err_msg=path)
    elif actual != expected:
        raise ValueError(path + ' differs')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Write full signals')
    parser.add_argument('--write', action='store_true',
                        help='Replace the tracked numerical baseline')
    args = parser.parse_args()
    result = generate(args.output)
    text = json.dumps(result, indent=2, allow_nan=False) + '\n'
    if args.write:
        BASELINE.write_text(text)
    else:
        compare(result, json.loads(BASELINE.read_text()))
    if args.output:
        (args.output / 'manifest.json').write_text(text)
    print(f'Engine 3 reference checked ({len(CASES)} cases)')


if __name__ == '__main__':
    main()
