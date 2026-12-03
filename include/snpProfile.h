#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <thread>
namespace SnpProfile {
enum Phase { idle, initialize, affected, remove, update, best, restore,
    convert, graph_copy, init_filter, init_dfs, init_apply, init_scores, recompute, count };
inline const char* names[]={"idle","initialize","affected","remove","update","best","restore",
    "convert","graph_copy","init_filter","init_dfs","init_apply","init_scores","recompute"};
using Clock=std::chrono::steady_clock;
inline bool enabled=std::getenv("SNP_PROFILE")!=nullptr;
// Diagnostic A/B switch: retain the old best-set copies and OpenMP launch policy.
inline bool baseline=std::getenv("SNP_BASELINE_COPY")!=nullptr;
inline std::atomic<int> active{idle};
inline std::atomic<long long> iterations{0}, nodes{0}, neighbors{0}, affected_count{0};
inline std::atomic<double> totals[count]{};
struct Scope {
    Phase phase; int previous=idle; Clock::time_point start;
    explicit Scope(Phase p):phase(p) {if(enabled){start=Clock::now();previous=active.exchange(p);}}
    ~Scope(){if(enabled){totals[phase]=totals[phase].load()+std::chrono::duration<double>(Clock::now()-start).count();active=previous;}}
};
struct Reporter {
    std::mutex mutex; std::condition_variable cv;bool done=false;std::thread thread;
    Clock::time_point start=Clock::now();
    void report(){
        std::cerr<<"SNP_PROFILE elapsed_s="<<std::chrono::duration<double>(Clock::now()-start).count()
          <<" mode="<<(baseline?"baseline":"optimized")<<" active="<<names[active.load()]
          <<" iterations="<<iterations.load()<<" nodes="<<nodes.load()<<" neighbors="<<neighbors.load()
          <<" affected_count="<<affected_count.load();
        for(int i=0;i<count;++i)std::cerr<<" "<<names[i]<<"_s="<<totals[i].load();
        std::cerr<<std::endl;
    }
    Reporter(){if(enabled){
        iterations=0;nodes=0;neighbors=0;affected_count=0;
        for(auto& value:totals)value=0;
        thread=std::thread([this]{std::unique_lock<std::mutex> lock(mutex);
          while(!cv.wait_for(lock,std::chrono::seconds(10),[this]{return done;}))report();});
    }}
    ~Reporter(){if(enabled){{std::lock_guard<std::mutex> lock(mutex);done=true;}cv.notify_all();thread.join();report();}}
};
}
