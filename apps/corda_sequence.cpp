// GRAFITE Corda - Offline polyphonic audition and sample peak measurement
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/polyphonic_player.hpp>

#include "wav.hpp"

#include <fstream>
#include <iomanip>
#include <sstream>
#include <string>

namespace {

using namespace grafite::corda;
using app::integer;

std::vector<NoteEvent> read_events(const char* path, const SampleBank& bank)
{
    std::ifstream file(path, std::ios::ate | std::ios::binary);
    if (!file || file.tellg() > 1024 * 1024) {
        throw std::runtime_error("Cannot open sequence or file exceeds 1 MiB");
    }
    file.seekg(0);
    std::vector<NoteEvent> events;
    std::string line, unit;
    std::size_t row = 0;
    int previous = 0;
    while (std::getline(file, line)) {
        ++row;
        std::istringstream input(line.substr(0, line.find('#')));
        std::string time, action, key, value, extra;
        if (!(input >> time)) {
            continue;
        }
        try {
            if (unit.empty()) {
                if ((time != "frames" && time != "ms") || input >> extra) {
                    throw std::invalid_argument("Expected frames or ms");
                }
                unit = time;
                continue;
            }
            const int t = integer(time);
            const int rate = bank.sample_rate();
            if (t < previous || t > (unit == "ms" ? 600000 : rate * 600)) {
                throw std::invalid_argument("Unordered time or beyond ten minutes");
            }
            previous = t;
            NoteEvent event{};
            event.offset = unit == "ms" ? (std::uint64_t(t) * rate + 500) / 1000 : t;
            input >> action;
            if (action == "on" || action == "off") {
                input >> key;
                event.note = integer(key);
                if (!bank.region(event.note, 1)) {
                    throw std::invalid_argument("Note outside bank");
                }
                event.type = EventType::note_off;
                if (action == "on") {
                    input >> value;
                    event.type = EventType::note_on;
                    event.value = integer(value);
                }
            } else if (action == "sustain") {
                input >> value;
                event.type = EventType::sustain;
                event.value = integer(value);
            } else if (action == "cc") {
                input >> key >> value;
                switch (integer(key)) {
                case 64: event.type = EventType::sustain; break;
                case 120: event.type = EventType::all_sound_off; break;
                case 121: event.type = EventType::reset_controllers; break;
                case 123: event.type = EventType::all_notes_off; break;
                default: throw std::invalid_argument("Unsupported controller");
                }
                event.value = integer(value);
            } else if (action == "panic") {
                event.type = EventType::panic;
            } else {
                throw std::invalid_argument("Unknown event");
            }
            if (event.value < 0 || event.value > 127 || input >> extra) {
                throw std::invalid_argument("Invalid MIDI value or extra field");
            }
            if (events.size() == 65535) {
                throw std::invalid_argument("Too many events");
            }
            events.push_back(event);
        } catch (const std::invalid_argument& error) {
            throw std::invalid_argument("Line " + std::to_string(row) + ": " + error.what());
        }
    }
    if (!file.eof() || events.empty()) {
        throw std::runtime_error("Unreadable or empty sequence");
    }
    return events;
}

// Render to the next event boundary. Preserve file order at equal times.
// The last block can contain up to 511 frames of trailing silence.
class Sequence {
public:
    Sequence(PolyphonicPlayer& player, std::span<const NoteEvent> events)
        : player_(player), events_(events)
    {
        player_.reset();
    }

    std::size_t render(std::span<float> left, std::span<float> right)
    {
        while (!events_.empty() && events_.front().offset == frame_) {
            const auto& e = events_.front();
            switch (e.type) {
            case EventType::note_on:
                if (!player_.note_on(e.note, e.value)) {
                    throw std::runtime_error("Rejected note-on");
                }
                break;
            case EventType::note_off: player_.note_off(e.note); break;
            case EventType::sustain: player_.sustain(e.value >= 64); break;
            case EventType::all_sound_off: player_.all_sound_off(); break;
            case EventType::reset_controllers: player_.reset_controllers(); break;
            case EventType::all_notes_off: player_.all_notes_off(); break;
            case EventType::panic:
                steals_ += player_.steals();
                player_.reset();
                break;
            }
            events_ = events_.subspan(1);
        }
        if (events_.empty() && !player_.active()) {
            return 0;
        }
        const auto n = events_.empty() ? left.size()
            : std::min(left.size(), events_.front().offset - frame_);
        player_.render(left.first(n), right.first(n));
        frame_ += n;
        return n;
    }

    std::uint64_t steals() const { return steals_ + player_.steals(); }

private:
    PolyphonicPlayer& player_;
    std::span<const NoteEvent> events_;
    std::size_t frame_{};
    std::uint64_t steals_{};
};

struct Levels {
    std::size_t frames{}, overloads{};
    double peak{}, energy{};
};

Levels measure(Sequence& sequence)
{
    Levels levels;
    std::array<float, 512> left{}, right{};
    while (const auto n = sequence.render(left, right)) {
        levels.frames += n;
        for (std::size_t i = 0; i < n; ++i) {
            for (double sample : {left[i], right[i]}) {
                if (!std::isfinite(sample)) {
                    throw std::runtime_error("Non-finite sequence output");
                }
                levels.peak = std::max(levels.peak, std::abs(sample));
                levels.energy += sample * sample;
                levels.overloads += std::abs(sample) > 1;
            }
        }
    }
    if (!levels.frames) {
        throw std::runtime_error("Sequence has zero duration");
    }
    return levels;
}

}  // namespace

int main(int argc, char** argv)
try {
    if (argc != 5 && argc != 6) {
        std::cerr << "Usage: corda_sequence BANK RATE EVENTS OUTPUT.wav [VOICES]\n";
        return 2;
    }
    const auto rate = integer(argv[2]);
    const int voices = argc == 6 ? integer(argv[5]) : 16;
    auto bank = SampleBank::load(argv[1], rate);
    const auto events = read_events(argv[3], bank);
    PolyphonicPlayer player(std::move(bank), voices);
    Sequence first(player, events);
    const auto levels = measure(first);
    const auto steals = first.steals();
    const double ceiling = std::pow(10.0, -3.0 / 20);
    const double gain = levels.peak > ceiling ? ceiling / levels.peak : 1;
    Sequence second(player, events);
    app::write_wav(argv[4], rate, [&](auto& left, auto& right) {
        const auto n = second.render(left, right);
        for (std::size_t i = 0; i < n; ++i) {
            left[i] *= gain;
            right[i] *= gain;
        }
        return n;
    }, false);
    std::cout << std::setprecision(12)
              << "{\"frames\":" << levels.frames << ",\"steals\":" << steals
              << ",\"peak\":" << levels.peak
              << ",\"rms\":" << std::sqrt(levels.energy / (2 * levels.frames))
              << ",\"overloads\":" << levels.overloads
              << ",\"gain\":" << gain << "}\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
