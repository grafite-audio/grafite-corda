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
| [C9 resonance and controls](C9.md) | Six piano variants and separate native CC120, CC121 and CC123 actions | Instrument-level events. No live host connection |
| [C10 GRAFITE node](C10.md) | Optional compiled graph, MIDI translation, gain ramp and offline stereo parity | No registry, daemon or browser connection. Bend counted but ignored |
| [C11 instrument sessions](C11.md) | Explicit provider, portable bank IDs, session creation, validation and stopped replacement | External GBK required. No daemon registration |
| [C12 daemon](C12.md) | Explicit GBK binding, native MIDI recovery, HTTP v2 and stereo capture | Opt-in build. Direct native hardware trial pending |
| [C13 performance](C13.md) | Browser keyboard, Web MIDI forwarding, dedicated daemon, single tab and disconnect recovery | Prepared 48 kHz impulse banks. Mac and external MIDI playback confirmed |
| [C14 volume](C14.md) | Live stereo volume, Web MIDI CC7, smoothed gain and linked peak limiter | Digital levels verified. Speaker and controller feedback pending |

## C15 audition

[Controller-free audition](C15.md) provides three registers, a six-note
chord and velocity presets. Offline strike dynamics are verified on the
default prepared bank. Listening and physical controller checks remain open.

## C16 stopped bank replacement

[Single-instrument rebinding](C16.md) preserves saved configuration in
a new definition. Verified with the real null host, no HTTP or devices.
The Performance launcher still creates temporary sessions.

## C17 instrument selection

[Performance selection](C17.md) adds two on-demand factory banks, Lab
export discovery, a remembered choice and an owner-controlled stop and
restart. Direct --bank launches remain available. Full loopback and
manual browser checks are pending.

## C18 output metering

[Performance metering](C18.md) reports stereo sample peaks and linked
gain reduction before host protection. The local launcher supplies a
private telemetry channel. Native measurements and simulated UI tests
are available. Live browser and hardware qualification remain open.

## C15–C18 consolidation

Manual keyboard strikes now take over a timed audition. Peak reset
ignores a read already in flight. These cases have regression tests.
The remaining local integration and listening checks are listed in
[STATUS](STATUS.md). Keep the C14 startup gain until listening feedback.

## Proposed next work

- **Performance controls and device qualification.** Confirm the new
  level on Mac speakers, assess peak reduction and compare Web MIDI
  with direct native MIDI at matched levels. Measure latency. Consider
  voicing controls with clear
  distinctions between live changes and bank preparation.
- **Host and device qualification.** Verify routing and performance on
  real hardware after the offline session round trip.
  Preserve the independent lab and standalone library.
- **Musical review.** Compare piano and guitar voicing in stereo at
  matched levels, test string spacing, review high-register brightness
  and release, and establish tuning and pitch-bend acceptance criteria.

No live bank switching, pitch-bend implementation in
the native player or change of lab default is implied by these plans.
