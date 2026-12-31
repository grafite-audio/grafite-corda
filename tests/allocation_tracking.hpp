// GRAFITE Corda - Ordinary allocation probes for single translation unit tests
// SPDX-License-Identifier: LGPL-2.1-only

#pragma once

#include <cstdlib>
#include <new>

namespace {
bool tracking = false;
std::size_t allocations = 0;
std::size_t frees = 0;
}

void* operator new(std::size_t size)
{
    allocations += tracking;
    if (void* p = std::malloc(size ? size : 1)) {
        return p;
    }
    throw std::bad_alloc();
}

void operator delete(void* ptr) noexcept
{
    frees += tracking;
    std::free(ptr);
}

void* operator new[](std::size_t size) { return ::operator new(size); }
void operator delete[](void* p) noexcept { ::operator delete(p); }
void operator delete(void* p, std::size_t) noexcept { ::operator delete(p); }
void operator delete[](void* p, std::size_t) noexcept { ::operator delete(p); }
