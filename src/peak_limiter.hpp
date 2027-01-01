// GRAFITE Corda - Stereo sample peak protection
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/core/node.hpp>

#include "peak_meter.hpp"

#include <algorithm>
#include <cmath>
#include <memory>
#include <utility>

namespace grafite::corda {

/// Zero lookahead. Both channels follow the larger absolute sample.
/// A first-order release restores unity without changing stereo balance.
class PeakLimiter final : public Node {
public:
    explicit PeakLimiter(std::shared_ptr<PeakMeter> meter = {})
        : meter_(std::move(meter))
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
        float left_peak = 0, right_peak = 0;
        double minimum_gain = 1;
        for (FrameCount i = 0; i < context.frames(); ++i) {
            const double left = input(0, i);
            const double right = input(1, i);
            const double peak = std::max(std::abs(left), std::abs(right));
            gain_ += release_ * (1.0 - gain_);
            if (peak * gain_ > ceiling) gain_ = ceiling / peak;
            output(0, i) = static_cast<Sample>(left * gain_);
            output(1, i) = static_cast<Sample>(right * gain_);
            if (meter_) {
                left_peak = std::max(left_peak, std::abs(output(0, i)));
                right_peak = std::max(right_peak, std::abs(output(1, i)));
                minimum_gain = std::min(minimum_gain, gain_);
            }
        }
        if (meter_ && context.frames()) {
            meter_->publish(left_peak, right_peak, static_cast<float>(minimum_gain));
        }
    }

private:
    std::shared_ptr<PeakMeter> meter_;
    static constexpr double ceiling = 0.89;
    double gain_ = 1.0;
    double release_ = 0.0;
};

}  // namespace grafite::corda
