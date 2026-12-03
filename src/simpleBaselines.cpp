#include "../include/simpleBaselines.h"
#include <algorithm>
#include <map>
#include <numeric>
#include <omp.h>
#include <stdexcept>
#include <limits>

namespace {
struct Flat {
    int k, n;
    std::vector<int> off, layer;
    std::vector<double> w;
    std::vector<std::vector<int>> in, out;
    explicit Flat(const MultipartiteSetGraph& g, bool rrpPreparation=false): k(g.getLayers()), off(k+1,0) {
        if(k<2) throw std::runtime_error("At least two layers required");
        for(int l=0;l<k;++l) off[l+1]=off[l]+g.getElementsInLayer(l);
        n=off.back();layer.resize(n);w.resize(n);in.resize(n);out.resize(n);
        if(rrpPreparation) {
            // Share each layer across threads, including graphs with few layers.
            #pragma omp parallel
            {
                for(int l=0;l<k;++l) {
                    #pragma omp for schedule(static) nowait
                    for(int v=off[l];v<off[l+1];++v) {
                        layer[v]=l;w[v]=g.getValue({l,v-off[l]});
                    }
                }
            }
        } else {
            #pragma omp parallel for schedule(static)
            for(int l=0;l<k;++l) for(int v=off[l];v<off[l+1];++v) {
                layer[v]=l;w[v]=g.getValue({l,v-off[l]});
            }
        }
        auto addEdge=[&](const Edge& e) {
            int u=off[e.first.layer]+e.first.element,v=off[e.second.layer]+e.second.element;
            out[u].push_back(v);in[v].push_back(u);
        };
        if(rrpPreparation) {
            // Avoid owning a derived iterator through the legacy EdgeIterator
            // base, which has no virtual destructor. The traversal is identical.
            for(const Edge& edge:g.edges) addEdge(edge);
        } else {
            auto it=g.getEdgeIterator();
            while(it->has_next()) {addEdge(it->current());it->next();}
        }
        // MultipartiteSetGraph iterates its std::set<Edge> in lexicographic
        // (source, destination) order. Both flat adjacency lists are already
        // sorted, so RRP needs no extra sorting. Leave other methods unchanged.
        if(!rrpPreparation)
            for(int v=0;v<n;++v) {std::sort(in[v].begin(),in[v].end());std::sort(out[v].begin(),out[v].end());}
    }
    Algorithms::Solution result(const std::vector<char>& chosen) const {
        Algorithms::Solution s{0,{},{},true};double sum=0;
        for(int v=0;v<n;++v) if(chosen[v]) {
            s.pickedNodes.insert({layer[v],v-off[layer[v]]});sum+=w[v];
            for(int u:in[v]) s.neighbors.insert({layer[u],u-off[layer[u]]});
            for(int u:out[v]) s.neighbors.insert({layer[u],u-off[layer[u]]});
        }
        if(s.pickedNodes.empty()) throw std::runtime_error("Input has no complete path");
        s.objectiveValue=static_cast<float>(sum/s.neighbors.size());return s;
    }
    Algorithms::Solution rrpResult(const std::vector<char>& chosen) const {
        // Each task owns one neighbor flag. No atomics or floating reductions.
        std::vector<char> neighbor(n,0);
        #pragma omp parallel for schedule(static)
        for(int v=0;v<n;++v) {
            for(int u:in[v]) if(chosen[u]) {neighbor[v]=1;break;}
            if(!neighbor[v])
                for(int u:out[v]) if(chosen[u]) {neighbor[v]=1;break;}
        }
        Algorithms::Solution s{0,{},{},true};double sum=0;
        for(int v=0;v<n;++v) {
            const VertexIndex node{layer[v],v-off[layer[v]]};
            if(chosen[v]) {
                // Preserve the original result() summation order exactly.
                sum+=w[v];s.pickedNodes.emplace_hint(s.pickedNodes.end(),node);
            }
            if(neighbor[v]) s.neighbors.emplace_hint(s.neighbors.end(),node);
        }
        if(s.pickedNodes.empty()) throw std::runtime_error("Input has no complete path");
        s.objectiveValue=static_cast<float>(sum/s.neighbors.size());return s;
    }
};

// The comparator is a total order (score descending, node ID ascending), so
// block boundaries and thread scheduling cannot change the resulting ranking.
template<class Compare>
void parallelRankSort(std::vector<int>& order, Compare less) {
    const size_t n=order.size();
    const size_t blocks=std::min(static_cast<size_t>(omp_get_max_threads()),
                                 std::max(size_t{1},(n+2047)/2048));
    if(blocks<2) {std::sort(order.begin(),order.end(),less);return;}
    std::vector<int> scratch(n);
    #pragma omp parallel num_threads(static_cast<int>(blocks))
    {
        #pragma omp for schedule(static)
        for(size_t b=0;b<blocks;++b)
            std::sort(order.begin()+b*n/blocks,order.begin()+(b+1)*n/blocks,less);
        for(size_t width=1;width<blocks;width*=2) {
            #pragma omp for schedule(static)
            for(size_t b=0;b<blocks;b+=2*width) {
                const size_t begin=b*n/blocks;
                const size_t middle=std::min(b+width,blocks)*n/blocks;
                const size_t end=std::min(b+2*width,blocks)*n/blocks;
                std::merge(order.begin()+begin,order.begin()+middle,
                           order.begin()+middle,order.begin()+end,
                           scratch.begin()+begin,less);
            }
            #pragma omp single
            order.swap(scratch);
        }
    }
}

// Fixed-size blocks and a fixed reduction tree make addition order independent
// of the worker count. Blelloch scan of block totals uses linear total work.
template<class T>
void parallelInclusiveScan(std::vector<T>& values) {
    const size_t blockSize=2048, n=values.size();
    const size_t blocks=(n+blockSize-1)/blockSize;
    if(!blocks) return;
    size_t leaves=1;while(leaves<blocks) leaves*=2;
    std::vector<T> totals(leaves,T{});
    #pragma omp parallel
    {
        #pragma omp for schedule(static)
        for(size_t b=0;b<blocks;++b) {
            T sum{};
            for(size_t i=b*blockSize;i<std::min(n,(b+1)*blockSize);++i) {
                sum+=values[i];values[i]=sum;
            }
            totals[b]=sum;
        }
        for(size_t stride=1;stride<leaves;stride*=2) {
            #pragma omp for schedule(static)
            for(size_t j=0;j<leaves/(2*stride);++j) {
                size_t end=(j+1)*2*stride-1;
                totals[end]+=totals[end-stride];
            }
        }
        #pragma omp single
        totals[leaves-1]=T{};
        for(size_t stride=leaves/2;stride;stride/=2) {
            #pragma omp for schedule(static)
            for(size_t j=0;j<leaves/(2*stride);++j) {
                size_t end=(j+1)*2*stride-1;
                T left=totals[end-stride];
                totals[end-stride]=totals[end];totals[end]+=left;
            }
        }
        #pragma omp for schedule(static)
        for(size_t b=0;b<blocks;++b)
            for(size_t i=b*blockSize;i<std::min(n,(b+1)*blockSize);++i)
                values[i]+=totals[b];
    }
}
}

namespace Algorithms {
Solution bestSinglePathNDRS(const MultipartiteSetGraph& graph) {
    Flat g(graph);
    struct State {double weight; int predecessor, previousCount;};
    // dp[y][z][a]: prefix ending in (y,z), finalized neighbor count a.
    std::vector<std::map<int,std::map<int,State>>> dp(g.n);
    #pragma omp parallel for schedule(dynamic)
    for(int y=g.off[0];y<g.off[1];++y)
        for(int z:g.out[y]) dp[y][z][g.in[z].size()]={g.w[y]+g.w[z],-1,-1};
    for(int l=1;l<g.k-1;++l) {
        // A y task owns all its destination states: no shared writes.
        #pragma omp parallel for schedule(dynamic)
        for(int y=g.off[l];y<g.off[l+1];++y) for(int z:g.out[y]) {
            auto& dest=dp[y][z];
            for(int x:g.in[y]) {
                int shared=0;size_t i=0,j=0;
                while(i<g.out[x].size() && j<g.in[z].size()) {
                    if(g.out[x][i]==g.in[z][j]) {++shared;++i;++j;}
                    else if(g.out[x][i]<g.in[z][j]) ++i;else ++j;
                }
                int extra=g.out[x].size()+g.in[z].size()-shared;
                const auto& prior=dp[x];auto p=prior.find(y);if(p==prior.end()) continue;
                for(const auto& entry:p->second) {
                    int a=entry.first+extra;double w=entry.second.weight+g.w[z];
                    auto old=dest.find(a);
                    // Ascending IDs and counts define deterministic ties.
                    if(old==dest.end() || w>old->second.weight)
                        dest[a]={w,x,entry.first};
                }
            }
        }
    }
    double best=-1;int by=-1,bz=-1,ba=-1;
    for(int y=g.off[g.k-2];y<g.off[g.k-1];++y) for(const auto& edge:dp[y])
        for(const auto& entry:edge.second) {
            double score=entry.second.weight/(entry.first+g.out[y].size());
            if(score>best) {best=score;by=y;bz=edge.first;ba=entry.first;}
        }
    if(by<0) throw std::runtime_error("Input has no complete path");
    std::vector<char> chosen(g.n,0);chosen[bz]=1;chosen[by]=1;
    while(g.layer[by]>0) {
        State s=dp[by].at(bz).at(ba);
        chosen[s.predecessor]=1;bz=by;by=s.predecessor;ba=s.previousCount;
    }
    return g.result(chosen);
}

// WRP and RRP differ only in priority. Ranks here are zero-based. Two layer
// passes compute first complete-path activation; grouped weights and neighbor
// counts then evaluate the same repaired prefixes without incremental queues.
// Total work O(m+n log n), space O(m+n), including the flat graph copy.
static Solution rankedPrefixNDRS(const MultipartiteSetGraph& graph, bool ratioRanking) {
    Flat g(graph,true);
    const int infinity=std::numeric_limits<int>::max();
    std::vector<int> order(g.n),rank(g.n),forward(g.n,infinity),
                     backward(g.n,infinity),activation(g.n,infinity);
    std::vector<double> priority(g.n);
    #pragma omp parallel for schedule(static)
    for(int v=0;v<g.n;++v) {
        order[v]=v;
        size_t degree=g.in[v].size()+g.out[v].size();
        priority[v]=ratioRanking ? (degree ? g.w[v]/degree : 0) : g.w[v];
    }
    parallelRankSort(order,[&](int a,int b) {
        return priority[a]!=priority[b] ? priority[a]>priority[b] : a<b;
    });
    #pragma omp parallel
    {
        #pragma omp for schedule(static)
        for(int i=0;i<g.n;++i) rank[order[i]]=i;
        // Implicit barriers preserve the dependency between consecutive layers.
        for(int l=0;l<g.k;++l) {
            #pragma omp for schedule(static)
            for(int v=g.off[l];v<g.off[l+1];++v) {
                int first=l==0 ? rank[v] : infinity;
                for(int u:g.in[v]) first=std::min(first,forward[u]);
                forward[v]=std::max(rank[v],first);
            }
        }
        for(int l=g.k-1;l>=0;--l) {
            #pragma omp for schedule(static)
            for(int v=g.off[l];v<g.off[l+1];++v) {
                int first=l==g.k-1 ? rank[v] : infinity;
                for(int u:g.out[v]) first=std::min(first,backward[u]);
                backward[v]=std::max(rank[v],first);
                activation[v]=std::max(forward[v],backward[v]);
            }
        }
    }
    // Each input node contributes once, when its first selected neighbor appears.
    std::vector<size_t> counts(g.n,0);
    #pragma omp parallel for schedule(static)
    for(int u=0;u<g.n;++u) {
        int first=infinity;
        for(int v:g.in[u]) first=std::min(first,activation[v]);
        for(int v:g.out[u]) first=std::min(first,activation[v]);
        if(first!=infinity) {
            #pragma omp atomic update
            counts[first]+=1;
        }
    }
    parallelInclusiveScan(counts);
    // Sort contributions by activation and node ID, then scan their weights.
    // Integer count atomics are exact; floating sums never use atomics.
    parallelRankSort(order,[&](int a,int b) {
        return activation[a]!=activation[b] ? activation[a]<activation[b] : a<b;
    });
    std::vector<long double> weights(g.n);
    #pragma omp parallel for schedule(static)
    for(int i=0;i<g.n;++i)
        weights[i]=activation[order[i]]!=infinity ? g.w[order[i]] : 0;
    parallelInclusiveScan(weights);
    // Each worker owns its candidate; merge only O(p) candidates after the loop.
    std::vector<long double> bestWeights(omp_get_max_threads(),0);
    std::vector<size_t> bestCounts(omp_get_max_threads(),0);
    std::vector<int> bestPrefixes(omp_get_max_threads(),infinity);
    auto better=[](long double w,size_t c,int j,long double bw,size_t bc,int bj) {
        if(!bc) return true;
        long double left=w*bc,right=bw*c;
        return left>right || (left==right && j<bj);
    };
    #pragma omp parallel
    {
        const int tid=omp_get_thread_num();
        #pragma omp for schedule(static)
        for(int i=0;i<g.n;++i) {
            int j=activation[order[i]];
            if(j==infinity || (i+1<g.n && activation[order[i+1]]==j)) continue;
            if(counts[j] && better(weights[i],counts[j],j,
                                  bestWeights[tid],bestCounts[tid],bestPrefixes[tid])) {
                bestWeights[tid]=weights[i];bestCounts[tid]=counts[j];bestPrefixes[tid]=j;
            }
        }
    }
    long double bestWeight=0;size_t bestCount=0;int bestPrefix=infinity;
    for(size_t t=0;t<bestCounts.size();++t)
        if(bestCounts[t] && better(bestWeights[t],bestCounts[t],bestPrefixes[t],
                                   bestWeight,bestCount,bestPrefix)) {
            bestWeight=bestWeights[t];bestCount=bestCounts[t];bestPrefix=bestPrefixes[t];
        }
    if(!bestCount) throw std::runtime_error("Input has no complete path");
    std::vector<char> chosen(g.n,0);
    #pragma omp parallel for schedule(static)
    for(int v=0;v<g.n;++v)
        chosen[v]=activation[v]!=infinity && activation[v]<=bestPrefix;
    return g.rrpResult(chosen);
}
Solution weightRankedPrefixNDRS(const MultipartiteSetGraph& graph) {
    return rankedPrefixNDRS(graph,false);
}
Solution ratioRankedPrefixNDRS(const MultipartiteSetGraph& graph) {
    return rankedPrefixNDRS(graph,true);
}
}
