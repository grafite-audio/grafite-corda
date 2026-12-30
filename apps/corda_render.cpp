// GRAFITE Corda - Offline single-note audition
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/rendered_voice.hpp>
#include <grafite/corda/impulse_voice.hpp>

#include "wav.hpp"

int main(int argc, char** argv)
try {
    using namespace grafite::corda;
    using namespace grafite::corda::app;
    if (argc != 6) {
        std::cerr << "Usage: corda_render BANK RATE NOTE VELOCITY OUTPUT.wav\n";
        return 2;
    }
    const int rate = integer(argv[2]);
    auto source = SampleBank::load(argv[1], rate);
    const int note = integer(argv[3]);
    const int velocity = integer(argv[4]);
    if (source.content() == BankContent::final_audio) {
        const RenderedBank bank(std::move(source));
        RenderedVoice voice;
        if (!voice.start(bank, note, velocity)) {
            throw std::invalid_argument("No matching note or velocity");
        }
        write_wav(argv[5], rate, [&](auto& left, auto& right) {
            return voice.render(left, right);
        });
    } else {
        const PreparedStrike strike(source, note, velocity);
        ModalBoard board(source);
        ImpulseVoice voice;
        voice.start(strike);
        write_wav(argv[5], rate, [&](auto& left, auto& right) {
            if (!voice.active()) {
                return board.drain(left, right);
            }
            std::array<double, 512> mix{};
            const auto n = voice.add(mix);
            board.process(std::span(mix).first(n), std::span(left).first(n),
                          std::span(right).first(n));
            return n;
        });
    }
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
