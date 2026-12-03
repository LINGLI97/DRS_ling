#pragma once
#include "greedyHNSNPathDirected.h"
#include <algorithm>
#include <queue>

// CGP usually peels a small cone, not the whole graph. Avoid allocating and
// zeroing two full-graph arrays on every prune, or scanning all endpoint nodes.
inline void pruneConeUnreachable(std::unordered_set<Vertex>& active,const GreedyGraph& graph) {
    if(active.empty()) return;
    struct Marks {
        std::vector<unsigned char> dense;
        std::unordered_set<Vertex> sparse;
        bool use_dense;
        Marks(size_t count,size_t total):use_dense(count>total/8) {
            if(use_dense)dense.assign(total,0);else sparse.reserve(count);
        }
        bool has(Vertex v) const {return use_dense?dense[v]!=0:sparse.count(v)!=0;}
        void add(Vertex v) {if(use_dense)dense[v]=1;else sparse.insert(v);}
    };
    Marks fwd(active.size(),graph.nr_nodes),bwd(active.size(),graph.nr_nodes);
    std::queue<Vertex> queue;
    // mpGraphToGreedyGraph produces sorted first_layer and last_layer vectors.
    for(Vertex v:active) if(std::binary_search(graph.first_layer.begin(),graph.first_layer.end(),v)) {
        fwd.add(v);queue.push(v);
    }
    while(!queue.empty()) {
        Vertex v=queue.front();queue.pop();
        for(Vertex next:graph.forward_arcs[v]) if(active.count(next) && !fwd.has(next)) {
            fwd.add(next);queue.push(next);
        }
    }
    for(Vertex v:active) if(std::binary_search(graph.last_layer.begin(),graph.last_layer.end(),v)) {
        bwd.add(v);queue.push(v);
    }
    while(!queue.empty()) {
        Vertex v=queue.front();queue.pop();
        for(Vertex prev:graph.backward_arcs[v]) if(active.count(prev) && !bwd.has(prev)) {
            bwd.add(prev);queue.push(prev);
        }
    }
    for(auto it=active.begin();it!=active.end();) {
        if(!fwd.has(*it)||!bwd.has(*it))it=active.erase(it);else ++it;
    }
}
