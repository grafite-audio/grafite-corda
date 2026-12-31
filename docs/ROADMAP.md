# Capabilities and roadmap

Use [STATUS](STATUS.md) for the current gate and [INDEX](INDEX.md) for
detailed contracts and measurements. Update this page whenever a feature
moves between planned, implemented and verified states.

## Available on develop

| Area | Available | Boundary |
|---|---|---|
| Python lab | Edit, save, play and inspect physical models. Export GBK 1 | Engine 2 default, engine 3 numerical reference. Audio and MIDI depend on the browser |
| [C2 preparation](C2.md) | Validate and load rendered and impulse banks | Exact bank rate. Offline file access |
| [C3 rendered notes](C3.md) | Velocity layers, transposition, stereo block output and WAV | Single rendered voice |
| [C4 physical playback](C4.md) | Hammer, pick, impulse, bridge convolution and modal stereo radiation | Uses prepared bridge responses |
| [C5 polyphony](C5.md) | Sample-offset events, bounded pool, damping, sustain, retriggers and steals | Impulse banks only. 16 primary slots by default |
| [C6 audition](C6.md) | Text schedules, polyphonic WAV, peak and RMS analysis, repeated-release protection | Standalone offline playback. Two-pass attenuation is specific to the sequence tool |
| [C7 acoustics](C7.md) | 15 stereo comparisons, masked C4, attack and spectral measurements | One Yamaha C5, approximate dynamic matching |
| [C8 voicing](C8.md) | Concert Grand, Warm Grand, partial bands and four-way WAVs | Prescribed hammer pulse, one measured piano |

## Proposed next work

- **Piano voicing.** Collect listening feedback on both new presets.
  Test adjacent keys for partial suppression and study fundamental
  decay separately from attack. Validate against another instrument.
- **Deferred offline GRAFITE adapter.** Implement the optional stereo node
  described in the [integration review](INTEGRATION.md). Verify event
  translation, controller distinctions, buffer lifetime and output gain
  against standalone playback before registering a module.
- **Host and device qualification.** Plan stopped bank replacement,
  session persistence, routing and performance tests on real hardware.
  Preserve the independent lab and standalone library.
- **Musical review.** Compare piano and guitar voicing in stereo at
  matched levels, test string spacing, review high-register brightness
  and release, and establish tuning and pitch-bend acceptance criteria.

No host registration, live bank switching, pitch-bend implementation in
the native player or change of lab default is implied by these plans.
