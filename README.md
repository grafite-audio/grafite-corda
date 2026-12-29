# grafite-corda
Physical modeling lab for struck and plucked strings: tune, play and export piano and guitar-like sounds

Physical modelling of struck and plucked strings. The Python lab is a
standalone reference. Native GRAFITE playback is planned.

- [Engine 3 preview and playback contract](docs/PREVIEW.md)
- [Development checkpoint](docs/STATUS.md)
- [C1c factory characterization](docs/C1c.md) and [metrics](audit/c1c.json)
- [C1b dispersion and bridge power](docs/C1b.md) and [metrics](audit/c1b.json)
- [C1a convergence study](docs/C1a.md) and [metrics](audit/c1a.json)
- [C0 evidence and decisions](docs/C0.md)
- [Machine-readable baseline](audit/results.json)
- [Lab guide](corda_lab/README.md) and [bank format](corda_lab/docs/FORMATS.md)

Use Python with NumPy. The full offline gate also requires Node.js. From the repository root run

```sh
./audit/check_preview.sh
(cd corda_lab && python3 -m unittest -v)
python3 corda_lab/corda_app.py
```

The first command is offline. The second runs the original suite with
loopback sockets. The last starts the interactive lab. Set PYTHON to
override the interpreter for the offline script. To inspect fresh metrics
without updating the reference run `PYTHONPATH=corda_lab python3 audit/c0.py`.

For the opt-in preview run `python3 corda_lab/corda_app.py --candidate`.
It uses 15 dB of additional attenuation. The default remains engine 2.
Both write GBK 1. See [LICENSE](LICENSE) for GNU LGPL 2.1.
