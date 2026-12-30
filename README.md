# GRAFITE Corda

Corda models struck and plucked strings, including detuned unisons,
a compliant bridge and stereo soundboard radiation. The standalone
Python lab lets you edit instruments, play them and export GBK banks.
The [C++20 reader](docs/C2.md) loads banks offline. The
[native voice](docs/C3.md) plays rendered stereo regions and the
corda_render tool exports a single note to WAV. Daemon integration
is planned.

## Quick start

Use Python 3 with NumPy. Run from the repository root.

```sh
python3 corda_lab/corda_app.py --engine 3
```

Engine 3 is the numerical reference for the C++ port. The default
remains engine 2 for comparison. Reduce monitor volume before switching
back to engine 2, which has 15 dB less attenuation.

## Verification

The offline suite also needs Node.js. Set PYTHON to select an interpreter
and CORDA_JOBS to control worker count. The second command needs loopback.

```sh
./audit/check_all.sh
(cd corda_lab && python3 -m unittest -v)
```

Run `./audit/check_native.sh` for the C++ reader and renderer with CMake, simdjson
and OpenSSL Crypto installed. See [build instructions](docs/C2.md).

## Documentation

- [Current checkpoint and restart instructions](docs/STATUS.md)
- [Lab guide](corda_lab/README.md) and [documentation index](docs/INDEX.md)
- [Native comparison fixtures](docs/C1d.md) and [GBK 1](corda_lab/docs/FORMATS.md)
- [GNU LGPL 2.1](LICENSE)
