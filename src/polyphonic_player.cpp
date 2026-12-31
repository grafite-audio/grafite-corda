// GRAFITE Corda - Bounded polyphonic bridge mixer
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/polyphonic_player.hpp>

#include <algorithm>
#include <cmath>
#include <limits>
#include <utility>

namespace grafite::corda {

PolyphonicPlayer::PolyphonicPlayer(SampleBank bank, std::size_t voices,
                                   std::size_t cache_budget)
    : bank_(std::move(bank)), board_(bank_)
{
    if (!voices || voices > 64) {
        throw std::invalid_argument("Expected 1 to 64 primary voices");
    }
    slots_.resize(voices);
    fade_frames_ = static_cast<std::size_t>(std::round(0.003 * bank_.sample_rate()));
    decay_ = std::pow(0.001, 1.0 / (bank_.excitation().release * bank_.sample_rate()));

    // C2 guarantees all velocities for every covered key. Reserve once so
    // later velocities can borrow the first shifted response of each region.
    std::size_t count = 0;
    for (int note = 21; note <= 108; ++note) {
        if (bank_.region(note, 1)) {
            keys_[note - 21] = count + 1;
            count += 127;
        }
    }
    if (count > cache_budget / sizeof(PreparedStrike)) {
        throw BankFormatError("Insufficient strike cache budget");
    }
    cache_.reserve(count);
    cache_bytes_ = cache_.capacity() * sizeof(PreparedStrike);
    if (cache_bytes_ > cache_budget) {
        throw BankFormatError("Insufficient strike cache budget");
    }
    for (int note = 21; note <= 108; ++note) {
        if (!keys_[note - 21]) {
            continue;
        }
        for (int velocity = 1; velocity <= 127; ++velocity) {
            const auto* previous = velocity == 1 ? nullptr : &cache_.back();
            PreparedStrike strike(bank_, note, velocity, previous,
                                  cache_budget - cache_bytes_);
            // The diagnostic kernel is not needed once taps are compiled.
            std::vector<double>().swap(strike.kernel_);
            strike.taps_.shrink_to_fit();
            const auto bytes = strike.shifted_.capacity() * sizeof(float) +
                               strike.taps_.capacity() * sizeof(PreparedStrike::Tap);
            if (bytes > cache_budget - cache_bytes_) {
                throw BankFormatError("Insufficient strike cache budget");
            }
            cache_bytes_ += bytes;
            cache_.push_back(std::move(strike));
        }
    }
}

const PreparedStrike* PolyphonicPlayer::find(int note, int velocity) const noexcept
{
    if (note < 21 || note > 108 || velocity < 1 || velocity > 127) {
        return nullptr;
    }
    const auto first = keys_[note - 21];
    return first ? &cache_[first - 1 + (velocity - 1)] : nullptr;
}

std::size_t PolyphonicPlayer::active_voices() const noexcept
{
    return std::count_if(slots_.begin(), slots_.end(),
                         [](const Slot& s) { return s.voice.active(); });
}

bool PolyphonicPlayer::active() const noexcept
{
    return board_.remaining() || std::any_of(slots_.begin(), slots_.end(),
        [](const Slot& s) { return s.voice.active() || s.retiring.active(); });
}

bool PolyphonicPlayer::held(int note) const noexcept
{
    return std::any_of(slots_.begin(), slots_.end(), [note](const Slot& s) {
        return s.note == note && s.voice.active() && s.state == State::held;
    });
}

bool PolyphonicPlayer::note_on(int note, int velocity) noexcept
{
    if (!velocity && find(note, 1)) {
        note_off(note);
        return true;
    }
    const auto* strike = find(note, velocity);
    if (!strike) {
        return false;
    }
    auto& count = pending_[note - 21];
    if (count == std::numeric_limits<std::uint16_t>::max()) {
        return false;
    }
    ++count;
    // Same key first, then free, releasing, sustained and held. Break
    // ties by age so equal input sequences always produce the same result.
    auto rank = [note](const Slot& s) {
        if (!s.voice.active()) {
            return 1;
        }
        return s.note == note ? 0 : 2 + static_cast<int>(s.state);
    };
    auto& slot = *std::min_element(slots_.begin(), slots_.end(),
        [&](const Slot& a, const Slot& b) {
            return std::pair{rank(a), a.age} < std::pair{rank(b), b.age};
        });
    if (slot.voice.active()) {
        steals_ += slot.note != note;
        slot.retiring = slot.voice;
        slot.fade_gain = slot.gain;
        slot.fade_left = fade_frames_;
    }
    slot.note = note;
    slot.state = State::held;
    slot.age = ++age_;
    slot.gain = 1;
    slot.voice.start(*strike);
    return true;
}

void PolyphonicPlayer::note_off(int note) noexcept
{
    if (note < 21 || note > 108) {
        return;
    }
    // Consume releases in FIFO order. Only the newest attack can still
    // own a primary slot, so older releases must not damp that attack.
    auto& count = pending_[note - 21];
    if (!count) {
        return;
    }
    if (--count != 0) {
        return;
    }
    for (auto& s : slots_) {
        if (s.voice.active() && s.note == note && s.state == State::held) {
            release(s);
        }
    }
}

void PolyphonicPlayer::release(Slot& slot) noexcept
{
    slot.state = pedal_ || slot.note >= bank_.excitation().undamped_from
               ? State::sustained : State::releasing;
}

void PolyphonicPlayer::all_notes_off() noexcept
{
    pending_.fill(0);
    for (auto& slot : slots_) {
        if (slot.voice.active() && slot.state == State::held) {
            release(slot);
        }
    }
}

void PolyphonicPlayer::sustain(bool down) noexcept
{
    pedal_ = down;
    if (!down) {
        for (auto& s : slots_) {
            if (s.state == State::sustained && s.note < bank_.excitation().undamped_from) {
                s.state = State::releasing;
            }
        }
    }
}

void PolyphonicPlayer::all_sound_off() noexcept
{
    for (auto& s : slots_) {
        s = {};
    }
    pending_.fill(0);
    board_.reset();
    age_ = 0;
}

void PolyphonicPlayer::reset() noexcept
{
    all_sound_off();
    pedal_ = false;
    steals_ = 0;
}

void PolyphonicPlayer::process(std::span<float> left, std::span<float> right) noexcept
{
    constexpr std::size_t chunk = 256;
    while (!left.empty()) {
        const auto n = std::min(chunk, left.size());
        std::array<double, chunk> mix{}, scratch{};
        std::size_t used = 0;
        for (auto& s : slots_) {
            if (s.retiring.active()) {
                const auto frames = s.retiring.add(
                    std::span(scratch).first(std::min(n, s.fade_left)));
                for (std::size_t i = 0; i < frames; ++i) {
                    mix[i] += scratch[i] * s.fade_gain * s.fade_left-- / fade_frames_;
                    scratch[i] = 0;
                }
                if (!s.fade_left) {
                    s.retiring.stop();
                }
                used = std::max(used, frames);
            }
            if (!s.voice.active()) {
                continue;
            }
            if (s.state != State::releasing) {
                used = std::max(used, s.voice.add(std::span(mix).first(n)));
                continue;
            }
            const auto frames = s.voice.add(std::span(scratch).first(n));
            std::size_t i = 0;
            while (i < frames && s.gain > 1e-5) {
                mix[i] += scratch[i] * s.gain;
                s.gain *= decay_;
                ++i;
            }
            if (s.gain <= 1e-5) {
                s.voice.stop();
            }
            std::fill_n(scratch.begin(), frames, 0.0);
            used = std::max(used, i);
        }
        if (used) {
            board_.process(std::span(mix).first(used), left.first(used),
                           right.first(used));
        }
        if (used < n) {
            board_.drain(left.subspan(used, n - used), right.subspan(used, n - used));
        }
        left = left.subspan(n);
        right = right.subspan(n);
    }
}

bool PolyphonicPlayer::render(std::span<float> left, std::span<float> right,
                              std::span<const NoteEvent> events) noexcept
{
    if (left.size() != right.size()) {
        return false;
    }
    std::size_t last = 0;
    for (const auto& e : events) {
        if (e.offset < last || e.offset >= left.size() ||
            e.value < 0 || e.value > 127) {
            return false;
        }
        switch (e.type) {
        case EventType::note_on:
        case EventType::note_off:
            if (e.note < 0 || e.note > 127) {
                return false;
            }
            break;
        case EventType::sustain:
        case EventType::panic:
        case EventType::all_sound_off:
        case EventType::reset_controllers:
        case EventType::all_notes_off:
            break;
        default:
            return false;
        }
        last = e.offset;
    }
    last = 0;
    for (const auto& e : events) {
        process(left.subspan(last, e.offset - last), right.subspan(last, e.offset - last));
        switch (e.type) {
        case EventType::note_on: note_on(e.note, e.value); break;
        case EventType::note_off: note_off(e.note); break;
        case EventType::sustain: sustain(e.value >= 64); break;
        case EventType::all_sound_off: all_sound_off(); break;
        case EventType::reset_controllers: reset_controllers(); break;
        case EventType::all_notes_off: all_notes_off(); break;
        case EventType::panic: reset(); break;
        }
        last = e.offset;
    }
    process(left.subspan(last), right.subspan(last));
    return true;
}

}  // namespace grafite::corda
