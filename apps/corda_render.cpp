// GRAFITE Corda - Offline single-note audition
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/rendered_voice.hpp>

#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <limits>
#include <memory>
#include <stdexcept>
#include <string_view>

namespace {

int integer(std::string_view text)
{
    int result = 0;
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        throw std::invalid_argument("Expected a decimal integer");
    }
    return result;
}

void put(std::FILE* file, std::uint32_t value, int bytes)
{
    for (int i = 0; i < bytes; ++i) {
        std::fputc(static_cast<int>(value & 255), file);
        value >>= 8;
    }
}

void header(std::FILE* file, int rate, std::uint32_t bytes)
{
    std::fputs("RIFF", file);
    put(file, 36 + bytes, 4);
    std::fputs("WAVEfmt ", file);
    put(file, 16, 4);
    put(file, 1, 2);  // Linear PCM
    put(file, 2, 2);
    put(file, rate, 4);
    put(file, 4 * rate, 4);
    put(file, 4, 2);
    put(file, 16, 2);
    std::fputs("data", file);
    put(file, bytes, 4);
}

}  // namespace

int main(int argc, char** argv)
try {
    using namespace grafite::corda;
    if (argc != 6) {
        std::cerr << "Usage: corda_render BANK RATE NOTE VELOCITY OUTPUT.wav\n";
        return 2;
    }
    const int rate = integer(argv[2]);
    const RenderedBank bank(SampleBank::load(argv[1], rate));
    RenderedVoice voice;
    if (!voice.start(bank, integer(argv[3]), integer(argv[4]))) {
        throw std::invalid_argument("No matching note or velocity");
    }
    using File = std::unique_ptr<std::FILE, decltype(&std::fclose)>;
    File out(std::fopen(argv[5], "wbx"), &std::fclose);
    if (!out) {
        throw std::runtime_error("Cannot create output. Choose a new writable path");
    }
    try {
        header(out.get(), rate, 0);
        std::array<float, 512> left{}, right{};
        std::uint32_t bytes = 0;
        std::size_t clipped = 0;
        while (voice.active()) {
            const auto count = voice.render(left, right);
            if (count > (std::numeric_limits<std::uint32_t>::max() - 36 - bytes) / 4) {
                throw std::runtime_error("Output exceeds RIFF size limit");
            }
            for (std::size_t i = 0; i < count; ++i) {
                for (float value : {left[i], right[i]}) {
                    clipped += std::abs(value) > 1.0f;
                    const auto pcm = std::lround(32767.0 * std::clamp(value, -1.0f, 1.0f));
                    put(out.get(), static_cast<std::uint16_t>(pcm), 2);
                }
            }
            bytes += static_cast<std::uint32_t>(4 * count);
        }
        if (std::ferror(out.get()) || std::fseek(out.get(), 0, SEEK_SET)) {
            throw std::runtime_error("Cannot write WAV samples");
        }
        header(out.get(), rate, bytes);
        if (std::ferror(out.get()) || std::fclose(out.release())) {
            throw std::runtime_error("Cannot finalize WAV file");
        }
        std::cout << bytes / 4 << " frames, " << clipped << " clipped samples\n";
    } catch (...) {
        out.reset();
        std::remove(argv[5]);
        throw;
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
