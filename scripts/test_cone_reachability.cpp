#include "../include/coneReachability.h"
#include <cassert>
#include <random>

// Independent repeated-relaxation oracle; covers dense and sparse mark storage.
int main() {
    std::mt19937 rng(20261010);
    for(int trial=0;trial<2000;++trial) {
        GreedyGraph graph;
        const int width=20,layers=4;
        graph.nr_nodes=width*layers;
        graph.forward_arcs.resize(graph.nr_nodes);
        graph.backward_arcs.resize(graph.nr_nodes);
        for(int i=0;i<width;++i) {
            graph.first_layer.push_back(i);
            graph.last_layer.push_back(3*width+i);
        }
        for(int l=0;l<layers-1;++l)for(int a=0;a<width;++a)for(int b=0;b<width;++b)
            if(rng()%10==0) {
                int u=l*width+a,v=(l+1)*width+b;
                graph.forward_arcs[u].insert(v);graph.backward_arcs[v].insert(u);
            }
        std::unordered_set<Vertex> active;
        for(int v=0;v<graph.nr_nodes;++v)
            if(rng()%100<static_cast<unsigned>(trial%101))active.insert(v);
        std::vector<bool> f(graph.nr_nodes),b(graph.nr_nodes);
        for(int v:graph.first_layer)f[v]=active.count(v);
        for(int v:graph.last_layer)b[v]=active.count(v);
        for(int round=0;round<layers;++round)
            for(int u:active)for(int v:graph.forward_arcs[u])if(active.count(v)) {
                f[v]=f[v]||f[u];b[u]=b[u]||b[v];
            }
        std::unordered_set<Vertex> expected;
        for(int v:active)if(f[v]&&b[v])expected.insert(v);
        pruneConeUnreachable(active,graph);
        assert(active==expected);
    }
    std::cout<<"2000 reachability checks passed\n";
}
