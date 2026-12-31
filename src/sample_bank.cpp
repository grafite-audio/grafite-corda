// GRAFITE Corda - Offline GBK preparation
// SPDX-License-Identifier: LGPL-2.1-only

#include <grafite/corda/sample_bank.hpp>

#include <algorithm>
#include <bit>
#include <cmath>
#include <fstream>
#include <limits>
#include <set>
#include <string_view>

#include <openssl/evp.h>
#include <simdjson.h>

namespace grafite::corda {
namespace {

using Json = simdjson::dom::element;
using View = std::string_view;

static_assert(sizeof(float) == 4 && std::numeric_limits<float>::is_iec559);
constexpr std::uint64_t max_metadata = 8 * 1024 * 1024;

void require(bool valid, const char* message)
{
    if (!valid) {
        throw BankFormatError(message);
    }
}

void read_at(std::ifstream& file, std::uint64_t offset, void* data,
             std::size_t bytes)
{
    file.seekg(static_cast<std::streamoff>(offset));
    file.read(static_cast<char*>(data), static_cast<std::streamsize>(bytes));
    require(file.good(), "Cannot read complete GBK data");
}

std::uint64_t little_endian(const unsigned char* bytes, int count)
{
    std::uint64_t result = 0;
    while (count > 0) {
        result = (result << 8) | bytes[--count];
    }
    return result;
}

void validate_json(Json value, unsigned depth = 0)
{
    require(depth <= 32, "GBK metadata too deeply nested");
    if (value.is_object()) {
        std::set<View> names;
        const auto object = value.get_object().value();
        for (auto field : object) {
            require(names.insert(field.key).second, "Duplicate JSON field");
            validate_json(field.value, depth + 1);
        }
    } else if (value.is_array()) {
        const auto array = value.get_array().value();
        for (auto item : array) {
            validate_json(item, depth + 1);
        }
    }
}

double number(Json value)
{
    const double result = value.get_double().value();
    require(std::isfinite(result), "Non-finite bank parameter");
    return result;
}

ExcitationSettings read_excitation(Json params)
{
    ExcitationSettings settings;
    // Legacy aliases are accepted only at the configuration boundary.
    const auto object = params.get_object().value();
    auto field = [&](View name, View legacy, auto assign) {
        bool found = false;
        for (auto item : object) {
            if (item.key == name || item.key == legacy) {
                require(!found, "Duplicate excitation parameter");
                found = true;
                assign(item.value);
            }
        }
    };
    field("excitation_type", "ecc_tipo", [&](Json value) {
        const View type = value.get_string().value();
        if (type == "hammer" || type == "martelletto") {
            settings.type = ExcitationType::hammer;
        } else if (type == "pick" || type == "plettro") {
            settings.type = ExcitationType::pick;
        } else {
            require(type == "impulse" || type == "impulso", "Invalid excitation");
            settings.type = ExcitationType::impulse;
        }
    });
    auto read = [&](View key, View legacy, double& target, double lo, double hi) {
        field(key, legacy, [&](Json item) {
            target = number(item);
            require(target >= lo && target <= hi, "Invalid excitation setting");
        });
    };
    read("bass_contact", "contatto_bassi", settings.bass_contact, 0.2, 12);
    read("treble_contact", "contatto_acuti", settings.treble_contact, 0.05, 4);
    read("shape", "forma", settings.shape, 0.5, 4);
    read("dynamics", "dinamica", settings.dynamics, 1, 4);
    read("cutoff", "taglio", settings.cutoff, 200, 20000);
    read("a4", "la4", settings.a4, 400, 480);
    read("release", "rilascio", settings.release, 0.03, 5);
    field("undamped_from", "senza_smorzatore", [&](Json item) {
        const double key = number(item);
        require(key >= 60 && key <= 109 && key == std::floor(key),
                "Invalid undamped key");
        settings.undamped_from = static_cast<int>(key);
    });
    return settings;
}

int integer(Json value, int lower, int upper)
{
    const auto result = value.get_int64().value();
    require(result >= lower && result <= upper, "Integer outside bank limits");
    return static_cast<int>(result);
}

std::array<int, 2> interval(Json value, int lower, int upper)
{
    const auto pair = value.get_array().value();
    require(pair.size() == 2, "Invalid region interval");
    const int first = integer(pair.at(0), lower, upper);
    return {first, integer(pair.at(1), first, upper)};
}

std::vector<BoardMode> read_modes(Json body, int rate)
{
    const View type = body["type"].get_string().value();
    const auto modes = body["modes"].get_array().value();
    require((type == "none" && modes.size() == 0) ||
            (type == "modal" && modes.size() > 0 && modes.size() <= 4096),
            "Invalid soundboard description");
    std::vector<BoardMode> result;
    for (Json mode : modes) {
        const auto gains = mode["gain"].get_array().value();
        require(gains.size() == 2, "Expected stereo radiation weights");
        BoardMode m{number(mode["frequency"]), number(mode["q"]),
                    number(mode["g"]), number(mode["a1"]), number(mode["a2"]),
                    {number(gains.at(0)), number(gains.at(1))}};
        // Strict second-order Schur conditions for 1 + a1 z^-1 + a2 z^-2.
        require(m.frequency > 0 && m.frequency < rate / 2 && m.q > 0 &&
                m.g > 0 && std::abs(m.a2) < 1 &&
                std::abs(m.a1) < 1 + m.a2, "Invalid or unstable board mode");
        constexpr double limit = std::numeric_limits<float>::max();
        require(m.g <= limit && std::abs(m.gain[0]) <= limit &&
                std::abs(m.gain[1]) <= limit, "Excessive board gain");
        result.push_back(m);
    }
    return result;
}

void verify_samples(std::span<float> samples, View expected)
{
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned length = 0;
    require(expected.size() == 64 &&
            EVP_Digest(samples.data(), samples.size_bytes(), digest, &length,
                       EVP_sha256(), nullptr) == 1 && length == 32,
            "Invalid SHA-256 digest");
    constexpr View hex = "0123456789abcdef";
    for (unsigned i = 0; i < length; ++i) {
        require(expected[2 * i] == hex[digest[i] >> 4] &&
                expected[2 * i + 1] == hex[digest[i] & 15], "GBK checksum mismatch");
    }
    for (float& sample : samples) {
        if constexpr (std::endian::native != std::endian::little) {
            const auto bytes = std::bit_cast<std::array<unsigned char, 4>>(sample);
            sample = std::bit_cast<float>(
                static_cast<std::uint32_t>(little_endian(bytes.data(), 4)));
        }
        require(std::isfinite(sample), "Non-finite GBK sample");
    }
}

std::string manifest(std::ifstream& file, std::uint64_t max_file_bytes,
                     std::uint64_t& start)
{
    require(file.is_open(), "Cannot open GBK file");
    const auto size = file.tellg();
    require(size >= 64 && static_cast<std::uint64_t>(size) <= max_file_bytes,
            "GBK file size outside limits");
    std::array<unsigned char, 64> header;
    read_at(file, 0, header.data(), header.size());
    require(View(reinterpret_cast<const char*>(header.data()), 8) == "GRAFBANK" &&
            little_endian(header.data() + 8, 8) == 1 &&
            std::all_of(header.begin() + 32, header.end(),
                        [](auto b) { return b == 0; }), "Invalid GBK 1 header");
    start = little_endian(header.data() + 16, 8);
    const auto length = little_endian(header.data() + 24, 8);
    require(start >= 64 && length > 0 && length <= max_metadata &&
            start <= static_cast<std::uint64_t>(size) &&
            length == static_cast<std::uint64_t>(size) - start,
            "Invalid GBK metadata bounds");
    std::string text(length, '\0');
    read_at(file, start, text.data(), text.size());
    return text;
}

std::string manifest_id(View text)
{
    unsigned char digest[EVP_MAX_MD_SIZE];
    unsigned length = 0;
    require(EVP_Digest(text.data(), text.size(), digest, &length,
                       EVP_sha256(), nullptr) == 1 && length == 32,
            "Cannot identify GBK manifest");
    constexpr View hex = "0123456789abcdef";
    std::string id = "gbk1_";
    for (unsigned i = 0; i < length; ++i) {
        id += hex[digest[i] >> 4];
        id += hex[digest[i] & 15];
    }
    return id;
}

struct Payload {
    std::uint64_t start, end;
    View digest;
};

}  // namespace

const SampleRegion* SampleBank::region(int note, int velocity) const noexcept
{
    if (note < 21 || note > 108 || velocity < 1 || velocity > 127) {
        return nullptr;
    }
    const auto index = lookup_[(note - 21) * 128 + velocity];
    return index && index <= regions_.size() ? &regions_[index - 1] : nullptr;
}

std::string SampleBank::identify(const std::filesystem::path& path)
{
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    std::uint64_t start{};
    return manifest_id(manifest(file, 512ULL * 1024 * 1024, start));
}

SampleBank SampleBank::load(const std::filesystem::path& path, int sample_rate,
                            std::uint64_t max_file_bytes)
try {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    std::uint64_t start{};
    const auto text = manifest(file, max_file_bytes, start);
    simdjson::dom::parser parser;
    const Json doc = parser.parse(text).value();
    validate_json(doc);
    require(doc["format"].get_string().value() == "grafite.sample_bank" &&
            doc["schema_version"].get_int64().value() == 1 &&
            doc["layout"].get_string().value() == "planar" &&
            doc["sample_type"].get_string().value() == "float32le",
            "Unsupported GBK encoding");
    require(doc["name"].value().is_string() &&
            doc["created"].value().is_string() &&
            doc["generator"]["name"].value().is_string(),
            "Invalid GBK provenance");
    SampleBank bank;
    bank.asset_id_ = manifest_id(text);
    bank.rate_ = integer(doc["sample_rate"], 44100, 96000);
    require(bank.rate_ == sample_rate &&
            (sample_rate == 44100 || sample_rate == 48000 || sample_rate == 96000),
            "Unsupported or mismatched sample rate");
    bank.engine_ = integer(doc["generator"]["engine"], 2, 3);
    const Json config = doc["configuration"];
    const View format = config["format"].get_string().value();
    require((format == "corda.configuration" || format == "corda.configurazione") &&
            config["version"].get_int64().value() == 1 &&
            config["engine"].get_int64().value() == bank.engine_ &&
            config["name"].value().is_string() &&
            config["parameters"].value().is_object(),
            "Invalid GBK configuration");
    const View content = doc["content"].get_string().value();
    const bool impulse = content == "string_impulse";
    require(impulse || content == "final_audio", "Unknown GBK content");
    if (impulse) {
        bank.content_ = BankContent::string_impulse;
        bank.excitation_ = read_excitation(config["parameters"]);
        bank.modes_ = read_modes(doc["body"], sample_rate);
    }

    const auto regions = doc["regions"].get_array().value();
    require(regions.size() > 0 && regions.size() <= 88 * 127,
            "Invalid region count");
    std::vector<Payload> payloads;
    int first = 108, last = 21;
    for (Json item : regions) {
        auto& r = bank.regions_.emplace_back();
        r.notes = interval(item["notes"], 21, 108);
        r.velocities = interval(item["velocities"], 1, 127);
        r.root_note = integer(item["root_note"], r.notes[0], r.notes[1]);
        r.root_frequency = number(item["root_frequency"]);
        r.gain = number(item["gain"]);
        r.force = impulse ? 0 : number(item["force"]);
        require(r.root_frequency > 0 && r.root_frequency < sample_rate / 2 &&
                r.gain > 0 && r.gain <= std::numeric_limits<float>::max() &&
                r.force >= 0 && r.force <= 1, "Invalid region parameters");
        r.channels = integer(item["channels"], 1, 2);
        require(r.channels == (impulse ? 1u : 2u), "Wrong channel count");
        const auto offset = item["offset"].get_uint64().value();
        const auto frames = item["frames"].get_uint64().value();
        const auto stride = 4 * r.channels;
        require(offset >= 64 && offset % 64 == 0 && offset < start &&
                frames > 0 && frames <= (start - offset) / stride &&
                frames <= std::numeric_limits<std::size_t>::max() / stride,
                "Invalid GBK sample span");
        r.frames = frames;
        payloads.push_back({offset, offset + frames * stride,
                            item["sha256"].get_string().value()});
        first = std::min(first, r.notes[0]);
        last = std::max(last, r.notes[1]);
        for (int key = r.notes[0]; key <= r.notes[1]; ++key) {
            for (int v = r.velocities[0]; v <= r.velocities[1]; ++v) {
                auto& slot = bank.lookup_[(key - 21) * 128 + v];
                require(!slot, "Overlapping MIDI regions");
                slot = static_cast<std::uint16_t>(bank.regions_.size());
            }
        }
    }
    for (int key = first; key <= last; ++key) {
        for (int v = 1; v <= 127; ++v) {
            require(bank.region(key, v), "Incomplete MIDI coverage");
        }
    }
    auto ordered = payloads;
    std::sort(ordered.begin(), ordered.end(), [](auto a, auto b) {
        return a.start < b.start;
    });
    for (std::size_t i = 1; i < ordered.size(); ++i) {
        require(ordered[i - 1].end <= ordered[i].start, "Overlapping GBK data");
    }
    for (std::size_t i = 0; i < payloads.size(); ++i) {
        const auto& p = payloads[i];
        auto& r = bank.regions_[i];
        r.samples_.resize(r.frames * r.channels);
        read_at(file, p.start, r.samples_.data(), p.end - p.start);
        verify_samples(r.samples_, p.digest);
        for (float sample : r.samples_) {
            require(std::abs(sample * r.gain) <= std::numeric_limits<float>::max(),
                    "GBK gain exceeds float range");
        }
    }
    return bank;
} catch (const simdjson::simdjson_error& error) {
    throw BankFormatError(std::string("Invalid GBK JSON: ") + error.what());
}

}  // namespace grafite::corda
