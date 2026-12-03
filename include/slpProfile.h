#pragma once
// Optional diagnostics only. Timers are inclusive; nested buckets must not be summed.
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <thread>
namespace SlpProfile {
enum Phase { idle, input, layer_copy, gar_init, peel, remove_node, adjacency_update,
    score_update, topk, dedup, candidate_copy, reorder_copy, truncate,
    best_copy, subgraph, reachability, output, materialize, count };
inline const char* names[] = {"idle", "input", "layer_copy", "gar_init", "peel",
    "remove_node", "adjacency_update", "score_update", "topk", "dedup",
    "candidate_copy", "reorder_copy", "truncate", "best_copy", "subgraph",
    "reachability", "output", "materialize"};
using Clock = std::chrono::steady_clock;
inline bool enabled = std::getenv("SLP_PROFILE") != nullptr;
inline std::atomic<int> active{idle}, layer{-1};
inline std::atomic<long long> iterations{0}, sources{0}, middles{0}, topk_calls{0};
inline std::atomic<double> total[count]{};
inline std::atomic<long long> calls[count]{};
struct Scope {
    Phase phase; int previous = idle; Clock::time_point start;
    explicit Scope(Phase p): phase(p) {
        if (enabled) { start=Clock::now(); previous=active.exchange(p); }
    }
    ~Scope() {
        if (enabled) {
            total[phase].store(total[phase].load()+std::chrono::duration<double>(Clock::now()-start).count());
            ++calls[phase]; active.store(previous);
        }
    }
};
struct Reporter {
    std::mutex mutex; std::condition_variable cv; bool done=false; std::thread worker;
    Clock::time_point start=Clock::now();
    void report() {
        std::cerr << "SLP_PROFILE elapsed_s=" << std::chrono::duration<double>(Clock::now()-start).count()
                  << " layer=" << layer.load() << " active=" << names[active.load()]
                  << " iterations=" << iterations.load() << " sources=" << sources.load()
                  << " middles=" << middles.load() << " topk_started=" << topk_calls.load();
        for(int p=0;p<count;++p) if(calls[p].load())
            std::cerr << " " << names[p] << "_s=" << total[p].load() << " " << names[p] << "_calls=" << calls[p].load();
        std::cerr << std::endl;
    }
    Reporter() {
        if(enabled) worker=std::thread([this] {
            std::unique_lock<std::mutex> lock(mutex);
            while(!cv.wait_for(lock,std::chrono::seconds(10),[this]{return done;})) report();
        });
    }
    ~Reporter() {
        if(enabled) {
            { std::lock_guard<std::mutex> lock(mutex); done=true; }
            cv.notify_all(); worker.join(); report();
        }
    }
};
}
