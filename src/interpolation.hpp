// GRAFITE Corda - Shared interpolation for stored audio and bridge forces
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>
#include <vector>

namespace grafite::corda::detail {

constexpr int taps = 64;
constexpr int phases = 512;
constexpr int center = taps / 2 - 1;

inline double ratio(int interval) noexcept
{
    return std::exp2(interval / 12.0);
}

// A centered Blackman-windowed sinc. Leave room for the transition band
// below output Nyquist when reading faster than the recorded rate.
inline std::vector<double> prepare_filter(int interval)
{
    const double cutoff = interval > 0 ? 0.94 / ratio(interval) : 1.0;
    std::vector<double> table((phases + 1) * taps);
    for (int p = 0; p <= phases; ++p) {
        double* row = table.data() + p * taps;
        double sum = 0;
        for (int i = 0; i < taps; ++i) {
            const double x = i - center - static_cast<double>(p) / phases;
            const double angle = std::numbers::pi * x;
            const double window = 0.42 + 0.5 * std::cos(angle / (taps / 2))
                                  + 0.08 * std::cos(angle / (taps / 4));
            row[i] = window * (x == 0 ? cutoff : std::sin(angle * cutoff) / angle);
            sum += row[i];
        }
        for (int i = 0; i < taps; ++i) {
            row[i] /= sum;
        }
    }
    return table;
}

inline float output_sample(double value) noexcept
{
    // Interpolation can overshoot even when all stored samples are finite.
    constexpr double limit = std::numeric_limits<float>::max();
    return static_cast<float>(std::clamp(value, -limit, limit));
}

template<class Accumulate>
inline void interpolate(const double* filter, double position, std::size_t frames,
                        Accumulate add) noexcept
{
    const auto base = static_cast<std::size_t>(position);
    const double phase = (position - base) * phases;
    const int index = static_cast<int>(phase);
    const double blend = phase - index;
    const double* row = filter + index * taps;
    const auto begin = base < center ? center - base : 0;
    const auto end = std::min<std::size_t>(taps, frames - base + center);
    for (auto i = begin; i < end; ++i) {
        const auto source = base + i - center;
        const double weight = row[i] + blend * (row[i + taps] - row[i]);
        add(source, weight);
    }
}

}  // namespace grafite::corda::detail
