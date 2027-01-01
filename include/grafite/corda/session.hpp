// GRAFITE Corda - Setup-only GRAFITE session integration
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <grafite/session/module_catalog.hpp>
#include <grafite/session/session_definition.hpp>

#include <filesystem>
#include <memory>
#include <string>
#include <vector>

namespace grafite::corda {

inline constexpr char instrument_type[] = "corda.instrument";

/// Register an application-provided list of trusted bank files. Returns their
/// portable manifest IDs in input order. No paths are accepted from session JSON.
[[nodiscard]] std::vector<std::string> register_provider(
    session::ModuleCatalog& catalog, const std::vector<std::filesystem::path>& banks);

/// Create the standard MIDI-in, stereo-out instrument graph.
[[nodiscard]] session::SessionDefinition instrument_session(
    std::string bank_id, ProcessSpec spec, unsigned channel = 0,
    std::size_t voices = 16, double gain = 0.05);

/// Browser performance graph. Requires the host built-in provider.
[[nodiscard]] session::SessionDefinition performance_session(
    std::string bank_id, ProcessSpec spec);

/// Control owner only. Quiesce producers and destroy driver bindings before
/// replacement. A successful replacement invalidates borrowed runtime handles.
class SessionSlot {
public:
    void replace(const session::ModuleCatalog& catalog, session::SessionDefinition definition);
    /// Rebuild a stopped, single-instrument session with a registered bank.
    /// Preserve the source definition and runtime on failure.
    void replace_bank(const session::ModuleCatalog& catalog, std::string bank_id);
    void open(const session::ModuleCatalog& catalog, const std::filesystem::path& path);
    void save(const std::filesystem::path& path) const;
    [[nodiscard]] session::BuiltSession& current() const;

private:
    struct Entry {
        session::SessionDefinition definition;
        session::BuiltSession built;
    };
    std::unique_ptr<Entry> entry_;
};

}  // namespace grafite::corda
