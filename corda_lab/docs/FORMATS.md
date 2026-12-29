# Configuration and bank formats

## Configuration

```json
{
  "format": "corda.configuration",
  "version": 1,
  "engine": 3,
  "name": "Grand Piano",
  "parameters": {"excitation_type": "hammer", "force": 50.0}
}
```

Missing parameters use current defaults. Unknown keys, invalid ranges
and duplicate aliases are rejected. The engine field records provenance.
Legacy document tags, parameter IDs and choices are normalized on input.
Engine 1 defaults of 50 for leveling and 0 for tilt migrate to current
defaults. User names remain unchanged. Older lab versions may reject new
documents. Keep originals when interoperability matters.

## GBK version 1

All integers are little-endian. The header occupies 64 bytes.

| Bytes | Encoding | Meaning |
|---|---|---|
| 0–7 | ASCII | GRAFBANK |
| 8–11 | uint32 | Version 1 |
| 12–15 | uint32 | Reserved, zero |
| 16–23 | uint64 | Absolute JSON offset |
| 24–31 | uint64 | JSON length in bytes |
| 32–63 | bytes | Zero padding |

Each sample region starts on a 64-byte boundary. Planar channels are
contiguous float32le. The final UTF-8 JSON object ends at EOF. It carries
format grafite.sample_bank, schema_version 1, name, content, sample_rate,
sample_type, layout, generator, created, configuration and regions.
Impulse banks also include body. The generator engine selects playback
semantics. The embedded configuration follows the document rules above.

| Region field | Meaning |
|---|---|
| root_note, root_frequency | MIDI key and nominal frequency in Hz |
| notes, velocities | Inclusive lower and upper bounds |
| offset, frames, channels | Absolute byte offset and planar dimensions |
| sha256 | Digest of sample bytes, excluding padding |
| gain | Linear playback gain |
| force | Rendered attack force from 0 to 1, final audio only |

For final_audio play both channels directly. Gain is 1. Samples can
exceed unity, so provide headroom. For string_impulse apply gain once,
then convolve with the selected engine's excitation. Engine 3 already
includes the 15 dB allowance in the gain. For body type none duplicate
mono to stereo. For modal bodies process each mode at the bank rate.

```text
H(z) = g (1 - z^-1)^2 / (1 + a1 z^-1 + a2 z^-2)
output[channel] += mode.gain[channel] * H(input)
```

See test_impulse_reconstructs_full_audio for a reconstruction example.
From the repository root verify a bank or extract its stored region.

```sh
python3 corda_lab/bank.py instrument.gbk
python3 corda_lab/bank.py instrument.gbk --extract 60 key.wav --velocity 64
```

Extraction writes 16-bit WAV and scales peaks above unity. Impulse
extraction gives the gained bridge signal without excitation or board.
