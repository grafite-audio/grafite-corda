// GRAFITE Corda - Optional instrument-level host adapter
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/core/node.hpp>

#include <cstdint>
#include <filesystem>
#include <memory>
#include <string>

namespace grafite::corda {

struct InstrumentStats {
    std::uint64_t filtered{}, malformed{}, unmapped{}, unsupported{}, bends{};
    std::uint64_t rejected_blocks{}, overflows{}, overloads{};
    float peak{};
};

/// One selected MIDI channel, one stereo bus. Prepare and replace while stopped.
/// All other operations belong to the processing owner or a quiescent host.
class InstrumentNode final : public Node {
public:
    static constexpr float default_gain = 0.05f;
    static constexpr EventInputIndex midi_input{0};
    static constexpr AudioOutputIndex stereo_output{0};

    explicit InstrumentNode(std::filesystem::path bank, unsigned channel = 0,
                            std::size_t voices = 16, float gain = default_gain,
                            std::string expected_asset = {});
    ~InstrumentNode() override;

    event::InputCapabilities event_input_capabilities(
        EventInputIndex index) const noexcept override;
    void prepare(const ProcessSpec& spec) override;
    void replace_bank(std::filesystem::path bank);
    void process(const ProcessContext& context) noexcept override;
    void reset() noexcept override;
    bool supports_realtime_reset() const noexcept override;
    bool supports_emergency_all_sound_off() const noexcept override;
    void emergency_all_sound_off() noexcept override;

    /// Linear target in [0, 1]. Ramp over 5 ms, including across block edges.
    [[nodiscard]] bool set_gain(float gain) noexcept;
    [[nodiscard]] bool active() const noexcept;
    [[nodiscard]] InstrumentStats stats() const noexcept { return stats_; }

private:
    struct State;
    std::unique_ptr<State> state_;
    std::filesystem::path path_;
    std::string expected_asset_;
    unsigned channel_;
    std::size_t voices_;
    float target_;
    InstrumentStats stats_{};
};

}  // namespace grafite::corda
