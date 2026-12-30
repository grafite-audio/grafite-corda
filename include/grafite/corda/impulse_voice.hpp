// GRAFITE Corda - Dynamic excitation and shared soundboard
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/corda/sample_bank.hpp>

namespace grafite::corda {

/// Prepare off the audio thread. Keep the source bank alive and stationary.
class PreparedStrike {
public:
    PreparedStrike(const SampleBank& bank, int note, int velocity);
    PreparedStrike(const SampleBank&&, int, int) = delete;
    [[nodiscard]] std::span<const double> excitation() const noexcept
    {
        return kernel_;
    }
    [[nodiscard]] std::span<const float> bridge() const noexcept
    {
        if (!shared_.empty()) {
            return shared_;
        }
        return shifted_.empty() ? region_->channel(0) : std::span(shifted_);
    }
    [[nodiscard]] std::size_t frames() const noexcept
    {
        return bridge().size() + kernel_frames_ - 1;
    }

private:
    friend class ImpulseVoice;
    friend class PolyphonicPlayer;
    PreparedStrike(const SampleBank& bank, int note, int velocity,
                   const PreparedStrike* previous, std::size_t budget);
    std::span<const float> shared_;
    std::size_t kernel_frames_{};
    struct Tap {
        std::size_t delay;
        double weight;
    };
    const SampleRegion* region_;
    std::vector<float> shifted_;
    std::vector<double> kernel_;
    std::vector<Tap> taps_;
    double feedback_{};
};

/// Add one gained bridge signal to an existing mono mix.
class ImpulseVoice {
public:
    void start(const PreparedStrike& strike) noexcept;
    void start(const PreparedStrike&&) = delete;
    void stop() noexcept { *this = {}; }
    [[nodiscard]] bool active() const noexcept { return strike_ != nullptr; }
    std::size_t add(std::span<double> mix) noexcept;

private:
    const PreparedStrike* strike_{};
    std::size_t frame_{};
    double previous_{};
};

/// One radiation stage per instrument, independent of individual voice ends.
class ModalBoard {
public:
    explicit ModalBoard(const SampleBank& bank);
    void reset() noexcept;
    [[nodiscard]] std::size_t remaining() const noexcept { return remaining_; }

    /// Overwrite equal-sized, disjoint outputs. Reject mismatches unchanged.
    bool process(std::span<const double> mix, std::span<float> left,
                 std::span<float> right) noexcept;
    /// After all voices end, render the bounded residual and zero-fill.
    std::size_t drain(std::span<float> left, std::span<float> right) noexcept;

private:
    struct Resonator {
        BoardMode mode;
        double y1{}, y2{};
    };
    void tick(double input, float& left, float& right) noexcept;
    std::vector<Resonator> modes_;
    double x1_{}, x2_{};
    std::size_t tail_{}, remaining_{}, fade_{};
};

}  // namespace grafite::corda
