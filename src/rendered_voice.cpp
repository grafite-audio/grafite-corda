// GRAFITE Corda - Prepared stereo sample playback
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/rendered_voice.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <numbers>
#include <utility>

namespace grafite::corda {
namespace {

constexpr int taps = 64;
constexpr int phases = 512;
constexpr int center = taps / 2 - 1;

double ratio(int interval) noexcept
{
    return std::exp2(interval / 12.0);
}

// A centered Blackman-windowed sinc. Leave room for the transition band
// below output Nyquist when reading faster than the recorded rate.
std::vector<double> prepare_filter(int interval)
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

float output_sample(double value) noexcept
{
    // Interpolation can overshoot even when all stored samples are finite.
    constexpr double limit = std::numeric_limits<float>::max();
    return static_cast<float>(std::clamp(value, -limit, limit));
}

}  // namespace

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
                const auto base = static_cast<std::size_t>(position);
                const double phase = (position - base) * phases;
                const int index = static_cast<int>(phase);
                const double blend = phase - index;
                const double* row = filter_ + index * taps;
                const auto begin = base < center ? center - base : 0;
                const auto end = std::min<std::size_t>(taps, l.size() - base + center);
                double a = 0, b = 0;
                for (auto i = begin; i < end; ++i) {
                    const auto source = base + i - center;
                    const double weight = row[i] + blend * (row[i + taps] - row[i]);
                    a += weight * l[source];
                    b += weight * r[source];
                }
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
