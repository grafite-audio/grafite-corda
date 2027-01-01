// GRAFITE Corda - Provider, session round trip and stopped replacement
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/session.hpp>
#include <grafite/corda/polyphonic_player.hpp>
#include <grafite/event/midi_event.hpp>
#include <grafite/session/builtin_catalog.hpp>
#include <grafite/session/session_file.hpp>

#include <algorithm>
#include <fstream>
#include <iostream>

namespace {
using namespace grafite;
using namespace grafite::corda;

void check(bool ok, const char* message)
{
    if (!ok) throw std::runtime_error(message);
}

template<class F>
void reject(F f)
{
    try {
        f();
    } catch (const std::exception&) {
        return;
    }
    throw std::runtime_error("Expected failure");
}

struct Driver {
    void start() {}
    void stop() {}
};

using Audio = std::array<float, 1024>;

Audio render(SessionSlot& slot, const session::ModuleCatalog& catalog,
             const session::SessionDefinition& next)
{
    auto& runtime = slot.current().runtime;
    auto& queue = *runtime.event_queues.at("midi");
    using event::MidiEvent;
    check(queue.submit(0, MidiEvent::make(0, 0x90, 60, 127)) ==
          event::SubmitResult::accepted, "Wrong-channel submission");
    check(queue.submit(21, MidiEvent::make(0, 0x92, 60, 76)) ==
          event::SubmitResult::accepted, "Note submission");
    auto& host = *runtime.host;
    runtime::RuntimeSession<Driver> run(host, std::make_unique<Driver>());
    run.start();
    reject([&] { slot.replace(catalog, next); });
    reject([&] {
        slot.replace_bank(catalog, std::get<std::string>(
            next.graphs.front().modules.front().config.at("bank")));
    });
    Audio result{};
    std::array<AudioBufferView, 1> outputs{AudioBufferView(result.data(), 2, 512, 512)};
    host.processor().process({}, outputs, 512);
    run.stop();
    check(host.stopped_frame_position() == 512, "Runtime did not advance");
    return result;
}

void test(const std::filesystem::path& bank, const std::filesystem::path& other,
          const std::filesystem::path& file)
{
    session::ModuleCatalog catalog;
    session::register_builtin_provider(catalog);
    reject([&] { (void)register_provider(catalog, {bank, bank}); });
    check(!catalog.find_provider("corda"), "Partial registration");
    const auto ids = register_provider(catalog, {bank, other});
    check(catalog.provider_for(instrument_type)->id == "corda" &&
          catalog.registry().find("grafite.gain"), "Catalog composition");
    reject([&] { (void)register_provider(catalog, {bank}); });
    // Check telemetry against samples leaving the actual Performance graph.
    const auto performance = performance_session(ids[0], {48000, 512, 64});
    SessionSlot audition;
    audition.replace(catalog, performance);
    const auto samples = render(audition, catalog, performance);
    for (std::size_t channel = 0; channel < 2; ++channel) {
        float maximum = 0;
        for (std::size_t i = 0; i < 512; ++i) {
            maximum = std::max(maximum, std::abs(samples[512 * channel + i]));
        }
        check(maximum > 0, "Empty performance channel");
        std::cout << maximum << " ";
    }
    auto definition = instrument_session(ids[0], {48000, 512, 64}, 2, 4, 0.25);
    SessionSlot slot;
    reject([&] { (void)slot.current(); });
    reject([&] { slot.replace_bank(catalog, ids[1]); });
    slot.replace(catalog, definition);
    slot.save(file);
    const auto first = render(slot, catalog, definition);
    PolyphonicPlayer player(SampleBank::load(bank, 48000), 4);
    Audio reference{};
    const std::array events{NoteEvent{21, EventType::note_on, 60, 76}};
    check(player.render(std::span(reference).first(512), std::span(reference).last(512),
                        events), "Reference render");
    for (auto& sample : reference) sample *= 0.25f;
    check(*std::max_element(reference.begin(), reference.end()) > 0 &&
          first == reference, "Session output differs from standalone");
    const auto moved = bank.parent_path() / "moved.gbk";
    std::filesystem::rename(bank, moved);
    session::ModuleCatalog relocated;
    const auto reversed = register_provider(relocated, {other, moved});
    check(reversed[1] == ids[0], "Relocation changed identity");
    slot.open(relocated, file);
    auto* retained = &slot.current();
    const auto broken = file.parent_path() / "broken.json";
    std::ofstream(broken) << "{";
    reject([&] { slot.open(relocated, broken); });
    auto mismatched = definition;
    mismatched.processing.sample_rate = 44100;
    reject([&] { slot.replace(relocated, mismatched); });
    auto missing = definition;
    missing.graphs.front().modules.front().config.erase("bank");
    reject([&] { slot.replace(relocated, missing); });
    auto invalid = definition;
    auto& module = invalid.graphs.front().modules.front();
    module.contract_version = {1, 1};
    reject([&] { slot.replace(relocated, invalid); });
    module.contract_version = {1, 0};
    for (const auto& [key, value] : ModuleConfig{
             {"channel", std::int64_t{16}}, {"voices", std::int64_t{-1}},
             {"gain", 1.1}, {"bank", moved.string()}}) {
        auto bad = definition;
        bad.graphs.front().modules.front().config[key] = value;
        reject([&] { slot.replace(relocated, bad); });
    }
    reject([&] { slot.open(catalog, file); });
    std::filesystem::copy_file(other, moved, std::filesystem::copy_options::overwrite_existing);
    reject([&] { slot.open(relocated, file); });
    reject([&] { slot.replace_bank(relocated, "unregistered"); });
    reject([&] { slot.replace_bank(relocated, ids[0]); });
    check(&slot.current() == retained, "Replacement discarded previous session");
    check(render(slot, relocated, definition) == first, "Rollback or round trip failed");
    auto changed = instrument_session(ids[1], {48000, 512, 64}, 2, 4, 0.25);
    slot.replace_bank(relocated, ids[1]);
    const auto second = render(slot, relocated, changed);
    check(second != first, "New bank ignored");
    const auto saved = file.parent_path() / "changed.json";
    slot.save(saved);
    SessionSlot reopened;
    reopened.open(relocated, saved);
    check(render(reopened, relocated, changed) == second, "New bank not persisted");
    PolyphonicPlayer guitar(SampleBank::load(other, 48000), 4);
    check(guitar.render(std::span(reference).first(512), std::span(reference).last(512),
                        events), "Replacement reference render");
    for (auto& sample : reference) sample *= 0.25f;
    check(second == reference, "Replacement changed channel, timing or gain");
}
}  // namespace

int main(int argc, char** argv)
try {
    check(argc == 4, "Expected two impulse banks and a session path");
    test(argv[1], argv[2], argv[3]);
    return 0;
} catch (const std::exception& error) {
    std::cerr << error.what() << '\n';
    return 1;
}
