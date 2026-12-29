# C1d | Native playback reference

Engine 3 is the numerical target for new GRAFITE playback work.
Engine 2 remains the launch default and regression control until a
listening comparison. Select either with `--engine 2` or `--engine 3`.
The earlier `--candidate` option still selects 3.

Engine 3 keeps the [combined corrections](PREVIEW.md) because they improve
convergence, restore ordered high guitar attacks and keep the factory
stress set below unity. This is an implementation reference. A measured
instrument and a listening panel would answer different questions.

## Reproduce

From the repository root, run with Python and NumPy.

```sh
PYTHONPATH=corda_lab python3 audit/reference.py
PYTHONPATH=corda_lab python3 audit/reference.py --output develop/output/reference
```

Both commands compare with [reference.json](../audit/reference.json).
The second also writes manifest.json and a directory per case. Only use
`--write` for an intentional, reviewed change to the numerical baseline.
The offline suite regenerates the data in a temporary directory, reads
the raw files back and checks that deliberate drift is detected.

| Preset | Key | Velocity | Hz | Purpose |
|---|---:|---:|---:|---|
| Grand Piano | 21 | 127 | 44100 | Low register and long tail |
| Grand Piano | 60 | 64 | 48000 | Calibration key |
| Upright Piano | 40 | 100 | 96000 | Two strings |
| Honky-tonk | 84 | 100 | 44100 | Detuning |
| Soft Felt | 23 | 127 | 48000 | High peak in C1c |
| Guitar | 108 | 13 and 14 | 48000 | Former velocity reversal |
| Steel Strings | 103 | 127 | 96000 | Short high response |

## Signal contract

Each inputs.json contains validated parameters and the same discrete
board coefficients as an impulse bank. Use the case sample rate and
force = velocity / 127. The calibration uses the engine's medium-force
reference. Files contain little-endian planar float32 without headers.
The manifest supplies frame counts, channel counts, gain and probes.

1. Compare bridge.f32 with the mono unit response trimmed at −80 dB.
2. Compare excitation.f32 with the force-dependent excitation kernel.
3. Convolve both signals, apply the board and region gain once, then
   compare stereo.f32, left channel first. Retain the bridge length
   plus the excitation length minus one. Exclude monitor gain, output
   protection, damper and pitch bend.

The oracle computes in float64 before serializing each stage. The
committed regression compares each channel's peak, RMS and indexed
samples with absolute tolerance 1e-8 plus relative tolerance 2e-5.
Dimensions, keys, rates and labels must match exactly. These tolerances
cover Python regeneration. For C++ measure full-buffer errors separately,
including float32 input quantization and finite board response length.
Sparse probes alone cannot certify a native implementation.

## Migration

The new Python modules are engine.py and bank.py. The lab and browser
share English parameter IDs and HTTP routes. Update any private scripts
using the former imports or HTTP names. Existing files are read through
[legacy.py](../corda_lab/legacy.py). Exported configurations use English
IDs and may require an updated reader. The GBK container stays at version
1. Neither configuration import nor bank import changes the active engine.
