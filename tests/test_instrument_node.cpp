// GRAFITE Corda - Host graph parity and processing contracts
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/instrument_node.hpp>
#include <grafite/corda/polyphonic_player.hpp>
#include <grafite/core/engine.hpp>
#include <grafite/core/graph.hpp>
#include <grafite/event/midi_event.hpp>

#include <cmath>
#include <fstream>
#include <iostream>

#include "allocation_tracking.hpp"
#include "../src/peak_limiter.hpp"

namespace {
using namespace grafite;
using namespace grafite::corda;
using Midi = event::MidiEvent;
using E = EventType;

void check(bool ok, const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

struct Strike {
    NoteEvent note;
    event::Event midi;
};

std::vector<Strike> score(const char* path)
{
    std::ifstream file(path);
    std::vector<Strike> result;
    std::size_t offset;
    std::string action;
    int key, value;
    while (file >> offset >> action >> key >> value) {
        const auto type = action == "on" ? E::note_on :
                          action == "off" ? E::note_off : E::sustain;
        const auto status = type == E::note_on ? 0x92 : type == E::note_off ? 0x82 : 0xb2;
        result.push_back({{offset, type, key, value}, Midi::make(offset, status, key, value)});
    }
    check(file.eof() && !result.empty(), "Invalid test schedule");
    return result;
}

void test_peak_limiter()
{
    auto meter = std::make_shared<PeakMeter>();
    PeakLimiter limiter(meter);
    std::array<float, 3> reading{};
    check(!meter->take(reading), "Spurious meter sample");
    limiter.prepare({48000, 4, 16});
    std::array<float, 8> in{0.25f, 4, 0, 0, -0.5f, -2, 0, 0};
    std::array<float, 8> out{};
    const ConstAudioBufferView input(in.data(), 2, 4, 4);
    AudioBufferView output(out.data(), 2, 4, 4);
    auto render = [&] {
        tracking = true;
        limiter.process({4, 0, {&input, 1}, {&output, 1}, {}, {}});
        tracking = false;
    };
    render();
    check(meter->take(reading) && std::abs(reading[0] - 0.89f) < 0.0002f &&
          reading[1] == 0.5f && std::abs(reading[2] - 0.2225f) < 0.0001f,
          "Left peak, independent right peak or reduction incorrect");
    check(out[0] == in[0] && out[4] == in[4], "Low signal changed");
    check(out[1] == 0.89f && out[5] == -0.445f, "Linked peak attenuation");
    in.fill(0.25f);
    render();
    check(out[0] < out[3] && out[3] < 0.25f, "Missing release across blocks");
    limiter.reset();
    in[4] = -8;
    render();
    check(out[4] == -0.89f && out[0] == 0.89f / 32, "Right peak ignored");
    limiter.reset();
    in.fill(0.125f);
    render();
    check(meter->take(reading) && reading[0] == 0.125f &&
          std::abs(reading[1] - 0.89f) < 0.0002f &&
          std::abs(reading[2] - 0.11125f) < 0.0001f,
          "Lost peak or reduction between meter reads");
    check(!meter->take(reading), "Stale meter data");
    check(in == out && !allocations && !frees, "Reset or allocation failure");
}

void parity(const char* path, int rate, const char* schedule, int voices,
            float gain = 1.0f)
{
    constexpr std::size_t block = 257;
    const auto events = score(schedule);
    Graph graph;
    const auto midi = graph.add_event_input("MIDI");
    const auto stereo = graph.add_audio_output("Stereo", 2);
    auto& node = graph.add_node<InstrumentNode>(path, 2, voices, gain);
    graph.connect(midi, node, node.midi_input);
    graph.connect(node, node.stereo_output, stereo);
    Engine host(std::move(graph).compile({double(rate), block, 32}));
    const auto out = host.audio_output_buffer(stereo);
    PolyphonicPlayer standalone(SampleBank::load(path, rate), voices);
    std::array<float, block> l{}, r{};
    std::array<NoteEvent, 32> batch{};
    std::size_t cursor = 0, pos = 0;
    float peak = 0;
    std::size_t overloads = 0;
    bool stereo_difference = false;
    tracking = true;
    do {
        check(pos < events.back().note.offset + 10 * std::size_t(rate), "Unbounded tail");
        const auto frames = pos % 3 == 0 ? block : 127;
        host.clear_event_inputs();
        auto input = host.event_input_buffer(midi);
        std::size_t count = 0;
        while (cursor < events.size() && events[cursor].note.offset < pos + frames) {
            const auto& item = events[cursor++];
            auto note = item.note;
            note.offset -= pos;
            check(input.push(item.midi.with_frame_offset(note.offset)), "Host ingress");
            batch[count++] = note;
        }
        host.process(frames);
        check(standalone.render(std::span(l).first(frames), std::span(r).first(frames),
                                std::span(batch).first(count)), "Standalone render");
        for (std::size_t i = 0; i < frames; ++i) {
            l[i] *= gain;
            r[i] *= gain;
            check(out(0, i) == l[i] && out(1, i) == r[i], "Stereo mismatch");
            stereo_difference |= l[i] != r[i];
            const float p = std::max(std::abs(l[i]), std::abs(r[i]));
            peak = std::max(peak, p);
            overloads += p > 1;
        }
        check(node.active() == standalone.active(), "Drain mismatch");
        pos += frames;
    } while (cursor < events.size() || standalone.active());
    tracking = false;
    const auto stats = node.stats();
    check(stereo_difference && stats.peak == peak && stats.overloads == overloads &&
          !stats.rejected_blocks && !stats.unmapped, "Incorrect graph stats");
    if (gain < 1) check(overloads == 0, "Headroom fixture clipped");
    std::cout << rate << " Hz " << schedule << " frames=" << pos
              << " gain=" << gain << " peak=" << peak << " overloads=" << overloads << '\n';
}

void controller_parity(const char* path, int rate)
{
    InstrumentNode node(path, 2, 4, 1);
    node.prepare({double(rate), 1024, 10});
    PolyphonicPlayer player(SampleBank::load(path, rate), 4);
    constexpr std::array midi{
        Midi::make(0, 0x92, 60, 110), Midi::make(0, 0x92, 64, 70),
        Midi::make(48, 0xb2, 64, 127), Midi::make(48, 0x92, 60, 0),
        Midi::make(96, 0xb2, 123, 0), Midi::make(96, 0x92, 67, 87),
        Midi::make(185, 0xb2, 121, 0), Midi::make(281, 0xe2, 127, 127),
        Midi::make(735, 0xb2, 120, 0), Midi::make(735, 0x92, 60, 100)};
    constexpr std::array expected{
        NoteEvent{0, E::note_on, 60, 110}, NoteEvent{0, E::note_on, 64, 70},
        NoteEvent{48, E::sustain, 0, 127}, NoteEvent{48, E::note_off, 60},
        NoteEvent{96, E::all_notes_off}, NoteEvent{96, E::note_on, 67, 87},
        NoteEvent{185, E::reset_controllers}, NoteEvent{735, E::all_sound_off},
        NoteEvent{735, E::note_on, 60, 100}};
    std::array<float, 2048> output{}, reference{};
    AudioBufferView audio(output.data(), 2, 1024, 1024);
    event::ConstEventBufferView input(midi.data(), midi.size());
    tracking = true;
    node.process({1024, 0, {}, {&audio, 1}, {&input, 1}, {}});
    check(player.render(std::span(reference).first(1024),
                        std::span(reference).last(1024), expected), "Controller reference");
    tracking = false;
    check(node.stats().bends == 1 && output == reference, "Controller translation");
}

void contracts(const char* path, int rate)
{
    InstrumentNode node(path, 2);
    check(!node.supports_realtime_reset(), "Unprepared reset");
    node.prepare({double(rate), 128, 8});
    check(node.supports_realtime_reset() && node.supports_emergency_all_sound_off() &&
          node.event_input_capabilities({0}).midi &&
          !node.event_input_capabilities({1}).midi, "Host capabilities");
    std::array<float, 300> data{};
    AudioBufferView audio(data.data(), 2, 128, 150);
    auto run = [&](std::size_t frames, std::span<const event::Event> events) {
        event::ConstEventBufferView input(events.data(), events.size());
        tracking = true;
        node.process({frames, 0, {}, {&audio, 1}, {&input, 1}, {}});
        tracking = false;
    };
    data.fill(2);
    run(0, {});
    check(data[0] == 2 && !node.stats().rejected_blocks, "Empty block");
    const std::array burst{
        Midi::make(0, 0x91, 60, 127), Midi::make(0, 0x92, 60),
        Midi::make(1, 0x92, 90, 90), Midi::make(1, 0x92, 60, 128),
        Midi::make(4, 0xe2, 0, 127), Midi::make(4, 0xb2, 1, 64),
        Midi::make(7, 0x92, 60, 95), Midi::make(7, 0xb2, 64, 127)};
    run(91, burst);
    const auto stats = node.stats();
    check(node.active() && stats.filtered == 1 && stats.malformed == 2 &&
          stats.unmapped == 1 && stats.bends == 1 && stats.unsupported == 2,
          "MIDI classification");
    check(data[91] == 2 && data[241] == 2 && data[6] == 0, "Output stride");
    try {
        node.replace_bank(std::string(path) + ".missing");
        check(false, "Missing bank accepted");
    } catch (const BankFormatError&) {}
    try {
        node.prepare({rate == 48000 ? 44100.0 : 48000.0, 128, 8});
        check(false, "Rate mismatch accepted");
    } catch (const BankFormatError&) {}
    check(node.active(), "Failed setup discarded playback");
    const std::array controls{
        Midi::make(0, 0x92, 60, 0), Midi::make(1, 0xb2, 123, 0),
        Midi::make(2, 0xb2, 121, 0), Midi::make(41, 0xb2, 120, 0)};
    run(91, controls);
    check(!node.active() && data[41] == 0 && data[191] == 0, "CC120");
    run(91, burst);
    std::array<event::Event, 9> excess{};
    excess.fill(Midi::make(0, 0x92, 60, 100));
    run(91, excess);
    check(!node.active() && node.stats().overflows == 1 && data[40] == 0,
          "Overflow must silence");
    const std::array late{Midi::make(91, 0x92, 60, 100)};
    const std::array unsorted{burst[6], burst[0]};
    run(91, late);
    run(91, unsorted);
    run(129, {});
    check(node.stats().rejected_blocks == 4 && !node.active(), "Invalid batches");
    run(91, burst);
    tracking = true;
    node.emergency_all_sound_off();
    check(!node.active(), "Emergency stop");
    node.reset();
    tracking = false;
    check(node.stats().peak == 0 && !node.set_gain(-1) && !node.set_gain(2),
          "Reset and gain range");
    node.replace_bank(path);
    check(node.set_gain(1), "Set unity");
    node.reset();
    run(91, burst);
    check(node.active() && node.set_gain(0), "Replacement");
    PolyphonicPlayer reference(SampleBank::load(path, rate));
    std::array<float, 128> left{}, right{};
    const std::array first{NoteEvent{7, E::note_on, 60, 95},
                           NoteEvent{7, E::sustain, 0, 127}};
    check(reference.render(std::span(left).first(91), std::span(right).first(91),
                           first), "Ramp setup");
    const auto length = std::lround(0.005 * rate);
    for (int i = 0; i < 5; ++i) {
        run(128, {});
        check(reference.render(left, right), "Ramp reference");
        for (int j = 0; j < 128; ++j) {
            const double scale = std::max(0.0, 1.0 - (128 * i + j + 1.0) / length);
            check(std::abs(data[j] - scale * left[j]) < 1e-6 &&
                  std::abs(data[j + 150] - scale * right[j]) < 1e-6, "Gain ramp");
        }
    }
    check(data[127] == 0 && data[277] == 0 && node.active(), "Mute ramp");
}

}  // namespace

int main(int argc, char** argv)
try {
    check(argc == 6, "Expected bank, rate and three schedules");
    const int rate = std::stoi(argv[2]);
    contracts(argv[1], rate);
    controller_parity(argv[1], rate);
    for (int i = 3; i < 6; ++i) parity(argv[1], rate, argv[i], i == 4 ? 4 : 16);
    test_peak_limiter();
    parity(argv[1], rate, argv[5], 16, InstrumentNode::default_gain);
    check(!allocations && !frees, "Processing allocated or released memory");
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
