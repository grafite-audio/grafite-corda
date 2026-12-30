# Development checkpoint

Updated 2026-12-30. This is the rolling acceptance record for Corda.
Work on develop. Keep main unchanged until explicit consolidation.

## Resume here

1. Check `git status -sb` and `git log -1 --oneline` on develop. Read
   [C5](C5.md), [C4](C4.md), [C3](C3.md), [C2](C2.md), [C1d](C1d.md),
   the [playback contract](PREVIEW.md) and
   [GBK 1](../corda_lab/docs/FORMATS.md).
2. Run `./audit/check_all.sh && ./audit/check_native.sh && git diff --check`.
   Set PYTHON to an interpreter containing NumPy. See C2 for dependencies.
3. For listening, export a string_impulse bank in the lab and use the
   [C4 audition commands](C4.md) with two velocities at the same key.
   Keep the lab launch default at engine 2 pending listening and MIDI.
4. Reproduce C5 timings with `python3 -B audit/benchmark_polyphony.py`
   after the Release build. Use the same interpreter as the offline suite.
5. Proposed C6 scope is a standalone polyphonic audition and integration
   review. Test repeated keys, steals, release and sustain with scheduled
   events, measure output headroom and verify the host event contract
   before adding a GRAFITE adapter. Review key identity, pitch bend,
   device rate, master protection, bank replacement and callback timing.
   The current daemon and instrument registry remain unchanged.

## C5 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop e9f07d7. User confirmed local C4 native tests and git diff --check |
| Scope | Polyphonic string_impulse player, default 16 voices, exact 127-velocity preparation, one shared board, sample-offset events and CC64. No GRAFITE changes |
| Regression | Full C0–C1d offline suite passed. All four native targets passed in Release and Debug with AddressSanitizer and UndefinedBehaviorSanitizer |
| Parity | Two-note relative L2 errors −90.97 dB for modal hammer and −142.62 dB for shifted rigid pick. Exact block split agreement. No ordinary C++ allocations or frees detected in tested processing |
| Benchmark | 88 keys, 48 and 96 kHz, 128 frames, 1/8/16 voices plus 16-key retriggers. Maximum 153.25 µs, zero over-budget blocks in 16,384. Peak process RSS 198.6 MiB. See [C5](C5.md) |
| Pending | Listening, live MIDI, callback performance, hosted CI and other platforms. HTTP lab unchanged. Real socket tests last confirmed by user at C2 |

## C4 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop a98b1e3. User confirmed local C3 native checks and git diff --check |
| Scope | Native impulse excitation, additive bridge voices, shared modal radiation, independent tail, rigid bypass and WAV audition. GRAFITE unchanged |
| Native | All three CTest targets passed on macOS arm64 in Release and Debug with AddressSanitizer and UndefinedBehaviorSanitizer |
| Offline | Full C0–C1d regression passed including 13 in-memory suite cases. Socket rerun had seven passes and six sandbox bind denials. Lab code unchanged |
| C1d | All eight bridge and excitation float32 references matched exactly at 44.1, 48 and 96 kHz. Relative L2 error for double-precision bridge convolution at most −273.23 dB |
| Stereo | Relative L2 error on the common prefix ranged from −94.87 to −85.45 dB. The native recurrence continues beyond Python's cropped render. Analytic one-mode tail and WAV tests passed |
| Outstanding | Live preparation policy, performance, polyphonic scheduling, listening, hardware MIDI, hosted CI and other platforms |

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
