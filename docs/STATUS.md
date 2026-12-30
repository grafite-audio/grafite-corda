# Development checkpoint

Updated 2026-12-30. This is the rolling acceptance record for Corda.
Work on develop. Keep main unchanged until explicit consolidation.

## Resume here

1. Check `git status -sb` and `git log -1 --oneline` on develop. Read
   [C3](C3.md), [C2](C2.md), [C1d](C1d.md), the [playback contract](PREVIEW.md) and
   [GBK 1](../corda_lab/docs/FORMATS.md).
2. Run `./audit/check_all.sh && ./audit/check_native.sh && git diff --check`.
   Set PYTHON to an interpreter containing NumPy. See C2 for dependencies.
3. For listening, export a final_audio bank and use the [C3 audition
   command](C3.md). Keep engine 2 as the lab default until listening
   and MIDI checks support a change.
4. Proposed C4 scope is native string_impulse playback. Retain and
   validate engine-specific excitation settings from the GBK configuration,
   including legacy aliases. Generate matched excitation kernels, apply
   bridge gain once, then add stereo board radiation or rigid bypass.
   Compare the three stages against [C1d](C1d.md) at all three rates.
   Account for the finite Python board response and independent board
   tail lifetime. Keep GRAFITE integration separate until parity is measured.

## C3 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop 0e9e2b7. User confirmed local C2 checks including real HTTP sockets and native Release |
| Scope | Standalone rendered stereo voice and WAV audition tool. No changes to the lab, daemon or GRAFITE repository |
| Offline | C0–C1d regression passed. Both native CTest targets passed in Release and Debug with AddressSanitizer and UndefinedBehaviorSanitizer on macOS arm64 |
| Root playback | All eight C1d cases matched stored samples exactly. Irregular block partitions matched single-buffer output |
| Transposition | Relative L2 errors −116.54, −118.58, −119.56 and −120.51 dB at −1, +1, +2 and +3 semitones. A4 = 442 Hz lab bank passed the boundary test |
| Alias probe | At 48 kHz, +3 semitones, 23 kHz residual −84.63 dB relative to the 256 Hz reference |
| Pending | Listening, interactive browser, MIDI hardware, other platforms, hosted CI and real-time performance |

## C2 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop b4e1326. Inspected GRAFITE develop 6ccb30d. No GRAFITE repository changes |
| Scope | Standalone C++20 reader for engines 2 and 3. Original lab launch defaults preserved |
| Host | macOS arm64, AppleClang 21, CMake 4.5.1, simdjson 5.3.0, OpenSSL 4.1.0 |
| Native | Release and Debug with warnings as errors passed. Debug included AddressSanitizer and UndefinedBehaviorSanitizer |
| Parity | All 16 banks from the eight C1d cases matched the raw float32 reference sample for sample. Gain, lookup, mode and rejection tests passed |
| Offline regression | C0 through C1d passed, including all 13 in-memory suite cases |
| Sockets | Seven passed, six setup errors due to denied loopback bind. Host suite subsequently confirmed by user |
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
