# GRAFITE integration review

Reviewed 2026-12-30 against [grafite develop at 6ccb30d](https://github.com/grafite-audio/grafite/tree/6ccb30d0bc4e850509d8f7215f1e183e953658a4).
[C10](C10.md) implements the optional offline node against that revision.
[C11](C11.md) implements explicit provider registration, bank identity and
offline session replacement. [C12](C12.md) adds opt-in daemon registration,
native ingress recovery and HTTP stereo capture against the updated
[C10 pin](C10.md). [C13](C13.md) adds a dedicated browser performance
mode with server-side credentials. Device tests remain pending. The original design follows.

## Proposed boundary

Build an optional instrument node inside grafite-corda linked to
grafite::core. Use one MIDI event input and one stereo audio output.
The node owns one PolyphonicPlayer and one shared board. Keep the
standalone library build independent of GRAFITE and keep simdjson
and OpenSSL private to bank preparation.

The existing grafite.voice.midi1 v1 interface provides frequency,
gate, velocity, wheel, bend and sustain with audio and complete outputs.
PolyphonicVoice already assigns voices and applies bend to frequency.
Reconstructing a key from frequency would lose original key identity
under bend or alternate tuning. Nesting that allocator around Corda
would also duplicate voice management and could duplicate the board.
A full instrument node retains original events and a single radiation
stage. This choice requires explicit host support for instrument-level
controls, telemetry and session assets.

## Contracts to test before registration

Paths below refer to include/grafite/ in the reviewed host revision.

| Area | Observed host contract | Proposed Corda behavior |
|---|---|---|
| Setup | core/node.hpp and core/process_context.hpp allow allocation in prepare. ProcessSpec supplies sample rate, maximum block and event capacity | Load and validate an immutable bank outside processing. Reject rate mismatch. Preallocate event translation and gain state |
| Blocks | ProcessContext lends buffers for one call. Event offsets are ordered and below frames(), with stable ties | Limit views to frames(), support short blocks, preserve event order. Test zero frames, boundary offsets and capacity overflow without partial state changes |
| MIDI | event/midi_event.hpp carries short messages. dsp/polyphonic_voice.hpp checks channel and data bytes | Filter one selected channel. Preserve the integer note for lookup. Translate note-on, zero velocity, note-off and CC64. Count rejected and unmapped inputs |
| Repetition | dsp/voice_allocator.hpp tracks duplicate presses in FIFO order including stolen occurrences | C6 consumes releases in FIFO order but retriggers a single primary voice per key. A late release cannot damp a newer strike. Keep this instrument-specific difference explicit |
| Controllers | CC120 silences voices while retaining pedal, CC123 clears key history respecting sustain, CC121 resets controllers | Use the distinct [C9 operations](C9.md) and verify host translation. Panic also clears pedal and counters |
| Bend | Host uses centered 14-bit bend and a configured semitone range | Keep root selection fixed. Change the bridge read rate continuously without repitching the shared board. Report unsupported bend until this is implemented |
| Lifetime | The host pool retires releasing voices using complete. The runtime binds stationary prepared resources | Corda frees exhausted slots even while held. Keep processing until the board drains. Initially replace banks only while stopped and preserve the previous instance if preparation fails |
| Output | io/output_protection_processor.hpp optionally zeros non-finite samples and hard clips outside unity | Use one smoothed master after radiation, count peaks before protection and keep final device protection enabled. Test output routing and avoid a second polyphony divisor |

C6 found +5.46 dBFS for engine 3 and +20.46 dBFS for engine 2 in a
low-register stress case. A conservative starting point for the tested
cases is −9 dB and −24 dB respectively. Keep the raw model unchanged.
The two-pass WAV adjustment needs the entire future waveform and cannot
be reused as a live limiter. Validate headroom under overlapping events
and arbitrary presets. Sample peaks alone do not bound intersample peaks.

## Acceptance sequence

1. Build an opt-in adapter against a pinned host checkout. Compare its
   stereo blocks with the C5 player using C6 schedules, including equal
   offsets, unsupported messages, controller resets and late releases.
2. Assert no processing allocation, reclamation, locks, I/O or retained
   host views. Exercise event bursts at configured capacity. On overflow
   avoid stuck notes and expose a diagnostic. Check stopped replacement
   and failure rollback. Recheck timing at 44.1, 48 and 96 kHz.
3. Review module catalog, preset asset paths, descriptor versions,
   master smoothing and bank ownership before changing either daemon or
   registry. Measure maximum callback time, underruns and clipping on a
   real device. Test the physical keyboard, pedal and pitch controls.

The existing [C5 timings](C5.md) cover offline processing only.
