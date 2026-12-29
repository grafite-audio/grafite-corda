# C1a | Convergence of the shifted inverse transform

The v2 lab and GBK 1 remain unchanged. The candidate in audit/c1a.py
uses four-point Lagrange interpolation above 3 kHz on the existing
six-bin grid and a cosine-squared roll-off confined to the last 1 kHz
below Nyquist. Keep the v2 shift. Carry this option into C1b as a
separate experimental path pending the wider C1c characterization.

## Reproduction and scope

Run `./audit/check_c1a.sh` from the repository root with Python and NumPy.
It reruns the C0 checks before the new study. To generate fresh numbers
without overwriting the baseline use `PYTHONPATH=corda_lab python3 audit/c1a.py`.
The stored JSON uses relative L2 levels in dB. More negative means closer
agreement. The regression tolerance is 0.2 dB with a comparison floor of
-125 dB. All metrics are numerical comparisons, not listening thresholds.

- Each short array follows MIDI 21, 60, 84, 108. Rates are 44.1, 48 and
  96 kHz. Stress sets both losses to 50 and the board Q control to 150.
  All other parameters use the grand defaults. Sympathetic load is off.
- Fix output at two seconds before trimming and the FFT period at 2.5 s.
  Hold sigma = ln(1000)/2.5 per second even as the period grows, isolating
  the wrap-around change from the compensation factor. Check the reconstructed
  linear, untapered result against the original solver within -125 dB.
- For common-band comparisons use a cosine-squared taper from 18 to 21 kHz
  at every rate. Evaluate dense compliance at double rate over 5 s and
  refine to triple rate over 7.5 s. Preserve the physical board. Take every
  second or third sample after inversion and multiply by the rate ratio
  to undo discrete impulse scaling. The common band ends below all target
  Nyquists. Agreement at fixed period is thus a normalization check, not
  independent evidence that the physics is accurate.
- Native comparisons keep the original Gaussian. Edge comparisons use
  only the final 1 kHz roll-off. Compare each to a longer dense calculation
  with the **same** band and rate. A change of bandwidth is a model change
  and is reported separately from convergence.
- The independent ideal-string check uses the two signed Gaussian arrivals
  at b/(2f) and (2-b)/(2f), plus the filter delay 2/B. At MIDI 21 the
  first 35 ms contain both and exclude the next image. With zero loss,
  zero stiffness, one string and a rigid bridge at 96 kHz, the discrepancy
  was -173.72 dB. This checks propagation, reflection sign and normalization.

## Findings

Worst relative levels across the four short notes and all three rates,
rounded to 0.1 dB. All rows except the last use the common band.

| Comparison | Grand | Stress |
|---|---:|---:|
| Dense 5 s vs 7.5 s with rate refinement | -139.1 | -205.2 |
| Dense 2.5 s vs 5 s | -72.9 | -120.8 |
| Linear vs dense at 2.5 s | -68.8 | -56.6 |
| Cubic vs dense at 2.5 s | -109.2 | -76.3 |
| Cubic vs long reference | -72.9 | -76.3 |
| Cubic every third bin vs long reference | -72.9 | -86.1 |
| Half shift vs long reference | -42.9 | -90.8 |
| Cubic, nominal vs double shift | -69.8 | -36.7 |
| Native v2, nominal vs double shift | -20.9 | -11.9 |

The short bass response is limited by the finite period at normal settings.
Halving sigma increases wrap-around. Doubling it amplifies late residuals
and makes even cubic interpolation unreliable under stress. A denser cubic
grid helps the stress case but offers no improvement in the worst default
result. No speedup is inferred from knot count.

## Long tails and decision

The bass_48000 arrays follow MIDI 21, 33, 45, 60. Retain the default
eight seconds and sigma = ln(1000)/8.5. Compare FFT periods of 8.5 and
17 seconds. Maximum native dense period sensitivity was -46.29 dB at
MIDI 33. With the narrow edge taper it was -83.51 dB across the set.
The candidate matched the corresponding longer dense reference within
-83.51 dB. The largest raw change from v2 was -46.49 dB. After the v2
cutoff and fade, a medium hammer strike and stereo board, that change
was at most -75.98 dB. The audio comparison excludes loudness correction
and zero-pads unequal lengths. It does not cover other dynamics or presets.

For short responses the narrow candidate matched its own long reference
within -72.92 dB on the grand and -76.34 dB under stress. On the grand
it changed v2 by at most -50.44 dB. The fixed 18–21 kHz window alone
changed the linear result by up to -34.40 dB. Prefer the narrower change
for further tests. Neither reference proves physical accuracy or alias
rejection for arbitrary excitation. Preserve the existing sound until
the remaining C1 comparisons, including passivity, are reviewed.

## Reading the metrics

- reference_refinement and rate_only compare the two long references
  and the two short sample rates respectively. period_only compares
  short dense to the double-rate long reference.
- linear, cubic and cubic3 use six-bin linear, six-bin cubic and three-bin
  cubic interpolation above 3 kHz. Grid comparisons use the same period.
  Shift comparisons use the doubled-shift result as denominator.
- native_period and edge_period compare short to long for each band.
  edge_delta compares dense tapered to dense native. band_change uses
  linear interpolation with and without the common taper.
- candidate_vs_ref and candidate_vs_v2 compare the proposed path with
  the long dense edge reference and the original native path respectively.
