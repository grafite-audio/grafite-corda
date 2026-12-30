// GRAFITE Corda - Prepared stereo sample playback
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/rendered_voice.hpp>

#include "interpolation.hpp"

#include <utility>

namespace grafite::corda {
using namespace detail;

RenderedBank::RenderedBank(SampleBank bank) : bank_(std::move(bank))
{
    if (bank_.content() != BankContent::final_audio) {
        throw BankFormatError("Rendered playback requires final_audio");
    }
    for (const auto& region : bank_.regions()) {
        for (int note = region.notes[0]; note <= region.notes[1]; ++note) {
            const int interval = note - region.root_note;
            auto& filter = filters_[max_interval + interval];
            if (interval != 0 && filter.empty()) {
                filter = prepare_filter(interval);
            }
        }
    }
}

bool RenderedVoice::start(const RenderedBank& bank, int note,
                          int velocity) noexcept
{
    stop();
    region_ = bank.bank_.region(note, velocity);
    if (!region_) {
        return false;
    }
    const int interval = note - region_->root_note;
    if (interval != 0) {
        filter_ = bank.filters_[RenderedBank::max_interval + interval].data();
        step_ = ratio(interval);
    }
    return true;
}

std::size_t RenderedVoice::render(std::span<float> left,
                                  std::span<float> right) noexcept
{
    if (left.size() != right.size() || left.empty()) {
        return 0;
    }
    std::size_t written = 0;
    if (region_) {
        const auto l = region_->channel(0);
        const auto r = region_->channel(1);
        const auto gain = region_->gain;
        if (!filter_) {
            const auto offset = static_cast<std::size_t>(frame_);
            written = std::min(left.size(), l.size() - offset);
            for (std::size_t i = 0; i < written; ++i) {
                left[i] = static_cast<float>(gain * l[offset + i]);
                right[i] = static_cast<float>(gain * r[offset + i]);
            }
            frame_ += written;
        } else {
            // Derive position from the absolute output frame so partitioning
            // cannot change the phase or accumulate rounding drift.
            while (written < left.size()) {
                const double position = frame_ * step_;
                if (position >= l.size()) {
                    break;
                }
                double a = 0, b = 0;
                interpolate(filter_, position, l.size(), [&](auto i, double weight) {
                    a += weight * l[i];
                    b += weight * r[i];
                });
                left[written] = output_sample(a * gain);
                right[written] = output_sample(b * gain);
                ++frame_;
                ++written;
            }
        }
        if (frame_ * step_ >= l.size()) {
            stop();
        }
    }
    std::fill(left.begin() + written, left.end(), 0.0f);
    std::fill(right.begin() + written, right.end(), 0.0f);
    return written;
}

}  // namespace grafite::corda
