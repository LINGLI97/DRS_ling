// Exercise the private RRP sorter against the original total-order std::sort.
// Including the implementation keeps the production helper out of the public API.
#include "../src/simpleBaselines.cpp"
#include <cassert>
#include <iostream>
#include <random>

int main() {
    omp_set_dynamic(0);
    std::mt19937 rng(20261119);
    int checks=0;
    for(int n:{0,1,2,2047,2048,2049,4095,4096,4097,8193,32769,65539}) {
        for(bool allTied:{false,true}) {
            std::vector<double> score(n);
            for(double& value:score) value=allTied ? 0.0 : double(rng()%17)/(rng()%9+1);
            auto less=[&](int a,int b) {return score[a]!=score[b] ? score[a]>score[b] : a<b;};
            std::vector<int> expected(n);
            std::iota(expected.begin(),expected.end(),0);
            std::sort(expected.begin(),expected.end(),less);
            for(int threads:{1,2,3,4,8,16}) {
                omp_set_num_threads(threads);
                std::vector<int> actual(n);
                std::iota(actual.begin(),actual.end(),0);
                parallelRankSort(actual,less);
                assert(actual==expected);
                ++checks;
            }
        }
    }
    std::cout << checks << " deterministic sort checks passed\n";
    checks=0;
    for(int n:{0,1,2,2047,2048,2049,4095,4096,4097,8193,32769,65539}) {
        std::vector<long double> input(n),expected(n);
        long double sum=0;
        for(int i=0;i<n;++i) {input[i]=(rng()%1024)/8.0L;sum+=input[i];expected[i]=sum;}
        for(int threads:{1,2,3,4,8,16}) {
            omp_set_num_threads(threads);
            auto actual=input;parallelInclusiveScan(actual);
            assert(actual==expected);++checks;
        }
    }
    std::cout << checks << " deterministic prefix-scan checks passed\n";
    // Non-dyadic values must follow the same summation tree at every thread count.
    std::vector<long double> fractional(32769);
    for(auto& value:fractional) value=1.0L/(rng()%100+1);
    omp_set_num_threads(1);
    auto reference=fractional;parallelInclusiveScan(reference);
    for(int threads:{2,3,4,8,16}) {
        omp_set_num_threads(threads);
        auto actual=fractional;parallelInclusiveScan(actual);
        assert(actual==reference);
    }
    MultipartiteSetGraph empty;
    empty.layers=3;empty.elementsPerLayer={1,1,1};empty.values={{1},{1},{1}};
    empty.edges.insert({{0,0},{1,0}});
    for(auto solver:{Algorithms::weightRankedPrefixNDRS,Algorithms::ratioRankedPrefixNDRS}) {
        bool rejected=false;
        try {solver(empty);} catch(const std::runtime_error&) {rejected=true;}
        assert(rejected);
    }
    std::cout << "Fractional scan determinism and no-complete-path checks passed\n";
}
