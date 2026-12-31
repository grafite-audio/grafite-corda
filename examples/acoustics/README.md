# C7 | Piano listening set

Play each WAV in stereo. The Yamaha recording comes first. After a
half-second pause, Corda starts at 3 seconds. Each excerpt lasts 2.5 s.
The two bodies have equal RMS over 100–300 ms. Keep playback volume fixed
within each pair. The files are for timbre comparisons, not dynamic range.

Start with [middle C](C4-076.wav), then play the [same pair with the first
100 ms muted](C4-076-body.wav). Does the plucked quality persist? The
second test fades in over 5 ms, leaving the rest of each clip unchanged.

| Key | Soft | Medium | Loud |
|---|---|---|---|
| A1 | [32](A1-032.wav) | [76](A1-076.wav) | [116](A1-116.wav) |
| C3 | [32](C3-032.wav) | [76](C3-076.wav) | [116](C3-116.wav) |
| C4 | [32](C4-032.wav) | [76](C4-076.wav) | [116](C4-116.wav) |
| A4 | [32](A4-032.wav) | [76](A4-076.wav) | [116](A4-116.wav) |
| C6 | [32](C6-032.wav) | [76](C6-076.wav) | [116](C6-116.wav) |

Numbers are Corda MIDI velocities. See the [method and results](../../docs/C7.md)
and [raw measurements](metrics.json).

## Recording credits and license

The first excerpt of every WAV is adapted from **Salamander Grand Piano
V3** by **Alexander Holm**, Yamaha C5, under [Creative Commons Attribution
3.0 Unported](https://creativecommons.org/licenses/by/3.0/).
[Original release](https://archive.org/details/SalamanderGrandPianoV3) ·
[FLAC edition remapped by kinwie](https://github.com/sfzinstruments/SalamanderGrandPiano/tree/3382bf9496bba2486f5ab0de55a264d1dfc38404) ·
[Source license](https://github.com/sfzinstruments/SalamanderGrandPiano/blob/3382bf9496bba2486f5ab0de55a264d1dfc38404/LICENSE).

Edits include onset alignment, excerpting, gain, end fade and conversion
to 48 kHz stereo PCM16. The body test also masks the attack. The second
excerpt is an independent GRAFITE Corda engine 3 simulation. Preserve
these credits and the license link when sharing the WAVs. The repository
software license does not replace the license of the recordings.
