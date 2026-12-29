# C1c | Factory instrument characterization

## Decision for C1d

Retain v2 as the control. Take the C1a cubic interpolation and final
1 kHz taper plus C1b implicit propagation into the reference comparison.
Leave the endpoint force unchanged. Separate numerical convergence from
instrument voicing, tail trimming and output gain. Do not treat the
observed peaks or velocity reversals as desired instrument behavior.

### Priority findings

1. **Pluck normalization.** Chitarra inverts the attack response at MIDI
   107 and 108 in both paths. The original engine was also scanned at
   all 127 velocities on MIDI 104–108 at 48 kHz, with the linear browser
   mapping max(0.02, velocity/127). At MIDI 108, velocity 13 to 14 drops
   the weighted attack by 18.26 dB. The rounded contact ramp changes
   from 17 to 16 samples. Normalization divides by the magnitude of the
   excitation spectrum at the nominal fundamental. Near a spectral null
   this magnifies other frequencies. The unfiltered excitation peak
   changes from 25.32 to 2.73. Test a bounded normalization against the
   complete velocity curve, in both Python and JavaScript. Keep the
   extreme keys in coverage even if outside a typical guitar's range.
2. **Headroom.** At 48 kHz, 58 of 1,584 single-note renders per path
   exceeded unity, including one at medium and one at low force.
   Every test chord exceeded unity. The lab browser applies a master
   gain and soft saturation above 0.8. The values below precede both
   stages. They indicate overload risk at a unity output, not measured
   clipping at a device. Native playback needs an explicit gain policy
   and a separate output protection test. Preserve raw float headroom.
3. **Tail sensitivity.** At 48 kHz the candidate shortened 117 responses
   and lengthened one out of 528. Chitarra MIDI 58 went from 7.55 to
   2.75 seconds, yet its largest relative audio change was -79.10 dB.
   Compare late-band energy and release timing before freezing bank
   lengths. Do not assume elapsed time alone predicts audible change.

## Measurements at 48 kHz

The table uses v2. Both paths give the same overload counts. Chord
values are sample peaks of an unscaled, simultaneous full-force sum of
MIDI 48, 52, 55, 60, 64, 67, 72 and 76. This is one reproducible stress
case, not an upper bound. The last column is the largest relative L2
change across notes and forces, zero-padding unequal tails.

| Preset | Single peak dBFS | MIDI | Over unity | Chord dBFS | Change dB |
|---|---:|---:|---:|---:|---:|
| Gran coda | +4.62 | 25 | 13 | +9.06 | -61.18 |
| Verticale | +1.93 | 25 | 7 | +8.11 | -60.20 |
| Honky-tonk | +3.73 | 108 | 7 | +5.45 | -63.10 |
| Feltro morbido | +10.46 | 23 | 30 | +9.26 | -63.35 |
| Chitarra | +10.09 | 108 | 1 | +3.08 | -70.74 |
| Corde metalliche | -0.55 | 21 | 0 | +5.15 | -48.59 |

The greatest waveform change occurred on Corde metalliche MIDI 103
at force 0.1. Across all rates the largest weighted attack change
was 0.000974 dB. These metrics weight time differently. Neither is
a listening test.

### Tuning and decay

Median absolute first-peak offset from equal temperament, median signed
second-partial stretch relative to twice the measured fundamental,
median early and late stereo RMS slopes, and maximum absolute medium
attack target deviation. Values below use v2 and matched analysis windows.

| Preset | Offset cent | Stretch cent | Early dB/s | Late dB/s | Target dB |
|---|---:|---:|---:|---:|---:|
| Gran coda | 1.19 | 3.40 | -31.79 | -4.96 | 0.78 |
| Verticale | 1.56 | 4.81 | -39.28 | -4.91 | 0.80 |
| Honky-tonk | 7.59 | 4.25 | -10.80 | -8.27 | 1.02 |
| Feltro morbido | 0.95 | 3.36 | -19.33 | -2.69 | 1.10 |
| Chitarra | 1.03 | 0.25 | -27.84 | -13.15 | 1.33 |
| Corde metalliche | 0.13 | 33.73 | -8.70 | -5.71 | 0.77 |

A dominant peak is not necessarily the perceived pitch or the isolated
string's eigenfrequency. Gran coda MIDI 33 reached -21.83 cent near the
first board mode. Inspect coupled peaks before retuning. Honky-tonk
intentionally detunes strings. Its MIDI 106 first peak differed by 6.93
cent after trimming (1.50 vs 0.75 s) but only 0.002 cent before trimming.
Across all matched raw windows the largest difference was 0.0393 cent.

## Reproduction and metric definitions

Run `./audit/check_c1c.sh` from the repository root with Python and NumPy.
CORDA_JOBS defaults to two independent preset workers. The script runs
the focused tests, regenerates 18 per-key reports in develop/output,
checks the [summary](../audit/c1c.json) and reruns the C1b gate and its
prerequisites. No audio files are written. Count and key checks are exact.
Summary floats allow 0.02 in their reported units, tightened to 0.00005
for paired raw pitch and attack changes. These are regression tolerances.

- Scan MIDI 21–108 at 48 kHz and 21, 33, 45, 60, 84, 108 at 44.1 and
  96 kHz. Six presets, two paths and normalized forces 0.1, 0.5 and 1
  yield 3,600 renders plus 635 dedicated v2 guitar probes. Each path
  uses its own C4 calibration, default duration and -80 dB trim.
- Estimate partials 1–4 from up to two seconds of untrimmed mono bridge
  force. Use a Hann window, 0.25 Hz FFT spacing and a log-parabolic
  peak estimate near each predicted stiff-string mode. Exclude windows
  above 11 kHz, boundary maxima and peaks below -80 dB relative to the
  strongest bin. Bin spacing is not frequency resolution. Partial
  residuals subtract the nominal stiff-string stretch from the measured
  stretch. Report the 95th percentile of absolute residuals.
- Fit medium-force 20 ms stereo RMS blocks above -90 dB relative to
  the maximum. Use the shorter response duration minus 0.55 s as end,
  then 0.05–0.6 s and max(0.6 s, 60% of end) through end, clipped to
  available data. Require eight blocks. Missing slopes remain absent.
  Local rises can reflect beats, so counts are diagnostic.
- Measure the first 250 ms with the lab's exponential weighting, A curve
  and power floor. Compare to the configured slope around C4. Dynamic
  span compares strong with soft attacks. Peak values use both channels
  and the full rendered note, before display or device processing.
