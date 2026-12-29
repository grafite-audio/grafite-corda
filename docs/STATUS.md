# Development checkpoint

Updated 2026-12-29. This is the rolling acceptance record for the
GRAFITE integration. The status in corda_lab/docs describes the imported lab.

| Item | Evidence |
|---|---|
| Branch | develop, based on C1b 02c81e5 |
| Current increment | [C1c factory characterization](C1c.md) |
| Production contracts | Corda Lab engine 2 and GBK 1 unchanged |
| Local macOS arm64 | Python 3.14.7, NumPy 2.5.3, full offline gate passed |
| Focused checks | Four focused tests, 3,600 paired-path renders and 635 guitar probes |
| Regression | C0, C1a and C1b passed, including 12 original cases with in-memory HTTP |
| Native HTTP | Seven cases passed, five setup errors on denied loopback bind |
| CI and hardware | No hosted CI or physical audio/MIDI results claimed |
| Next | C1d reference selection after reviewing pluck normalization, headroom and tail policy |

Run `./audit/check_c1c.sh` from the repository root. Set PYTHON if the
default python3 lacks NumPy. Run `(cd corda_lab && python3 -m unittest -v)`
on a host with loopback access for the original HTTP suite. Keep local
logs in ignored develop/output/. Record new validation here and keep
methods in their respective study documents. Work on develop and reserve
main for explicitly approved checkpoints.
