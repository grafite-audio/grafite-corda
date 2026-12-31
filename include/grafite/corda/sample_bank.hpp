// GRAFITE Corda - Offline GBK preparation
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace grafite::corda {

class BankFormatError : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

enum class BankContent { final_audio, string_impulse };

enum class ExcitationType { hammer, pick, impulse };

struct ExcitationSettings {
    ExcitationType type{ExcitationType::hammer};
    double bass_contact{3.0}, treble_contact{0.3};  // Milliseconds
    double shape{1.2}, dynamics{1.5}, cutoff{20000}, a4{440};
    double release{0.35};  // Seconds to attenuate 60 dB
    int undamped_from{90};
};

struct BoardMode {
    double frequency, q, g, a1, a2;
    std::array<double, 2> gain;
};

struct SampleRegion {
    int root_note;
    double root_frequency;
    std::array<int, 2> notes, velocities;
    double gain;
    double force;  // Rendered audio only, zero for impulses.
    std::size_t frames, channels;

    /// Raw planar samples. Apply gain once when consuming a region.
    [[nodiscard]] std::span<const float> channel(std::size_t index) const noexcept
    {
        if (index >= channels ||
            frames > samples_.size() / channels) {
            return {};
        }
        return std::span(samples_).subspan(index * frames, frames);
    }

    [[nodiscard]] float sample(std::size_t channel_index,
                               std::size_t frame) const noexcept
    {
        const auto data = channel(channel_index);
        return frame < data.size() ? static_cast<float>(data[frame] * gain) : 0.0f;
    }

private:
    friend class SampleBank;
    std::vector<float> samples_;
};

/// Prepare on the control thread. Keep the bank alive throughout playback.
class SampleBank {
public:
    [[nodiscard]] static SampleBank load(
        const std::filesystem::path& path, int sample_rate,
        std::uint64_t max_file_bytes = 512ULL * 1024 * 1024);

    /// Read only the bounded manifest. Full validation occurs in load().
    [[nodiscard]] static std::string identify(const std::filesystem::path& path);
    [[nodiscard]] const std::string& asset_id() const noexcept { return asset_id_; }

    [[nodiscard]] int sample_rate() const noexcept { return rate_; }
    [[nodiscard]] int engine() const noexcept { return engine_; }
    [[nodiscard]] BankContent content() const noexcept { return content_; }
    [[nodiscard]] const ExcitationSettings& excitation() const noexcept
    {
        return excitation_;
    }
    [[nodiscard]] std::span<const BoardMode> modes() const noexcept
    {
        return modes_;
    }
    [[nodiscard]] std::span<const SampleRegion> regions() const noexcept
    {
        return regions_;
    }

    /// MIDI note-on lookup, independent of subsequent pitch bend.
    [[nodiscard]] const SampleRegion* region(int note, int velocity) const noexcept;

private:
    SampleBank() = default;
    std::string asset_id_;
    int rate_{}, engine_{};
    BankContent content_{};
    ExcitationSettings excitation_;
    std::vector<BoardMode> modes_;
    std::vector<SampleRegion> regions_;
    std::array<std::uint16_t, 88 * 128> lookup_{};  // One-based indices.
};

}  // namespace grafite::corda
