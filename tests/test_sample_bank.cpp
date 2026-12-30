// GRAFITE Corda - Cross-language GBK test driver
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/sample_bank.hpp>

#include <fstream>
#include <iomanip>
#include <iostream>
#include <string>

using namespace grafite::corda;

int main(int argc, char** argv)
try {
    if (argc != 5) {
        return 2;
    }
    const auto bank = SampleBank::load(argv[1], std::stoi(argv[2]),
                                       std::stoull(argv[3]));
    std::ofstream out(argv[4], std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    const auto regions = bank.regions();
    if (bank.region(20, 1) || bank.region(109, 127) ||
        bank.region(60, 0) || bank.region(60, 128)) {
        return 3;
    }
    std::cout << bank.engine() << ' ' << bank.sample_rate() << ' '
              << (bank.content() == BankContent::string_impulse) << ' '
              << bank.modes().size() << '\n' << std::setprecision(17);
    for (const auto& m : bank.modes()) {
        std::cout << m.frequency << ' ' << m.q << ' ' << m.g << ' '
                  << m.a1 << ' ' << m.a2 << ' ' << m.gain[0] << ' '
                  << m.gain[1] << '\n';
    }
    for (int note = 21; note <= 108; ++note) {
        for (int velocity = 1; velocity <= 127; ++velocity) {
            const auto* region = bank.region(note, velocity);
            std::cout << (region ? region - regions.data() : -1) << ' ';
        }
    }
    std::cout << '\n';
    for (const auto& region : regions) {
        if (!region.channel(region.channels).empty() ||
            region.sample(0, region.frames) != 0) {
            return 4;
        }
        std::cout << region.root_note << ' ' << region.root_frequency << ' '
                  << region.frames << ' ' << region.channels << ' '
                  << region.gain << ' ' << region.force << '\n';
        for (std::size_t c = 0; c < region.channels; ++c) {
            const auto raw = region.channel(c);
            out.write(reinterpret_cast<const char*>(raw.data()), raw.size_bytes());
            std::vector<float> gained(region.frames);
            for (std::size_t i = 0; i < region.frames; ++i) {
                gained[i] = region.sample(c, i);
            }
            out.write(reinterpret_cast<const char*>(gained.data()),
                      gained.size() * sizeof(float));
        }
    }
    out.close();
    return 0;
} catch (const BankFormatError& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
