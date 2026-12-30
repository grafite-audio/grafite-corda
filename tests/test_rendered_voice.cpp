// GRAFITE Corda - Render full buffers and check voice state
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/rendered_voice.hpp>

#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace grafite::corda;

namespace {

void check(bool condition, const char* message)
{
    if (!condition) {
        throw std::runtime_error(message);
    }
}

}  // namespace

int main(int argc, char** argv)
try {
    check(argc == 7, "Expected bank, rate, key, velocity, frames and output");
    const int rate = std::stoi(argv[2]);
    const int key = std::stoi(argv[3]);
    const int velocity = std::stoi(argv[4]);
    const std::size_t frames = std::stoull(argv[5]);
    const RenderedBank bank(SampleBank::load(argv[1], rate));
    check(bank.sample_rate() == rate, "Wrong playback rate");
    RenderedVoice voice;
    std::vector<float> left(frames + 29, 1), right(left);
    check(!voice.active() && !voice.render(left, right), "Idle state");
    check(std::all_of(left.begin(), left.end(), [](float v) { return !v; })
          && left == right, "Idle output");
    check(voice.start(bank, key, velocity), "Note rejected");
    check(!voice.start(bank, key, 0) && !voice.active(), "Velocity zero");
    check(!voice.start(bank, 109, velocity), "Out of range");
    check(voice.start(bank, key, velocity), "Restart failed");
    std::fill(left.begin(), left.end(), 1);
    std::fill(right.begin(), right.end(), 1);
    check(voice.render(left, right) == frames && !voice.active(), "EOF");
    for (std::size_t i = frames; i < left.size(); ++i) {
        check(left[i] == 0 && right[i] == 0, "Nonzero tail");
    }

    check(voice.start(bank, key, velocity), "Retrigger failed");
    std::array<float, 1> first{1};
    check(!voice.render(first, {}) && first[0] == 1, "Mismatched buffers");
    check(!voice.render({}, {}) && voice.active(), "Zero-length block");
    std::array<float, 513> a{}, b{};
    check(voice.render(first, std::span(b).first(1)) == 1, "First frame");
    check(voice.start(bank, key, velocity), "Reset failed");
    constexpr std::array<std::size_t, 6> blocks{1, 17, 128, 513, 32, 255};
    for (std::size_t pos = 0, block = 0; pos < frames; ++block) {
        const auto n = std::min(frames - pos, blocks[block % blocks.size()]);
        check(voice.active(), "Premature end");
        check(voice.render(std::span(a).first(n), std::span(b).first(n)) == n,
              "Wrong frame count");
        check(std::equal(a.begin(), a.begin() + n, left.begin() + pos) &&
              std::equal(b.begin(), b.begin() + n, right.begin() + pos),
              "Block partition changed samples");
        pos += n;
    }
    check(!voice.active(), "Still active at exact end");
    check(voice.start(bank, key, velocity), "Cannot start after end");
    voice.stop();
    check(!voice.active() && !voice.render(a, b), "Stop failed");
    std::ofstream out(argv[6], std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.write(reinterpret_cast<const char*>(left.data()), frames * sizeof(float));
    out.write(reinterpret_cast<const char*>(right.data()), frames * sizeof(float));
    out.close();
    return 0;
} catch (const BankFormatError& e) {
    std::cerr << e.what() << '\n';
    return 1;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 2;
}
