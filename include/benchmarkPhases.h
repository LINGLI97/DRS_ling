#pragma once
#include <algorithm>
// Opt-in benchmark instrumentation; no graph or algorithm changes.
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <string>
#include <unistd.h>
namespace NdrsBench {
using Clock = std::chrono::steady_clock;
inline const Clock::time_point epoch = Clock::now();
inline double seconds() { return std::chrono::duration<double>(Clock::now()-epoch).count(); }
inline long rssBytes() {
    std::ifstream f("/proc/self/statm"); long total=0,resident=0;
    if (!(f>>total>>resident)) return -1;
    return resident*sysconf(_SC_PAGESIZE);
}
inline void mark(const char* phase) {
    if (std::getenv("NDRS_BENCH_PHASES"))
        std::cerr << std::setprecision(17) << "NDRS_PHASE " << phase << " " << seconds()
                  << " " << rssBytes() << std::endl;
}
inline double solverBudget(double fallback) {
    const char* p=std::getenv("NDRS_BENCH_WALL_SECONDS");
    return p ? std::max(0.001, std::min(fallback, std::stod(p)-seconds()-10.0)) : fallback;
}
}
