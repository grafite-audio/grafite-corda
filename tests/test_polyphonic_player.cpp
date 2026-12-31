// GRAFITE Corda - Voice lifecycle, timing and allocation checks
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/polyphonic_player.hpp>

#include <algorithm>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <new>
#include <string>

namespace {
bool tracking = false;
std::size_t allocations = 0;
std::size_t frees = 0;
}

void* operator new(std::size_t size)
{
    allocations += tracking;
    if (void* p = std::malloc(size ? size : 1)) {
        return p;
    }
    throw std::bad_alloc();
}

void operator delete(void* ptr) noexcept
{
    frees += tracking;
    std::free(ptr);
}

void* operator new[](std::size_t size) { return ::operator new(size); }
void operator delete[](void* p) noexcept { ::operator delete(p); }
void operator delete(void* p, std::size_t) noexcept { ::operator delete(p); }
void operator delete[](void* p, std::size_t) noexcept { ::operator delete(p); }

namespace {
using namespace grafite::corda;

void check(bool condition, const char* message)
{
    if (!condition) {
        throw std::runtime_error(message);
    }
}

using E = EventType;
constexpr std::array events{
    NoteEvent{13, E::note_on, 60, 32}, NoteEvent{45, E::note_on, 61, 110},
    NoteEvent{128, E::sustain, 0, 64}, NoteEvent{128, E::note_off, 60},
    NoteEvent{512, E::sustain, 0, 63}, NoteEvent{790, E::note_on, 61, 0}
};

void lifecycle(PolyphonicPlayer& player)
{
    std::array<float, 128> l{}, r{};
    check(!player.active() && !player.note_on(20, 1), "Idle state");
    check(player.note_on(60, 1) && player.note_on(61, 127), "Full range");
    check(!player.note_on(62, 128) && !player.note_on(100, 64), "Invalid note");
    check(player.render(l, r), "Initial block");
    player.note_off(61);
    check(player.note_on(62, 60) && player.held(60) && player.held(62),
          "Prefer releasing over held");
    player.sustain(true);
    player.note_off(62);
    check(!player.held(62) && player.active_voices() == 2, "Sustained");
    check(player.note_on(61, 100) && player.held(60), "Prefer sustained");
    check(player.note_on(62, 80) && !player.held(60), "Steal oldest held");
    check(player.note_on(62, 80) && player.steals() == 3, "Retrigger");
    check(player.active_voices() == 2, "Capacity");
    player.note_off(62);
    check(player.held(62), "Old release damped a retrigger");
    player.note_off(60);
    check(player.held(61) && player.held(62), "Late release");
    check(player.render(l, r), "Steal fade");
    player.note_off(62);
    check(!player.held(62), "Last release failed");
    player.reset();
    check(player.note_on(61, 96) && player.note_on(60, 96), "Fill pool");
    check(player.note_on(62, 96) && !player.held(61), "Steal held key");
    check(player.note_on(61, 110), "Reassign key");
    player.note_off(61);
    check(player.held(61), "Release of stolen note hit a new attack");
    l.fill(1);
    const std::array bad{NoteEvent{10, E::panic}, NoteEvent{9, E::note_off, 61}};
    check(!player.render(l, r, bad) && player.held(61) && l[0] == 1,
          "Event rejection must be atomic");
    check(!player.render(l, {}) && player.render({}, {}), "Buffer sizes");
    const std::array panic{NoteEvent{7, E::panic}};
    check(player.render(l, r, panic) && !player.active(), "Panic");
    check(std::all_of(l.begin() + 7, l.end(), [](float x) { return x == 0; }),
          "Panic offset");
}

void controllers(PolyphonicPlayer& player)
{
    std::array<float, 128> l{}, r{};
    player.reset();
    constexpr std::array sequence{
        NoteEvent{0, E::sustain, 0, 127}, NoteEvent{0, E::note_on, 60, 80},
        NoteEvent{4, E::note_on, 60, 90}, NoteEvent{8, E::all_notes_off},
        NoteEvent{8, E::note_on, 60, 100}, NoteEvent{12, E::note_off, 60},
        NoteEvent{24, E::note_on, 61, 110}, NoteEvent{32, E::reset_controllers}
    };
    check(player.render(l, r, sequence), "Controller block");
    check(!player.held(60) && player.held(61), "Key history and controller reset");
    check(player.note_on(62, 90), "Fill occupied pool");
    const auto steals = player.steals();
    check(steals == 1, "Expected one cross-key steal");
    const std::array stop{NoteEvent{45, E::all_sound_off}};
    check(player.render(l, r, stop) && !player.active(), "CC120 clears board");
    check(player.steals() == steals, "CC120 changed statistics");
    for (std::size_t i = 45; i < l.size(); ++i) {
        check(l[i] == 0 && r[i] == 0, "CC120 offset");
    }
    check(player.note_on(61, 70), "Restart after CC120");
    player.note_off(61);
    check(!player.held(61), "CC120 retained pending key");
    player.reset();
}

void partitioned(PolyphonicPlayer& player, std::span<float> l, std::span<float> r)
{
    player.reset();
    constexpr std::array<std::size_t, 5> sizes{13, 1, 257, 32, 513};
    std::size_t pos = 0, cursor = 0, step = 0;
    while (pos < l.size()) {
        const auto n = std::min(sizes[step++ % sizes.size()], l.size() - pos);
        std::array<NoteEvent, events.size()> local{};
        std::size_t count = 0;
        while (cursor < events.size() && events[cursor].offset < pos + n) {
            local[count] = events[cursor++];
            local[count++].offset -= pos;
        }
        check(player.render(l.subspan(pos, n), r.subspan(pos, n),
                            std::span(local).first(count)), "Partition");
        pos += n;
    }
}

}  // namespace

int main(int argc, char** argv)
try {
    check(argc == 4, "Expected bank, output and frame count");
    const auto bank = SampleBank::load(argv[1], 48000);
    try {
        PolyphonicPlayer tiny(bank, 2, 1);
        check(false, "Budget ignored");
    } catch (const BankFormatError&) {
    }
    PolyphonicPlayer player(bank, 2);
    const auto frames = std::stoul(argv[3]);
    std::vector<float> l(frames), r(frames), a(frames), b(frames);
    tracking = true;
    lifecycle(player);
    controllers(player);
    check(player.render(l, r, events), "Single block");
    partitioned(player, a, b);
    check(a == l && b == r, "Block partition changed samples");
    player.reset();
    check(player.note_on(62, 90), "Start held key");
    check(player.render(a, b) && !player.held(62) && !player.active_voices(),
          "Natural completion");
    check(player.active() == !bank.modes().empty(), "Board outlives voice");
    check(player.note_on(62, 90), "Restart after natural completion");
    player.note_off(62);
    check(player.held(62), "Late natural release hit the next note");
    player.note_off(62);
    check(!player.held(62), "Natural release history");
    check(player.render(a, b), "Finish second note");
    for (int i = 0; i < 32 && player.active(); ++i) {
        check(player.render(a, b), "Drain");
    }
    check(!player.active(), "Tail did not finish");
    tracking = false;
    check(!allocations && !frees, "Heap activity during processing");
    std::ofstream out(argv[2], std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.write(reinterpret_cast<const char*>(l.data()), l.size() * sizeof(float));
    out.write(reinterpret_cast<const char*>(r.data()), r.size() * sizeof(float));
    out.close();
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
