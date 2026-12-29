# Physical model

## Strings and tuning

A key drives one to three stiff, damped strings. For key m and detuning c
in cents, f = A4 × 2^((m − 69)/12 + c/1200). The piano scale shortens
toward the treble and limits bass length smoothly. The fixed scale keeps
a common length. Automatic unisons change at MIDI 33 and 45.

Starting from tension T and length L, use mass per length T/(2Lf)²
to estimate the diameter of a steel core. Cap the diameter to represent
wound strings. Flexural rigidity EI sets B = π² EI/(TL²). Multiplying
mass per length by 1 + B compensates fundamental stretch for the
unloaded lossless string. Bridge loading can still shift measured pitch.

## Bridge force

At each complex frequency solve for wave number k. Engine 2 approximates
the frequency-dependent loss term. Engine 3 uses the implicit solution
from [C1b](../../docs/C1b.md). Both use the endpoint factor (T + EI k²)k.
For each string the strike contribution is proportional to
sin(kL(1 − b))/sin(kL), with strike fraction b measured from the bridge.
The implementation evaluates ratios using decaying exponentials.

Sum weighted contributions F and dynamic stiffness A across the unison.
Free strings add approximate passive loading from other keys. For bridge
compliance C the response is F/(1 + CA). A rigid bridge sets C to zero.

## Radiation and time conversion

Board modes carry frequency, Q, mass and stereo radiation weights.
A seed fixes the distribution. The guitar body starts with five specified
modes. Mobility changes modal masses. Width controls channel correlation.
Compliance affects the strings during preparation. Radiation is applied
once downstream using the [modal filters](FORMATS.md).

Shift the frequency grid into the complex plane to reduce periodic
wraparound. Apply a high-frequency roll-off, inverse real FFT and
exponential correction, then trim and fade. Duration caps can remove
audible energy. Engine 3 improves compliance interpolation, Nyquist
roll-off and tail selection as described in [PREVIEW](../../docs/PREVIEW.md).

## Excitation, calibration and limitations

Hammer contact uses a powered half sine. Pick excitation rises on a
cosine ramp and decays exponentially. The impulse is a single sample
before optional filtering. Force affects amplitude and contact time.
Engine 3 bounds the pick normalization near spectral zeros.

Attack-band energies and excitation spectra estimate perceived volume
relative to C4 at medium force. Leveling sets compensation strength and
tilt changes balance by register. The estimate is a calibration heuristic.
The model omits nonlinear felt contact, room response and half pedaling.
Free strings are independent of the sustain pedal. Pitch bend also changes
decay time. The factory scans do not validate arbitrary settings.
