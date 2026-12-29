# Corda engine 3 preview

Run `python3 corda_lab/corda_app.py --candidate` from the repository root.
The page identifies the preview in its title and header. Without the flag
the lab still runs engine 2. Two processes on different ports can compare
the same settings. The preview has 15 dB more output attenuation. Match
levels before judging timbre and lower the monitor level before switching
back to v2.

The process selects the engine for analysis, live synthesis and exports.
Opening a configuration or importing settings from a bank does not switch
engines. Both processes use the same local directories. Choose distinct
names when saving comparison files.

## Processing contract

The preview uses the C1a cubic compliance interpolation and last 1 kHz
cosine-squared roll-off. It solves the C1b implicit dispersion equation
with the v2 endpoint force. The hinged model and spatial force correction
remain separate research options. See [C1a](C1a.md) and [C1b](C1b.md).
The original C1c study uses its original trim, excitation and level so
that it remains a valid regression control.

### Pluck

Let t be the requested ramp time in seconds, f the nominal key frequency,
and fs the sample rate. The preview uses a fractional ramp length

    n = max(4, fs t / (1 + (2 f t)^4)^(1/4)).

The effective ramp approaches half a period. This changes contact time
most at the top of the keyboard. It trades some extreme timbral range for
a smooth dynamic response. Only the buffer length uses ceil(n). The
raised cosine uses n directly. At omega = 2 pi f / fs, the denominator
of the v2 spectral normalization is bounded below by
0.5 / |1 - exp(-i omega)|. This prevents amplification near a spectral
zero. Python and the 48 kHz browser compute the same excitation and
recalibrate medium-force loudness using the selected engine.

### Tail

The trim uses 50 ms blocks, including the final partial block. Preserve
each block whose mean-square level relative to the strongest block or
remaining energy relative to total energy exceeds 10^(threshold_dB/10).
Retain one guard block and one cosine-squared fade block after the last
qualifying block. The minimum retained length is four blocks if available.
A late return after a quiet gap is retained.

When the response is shortened, the squared error from fading and cutting
cannot exceed the energy in the retained guard and subsequent tail.
The check measures this against the complete untrimmed bridge response.
At a hard duration cap, there is no such guarantee. When the last block
is still active, retain the v2 fade length of up to half a second.
The exported bridge does not include subsequent ringing of the board.

### Gain and compatibility

Use a fixed linear factor 10^(-15/20) on the calibrated level. The largest
single-key peak in C1c was +10.46 dBFS. The margin targets at least 3 dB
of remaining headroom in the factory test set without compressing voices.
Meter peaks before browser master gain and soft saturation. This is not
a bound for arbitrary presets, overlapping events or intersample peaks.
Keep final output protection independent of the instrument model.

GBK stays at schema 1. Engine 3 identifies the preview in the generator
and configuration. For final_audio the samples already include the gain.
For string_impulse apply the region gain once, then use the generator's
excitation law and the modal board at the bank rate. A reader supporting
only v2 excitation must not assume equivalent playback of v3 impulses.
A future incompatible change to this playback contract requires another
engine identifier. See [C1d](C1d.md) for reference selection and launch defaults.

## Reproduction

Run `./audit/check_preview.sh` with Python, NumPy and Node.js. The command
checks the browser functions in Node, the in-memory schema handler, bank
round trip, tail budget and gain. It runs the factory sweep and all prior
offline checks. Set CORDA_JOBS to control the number of preset workers.
Generated reports and the detailed regression log stay in develop/output.
See [STATUS](STATUS.md) for acceptance and remaining checks.
