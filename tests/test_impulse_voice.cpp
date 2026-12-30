// GRAFITE Corda - Staged physical playback comparison
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/impulse_voice.hpp>

#include <algorithm>
#include <fstream>
#include <iostream>
#include <string>

using namespace grafite::corda;

namespace {

void check(bool valid)
{
    if (!valid) {
        throw std::runtime_error("Impulse voice state mismatch");
    }
}

}  // namespace

int main(int argc, char** argv)
try {
    check(argc == 7);
    const auto bank = SampleBank::load(argv[1], std::stoi(argv[2]));
    const PreparedStrike strike(bank, std::stoi(argv[3]), std::stoi(argv[4]));
    const auto block = std::stoul(argv[5]);
    check(block > 0);
    ImpulseVoice voice;
    ModalBoard board(bank);
    voice.start(strike);
    std::vector<double> mix(strike.frames());
    std::vector<float> l(mix.size()), r(mix.size());
    check(!voice.add({}) && voice.active());
    for (std::size_t i = 0; i < mix.size(); i += block) {
        const auto n = std::min(block, mix.size() - i);
        const auto input = std::span(mix).subspan(i, n);
        check(voice.add(input) == n);
        check(board.process(input, std::span(l).subspan(i, n),
                            std::span(r).subspan(i, n)));
    }
    check(!voice.active() && !voice.add(mix));
    const auto tail = board.remaining();
    check((tail == 0) == bank.modes().empty());
    l.resize(mix.size() + tail + 1, 1);
    r.resize(l.size(), 1);
    for (std::size_t i = mix.size(); i < l.size(); i += block) {
        const auto n = std::min(block, l.size() - i);
        check(board.drain(std::span(l).subspan(i, n),
                          std::span(r).subspan(i, n)) == std::min(n, l.size() - i - 1));
    }
    check(!board.remaining() && !l.back() && !r.back());
    l.pop_back();
    r.pop_back();

    std::array<double, 64> sum{};
    ImpulseVoice other;
    voice.start(strike);
    other.start(strike);
    const auto count = voice.add(sum);
    check(other.add(sum) == count);
    for (std::size_t i = 0; i < count; ++i) {
        check(sum[i] == 2 * mix[i]);
    }
    voice.stop();
    check(!voice.active() && !voice.add(sum));
    std::array<float, 64> a{}, b{};
    check(!board.process(sum, {}, b) && !board.remaining());
    check(board.process(sum, a, b));
    board.reset();
    check(!board.remaining());
    sum.fill(0);
    check(board.process(sum, a, b));
    check(a == std::array<float, 64>{} && a == b);

    std::ofstream out(argv[6], std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    auto write = [&](const auto& data) {
        out.write(reinterpret_cast<const char*>(data.data()),
                  data.size() * sizeof(data[0]));
    };
    write(strike.excitation());
    write(strike.bridge());
    write(mix);
    write(l);
    write(r);
    out.close();
    std::cout << strike.excitation().size() << ' ' << strike.bridge().size()
              << ' ' << mix.size() << ' ' << l.size() << '\n';
    return 0;
} catch (const BankFormatError& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
