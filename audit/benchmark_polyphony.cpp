// GRAFITE Corda - Offline timing probe for the C5 fixture banks
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/polyphonic_player.hpp>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <string>
#include <utility>
#if defined(__APPLE__) || defined(__linux__)
#include <sys/resource.h>
#endif

using namespace grafite::corda;
using Clock = std::chrono::steady_clock;

namespace {

double elapsed_us(Clock::time_point start)
{
    return std::chrono::duration<double, std::micro>(Clock::now() - start).count();
}

long peak_rss()
{
#if defined(__APPLE__) || defined(__linux__)
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) == 0) {
#ifdef __APPLE__
        return usage.ru_maxrss;
#else
        return usage.ru_maxrss * 1024;
#endif
    }
#endif
    return -1;
}

}  // namespace

int main(int argc, char** argv)
try {
    if (argc != 3) {
        return 2;
    }
    const int rate = std::stoi(argv[2]);
    auto bank = SampleBank::load(argv[1], rate);
    const auto start = Clock::now();
    PolyphonicPlayer player(std::move(bank));
    const auto preparation = elapsed_us(start);
    std::array<float, 128> left{}, right{};
    const double budget = left.size() * 1e6 / rate;
    for (int first : {21, 60}) {
        for (int scenario : {1, 8, 16, -16}) {
            const bool retrigger = scenario < 0;
            const int voices = std::abs(scenario);
            std::array<double, 512> times{};
            double peak = 0;
            for (std::size_t i = 0; i < times.size(); ++i) {
                if (i % 128 == 0) {
                    player.reset();
                }
                const auto tick = Clock::now();
                if (i % (retrigger ? 8 : 128) == 0) {
                    for (int j = 0; j < voices; ++j) {
                        if (!player.note_on(first + j, retrigger ? 1 : 32 + j * 6)) {
                            return 3;
                        }
                    }
                }
                player.render(left, right);
                times[i] = elapsed_us(tick);
                for (std::size_t k = 0; k < left.size(); ++k) {
                    if (!std::isfinite(left[k]) || !std::isfinite(right[k])) {
                        return 4;
                    }
                    peak = std::max(peak, std::abs(static_cast<double>(left[k])));
                }
            }
            if (!(peak > 0) || !std::isfinite(peak)) {
                return 4;
            }
            std::sort(times.begin(), times.end());
            std::cout << rate << ',' << first << ',' << voices << ','
                      << (retrigger ? "retrigger" : "chord") << ','
                      << preparation / 1000 << ','
                      << player.cache_bytes() << ',' << peak_rss() << ',' << budget
                      << ',' << times[255] << ',' << times[506] << ',' << times.back()
                      << ',' << (times.end() - std::upper_bound(times.begin(), times.end(),
                                                                budget)) << '\n';
        }
    }
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
