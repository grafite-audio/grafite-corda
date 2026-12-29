# Development checkpoint

Updated 2026-12-29. This is the rolling acceptance record for the
GRAFITE integration. The status in corda_lab/docs describes the imported lab.

| Item | Evidence |
|---|---|
| Branch | develop, based on C1c 5157ea7 |
| Current increment | [C1c.1 combined corrections and engine 3 preview](PREVIEW.md) |
| Production contracts | Default engine 2, opt-in engine 3, GBK schema 1 |
| Local macOS arm64 | Python 3.14.7, NumPy 2.5.3, Node 26.13.1 |
| Focused checks | Five integration tests plus preview stress, tuning and two-stage decay probes |
| Regression | Full offline gate passed, including C0 through C1c and in-memory HTTP |
| Native HTTP | Seven cases passed, five setup errors on denied loopback bind |
| CI and hardware | No hosted CI or physical audio/MIDI results claimed |
| Next | C1d reference selection and reproducible native comparison fixtures |

## Preview acceptance

The six factory presets cover all 88 keys at three forces (0.1, 0.5, 1)
and three rates. None of the 4,752 renders exceeded unity or reversed
the three-point attack ordering. Peaks are measured before the master
and protection stage. The chord repeats the C1c eight-key sum at full
force. These checks do not cover every custom preset or possible chord.

| Hz | Highest single peak dBFS | Highest chord peak dBFS | Shortened responses |
|---|---:|---:|---:|
| 44100 | -4.62 | -5.73 | 109 / 528 |
| 48000 | -4.54 | -5.74 | 109 / 528 |
| 96000 | -4.60 | -5.83 | 109 / 528 |

The worst relative bridge error after shortening, including the fade,
was -80.29 dB at a -80 dB threshold. Forced duration caps are excluded.
The extra 1,905 guitar renders cover velocities 1–127 for keys 104–108
at all three rates. Attack never decreased. At MIDI 108 and 48 kHz,
velocity 13 to 14 changed the weighted attack by +0.128 dB compared
with -18.26 dB in v2. The browser's lower force bound maps velocities
1 and 2 to the same value.

Run `./audit/check_preview.sh` from the repository root for offline
acceptance. Set PYTHON if the default python3 lacks NumPy. Run
`(cd corda_lab && python3 -m unittest -v)` on a host with loopback
access for the original HTTP suite. Keep local logs in ignored
develop/output/. Work on develop and reserve main for explicitly
approved checkpoints.
