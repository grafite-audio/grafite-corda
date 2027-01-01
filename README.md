# GRAFITE Corda

Corda models struck and plucked strings, including detuned unisons,
a compliant bridge and stereo soundboard radiation. The standalone
Python lab lets you edit instruments, play them and export GBK banks.
The [C++20 reader](docs/C2.md) loads both bank types offline.
The native engine plays [rendered stereo regions](docs/C3.md) and
[dynamic string impulses](docs/C4.md) with a shared soundboard.
The [polyphonic player](docs/C5.md) adds sample-offset events, sustain,
damping and bounded voice allocation for impulse banks. Use corda_render
to audition either bank type as a single note in a WAV file.
The [sequence renderer](docs/C6.md) creates polyphonic WAVs and measures
unscaled peaks. The [optional GRAFITE node](docs/C10.md) runs Corda
in an offline stereo graph. The [session provider](docs/C11.md)
registers corda.instrument and prepares saved sessions with external
GBK files. [Replace a bank](docs/C16.md) in a stopped session while
keeping the stored settings. The [optional daemon build](docs/C12.md) accepts native MIDI
and authenticated HTTP v2 commands. Launch the [performance keyboard](docs/C13.md)
and [choose an instrument](docs/C17.md) from the browser. Warm Grand
and Guitar are prepared on demand. You can also play local Lab exports.
[Performance volume](docs/C14.md) starts 20 dB higher than C13.
Lower the monitoring level before the first note.
[Monitor stereo peaks and limiter reduction](docs/C18.md) during playback.
[Audition notes and a chord](docs/C15.md) without a MIDI controller.

[Listen to Yamaha C5 and Corda side by side](examples/acoustics/README.md)
or read the [acoustic comparison](docs/C7.md). Recording credits and
license terms are included with the WAVs.

[Compare the Yamaha with three piano voicings](examples/voicing/README.md)
and review the [partial decay analysis](docs/C8.md). Concert Grand and
Warm Grand are available in the lab alongside the original Grand Piano.
Each has [Close Unison and Damped Board variants](docs/C9.md).
The native sequence tool also accepts CC64, CC120, CC121 and CC123.

## Quick start

Use Python 3 with NumPy. Run from the repository root.

```sh
python3 corda_lab/corda_app.py --engine 3
```

Engine 3 is the numerical reference for the C++ port. The default
remains engine 2 for comparison. Reduce monitor volume before switching
back to engine 2, which has 15 dB less attenuation.

## Hear native polyphony

With the [native prerequisites](docs/C2.md) installed, run

```sh
./audit/check_native.sh &&
python3 -B audit/audition.py
```

The script generates piano and guitar WAVs in a new directory under
develop/output/. No pre-existing bank or MIDI keyboard is required.

## Verification

The offline suite also needs Node.js. Set PYTHON to select an interpreter
and CORDA_JOBS to control worker count. The second command needs loopback.

```sh
./audit/check_all.sh
(cd corda_lab && python3 -m unittest -v)
```

Run `./audit/check_native.sh` for the C++ reader and renderer with CMake, simdjson
and OpenSSL Crypto installed. See [build instructions](docs/C2.md).

For the optional 88-key offline benchmark, run
`python3 -B audit/benchmark_polyphony.py` after the native tests.

## Documentation

- [Available features and roadmap](docs/ROADMAP.md)
- [Current checkpoint and restart instructions](docs/STATUS.md)
- [Lab guide](corda_lab/README.md) and [documentation index](docs/INDEX.md)
- [Native comparison fixtures](docs/C1d.md) and [GBK 1](corda_lab/docs/FORMATS.md)
- [GNU LGPL 2.1](LICENSE)
