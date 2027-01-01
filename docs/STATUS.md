# Development checkpoint

Updated 2027-01-01. This is the rolling acceptance record for Corda.
Work on develop. Keep main unchanged until explicit consolidation.

## Resume here

1. Check `git status -sb` and `git log -1 --oneline` on develop. Read
   [ROADMAP](ROADMAP.md), [C18](C18.md) and [INTEGRATION](INTEGRATION.md).
2. Run `./audit/check_all.sh && ./audit/check_native.sh && git diff --check`.
   Set PYTHON to an interpreter containing NumPy. See [C2](C2.md) for dependencies.
3. Run `./audit/check_daemon.sh ../grafite` with the pinned checkout
   described in [C10](C10.md). Append --offline when loopback is
   unavailable. Keep generated files under develop/output/.
4. With the prepared default bank run `python3 -B audit/check_audition.py`.
   Lower the monitoring level before starting CoreAudio. Try the
   [audition panel](C15.md) without MIDI. When available repeat the
   [volume trial](C14.md) and record the preferred level, chord dynamics
   and CC7 behavior. Compare Web MIDI with direct MIDI at matched gain.
   Treat the subtractive synth as a separate calibration task.

## C15–C18 consolidation

- GitHub revisions for C15 through C18 are ffe31c5, 5258f11, 71e12c1
  and 58886c0. Each tree matches the corresponding local revision
  referenced in the earlier checkpoints below.
- A manual strike now takes over a timed audition of the same key.
  Resetting the peak display discards pending pre-reset readings.
  Both regressions were reproduced and covered by automated tests.
- The full offline suite, five native tests, seven GRAFITE tests,
  null daemon checks and all twelve audition strikes passed.
  This environment denied localhost binding. HTTP tests and the
  CoreAudio listening trial remain open on the Mac. Test the panel
  without MIDI first, then check the Axiom 49 separately.

## C18 Performance metering

- Baseline Corda cbcb5b5, GRAFITE 1d4f0fc. Corda changes only.
  [C18](C18.md) records the signal tap, private transport, panel and
  controlled full-bank six-note comparison. No gain or ceiling change.
- Full offline regression suite, five native tests, seven GRAFITE tests
  and both whitespace checks passed. The one-key Performance
  fixture measured −29.1 and −32.1 dBFS with no reduction, within
  0.06 dB of the channel buffers. The null daemon reported silence.
  Offline meter ownership, sequence, timeout and display checks passed.
- Loopback denied for seven lab and six live Performance tests.
  Browser appearance, CoreAudio, physical MIDI and hosted CI unverified.
- Next: rebuild and run the [C17 launch](C17.md) with loopback. Compare
  the two instruments at matched velocity, check peak hold, release,
  reset, bank change and reconnect. Record listening results before
  changing defaults. Physical CC7 and latency remain separate.

## C17 instrument selection

- Baseline Corda c7d3bdb, GRAFITE 1d4f0fc. Corda changes only.
  [C17](C17.md) documents the picker, saved preference, stop and
  restart behavior, default level and direct launch.
- Five native tests, seven GRAFITE tests and the offline daemon gate
  passed. A separate probe prepared both 88-key factory banks and
  started each with the real null host without listening. The probe
  used a simulated bridge. The selected ID survived a new picker.
- Full offline regression suite and both whitespace checks passed.
  Four focused in-memory HTTP tests and the three Node suites passed
  after the final picker adjustments.
  Loopback binding was denied for the seven lab HTTP tests and six
  Performance tests, including the new selector lifecycle test.
  No live browser, CoreAudio, physical controller or hosted CI claim.
- Next: run the full daemon gate with loopback and verify both banks
  using [C15](C15.md) at matched volume. Keep the hardware CC7 and
  latency checks separate. Assess availability of measured output
  levels before designing the meter.

## C16 stopped bank replacement

- Baseline Corda d5854a2, GRAFITE 1d4f0fc. Corda changes only.
  [C16](C16.md) covers the single-instrument API and rebind command.
- Full offline suite, five standalone tests, seven GRAFITE tests and
  working tree and staged whitespace checks passed. The real
  grafited null backend passed the offline gate with gain 0.375,
  rejection of the old binding, relocation and a return to the piano.
  A separate 88-key Warm Grand - Damped Board and Guitar round trip
  preserved the graph and made the default 0.5 gain explicit on save.
- Loopback binding was denied for the seven lab HTTP tests and the
  daemon HTTP capture. Browser, physical MIDI, CoreAudio and hosted CI
  remain unverified. C14 listening and controller checks remain open.
- Next: offer local selection of prepared banks before Performance
  playback. Keep paths under control of the launcher. Preserve the
  existing default and avoid replacing an active audio graph.

## C15 controller-free audition

- Baseline Corda ea7dbbf and pinned GRAFITE 1d4f0fc. Performance only.
  [C15](C15.md) documents controls, release ownership and offline levels.
- The five native tests and seven GRAFITE node/session tests passed.
  Node tests cover overlapping trials, retriggers, blur and disconnect.
  All twelve offline strikes had stereo signal and increasing RMS within
  each group. Full offline suite passed, including all 14 lab tests
  with in-memory HTTP handling. The simulated page exercised the actual
  scripts for all strikes and releases, CC7 and MIDI retrigger ownership.
  Both working tree and staged whitespace checks passed.
- Local HTTP binding was denied before seven lab application tests and
  the daemon capture could run. Repeat the lab and daemon suites with
  loopback available. Browser, CoreAudio, hardware CC7, direct MIDI
  latency and hosted CI remain unverified for this change.
- Next software task while hardware is unavailable: check stopped bank
  replacement and persistence independently of live playback. Keep
  Mezzoforte deferred until Corda and the synth are complete.

## C14 acceptance

- Baseline Corda 1b14f3f and GRAFITE 1d4f0fc. The maintainer confirmed
  C13 compilation, virtual keys and external MIDI playback on macOS.
  Output remained too quiet even with the Mac speakers at maximum.
- Corda changes only. The temporary Performance graph adds a smoothed
  stereo gain and a linked sample peak limiter. Startup level increased
  by 20 dB below limiting. Existing sessions retain their gain. See
  [C14](C14.md) for measurements and the trial procedure.
- macOS offline checks, five native targets, 14 lab tests, seven tests
  with GRAFITE, five bridge tests and Node checks passed. Both session
  modes passed capture, recovery and relocation. The two stereo captures
  matched at a factor of ten below limiting. The focused preview suite
  also passed after extending CC7 coverage. Limiter tests covered stereo
  balance, release across blocks, reset and ordinary allocation probes.
- The in-app browser trial on null audio exercised sustain, the 0 dB
  button, boost and mute. Eight events delivered, zero late or dropped,
  peak 0.213704 and healthy shutdown. No C14 speaker or physical CC7
  trial, direct MIDI latency measurement or hosted CI result yet.
- A separate null probe of the pinned host's subtractive_poly example
  measured C4 at −52.2 dBFS and eight notes at −39.0 dBFS using the same
  velocity and window as C14. That example uses master_gain 0.08 and
  root_capacity mixing. Recheck its patches before changing its defaults.
  No host-wide level change was made.

## C13 acceptance

- Baseline Corda fc1df15 and pinned GRAFITE 1d4f0fc. Corda changes only.
  Performance starts a dedicated daemon and temporary session. The
  standalone editor retains its original Web Audio path. See [C13](C13.md)
  for startup, supported controls, timeout behavior and the device trial.
- Local macOS offline suite, 14 lab tests including loopback, five
  standalone native tests, seven tests with the host and the C12 capture
  passed. Four new bridge tests passed with the real null daemon.
  They cover queue eligibility, origin, exclusive ownership, release,
  stream rotation with forced renewal time, abandoned tab, malformed
  MIDI, sequence errors and a simulated failed emergency. Node checks
  covered ordered batches, panic priority and page exit. The new Node
  test was run separately after the offline suite started.
- Generated and loaded the 88-key Warm Grand Damped Board default bank.
  The in-app browser trial used the existing equivalent C11 bank. The
  keyboard, sustain, Panic, second-tab exclusion and reconnection after
  tab close worked on null audio. Seven events delivered, zero late or
  dropped, peak 0.00267989 and healthy shutdown. No device latency or
  acoustic quality is inferred. CoreAudio, ALSA, physical Web MIDI,
  hosted CI and a maintainer interface review remain open.

## C12 acceptance

- Baseline Corda b9752a6, GRAFITE 6ccb30d. The integrated host is
  [1d4f0fc](https://github.com/grafite-audio/grafite/commit/1d4f0fc77eeda4c6cc52bc978bf118607470afd3).
  See [C12](C12.md) for the opt-in build, recovery scope and device trial.
- Offline suite, 14 lab tests including loopback, five standalone native
  tests, seven tests with the host and the authenticated daemon test
  passed on macOS. Invalid bindings, save collisions including a symlink,
  MIDI admission, queue saturation, cancellation, panic, stereo timing and
  relocated bank validation were exercised. See host STATUS for its gates.
- Additional 48 kHz null capture with the local 88-key Warm Grand Damped
  Board bank and 16 voices at gain 0.05. C4 velocity 86 first produced
  nonzero output one sample after the scheduled frame. At velocity 127
  the first 16000 frames peaked at -49.1 dBFS for C4, -32.7 for six
  keys and -31.9 for sixteen. Chords used the first 6 or all 16 of
  MIDI 36, 43, 48, 52, 55, 60, 64, 67, 72, 76, 79, 84, 88, 91, 96, 100.
  CC120 separated strikes by 6000 silent frames. No late or dropped
  events, nonfinite output or clipping. This is a limited level probe,
  not a maximum bound or a device latency measurement.
- Native device output, Axiom 49, browser playback and hosted CI remain
  unverified. No new listening comparison or acoustic changes.

## C11 acceptance

- Baseline Corda 5a5619c and GRAFITE 6ccb30d. No host edits.
  Registered corda.instrument 1.0 in the optional offline provider.
  Session JSON stores a portable GBK manifest ID and setup options.
- Session runtime output matched the standalone stereo reference
  before and after bank relocation. Rejected invalid JSON, contract,
  options, missing or changed assets, corrupt samples, rate mismatch
  and running replacement. The previous runtime remained usable.
- Offline suite passed, 14 lab tests including loopback, five standalone
  native targets and seven Release targets with the host. The focused
  session test passed Debug (-O1) with AddressSanitizer and
  UndefinedBehaviorSanitizer. CLI create and check also prepared an
  88-region 48 kHz Warm Grand - Damped Board impulse bank (86.1 MiB).
- No live driver, browser, physical MIDI, other platforms or hosted CI
  tested. Session state covers setup only. See [C11](C11.md).

## C10 acceptance

- Baseline Corda cb887b8 and GRAFITE 6ccb30d. No host edits.
  Optional grafite::corda_node, explicit MIDI channel, native C9
  controls, transactional stopped replacement and bounded translation.
- Offline suite passed, 14 lab tests including loopback, five standalone
  native targets and six Release targets with the host. The C10 graph
  matched standalone stereo samples on three schedules at three rates.
  Default gain 0.05 kept the low-register stress fixture below unity.
  Ordinary processing allocation and free probes stayed at zero.
  The node also passed Debug (-O1) with AddressSanitizer and
  UndefinedBehaviorSanitizer. The documented example compiled.
- Remaining limits include native pitch bend, live callback timing,
  host registry, browser, physical MIDI, other platforms and hosted CI.

## C9 acceptance

- Baseline 884fac3. The listener preferred F and G to exact unison B,
  which faded too quickly compared with their own piano. Preserve both
  choices on all three grand voicings. Original entries remain available.
- Added Close Unison and Damped Board, native channel controls and
  sequence CC parsing. Web MIDI CC121 resets pedal and bend.
  No host, main branch or bank format changes.
- Offline regression and git diff --check passed.
- Engine 3 preview scan passed for 14 presets at three rates. All six
  new GBK exports matched the model. The expanded seven preview tests
  ran separately, including Node checks. All 14 lab tests including
  loopback and five native targets in both Release and Debug with
  AddressSanitizer and UndefinedBehaviorSanitizer passed.
- Browser playback, physical MIDI, hardware audio and hosted CI were
  not tested. No new listening session or WAV fixtures.

## C8 acceptance

- Baseline c6a1ac3. User found Grand Piano believable, with metallic
  brightness persisting in the masked comparison. Preserve that voice.
- Added Concert Grand and Warm Grand to the lab, eight four-way WAVs,
  stage measurements, parameter controls and six-band decay analysis.
  No DSP algorithm, host, default, guitar or main branch change.
- Warm Grand reduced body centroid error in 15/15 C7 comparisons.
  Attack contrast and partial balance still differ. See [C8](C8.md).
- Offline regression passed. Four C8 tests passed separately. Both
  new voices passed the engine 3 preview scan across 88 keys at 44.1,
  48 and 96 kHz. Five native Release and 14 lab tests including
  loopback passed. WAVs and metrics reproduced byte for byte.
- Listener assessment of new voices, browser playback, physical MIDI,
  hardware audio and hosted CI remain unverified.

## C7 acceptance

- Baseline 6559fb4. Acoustic review took priority over the adapter.
  No engine, preset, host or main branch changes.
- User found the guitar convincing and the piano possibly too plucked.
  Published 15 recorded/model pairs plus one masked C4 comparison.
  Source FLACs matched the pinned upstream Git objects. See [C7](C7.md)
  for conditions, limitations and the next experiment.
- Higher body centroid in all 15 simulations. Attack contrast varies by
  register. Cause and listener preference remain open.
- Offline suite, git diff --check and four separate acoustic tests passed.
  Regeneration reproduced the WAVs and metrics byte for byte. All five
  native Release targets and 13 lab tests including loopback passed.
  Browser, hardware, live MIDI and hosted CI were not tested.

## C6 acceptance

| Item | Evidence |
|---|---|
| Baseline | Corda develop f575a0a. Inspected GRAFITE develop 6ccb30d. No GRAFITE changes. C5 host confirmation not separately recorded |
| Implementation | Native corda_sequence, FIFO release tracking, three schedules, repeatable audition script, two-pass WAV attenuation and integration review |
| Regression | Full C0–C1d offline gate passed. Five native CTest targets passed in Release and Debug with AddressSanitizer and UndefinedBehaviorSanitizer on macOS arm64 |
| Sweep | 54 WAVs across two engines, three presets, three rates and three schedules. All 18 touch cases had ordered attacks. All steal cases reported four replacements |
| Headroom | Over unity before gain in 12/27 engine 2 renders and 3/27 engine 3 renders. Worst raw peaks +20.46 and +5.46 dBFS. All sequence WAVs at or below −3 dBFS within PCM quantization |
| Listening | Reviewed downmixed 48 kHz source previews for Grand Piano and Guitar. Additional step 1 run passed. Stereo hardware, real-time callbacks, physical MIDI, hosted CI and other platforms remain unverified |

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
