// GRAFITE Corda - Dynamic excitation and shared soundboard
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/impulse_voice.hpp>

#include "interpolation.hpp"

#include <complex>
#include <numeric>

namespace grafite::corda {
namespace {

constexpr double pi = std::numbers::pi;

std::vector<double> pulse(const SampleBank& bank, int note, double force,
                          std::size_t& ramp_end)
{
    const auto& p = bank.excitation();
    if (p.type == ExcitationType::impulse) {
        return {0.6};
    }
    const double rate = bank.sample_rate();
    const double x = (note - 21) / 87.0;
    const double t = std::pow(p.bass_contact, 1 - x) *
                     std::pow(p.treble_contact, x) * 0.001 *
                     std::pow(p.dynamics, 1 - 2 * force);
    double n = std::max(4.0, std::floor(t * rate + 0.5));
    if (p.type == ExcitationType::hammer) {
        std::vector<double> h(static_cast<std::size_t>(n));
        for (std::size_t i = 0; i < h.size(); ++i) {
            h[i] = std::pow(std::sin(pi * i / n), p.shape) / n;
        }
        return h;
    }

    const double f = p.a4 * detail::ratio(note - 69);
    if (bank.engine() == 3) {
        n = std::max(4.0, t * rate / std::pow(1 + std::pow(2 * f * t, 4), 0.25));
    }
    ramp_end = static_cast<std::size_t>(std::ceil(n));
    const double tau = 0.02 * rate;
    const double omega = 2 * pi * f / rate;
    std::vector<double> h(ramp_end + static_cast<std::size_t>(6 * tau));
    std::complex<double> spectrum{};
    for (std::size_t i = 0; i < h.size(); ++i) {
        const double ramp = i < n ? (1 - std::cos(pi * i / n)) / 2 : 1;
        h[i] = ramp * std::exp(-static_cast<double>(i) / tau);
        spectrum += std::polar(h[i], -omega * i);
    }
    double denominator = std::abs(spectrum);
    if (bank.engine() == 3) {
        denominator = std::max(denominator, 0.25 / std::sin(omega / 2));
    }
    if (!(denominator > 0)) {
        throw BankFormatError("Undefined pick normalization");
    }
    for (auto& sample : h) {
        sample *= 0.6 / denominator;
    }
    return h;
}

std::vector<double> low_pass(std::span<const double> input, double sigma)
{
    const int radius = static_cast<int>(std::ceil(4 * sigma));
    std::vector<double> weights(2 * radius + 1);
    for (int i = -radius; i <= radius; ++i) {
        weights[i + radius] = std::exp(-0.5 * (i / sigma) * (i / sigma));
    }
    const double sum = std::accumulate(weights.begin(), weights.end(), 0.0);
    std::vector<double> output(input.size() + 2 * radius);
    for (std::size_t i = 0; i < weights.size(); ++i) {
        const double coefficient = weights[i] / sum;
        for (std::size_t j = 0; j < input.size(); ++j) {
            output[i + j] += coefficient * input[j];
        }
    }
    return output;
}

}  // namespace

PreparedStrike::PreparedStrike(const SampleBank& bank, int note, int velocity)
    : PreparedStrike(bank, note, velocity, nullptr,
                     std::numeric_limits<std::size_t>::max())
{
}

PreparedStrike::PreparedStrike(const SampleBank& bank, int note, int velocity,
                               const PreparedStrike* previous, std::size_t budget)
    : region_(bank.region(note, velocity))
{
    if (!region_ || bank.content() != BankContent::string_impulse) {
        throw BankFormatError("Expected a matching string_impulse region");
    }
    const int interval = note - region_->root_note;
    if (previous && previous->region_ == region_) {
        shared_ = previous->bridge();
    } else if (interval != 0) {
        const auto raw = region_->channel(0);
        const auto step = detail::ratio(interval);
        const double count = std::ceil(raw.size() / step);
        if (count > 32 * bank.sample_rate()) {
            throw BankFormatError("Transposed bridge exceeds 32 seconds");
        }
        if (count > budget / sizeof(float)) {
            throw BankFormatError("Insufficient bridge cache budget");
        }
        const auto filter = detail::prepare_filter(interval);
        shifted_.resize(static_cast<std::size_t>(count));
        for (std::size_t i = 0; i < shifted_.size(); ++i) {
            double sample = 0;
            detail::interpolate(filter.data(), i * step, raw.size(),
                                [&](auto j, double w) { sample += w * raw[j]; });
            shifted_[i] = detail::output_sample(sample);
        }
    }

    const double force = velocity / 127.0;
    std::size_t ramp = 0;
    kernel_ = pulse(bank, note, force, ramp);
    const auto original = kernel_.size();
    const double cutoff = bank.excitation().cutoff;
    if (cutoff < 20000) {
        kernel_ = low_pass(kernel_, std::sqrt(2.0) / (2 * pi * cutoff) *
                                    bank.sample_rate());
    }
    kernel_frames_ = kernel_.size();
    for (double& value : kernel_) {
        value *= 0.3 + 0.7 * force;
    }

    // The pick's middle section is exactly exponential even after the
    // Gaussian filter. Factor out its pole and retain both finite edges.
    if (ramp) {
        feedback_ = std::exp(-1.0 / (0.02 * bank.sample_rate()));
    }
    const auto edge = ramp + (kernel_.size() - original);
    for (std::size_t i = 0; i <= kernel_.size(); ++i) {
        if (ramp && i > edge && i < original) {
            continue;
        }
        const double current = i < kernel_.size() ? kernel_[i] : 0;
        const double weight = current - (i ? feedback_ * kernel_[i - 1] : 0);
        if (weight != 0) {
            taps_.push_back({i, weight});
        }
    }
}

void ImpulseVoice::start(const PreparedStrike& strike) noexcept
{
    stop();
    strike_ = &strike;
}

std::size_t ImpulseVoice::add(std::span<double> mix) noexcept
{
    if (!strike_) {
        return 0;
    }
    const auto input = strike_->bridge();
    const auto count = std::min(mix.size(), strike_->frames() - frame_);
    // Accumulate contiguous sample ranges for each tap, preserving tap
    // order at every output frame. Only the pick recurrence is serial.
    constexpr std::size_t chunk = 256;
    for (std::size_t pos = 0; pos < count; pos += chunk) {
        const auto n = std::min(chunk, count - pos);
        std::array<double, chunk> values{};
        for (const auto& tap : strike_->taps_) {
            if (tap.delay >= frame_ + n) {
                break;
            }
            const auto begin = tap.delay > frame_ ? tap.delay - frame_ : 0;
            const auto source = frame_ + begin - tap.delay;
            if (source >= input.size()) {
                continue;
            }
            const auto length = std::min(n - begin, input.size() - source);
            for (std::size_t j = 0; j < length; ++j) {
                values[begin + j] += input[source + j] * tap.weight;
            }
        }
        if (strike_->feedback_) {
            for (std::size_t j = 0; j < n; ++j) {
                previous_ = values[j] + strike_->feedback_ * previous_;
                values[j] = previous_;
            }
        }
        for (std::size_t j = 0; j < n; ++j) {
            mix[pos + j] += values[j] * strike_->region_->gain;
        }
        frame_ += n;
    }
    if (frame_ == strike_->frames()) {
        stop();
    }
    return count;
}

ModalBoard::ModalBoard(const SampleBank& bank)
{
    if (bank.content() != BankContent::string_impulse) {
        throw BankFormatError("Modal playback requires string_impulse");
    }
    for (const auto& mode : bank.modes()) {
        modes_.push_back({mode});
        const double length = 11 * mode.q * bank.sample_rate() / (pi * mode.frequency);
        const auto n = std::ceil(std::min(length, 4.0 * bank.sample_rate()));
        tail_ = std::max(tail_, static_cast<std::size_t>(n) + 1);
    }
    fade_ = std::min(tail_ / 10, static_cast<std::size_t>(bank.sample_rate() / 10));
}

void ModalBoard::reset() noexcept
{
    x1_ = x2_ = 0;
    remaining_ = 0;
    for (auto& mode : modes_) {
        mode.y1 = mode.y2 = 0;
    }
}

void ModalBoard::tick(double input, float& left, float& right) noexcept
{
    if (modes_.empty()) {
        left = right = detail::output_sample(input);
        return;
    }
    const double difference = input - 2 * x1_ + x2_;
    x2_ = x1_;
    x1_ = input;
    double l = 0, r = 0;
    for (auto& state : modes_) {
        const auto& m = state.mode;
        const double y = m.g * difference - m.a1 * state.y1 - m.a2 * state.y2;
        state.y2 = state.y1;
        state.y1 = y;
        l += y * m.gain[0];
        r += y * m.gain[1];
    }
    left = detail::output_sample(l);
    right = detail::output_sample(r);
}

bool ModalBoard::process(std::span<const double> mix, std::span<float> left,
                         std::span<float> right) noexcept
{
    if (left.size() != mix.size() || right.size() != mix.size()) {
        return false;
    }
    for (std::size_t i = 0; i < mix.size(); ++i) {
        tick(mix[i], left[i], right[i]);
    }
    if (!mix.empty()) {
        remaining_ = tail_;
    }
    return true;
}

std::size_t ModalBoard::drain(std::span<float> left, std::span<float> right) noexcept
{
    if (left.size() != right.size()) {
        return 0;
    }
    const auto count = std::min(left.size(), remaining_);
    for (std::size_t i = 0; i < count; ++i) {
        tick(0, left[i], right[i]);
        if (remaining_ <= fade_) {
            const double scale = static_cast<double>(remaining_ - 1) / fade_;
            left[i] *= scale;
            right[i] *= scale;
        }
        --remaining_;
    }
    std::fill(left.begin() + count, left.end(), 0);
    std::fill(right.begin() + count, right.end(), 0);
    if (count && !remaining_) {
        reset();
    }
    return count;
}

}  // namespace grafite::corda
