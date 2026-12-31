// GRAFITE Corda - Stereo sample peak protection
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/core/node.hpp>

#include <algorithm>
#include <cmath>

namespace grafite::corda {

/// Zero lookahead. Both channels follow the larger absolute sample.
/// A first-order release restores unity without changing stereo balance.
class PeakLimiter final : public Node {
public:
    PeakLimiter()
    {
        (void)add_audio_input(2);
        (void)add_audio_output(2);
    }

    void prepare(const ProcessSpec& spec) override
    {
        release_ = -std::expm1(-1.0 / (0.080 * spec.sample_rate));
        reset();
    }

    void reset() noexcept override { gain_ = 1.0; }
    bool supports_realtime_reset() const noexcept override { return true; }

    void process(const ProcessContext& context) noexcept override
    {
        const auto input = context.audio_input(AudioInputIndex{0});
        auto output = context.audio_output(AudioOutputIndex{0});
        for (FrameCount i = 0; i < context.frames(); ++i) {
            const double left = input(0, i);
            const double right = input(1, i);
            const double peak = std::max(std::abs(left), std::abs(right));
            gain_ += release_ * (1.0 - gain_);
            if (peak * gain_ > ceiling) gain_ = ceiling / peak;
            output(0, i) = static_cast<Sample>(left * gain_);
            output(1, i) = static_cast<Sample>(right * gain_);
        }
    }

private:
    static constexpr double ceiling = 0.89;
    double gain_ = 1.0;
    double release_ = 0.0;
};

}  // namespace grafite::corda
