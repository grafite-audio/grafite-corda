// GRAFITE Corda - Explicit provider and stopped session replacement
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/session.hpp>
#include <grafite/corda/instrument_node.hpp>
#include <grafite/corda/sample_bank.hpp>
#include <grafite/session/session_file.hpp>

#include "peak_limiter.hpp"
#include "meter_sender.hpp"

#include <map>

namespace grafite::corda {
namespace {

void validate_options(std::int64_t channel, std::int64_t voices, double gain)
{
    if (channel < 0 || channel > 15 || voices < 1 || voices > 64 ||
        !(gain >= 0 && gain <= 1)) {
        throw std::invalid_argument("Invalid Corda channel, voice count or gain");
    }
}

}  // namespace

std::vector<std::string> register_provider(
    session::ModuleCatalog& catalog, const std::vector<std::filesystem::path>& banks)
{
    std::map<std::string, std::filesystem::path> assets;
    std::vector<std::string> ids;
    for (const auto& bank : banks) {
        const auto path = std::filesystem::canonical(bank);
        if (!std::filesystem::is_regular_file(path)) {
            throw std::invalid_argument("Expected a regular GBK file");
        }
        auto id = SampleBank::identify(path);
        if (!assets.emplace(id, path).second) {
            throw std::invalid_argument("Duplicate Corda bank identity");
        }
        ids.push_back(std::move(id));
    }
    // The catalog probes the default descriptor before a session selects a
    // bank. The empty ID is inspectable but never resolves to a playable file.
    ModuleDescriptor descriptor{instrument_type, "Corda Instrument", {
        {"bank", std::string{}, {}}, {"channel", std::int64_t{0}, {}},
        {"voices", std::int64_t{16}, {}}, {"gain", 0.05, {}}}};
    auto factory = [assets = std::move(assets)](const ModuleConfig& config) {
        const auto channel = std::get<std::int64_t>(config.at("channel"));
        const auto voices = std::get<std::int64_t>(config.at("voices"));
        const auto gain = std::get<double>(config.at("gain"));
        validate_options(channel, voices, gain);
        const auto& id = std::get<std::string>(config.at("bank"));
        std::filesystem::path path;
        if (!id.empty()) {
            const auto found = assets.find(id);
            if (found == assets.end()) {
                throw std::invalid_argument("Unregistered Corda bank");
            }
            path = found->second;
        }
        return std::make_unique<InstrumentNode>(
            path, static_cast<unsigned>(channel), static_cast<std::size_t>(voices),
            static_cast<float>(gain), id);
    };
    catalog.register_provider({"corda", 1}, {{
        std::move(descriptor), std::move(factory),
        {instrument_type, {1, 0}, {}, {"audio"}, {"midi"}, {}}}, {
        {"corda.peak_limiter", "Corda stereo peak limiter", {}},
        [meter = performance_meter()](const ModuleConfig&) {
            return std::make_unique<PeakLimiter>(meter);
        },
        {"corda.peak_limiter", {1, 0}, {"audio"}, {"audio"}, {}, {}}}});
    return ids;
}

session::SessionDefinition instrument_session(std::string bank_id, ProcessSpec spec,
                                              unsigned channel, std::size_t voices,
                                              double gain)
{
    if (bank_id.empty() || voices > 64) {
        throw std::invalid_argument("Missing bank or invalid voice count");
    }
    validate_options(channel, static_cast<std::int64_t>(voices), gain);
    session::GraphDefinition graph;
    graph.identity = {"instrument", "Corda"};
    graph.modules = {{{"player", "Corda"}, instrument_type, {1, 0},
        {{"bank", std::move(bank_id)}, {"channel", std::int64_t(channel)},
         {"voices", std::int64_t(voices)}, {"gain", gain}}}};
    graph.audio_outputs = {{{"audio", "Stereo"}, 2}};
    graph.event_inputs = {{"midi", "MIDI"}};
    graph.audio_output_connections = {{{"player", "audio"}, "audio"}};
    graph.event_input_connections = {{"midi", {"player", "midi"}}};
    session::SessionDefinition result;
    result.identity = {"corda", "Corda instrument"};
    result.processing = spec;
    result.graphs.push_back(std::move(graph));
    result.audio_outputs = {{{"main", "Stereo"}, {"instrument", "audio"}}};
    result.event_inputs = {{{"midi", "MIDI"}, {"instrument", "midi"},
                            spec.max_events_per_port}};
    return result;
}

session::SessionDefinition performance_session(std::string bank_id, ProcessSpec spec)
{
    auto result = instrument_session(std::move(bank_id), spec, 0, 16, 1.0);
    auto& graph = result.graphs.front();
    graph.modules.push_back({{"volume", "Volume"}, "grafite.gain", {1, 0},
        {{"channels", std::int64_t{2}}, {"initial_gain", 0.5},
         {"smoothing_seconds", 0.010}}});
    graph.modules.push_back({{"limiter", "Peak limiter"}, "corda.peak_limiter", {1, 0}, {}});
    graph.audio_connections = {{{"player", "audio"}, {"volume", "audio"}},
                               {{"volume", "audio"}, {"limiter", "audio"}}};
    graph.audio_output_connections = {{{"limiter", "audio"}, "audio"}};
    graph.event_inputs.push_back({"level", "Output level"});
    graph.event_input_connections.push_back({"level", {"volume", "parameters"}});
    graph.parameters.push_back({"level", {"volume", "parameters"}, "gain"});
    result.event_inputs.push_back({{"level", "Output level"}, {"instrument", "level"},
                                   spec.max_events_per_port});
    return result;
}

void SessionSlot::replace(const session::ModuleCatalog& catalog,
                          session::SessionDefinition definition)
{
    if (entry_ && entry_->built.runtime.host->running()) {
        throw std::logic_error("Stop the session before replacement");
    }
    session::SessionBuilder builder(catalog.registry(), catalog.contracts());
    auto built = builder.build(definition);
    auto next = std::make_unique<Entry>(Entry{std::move(definition), std::move(built)});
    entry_.swap(next);
}

void SessionSlot::replace_bank(const session::ModuleCatalog& catalog,
                               std::string bank_id)
{
    if (!entry_) throw std::logic_error("No Corda session");
    if (bank_id.empty()) throw std::invalid_argument("Missing bank identity");
    auto candidate = entry_->definition;
    session::ModuleDefinition* player = nullptr;
    for (auto& graph : candidate.graphs) {
        for (auto& module : graph.modules) {
            if (module.type != instrument_type) continue;
            if (player) throw std::invalid_argument("Ambiguous Corda instrument");
            player = &module;
        }
    }
    if (!player) throw std::invalid_argument("No Corda instrument");
    player->config.at("bank") = std::move(bank_id);
    replace(catalog, std::move(candidate));
}

void SessionSlot::open(const session::ModuleCatalog& catalog,
                       const std::filesystem::path& path)
{
    replace(catalog, session::load_session(path, catalog.registry()));
}

void SessionSlot::save(const std::filesystem::path& path) const
{
    if (!entry_) throw std::logic_error("No Corda session");
    session::save_session(path, entry_->definition);
}

session::BuiltSession& SessionSlot::current() const
{
    if (!entry_) throw std::logic_error("No Corda session");
    return entry_->built;
}

}  // namespace grafite::corda
