# grafite-corda
Physical modeling lab for struck and plucked strings: tune, play and export piano and guitar-like sounds

Physical modelling of struck and plucked strings. The Python lab is a
standalone reference. Native GRAFITE playback is planned.

- [Development checkpoint](docs/STATUS.md)
- [C1c factory characterization](docs/C1c.md) and [metrics](audit/c1c.json)
- [C1b dispersion and bridge power](docs/C1b.md) and [metrics](audit/c1b.json)
- [C1a convergence study](docs/C1a.md) and [metrics](audit/c1a.json)
- [C0 evidence and decisions](docs/C0.md)
- [Machine-readable baseline](audit/results.json)
- [Lab guide](corda_lab/README.md) and [bank format](corda_lab/docs/FORMATS.md)

Use a Python environment with NumPy. From the repository root run

```sh
./audit/check_c1c.sh
(cd corda_lab && python3 -m unittest -v)
python3 corda_lab/corda_app.py
```

The first command is offline. The second runs the original suite with
loopback sockets. The last starts the interactive lab. Set PYTHON to
override the interpreter for the offline script. To inspect fresh metrics
without updating the reference run `PYTHONPATH=corda_lab python3 audit/c0.py`.

C0 preserves engine 2 and GBK 1. C1 will decide which numerical changes
warrant a new engine version. See [LICENSE](LICENSE) for GNU LGPL 2.1.
