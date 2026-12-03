// Standalone streaming generator; no Gurobi dependency and no full edge set.
#include "../include/sparseSampling.h"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <numeric>
#include <string>

using U64=std::uint64_t;

int main(int argc,char** argv) {
    try {
        if(argc!=7 && !(argc==8 && std::string(argv[7])=="--edges")) {
            std::cerr<<"Usage: generate_scalability_graph N L DEGREE_OR_EDGES SEED OUTPUT WEIGHT_MAX [--edges]\n";
            return 2;
        }
        const long long parsedN=std::stoll(argv[1]);
        const int layers=std::stoi(argv[2]);
        const double degree=std::stod(argv[3]);
        const auto seed=std::stoull(argv[4]);
        const int weightMax=std::stoi(argv[6]);
        if(layers<2 || parsedN<layers || parsedN>std::numeric_limits<int>::max() ||
           !std::isfinite(degree) || degree<=0 || weightMax<1 || seed>2147483647ULL)
            throw std::invalid_argument("invalid N/L/degree/seed/weight bound");
        const int nodes=static_cast<int>(parsedN);
        const long double target=argc==8 ? std::stold(argv[3]) : static_cast<long double>(nodes)*degree/2;
        if(argc==8 && std::floor(target)!=target) throw std::invalid_argument("edge count must be an integer");
        if(target>std::numeric_limits<int>::max())
            throw std::invalid_argument("edge count exceeds current solver input integer limit");
        const U64 edges=static_cast<U64>(std::llround(target));
        std::vector<int> sizes(layers,nodes/layers);
        for(int i=0;i<nodes%layers;++i) ++sizes[i];
        // Balanced layers: distribute edges evenly between adjacent layer pairs.
        std::vector<U64> pairEdges(layers-1,edges/(layers-1));
        for(U64 i=0;i<edges%(layers-1);++i) ++pairEdges[i];
        for(int l=0;l<layers-1;++l) {
            const U64 a=sizes[l],b=sizes[l+1];
            if(pairEdges[l]<std::max(a,b) || pairEdges[l]>a*b)
                throw std::invalid_argument("edge budget cannot support coverage or exceeds pair capacity");
        }
        const std::filesystem::path output(argv[5]);
        if(std::filesystem::exists(output)) throw std::invalid_argument("output exists; refusing overwrite");
        auto partial=output; partial += ".partial";
        if(std::filesystem::exists(partial)) throw std::invalid_argument("partial output exists; inspect before retry");
        std::mt19937_64 rng(seed);
        std::vector<std::vector<int>> permutation(layers);
        for(int l=0;l<layers;++l) {
            permutation[l].resize(sizes[l]);
            std::iota(permutation[l].begin(),permutation[l].end(),0);
            std::shuffle(permutation[l].begin(),permutation[l].end(),rng);
        }
        std::ofstream out(partial);
        if(!out) throw std::runtime_error("cannot open output");
        out.exceptions(std::ios::badbit|std::ios::failbit);
        // Match the established benchmark input format. Seed stays in metadata.
        out<<-1<<'\n'<<layers<<'\n';
        for(int s:sizes) out<<s<<'\n';
        out<<edges<<'\n';
        std::uniform_int_distribution<int> weights(1,weightMax);
        for(int l=0;l<layers;++l) {
            for(int i=0;i<sizes[l];++i) out<<weights(rng)<<'\n';
        }
        U64 emitted=0;
        for(int l=0;l<layers-1;++l) {
            const U64 a=sizes[l],b=sizes[l+1];
            const U64 extra=pairEdges[l]-std::max(a,b);
            // Balanced sizes differ by at most one. Assign one extra per row
            // in a seeded cyclic order; every row budget is checked explicitly.
            const U64 shift=std::uniform_int_distribution<U64>(0,a-1)(rng);
            for(U64 u=0;u<a;++u) {
                auto emit=[&](U64 v) {
                    out<<l<<' '<<permutation[l][u]<<' '<<permutation[l+1][v]<<'\n';
                    ++emitted;
                };
                const U64 blocked=a<=b ? (b-1-u)/a+1 : 1;
                U64 take=extra/a+((u+shift)%a<extra%a);
                // One unequal boundary row can have a smaller capacity.
                // Instead of silently changing m, invalid row budgets fail.
                if(take>b-blocked) throw std::invalid_argument("row edge budget exceeds capacity");
                if(a<=b) { for(U64 v=u;v<b;v+=a) emit(v); }
                else emit(u%b);
                for(U64 rank:NdrsSampling::sample(b-blocked,take,rng)) {
                    U64 v;
                    if(a<=b) {
                        // Complement of {u, u+a, ...}; a==1 has no free slots.
                        v=rank<u ? rank : rank+1+(rank-u)/(a-1);
                    } else {
                        const U64 forbidden=u%b;
                        v=rank+(rank>=forbidden);
                    }
                    emit(v);
                }
            }
        }
        if(emitted!=edges) throw std::logic_error("edge count mismatch");
        out.close();
        std::filesystem::rename(partial,output);
        std::cout<<"{\"nodes\":"<<nodes<<",\"layers\":"<<layers
                 <<",\"edges\":"<<edges<<",\"actual_average_degree\":"
                 <<std::setprecision(12)<<2.0*edges/nodes<<",\"seed\":"<<seed<<"}\n";
    } catch(const std::exception& e) {
        std::cerr<<e.what()<<'\n'; return 1;
    }
}
