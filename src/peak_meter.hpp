// GRAFITE Corda - One audio producer and one telemetry consumer
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cstdint>
#include <limits>

namespace grafite::corda {

/// Absolute stereo peaks and lowest linked gain since the last read.
/// Three positive binary32 values share a single lock-free word. Keep the
/// exponent and 12 fraction bits (under 0.003 dB error for normal values).
class PeakMeter {
    using Word = std::uint64_t;
    static_assert(std::atomic<Word>::is_always_lock_free);
    static_assert(std::numeric_limits<float>::is_iec559);
    static constexpr Word valid = Word{1} << 63;
    static constexpr Word mask = (Word{1} << 21) - 1;
    std::atomic<Word> pending_{0};

    static Word encode(float x) noexcept
    {
        return std::bit_cast<std::uint32_t>(x) >> 11;
    }

    static float decode(Word x) noexcept
    {
        return std::bit_cast<float>(static_cast<std::uint32_t>((x & mask) << 11));
    }

public:
    void publish(float left, float right, float gain) noexcept
    {
        const auto l = encode(left), r = encode(right), g = encode(gain);
        const Word block = valid | l | (r << 21) | (g << 42);
        auto old = pending_.load(std::memory_order_relaxed);
        if (old) {
            const Word combined = valid | std::max(l, old & mask) |
                (std::max(r, (old >> 21) & mask) << 21) |
                (std::min(g, (old >> 42) & mask) << 42);
            if (pending_.compare_exchange_strong(old, combined,
                                                 std::memory_order_relaxed)) return;
        }
        // Only the consumer can have cleared the word. No retry loop.
        pending_.store(block, std::memory_order_relaxed);
    }

    bool take(std::array<float, 3>& result) noexcept
    {
        const auto word = pending_.exchange(0, std::memory_order_relaxed);
        if (!word) return false;
        result = {decode(word), decode(word >> 21), decode(word >> 42)};
        return true;
    }
};

}  // namespace grafite::corda
