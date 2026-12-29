# Lab architecture

The local Python service prepares unit bridge responses. Web Audio
combines them with per-strike excitation and a shared board. This keeps
the expensive string solution out of the key-down path for prepared keys.

## Ownership

- engine.py defines the parameter schema, factory presets, validation,
  engine 2, the soundboard, calibration and analysis.
- candidate.py specializes the engine 3 propagation, compliance, trim,
  excitation and output level. The service selects one model at launch.
- corda_app.py serves static files, manages preparation and exports, and
  translates stored documents through legacy.py.
- bank.py owns GBK serialization, verification and WAV extraction.
- web/app.js builds controls from the schema and handles playback,
  measurements, A/B state, history, file dialogs and Web MIDI.

The model fingerprint includes the engine, sample rate and structural
parameters. Excitation and other live controls can reuse prepared notes.
The server keeps six recent instruments and approximately 500 MiB of
note buffers. Per-key locks coordinate requests. A semaphore bounds
concurrent computations. The browser requests three notes at a time,
prioritizes the current key and discards obsolete generations.

## Audio path

The browser uses 48 kHz buffers. Each note passes through an unnormalized
excitation convolver and calibrated gain, then the shared board or rigid
bridge bypass. The meter observes the master output before soft saturation.
Sustain defers damping. Pitch bend changes reading speed. Web MIDI access
is optional. The Python and JavaScript excitation and gain implementations
are compared in audit/test_preview.py.

## Loopback service

| Method | Routes under /api/ | Purpose |
|---|---|---|
| GET | schema, configurations | Controls, presets and saved names |
| POST | prepare, analysis | Instrument identity and note measurements |
| GET | soundboard, note | Planar float32 responses |
| POST | save, load, import_config | Configuration documents |
| POST | export_bank, cancel | Background bank job |
| GET | export_status | Progress, completion or error |

Binary replies begin with a little-endian uint32 byte count followed by
space-padded UTF-8 JSON, then aligned float32 samples. The service binds
to loopback, checks Host and Origin and requires X-Corda = 1 for POST.
Keep it local. Configuration and bank writes use a temporary file and
atomic replacement. The HTTP API is internal to the matching browser.
