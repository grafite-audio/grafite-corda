# Development checkpoint

Updated 2026-12-29. This is the rolling acceptance record for the
GRAFITE integration. The status in corda_lab/docs describes the imported lab.

| Item | Evidence |
|---|---|
| Branch | develop, based on C1a 5869b2d |
| Current increment | [C1b dispersion and bridge power](C1b.md) |
| Production contracts | Corda Lab engine 2 and GBK 1 unchanged |
| Local macOS arm64 | Python 3.14.7, NumPy 2.5.3, full offline gate passed |
| Focused checks | Six analytical and numerical tests plus four parameter sweeps and six render groups |
| Regression | C0 and C1a passed, including 12 original cases with in-memory HTTP |
| Native HTTP | Seven cases passed, five setup errors on denied loopback bind |
| CI and hardware | No hosted CI or physical audio/MIDI results claimed |
| Next | C1c characterization across presets, velocities, pitch, decay and headroom |

Run `./audit/check_c1b.sh` from the repository root. Set PYTHON if the
default python3 lacks NumPy. Run `(cd corda_lab && python3 -m unittest -v)`
on a host with loopback access for the original HTTP suite. Keep local
logs in ignored develop/output/. Record new validation here and keep
methods in their respective study documents. Work on develop and reserve
main for explicitly approved checkpoints.
