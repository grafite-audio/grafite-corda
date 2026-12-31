// GRAFITE Corda - Offline MIDI and stereo adaptation
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/instrument_node.hpp>
#include <grafite/corda/polyphonic_player.hpp>
#include <grafite/event/midi_event.hpp>

#include <algorithm>
#include <cmath>

namespace grafite::corda {

struct InstrumentNode::State {
    ProcessSpec spec;
    std::array<bool, 128> covered{};
    std::vector<NoteEvent> events;
    PolyphonicPlayer player;
    float gain{};
    std::size_t remaining{};

    State(const std::filesystem::path& path, ProcessSpec setup, std::size_t voices,
          const std::string& expected)
        : spec(setup), events(spec.max_events_per_port),
          player(load(path, expected), voices)
    {}

    SampleBank load(const std::filesystem::path& path, const std::string& expected)
    {
        auto bank = SampleBank::load(path, static_cast<int>(spec.sample_rate));
        if (!expected.empty() && bank.asset_id() != expected) {
            throw BankFormatError("Corda bank identity changed");
        }
        for (int key = 21; key <= 108; ++key) {
            covered[key] = bank.region(key, 1) != nullptr;
        }
        return bank;
    }

    bool translate(const event::Event& input, unsigned channel,
                   NoteEvent& out, InstrumentStats& stats) const noexcept
    {
        using Midi = event::MidiEvent;
        if (!Midi::is_midi(input)) {
            ++stats.unsupported;
            return false;
        }
        const auto size = Midi::size(input);
        const auto status = size ? Midi::byte(input, 0) : 0;
        const int kind = status & 0xf0;
        if (status < 0x80) {
            ++stats.malformed;
            return false;
        }
        if (kind == 0xf0) {
            ++stats.unsupported;
            return false;
        }
        if ((status & 15u) != channel) {
            ++stats.filtered;
            return false;
        }
        const bool short_message = kind == 0xc0 || kind == 0xd0;
        if (size != (short_message ? 2u : 3u) || Midi::byte(input, 1) >= 128 ||
            (!short_message && Midi::byte(input, 2) >= 128)) {
            ++stats.malformed;
            return false;
        }
        const int key = Midi::byte(input, 1);
        const int value = short_message ? 0 : Midi::byte(input, 2);
        out = {input.frame_offset(), EventType::note_off, key, value};
        if (kind == 0x80 || kind == 0x90) {
            if (!covered[key]) {
                ++stats.unmapped;
                return false;
            }
            if (kind == 0x90 && value) out.type = EventType::note_on;
            return true;
        }
        if (kind == 0xb0) {
            switch (key) {
            case 64: out.type = EventType::sustain; return true;
            case 120: out.type = EventType::all_sound_off; return true;
            case 121: out.type = EventType::reset_controllers; return true;
            case 123: out.type = EventType::all_notes_off; return true;
            }
        }
        if (kind == 0xe0) ++stats.bends;
        ++stats.unsupported;
        return false;
    }
};

InstrumentNode::InstrumentNode(std::filesystem::path bank, unsigned channel,
                               std::size_t voices, float gain, std::string expected_asset)
    : path_(std::move(bank)), expected_asset_(std::move(expected_asset)),
      channel_(channel), voices_(voices), target_(gain)
{
    if (channel > 15 || !(gain >= 0 && gain <= 1)) {
        throw std::invalid_argument("Invalid Corda channel or master gain");
    }
    (void)add_event_input();
    (void)add_audio_output(2);
}

InstrumentNode::~InstrumentNode() = default;

event::InputCapabilities InstrumentNode::event_input_capabilities(
    EventInputIndex index) const noexcept
{
    return {index.value == midi_input.value, false};
}

void InstrumentNode::prepare(const ProcessSpec& spec)
{
    if (path_.empty()) throw BankFormatError("Missing Corda bank binding");
    if (!spec.max_block_size || !spec.max_events_per_port ||
        (spec.sample_rate != 44100 && spec.sample_rate != 48000 &&
         spec.sample_rate != 96000)) {
        throw std::invalid_argument("Invalid Corda process specification");
    }
    state_ = std::make_unique<State>(path_, spec, voices_, expected_asset_);
    reset();
}

void InstrumentNode::replace_bank(std::filesystem::path bank)
{
    if (!state_) throw std::logic_error("Prepare Corda before replacing its bank");
    auto next = std::make_unique<State>(bank, state_->spec, voices_, expected_asset_);
    path_.swap(bank);
    state_.swap(next);
    reset();
}

bool InstrumentNode::active() const noexcept
{
    return state_ && state_->player.active();
}

bool InstrumentNode::supports_realtime_reset() const noexcept { return bool(state_); }
bool InstrumentNode::supports_emergency_all_sound_off() const noexcept { return bool(state_); }

void InstrumentNode::emergency_all_sound_off() noexcept
{
    if (state_) state_->player.all_sound_off();
}

void InstrumentNode::reset() noexcept
{
    stats_ = {};
    if (state_) {
        state_->player.reset();
        state_->gain = target_;
        state_->remaining = 0;
    }
}

bool InstrumentNode::set_gain(float gain) noexcept
{
    if (!(gain >= 0 && gain <= 1)) return false;
    if (state_ && gain != target_) {
        state_->remaining = static_cast<std::size_t>(std::lround(state_->spec.sample_rate * 0.005));
    }
    target_ = gain;
    return true;
}

void InstrumentNode::process(const ProcessContext& context) noexcept
{
    const auto frames = context.frames();
    const auto reject = [&] {
        ++stats_.rejected_blocks;
        if (state_) state_->player.reset();
        if (context.audio_output_count()) {
            context.audio_output(stereo_output).clear_prefix(frames);
        }
    };
    if (!state_ || frames > state_->spec.max_block_size ||
        context.audio_output_count() != 1 || context.event_input_count() != 1) {
        return reject();
    }
    const auto audio = context.audio_output(stereo_output);
    const auto input = context.event_input(midi_input);
    if (audio.channels() != 2 || !audio.valid_for(frames)) return reject();
    auto& s = *state_;
    if (input.size() > s.events.size()) {
        ++stats_.overflows;
        return reject();
    }
    if (!input.empty() && !input.begin()) return reject();
    std::size_t previous = 0;
    for (const auto& e : input) {
        if (e.frame_offset() < previous || e.frame_offset() >= frames) return reject();
        previous = e.frame_offset();
    }
    if (!frames) return;
    std::size_t count = 0;
    for (const auto& e : input) {
        if (s.translate(e, channel_, s.events[count], stats_)) ++count;
    }
    auto left = std::span(audio.channel(0), frames);
    auto right = std::span(audio.channel(1), frames);
    if (!s.player.render(left, right, std::span(s.events).first(count))) return reject();
    for (std::size_t i = 0; i < frames; ++i) {
        if (s.remaining) {
            s.gain += (target_ - s.gain) / static_cast<float>(s.remaining);
            if (!--s.remaining) s.gain = target_;
        }
        left[i] *= s.gain;
        right[i] *= s.gain;
        const auto peak = std::max(std::abs(left[i]), std::abs(right[i]));
        stats_.peak = std::max(stats_.peak, peak);
        stats_.overloads += peak > 1;
    }
}

}  // namespace grafite::corda
