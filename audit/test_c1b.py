"""Independent limit, boundary and energy checks for the C1b model."""
import unittest

import numpy as np

import c1b
import engine as m


class DispersionTests(unittest.TestCase):
    def setUp(self):
        self.c = m.Instrument({}).string(60)
        self.w = 2 * np.pi * np.array([20., 261., 1300., 18000.])

    def test_lossless_modes(self):
        c = dict(self.c, b1=0, b2=0)
        k = np.arange(1, 21) * np.pi / c['L']
        w = k * np.sqrt((c['T'] + c['EI'] * k ** 2) / c['mu'])
        actual, _ = c1b.wave(w, c)
        np.testing.assert_allclose(actual, k, rtol=1e-13)
        np.testing.assert_allclose(c1b.resistance(self.w, c), 0, atol=1e-13)

    def test_flexible_limit(self):
        c = dict(self.c, EI=0)
        a = c['T'] + 2j * self.w * c['mu'] * c['b2']
        k = np.sqrt(c['mu'] * self.w * (self.w - 2j * c['b1']) / a)
        load = a * k / np.tan(k * c['L'])
        np.testing.assert_allclose(c1b.hinged_load(self.w, c), load,
                                   rtol=1e-12)

    def test_no_spatial_loss(self):
        c = dict(self.c, b2=0)
        np.testing.assert_allclose(c1b.wave(self.w, c),
                                   m.Instrument._wave(self.w, c), rtol=1e-13)

    def test_shifted_branch_and_dc(self):
        w = np.array([0, -3j, 1e-10 - 3j, 1 - 3j])
        k, force = c1b.wave(w, self.c)
        self.assertEqual(k[0], 0)
        self.assertEqual(force[0], 0)
        self.assertTrue(np.all(k.imag <= 0))
        self.assertLess(abs(k[1] - k[2]), 1e-10)
        self.assertLess(c1b.residual(w, self.c, k).max(), 1e-13)
        for invalid in (w, np.array([0.]), np.array([-1.])):
            with self.assertRaises(ValueError):
                c1b.resistance(invalid, self.c)

    def test_bulk_quadrature(self):
        c = self.c
        w = self.w[:, None]
        k, _ = c1b.wave(w, c)
        x = np.linspace(0, c['L'], 65537)
        y = np.sin(k * x) / np.sin(k * c['L'])
        dy = k * np.cos(k * x) / np.sin(k * c['L'])
        loss = c['b1'] * abs(y) ** 2 + c['b2'] * abs(dy) ** 2
        integral = (loss[:, :-1] + loss[:, 1:]).sum(axis=1) * x[1] / 2
        expected = c['mu'] * self.w ** 2 * integral
        shear, moment, bulk = c1b.energy(self.w, c)
        np.testing.assert_allclose(bulk, expected, rtol=1e-7)
        np.testing.assert_allclose(shear + moment, bulk, rtol=1e-9)

    def test_hinged_four_boundary_conditions(self):
        # Solve the fourth-order equation directly in an exponential
        # basis anchored at each end to avoid growing exponentials.
        c = self.c
        for w in self.w:
            a = c['T'] + 2j * w * c['mu'] * c['b2']
            d = c['mu'] * w * (w - 2j * c['b1'])
            roots = np.roots([c['EI'], 0, -a, 0, -d])
            left = np.exp(np.where(roots.real > 0, -roots, 0) * c['L'])
            right = np.exp(np.where(roots.real > 0, 0, roots) * c['L'])
            system = np.array([left, left * roots ** 2,
                               right, right * roots ** 2])
            weights = np.linalg.solve(system, [1, 0, 0, 0])
            force = roots * (c['EI'] * roots ** 2 - a)
            ref = np.dot(weights, force * left)
            np.testing.assert_allclose(c1b.hinged_load(w, c), ref,
                                       rtol=1e-8)


if __name__ == '__main__':
    unittest.main()
