# Development checkpoint

Updated 2026-12-29. This is the rolling acceptance record for Corda.
Work on develop. Keep main unchanged until explicit consolidation.

## Resume here

1. Check the current develop commit and local edits with `git status -sb`
   and `git log -1 --oneline`. Read [C1d](C1d.md), the
   [playback contract](PREVIEW.md) and [GBK 1](../corda_lab/docs/FORMATS.md).
2. Run `./audit/check_all.sh` from the root with Python, NumPy and Node.
   Set PYTHON to select an interpreter and CORDA_JOBS for parallel scans.
3. On a host with loopback access run
   `(cd corda_lab && python3 -m unittest -v)`. Verify the page prepares
   notes and updates the analysis in both engines. Check audio and MIDI
   separately before changing the launch default.
4. For C2, generate native fixtures with
   `PYTHONPATH=corda_lab python3 audit/reference.py --output develop/output/reference`.
   Inspect the current GRAFITE develop interfaces before adding a C++20
   offline GBK reader. Start with validated headers, bounds, region
   selection, checksums and final_audio gain. Test malformed inputs and
   both engines. Keep file access and preparation outside audio processing.
   Compare dynamic impulse playback against the staged signals before
   enabling it. Native playback remains unimplemented.

## C1d acceptance

| Item | Evidence |
|---|---|
| Parent | 9f6f57d on develop, C1c.1. User reported all local tests passed for that revision |
| Selection | Engine 3 for numerical comparisons, engine 2 launch default, GBK 1 |
| Migration | English code, UI, tests and docs. Legacy files accepted at input. Private HTTP and Python names changed |
| Equivalence | All six old factory documents loaded in both engines. All 12 calibrated stereo renders matched the previous revision sample for sample at MIDI 60, force 0.5 and 48 kHz |
| Native fixtures | Eight cases, three stages, three rates, planar float32 round trips and drift rejection |
| Local environment | macOS arm64, Python 3.14.7, NumPy 2.5.3, Node 26.13.1 |
| Offline | Full suite passed including C0 through C1d and 13 application, engine and bank tests with in-memory HTTP |
| Socket suite | Seven passed. Six HTTP setups blocked by loopback bind permission in the sandbox. Repeat on the host |
| Outstanding | Interactive browser, listening, physical MIDI, hosted CI and native comparisons |

Keep generated reports in ignored develop/output/. See the
[documentation index](INDEX.md) for historical results.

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
