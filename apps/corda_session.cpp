// GRAFITE Corda - Create, rebind and check offline instrument sessions
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/session.hpp>

#include <grafite/session/builtin_catalog.hpp>

#include <charconv>
#include <iostream>

int main(int argc, char** argv)
try {
    using namespace grafite;
    const std::string_view command = argc > 1 ? argv[1] : "";
    const bool performance = command == "performance";
    const bool create = (command == "create" || performance) && argc == 5;
    const bool rebind = command == "rebind" && argc == 6;
    if (!create && !rebind && !(command == "check" && argc >= 4)) {
        throw std::invalid_argument(
            "Usage: corda_session create|performance SESSION BANK RATE | "
            "check SESSION BANK [BANK...] | rebind SOURCE OUTPUT CURRENT_BANK NEW_BANK");
    }
    const std::filesystem::path target = argv[rebind ? 3 : 2];
    if ((create || rebind) && std::filesystem::exists(std::filesystem::symlink_status(target))) {
        throw std::invalid_argument("Session target already exists");
    }
    session::ModuleCatalog source;
    session::ModuleCatalog catalog;
    session::register_builtin_provider(catalog);
    corda::SessionSlot slot;
    std::vector<std::filesystem::path> paths;
    for (int i = rebind ? 5 : 3; i < (create ? 4 : argc); ++i) {
        paths.emplace_back(argv[i]);
    }
    const auto ids = corda::register_provider(catalog, paths);
    if (rebind) {
        // Resolve the original against the current bank alone. A reversed
        // pair of arguments must never silently select the wrong source.
        session::register_builtin_provider(source);
        const auto original = corda::register_provider(source, {argv[4]});
        if (original.front() == ids.front()) {
            throw std::invalid_argument("Replacement has the same bank identity");
        }
        slot.open(source, argv[2]);
        slot.replace_bank(catalog, ids.front());
        slot.save(target);
    } else if (create) {
        const std::string_view text = argv[4];
        int rate{};
        const auto end = text.data() + text.size();
        const auto parsed = std::from_chars(text.data(), end, rate);
        if (parsed.ec != std::errc{} || parsed.ptr != end) {
            throw std::invalid_argument("Expected an integer sample rate");
        }
        const ProcessSpec spec{double(rate), 512, 256};
        slot.replace(catalog, performance ? corda::performance_session(ids.front(), spec)
                                          : corda::instrument_session(ids.front(), spec));
        slot.save(target);
    } else {
        slot.open(catalog, target);
    }
    std::cout << "Prepared session at " << slot.current().resolved.processing.sample_rate
              << " Hz\n";
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
