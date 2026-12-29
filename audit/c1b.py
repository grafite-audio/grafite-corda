"""Experimental propagation and bridge load for the C1b audit only."""
import numpy as np


def wave(omega, string, *, traction=True):
    """Solve the implicit dispersion relation for exp(i omega t - i k x).

    Args:
        omega: Nonnegative angular frequencies, optionally shifted down.
        string: Physical coefficients returned by Strumento.corda.
        traction: Include the spatial damping term in the endpoint force.

    Returns:
        Wave number and force factor. The latter is not force / velocity.
    """
    w = np.asarray(omega, dtype=complex)
    mu = string['mu']
    ei = string['EI']
    viscous = 2j * w * mu * string['b2']
    a = string['T'] + viscous
    d = mu * w * (w - 2j * string['b1'])
    q = 2 * d / (a + np.sqrt(a * a + 4 * ei * d))
    k = np.sqrt(q)
    # Choose the decaying root on the shifted DC axis as well.
    k = np.where(k.imag > 0, -k, k)
    return k, k * ((a if traction else string['T']) + ei * q)


def resistance(omega, string, solver=wave):
    """Real input force / velocity of a string fixed at the far end."""
    if np.any(omega <= 0) or not np.isrealobj(omega):
        raise ValueError('Resistance requires positive real frequencies')
    k, force = solver(omega, string)
    return (force / np.tan(k * string['L']) / (1j * omega)).real


def propagation_only(omega, string):
    """Keep the original endpoint law while changing the wave number."""
    return wave(omega, string, traction=False)


def residual(omega, string, k):
    """Return a dimensionless backward error, including the zero bin."""
    q = k * k
    bending = string['EI'] * q * q
    tension = string['T'] * q
    loss = 2j * omega * string['mu'] * (string['b1'] + q * string['b2'])
    inertia = string['mu'] * omega ** 2
    scale = abs(bending) + abs(tension) + abs(loss) + abs(inertia)
    return abs(bending + tension + loss - inertia) / np.where(scale, scale, 1)


def energy(omega, string):
    """Compare boundary work with integrated loss for unit displacement.

    The far end has zero displacement. A propagating-only stiff string
    imposes curvature at the driven end, so include its moment power.
    """
    k, force = wave(omega, string)
    length = string['L']
    slope = -k / np.tan(k * length)
    shear = (force / np.tan(k * length)).imag
    moment = (string['EI'] * k ** 2 * slope.conj()).imag
    # Integrate |sin(k x)|^2 and |cos(k x)|^2 analytically.
    a = 2 * k.real * length
    b = 2 * k.imag * length
    hyper = np.sinh(b) / np.where(b == 0, 1, b)
    hyper = np.where(b == 0, 1, hyper)
    trig = np.sinc(a / np.pi)
    factor = length / (2 * abs(np.sin(k * length)) ** 2)
    displacement = factor * (hyper - trig)
    gradient = factor * abs(k) ** 2 * (hyper + trig)
    bulk = 2 * omega * string['mu'] * (
        string['b1'] * displacement + string['b2'] * gradient)
    return tuple(0.5 * omega * v for v in (shear, moment, bulk))


def hinged_load(omega, string):
    """Dynamic stiffness for prescribed motion and zero end moments.

    This independent endpoint comparison is not a strike transfer model.
    Both spatial roots contribute when bending stiffness is positive.
    """
    k, force = wave(omega, string)
    length = string['L']
    load = force / np.tan(k * length)
    ei = string['EI']
    if ei == 0:
        return load
    a = string['T'] + 2j * omega * string['mu'] * string['b2']
    q = k * k
    other = -a / ei - q
    h = np.sqrt(other)
    # A + EI * other = -EI * q avoids subtracting nearly equal terms.
    second = -ei * q * h / np.tan(h * length)
    return (other * load - q * second) / (other - q)
