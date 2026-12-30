// GRAFITE Corda - Prepared stereo sample playback
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/corda/sample_bank.hpp>

namespace grafite::corda {

/// Own the loaded samples and the interpolation tables shared by all voices.
/// Construct and destroy outside processing. Keep stationary while in use.
class RenderedBank {
public:
    explicit RenderedBank(SampleBank bank);
    [[nodiscard]] int sample_rate() const noexcept { return bank_.sample_rate(); }

private:
    friend class RenderedVoice;
    static constexpr int max_interval = 87;
    SampleBank bank_;
    std::array<std::vector<double>, 2 * max_interval + 1> filters_;
};

/// One naturally terminating voice. No allocation, locks or I/O after setup.
class RenderedVoice {
public:
    /// Retrigger from frame zero. An invalid note-on clears the voice.
    [[nodiscard]] bool start(const RenderedBank& bank, int note,
                             int velocity) noexcept;
    bool start(const RenderedBank&&, int, int) = delete;
    void stop() noexcept { *this = {}; }
    [[nodiscard]] bool active() const noexcept { return region_ != nullptr; }

    /// Overwrite two disjoint, equally sized channels. Zero-fill after EOF.
    /// Return the number of source-backed output frames. A size mismatch
    /// leaves the voice and both buffers untouched.
    std::size_t render(std::span<float> left, std::span<float> right) noexcept;

private:
    const SampleRegion* region_{};
    const double* filter_{};
    double step_{1.0};
    std::uint64_t frame_{};
};

}  // namespace grafite::corda
