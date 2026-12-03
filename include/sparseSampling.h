#ifndef NDRS_SPARSE_SAMPLING_H
#define NDRS_SPARSE_SAMPLING_H
#include <cstdint>
#include <random>
#include <stdexcept>
#include <unordered_set>
#include <vector>

namespace NdrsSampling {
// Floyd sampling: a uniform subset without constructing the population.
// Expected O(count) time and memory. Output order is deterministic for an RNG.
template<class RNG>
std::vector<std::uint64_t> sample(std::uint64_t population, std::uint64_t count, RNG& rng) {
    if (count > population) throw std::invalid_argument("sample exceeds population");
    std::unordered_set<std::uint64_t> seen;
    std::vector<std::uint64_t> result;
    seen.reserve(count); result.reserve(count);
    for (auto j = population-count; j < population; ++j) {
        auto t = std::uniform_int_distribution<std::uint64_t>(0,j)(rng);
        auto value = seen.count(t) ? j : t;
        seen.insert(value); result.push_back(value);
    }
    return result;
}
}
#endif
