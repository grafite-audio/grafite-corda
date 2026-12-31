# C8 | Four-way piano comparison

Start with [middle C](C4-076.wav), then [middle C without the first
100 ms](C4-076-body.wav). Listen at a fixed volume within each file.
The order is always the same.

| Start | Instrument |
|---|---|
| 0 s | Salamander Yamaha C5 recording |
| 3 s | Grand Piano, the unchanged C7 baseline |
| 6 s | Concert Grand |
| 9 s | Warm Grand |

| Key | Soft | Medium | Loud |
|---|---|---|---|
| A1 | | [76](A1-076.wav) | |
| C3 | | [76](C3-076.wav) | |
| C4 | [32](C4-032.wav) | [76](C4-076.wav) | [116](C4-116.wav) |
| A4 | | [76](A4-076.wav) | |
| C6 | | [76](C6-076.wav) | |

Each excerpt is 2.5 seconds of stereo PCM16 at 48 kHz, with 40 ms
pre-roll. Matching uses the 100–300 ms body before masking. The body
test fades in over 5 ms. Do not compare absolute levels across files.

## Credits and terms

The first excerpt of each file is derived from Alexander Holm's
[Salamander Grand Piano V3](https://archive.org/details/SalamanderGrandPianoV3)
under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/), using
[kinwie's FLAC edition](https://github.com/sfzinstruments/SalamanderGrandPiano/tree/3382bf9496bba2486f5ab0de55a264d1dfc38404).
The [C7 excerpts](../acoustics/README.md) were aligned, trimmed, level
matched, faded and converted to PCM16. C8 rematches gain, sequences
the comparison and optionally masks the onset. The remaining three
excerpts are independent GRAFITE Corda simulations. Keep these credits
and license link when sharing. The software license does not replace
the recording license.

[Analysis](../../docs/C8.md) · [Measurements](metrics.json)
