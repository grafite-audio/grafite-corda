// GRAFITE Corda - Bounded polyphonic bridge mixer
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/corda/impulse_voice.hpp>

namespace grafite::corda {

enum class EventType {
    note_on, note_off, sustain, panic,
    all_sound_off, reset_controllers, all_notes_off
};

struct NoteEvent {
    std::size_t offset;
    EventType type;
    int note{};
    int value{};  // Velocity or controller value
};

/// Owns its impulse bank, prepared velocity cache, voices and shared board.
/// Construct and destroy outside processing. Use from one audio thread.
class PolyphonicPlayer {
public:
    explicit PolyphonicPlayer(SampleBank bank, std::size_t voices = 16,
                             std::size_t cache_budget = 256 * 1024 * 1024);
    PolyphonicPlayer(const PolyphonicPlayer&) = delete;
    PolyphonicPlayer& operator=(const PolyphonicPlayer&) = delete;

    [[nodiscard]] std::size_t cache_bytes() const noexcept { return cache_bytes_; }
    [[nodiscard]] std::size_t active_voices() const noexcept;
    [[nodiscard]] bool active() const noexcept;
    [[nodiscard]] bool held(int note) const noexcept;
    [[nodiscard]] std::uint64_t steals() const noexcept { return steals_; }

    /// Missing notes leave playback unchanged. Velocity zero releases the key.
    bool note_on(int note, int velocity) noexcept;
    void note_off(int note) noexcept;
    void sustain(bool down) noexcept;
    /// CC120 silences the board and voices but preserves pedal and statistics.
    void all_sound_off() noexcept;
    /// CC121 restores the only supported continuous controller (CC64).
    void reset_controllers() noexcept { sustain(false); }
    /// CC123 releases every key, respecting sustain and undamped strings.
    void all_notes_off() noexcept;
    void reset() noexcept;

    /// Overwrite disjoint stereo buffers. Events must be ordered within
    /// the block. Reject invalid batches before changing output or state.
    bool render(std::span<float> left, std::span<float> right,
                std::span<const NoteEvent> events = {}) noexcept;

private:
    enum class State { releasing, sustained, held };
    struct Slot {
        ImpulseVoice voice;
        ImpulseVoice retiring;
        int note{};
        State state{};
        std::uint64_t age{};
        double gain{1}, fade_gain{};
        std::size_t fade_left{};
    };

    void release(Slot& slot) noexcept;
    void process(std::span<float> left, std::span<float> right) noexcept;
    const PreparedStrike* find(int note, int velocity) const noexcept;

    SampleBank bank_;
    ModalBoard board_;
    std::vector<PreparedStrike> cache_;
    std::array<std::size_t, 88> keys_{};  // One-based first strike per key
    // Older occurrences can outlive a steal, retrigger or natural end.
    std::array<std::uint16_t, 88> pending_{};
    std::vector<Slot> slots_;
    std::size_t cache_bytes_{}, fade_frames_{};
    std::uint64_t age_{}, steals_{};
    double decay_{};
    bool pedal_{};
};

}  // namespace grafite::corda
