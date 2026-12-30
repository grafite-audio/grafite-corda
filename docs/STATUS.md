# Development checkpoint

Updated 2026-12-30. This is the rolling acceptance record for Corda.
Work on develop. Keep main unchanged until explicit consolidation.

## Resume here

1. Check `git status -sb` and `git log -1 --oneline` on develop. Read
   [C2](C2.md), [C1d](C1d.md), the [playback contract](PREVIEW.md) and
   [GBK 1](../corda_lab/docs/FORMATS.md).
2. Run `./audit/check_all.sh && ./audit/check_native.sh && git diff --check`.
   Set PYTHON to an interpreter containing NumPy. See C2 for dependencies.
3. On a host with loopback access run
   `(cd corda_lab && python3 -m unittest -v)`. Verify the lab in a browser,
   including audio and MIDI, before changing the launch default.
4. Proposed C3 scope is offline native final_audio playback. Start with
   an allocation-free block renderer over prepared regions. Check root
   pitch, transposed playback, velocity boundaries, gain, end of sample
   and block partition invariance. Compare complete buffers with Python.
   Keep the daemon unchanged until the offline contract is verified.
   Dynamic string_impulse playback will also require validated excitation
   settings and the C1d bridge, excitation and stereo comparisons.

## C2 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop b4e1326. Inspected GRAFITE develop 6ccb30d. No GRAFITE repository changes |
| Scope | Standalone C++20 reader for engines 2 and 3. Original lab launch defaults preserved |
| Host | macOS arm64, AppleClang 21, CMake 4.5.1, simdjson 5.3.0, OpenSSL 4.1.0 |
| Native | Release and Debug with warnings as errors passed. Debug included AddressSanitizer and UndefinedBehaviorSanitizer |
| Parity | All 16 banks from the eight C1d cases matched the raw float32 reference sample for sample. Gain, lookup, mode and rejection tests passed |
| Offline regression | C0 through C1d passed, including all 13 in-memory suite cases |
| Sockets | Seven passed, six setup errors due to denied loopback bind. No host confirmation for C1d or C2 yet |
| Outstanding | Interactive browser, hardware, hosted CI, other platforms and native rendering |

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
