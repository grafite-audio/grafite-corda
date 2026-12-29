# C1b | Dispersion and bridge power

## Decision

Carry the implicit wave number into C1c alongside the v2 control.
Keep the spatial damping force as a separate switch in the audit.
A change to the endpoint law needs a matching strike transfer and a
choice of mechanical boundary conditions. Do not mix the hinged load
with the existing propagating-only source. Engine 2 and GBK 1 stay fixed.

## Conventions and derivation

Use exp(i omega t - i k x), with x measured from the driven end.
For a uniform string let mu be line density, T tension, EI bending
stiffness, b1 the uniform loss rate and b2 the spatial loss coefficient.
The distributed equation assumed for this experiment is

    mu y_tt + 2 mu b1 y_t - 2 mu b2 y_xxt - T y_xx + EI y_xxxx = 0.

For q = k² the harmonic equation gives

    A = T + 2 i omega mu b2
    D = mu omega (omega - 2 i b1)
    EI q² + A q - D = 0
    q = 2 D / (A + sqrt(A² + 4 EI D)).

Rationalization avoids cancellation as EI tends to zero. Select the
decaying k branch on the positive real frequency axis and on the shifted
grid, including the negative imaginary DC axis. The normalized residual
divides the absolute equation defect by the sum of magnitudes of bending,
tension, loss and inertia terms. Small residuals test the assumed equation,
not the fidelity of that equation to a real instrument.

For prescribed unit displacement at x = 0 and zero displacement at L,
the reduced field is Y = sin(k(L-x))/sin(kL). Its input force is

    F = EI Y'''(0) - A Y'(0) = (A + EI q) k cot(kL).

The three variants are v2, implicit q with T in the force factor, and
implicit q with A in the force factor. F here represents dynamic stiffness
in N/m. Mechanical resistance is Re(F/(i omega)) in N s/m. Use positive
real frequencies for all power checks. A shifted FFT grid cannot serve
as a power measurement.

## The endpoint moment matters

Multiply the harmonic equation by the conjugate displacement, integrate
twice by parts and take the imaginary part times omega/2. For unit drive,

    P_force  = omega Im(F) / 2
    P_moment = omega Im(EI q conj(Y'(0))) / 2
    P_loss   = mu omega² integral (b1 |Y|² + b2 |Y'|²) dx
    P_force + P_moment = P_loss.

The propagating field implies Y''(0) = -q. For EI > 0 its driven end
generally carries a bending moment. The maximum absolute moment fraction
on the default grid was 46.64% at MIDI 21 and 20 kHz. This is a local
unit-drive ratio at one frequency, not a fraction of a piano note's energy.
It vanishes in the flexible control. The largest relative balance defect
across the four grids was below 2.4e-12.

For comparison only, prescribe zero moment at both ends. Include the
second spatial root r = -A/EI - q and weight the two unit-displacement
solutions by r/(r-q) and -q/(r-q). This cancels curvature at the driven
end. The test independently solves the quartic and all four boundary
conditions. Hinged ends are one possible model, not an experimentally
identified bridge. Carrying this further requires a consistent response
to a point force inside the string.

## Evidence and limits

See [measurements](../audit/c1b.json). Each sweep covers MIDI 21–108,
one nominal string per key and 1024 log-spaced frequencies from 20 Hz
through 20 kHz. Check dispersion on real frequencies and at the C1a
shift. Compare resistance on the real axis for all three variants and
the hinged load. No negative values appeared on these grids. This is
not a passivity proof for the continuous or coupled instrument.

| Parameters | v2 maximum residual | Implicit maximum residual |
|---|---:|---:|
| Grand defaults | 2.26e-7 | 6.24e-16 |
| Both losses 50, board Q control 150 | 5.55e-4 | 6.72e-16 |
| Stiffness 0, losses 0.1 and 50 | 1.60e-3 | 4.34e-16 |
| Stiffness 40, losses 50 and 0.1 | 2.22e-7 | 6.92e-16 |

Board Q only affects renders. Each render array follows MIDI 21, 60,
84 and 108 at the indicated rate. Hold C1a cubic interpolation, the
1 kHz edge taper, 2 s untrimmed duration and nominal shift fixed.
Audio uses a medium hammer and the stereo board without loudness gain.
Each entry is 20 log10 of the L2 change divided by the earlier signal
norm. The traction comparison uses the implicit-only result as its
reference. The other comparisons use v2 physics on the C1a grid.

| Largest audio change at any tested rate | Grand | Stress |
|---|---:|---:|
| Dispersion alone | -89.41 dB | -50.10 dB |
| Additional spatial force term | -80.95 dB | -70.38 dB |
| Both changes together | -83.86 dB | -50.77 dB |

The two changes are correlated. Do not add their dB values. The sweep
does not measure perceptual thresholds, real-time cost or hardware output.
Regression tolerances are 0.2 dB on renders, relative 1e-6 plus absolute
1e-12 on scalar baselines, and absolute ceilings of 1e-12 for the implicit
residual and 1e-8 for relative power imbalance.
