// GRAFITE Corda - Optional private Performance telemetry
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include "peak_meter.hpp"

#include <memory>

#if defined(__unix__) || defined(__APPLE__)
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <string_view>
#include <sys/socket.h>
#include <thread>
#endif

namespace grafite::corda {

#if defined(__unix__) || defined(__APPLE__)
class MeterSender final : public PeakMeter {
    int fd_;
    std::atomic<bool> stop_{false};
    std::thread worker_;

    void emit() noexcept
    {
        std::array<float, 3> values;
        if (take(values)) {
            // Drop old display data under backpressure. No audio depends on it.
            (void)::send(fd_, values.data(), 3 * sizeof(float), MSG_DONTWAIT);
        }
    }

public:
    explicit MeterSender(int fd) : fd_(fd), worker_([this] {
        while (!stop_.load(std::memory_order_relaxed)) {
            std::this_thread::sleep_for(std::chrono::milliseconds(40));
            emit();
        }
    }) {}

    ~MeterSender()
    {
        stop_.store(true, std::memory_order_relaxed);
        worker_.join();
        emit();  // Include a final short render before teardown.
    }
};
#endif

/// Only the dedicated single-limiter launcher supplies a local datagram pair.
inline std::shared_ptr<PeakMeter> performance_meter()
{
#if defined(__unix__) || defined(__APPLE__)
    const auto* value = std::getenv("GRAFITE_CORDA_METER_FD");
    if (!value) return {};
    const std::string_view text(value);
    int fd = -1;
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, fd);
    if (parsed.ec != std::errc{} || parsed.ptr != end || fd < 3) return {};
    sockaddr_storage peer{};
    socklen_t size = sizeof(peer);
    int type = 0;
    socklen_t length = sizeof(type);
    if (::getpeername(fd, reinterpret_cast<sockaddr*>(&peer), &size) ||
        peer.ss_family != AF_UNIX ||
        ::getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &length) ||
        type != SOCK_DGRAM) return {};
    try {
        return std::make_shared<MeterSender>(fd);
    } catch (const std::system_error&) {
        // An unavailable meter must not prevent playback.
    }
#endif
    return {};
}

}  // namespace grafite::corda
