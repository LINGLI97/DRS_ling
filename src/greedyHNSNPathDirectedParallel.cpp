#include "../include/greedyHNSNPathDirected.h"
#include "../include/algorithmWrappers.h"
#include <omp.h>
#include <stack>
#include <vector>
#include <set>
#include <unordered_set>

// Thread-local version of implicationDFS: uses per-thread scratch buffers instead of
// the shared vars._fwd_count / vars._bwd_count buffers.  Required for the parallel
// DFS phase where multiple threads run DFS concurrently on the same graph.
static std::unordered_set<Vertex> implicationDFS_tl(Vertex current_nb, const GreedyGraph& graph){
    static thread_local std::vector<int> tl_fwd;
    static thread_local std::vector<int> tl_bwd;
    static thread_local std::vector<Vertex> tl_touched;

    if((int)tl_fwd.size() < graph.nr_nodes){
        tl_fwd.assign(graph.nr_nodes, 0);
        tl_bwd.assign(graph.nr_nodes, 0);
        tl_touched.clear();
    }

    std::unordered_set<Vertex> discovered_nodes;
    const auto& nb_nodes = graph.nb_to_nodes[current_nb];

    for(Vertex start_node : nb_nodes){
        std::stack<Vertex> stk;
        stk.push(start_node);
        while(!stk.empty()){
            Vertex cur = stk.top(); stk.pop();
            for(Vertex x : graph.forward_arcs[cur]){
                if(!nb_nodes.count(x) && !discovered_nodes.count(x)){
                    if(tl_fwd[x] == 0 && tl_bwd[x] == 0) tl_touched.push_back(x);
                    tl_fwd[x]++;
                    if(tl_fwd[x] == (int)graph.backward_arcs[x].size()){
                        discovered_nodes.insert(x);
                        stk.push(x);
                    }
                }
            }
            for(Vertex x : graph.backward_arcs[cur]){
                if(!nb_nodes.count(x) && !discovered_nodes.count(x)){
                    if(tl_fwd[x] == 0 && tl_bwd[x] == 0) tl_touched.push_back(x);
                    tl_bwd[x]++;
                    if(tl_bwd[x] == (int)graph.forward_arcs[x].size()){
                        discovered_nodes.insert(x);
                        stk.push(x);
                    }
                }
            }
        }
    }

    for(Vertex t : tl_touched){ tl_fwd[t] = 0; tl_bwd[t] = 0; }
    tl_touched.clear();
    return discovered_nodes;
}

// Parallel update_nb_sets.
//
// Correctness argument:
//   implicationDFS_tl reads graph.nb_to_nodes[nb] (only its own entry),
//   graph.forward_arcs, graph.backward_arcs (read-only; stable after removeNeighbor),
//   and thread-local scratch.  DFS calls for different nbs are fully independent.
//
//   Phase 2 (applying results) is kept sequential to avoid races on
//   graph.node_to_nbs[x] and vars.nb_values_set.
static void update_nb_sets_parallel(GreedyGraph& graph, GreedyAlgorithmVariables& vars,
                                     const std::unordered_set<Vertex>& affected_nbs){
    std::vector<Vertex> nb_vec;
    nb_vec.reserve(affected_nbs.size());
    for(Vertex nb : affected_nbs)
        if(vars.current_nb_set.count(nb)) nb_vec.push_back(nb);
    int n = (int)nb_vec.size();
    if(n==0 && !SnpProfile::baseline) return;
    std::vector<std::unordered_set<Vertex>> all_new_nodes(n);

    // Phase 1: parallel DFS — purely read-only on shared state.
    #pragma omp parallel for schedule(dynamic) if(SnpProfile::baseline || n >= 64)
    for(int i = 0; i < n; i++)
        all_new_nodes[i] = implicationDFS_tl(nb_vec[i], graph);

    // Phase 2: apply results sequentially (node_to_nbs and nb_values_set are shared).
    for(int i = 0; i < n; i++){
        Vertex nb = nb_vec[i];
        graph.nb_to_nodes[nb].insert(all_new_nodes[i].begin(), all_new_nodes[i].end());
        double diff = 0;
        for(Vertex x : all_new_nodes[i]){
            graph.node_to_nbs[x].insert(nb);
            diff += graph.node_values[x];
        }
        update_nb_value(nb, diff, graph, vars);
    }
}

// Parallel greedyInitialize: same logic as greedyInitialize but uses
// implicationDFS_tl in the parallel DFS phase.
static GreedyAlgorithmVariables greedyInitializeParallel(
    GreedyGraph& graph, const std::vector<double>& acc_neighbor_values
) {
    GreedyAlgorithmVariables vars;
    vars.acc_neighbor_values = acc_neighbor_values.empty()
        ? std::vector<double>(graph.nr_nodes, 0)
        : acc_neighbor_values;

    for(Vertex nb = 0; nb < graph.nr_neighbors; nb++)
        vars.current_nb_set.insert(nb);
    for(Vertex x = 0; x < graph.nr_nodes; x++){
        vars.current_node_set.insert(x);
    }

    // Initialize serial scratch (needed if serial greedyAlgorithm path is ever called).
    vars._fwd_count.assign(graph.nr_nodes, 0);
    vars._bwd_count.assign(graph.nr_nodes, 0);

    {
    SnpProfile::Scope timer(SnpProfile::init_filter);
    std::list<Vertex> unreachables = find_unreachables(graph);
    for(Vertex x : unreachables){
        vars.current_node_set.erase(x);
        for(Vertex nb : graph.node_to_nbs[x])
            graph.nb_to_nodes[nb].erase(x);
        for(Vertex y : graph.forward_arcs[x])
            graph.backward_arcs[y].erase(x);
        for(Vertex y : graph.backward_arcs[x])
            graph.forward_arcs[y].erase(x);
    }

    vars.sum_of_nodes = 0;
    for(Vertex x : vars.current_node_set)
        vars.sum_of_nodes += graph.node_values[x];
    }

    // Phase 1: parallel DFS over all nbs.
    std::vector<Vertex> nb_vec(vars.current_nb_set.begin(), vars.current_nb_set.end());
    int n = (int)nb_vec.size();
    std::vector<std::unordered_set<Vertex>> all_new_nodes(n);

    {
    SnpProfile::Scope timer(SnpProfile::init_dfs);
    #pragma omp parallel for schedule(dynamic)
    for(int i = 0; i < n; i++)
        all_new_nodes[i] = implicationDFS_tl(nb_vec[i], graph);
    }

    // Phase 2: apply DFS results sequentially.
    {
    SnpProfile::Scope timer(SnpProfile::init_apply);
    for(int i = 0; i < n; i++){
        Vertex nb = nb_vec[i];
        graph.nb_to_nodes[nb].insert(all_new_nodes[i].begin(), all_new_nodes[i].end());
        for(Vertex x : all_new_nodes[i])
            graph.node_to_nbs[x].insert(nb);
    }
    }

    {
    SnpProfile::Scope timer(SnpProfile::init_scores);
    for(Vertex nb : vars.current_nb_set){
        double sum = 0;
        for(Vertex x : graph.nb_to_nodes[nb])
            sum += graph.node_values[x];
        vars.nb_values_map[nb] = sum;
    }
    for(Vertex nb : vars.current_nb_set)
        vars.nb_values_set.insert({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});
    }

    return vars;
}

// Parallel greedy algorithm: same logic as greedyAlgorithm but uses
// greedyInitializeParallel and update_nb_sets_parallel for the DFS phases.
static GreedySolution greedyAlgorithmParallel(GreedyGraph graph, std::vector<double>& accNeighborValues){
    GreedyAlgorithmVariables vars;
    { SnpProfile::Scope timer(SnpProfile::initialize); vars=greedyInitializeParallel(graph, accNeighborValues); }

    double max_value = vars.current_nb_set.empty() ? 0.0
        : vars.sum_of_nodes / vars.current_nb_set.size();
    GreedyBestCheckpoint checkpoint(vars);

    while(vars.current_nb_set.size() > 1){
        std::pair<double,Vertex> chosen_pair = *vars.nb_values_set.begin();
        Vertex chosen_nb = chosen_pair.second;
        vars.acc_neighbor_values[chosen_nb] += vars.nb_values_map[chosen_nb];
        vars.nb_values_set.erase(chosen_pair);
        vars.current_nb_set.erase(chosen_nb);
        checkpoint.removed(chosen_nb);

        // Collect affected neighbors BEFORE removal.
        std::unordered_set<Vertex> affected_nbs;
        {
        SnpProfile::Scope timer(SnpProfile::affected);
        const auto will_remove = graph.nb_to_nodes[chosen_nb];
        std::unordered_set<Vertex> scanned_forward, scanned_backward, scanned_nodes;
        for(Vertex r : will_remove){
            for(Vertex nb : graph.node_to_nbs[r])
                if(nb != chosen_nb) affected_nbs.insert(nb);
            for(Vertex y : graph.forward_arcs[r]){
                if(!will_remove.count(y) && (SnpProfile::baseline || scanned_forward.insert(y).second)){
                    for(Vertex p : graph.backward_arcs[y])
                        if(!will_remove.count(p) && (SnpProfile::baseline || scanned_nodes.insert(p).second))
                            for(Vertex nb : graph.node_to_nbs[p])
                                if(nb != chosen_nb) affected_nbs.insert(nb);
                }
            }
            for(Vertex y : graph.backward_arcs[r]){
                if(!will_remove.count(y) && (SnpProfile::baseline || scanned_backward.insert(y).second)){
                    for(Vertex p : graph.forward_arcs[y])
                        if(!will_remove.count(p) && (SnpProfile::baseline || scanned_nodes.insert(p).second))
                            for(Vertex nb : graph.node_to_nbs[p])
                                if(nb != chosen_nb) affected_nbs.insert(nb);
                }
            }
        }

        }
        { SnpProfile::Scope timer(SnpProfile::remove); removeNeighbor(chosen_nb, graph, vars); }
        { SnpProfile::Scope timer(SnpProfile::update); update_nb_sets_parallel(graph, vars, affected_nbs); }

        if(!vars.current_node_set.empty() &&
           vars.sum_of_nodes / vars.current_nb_set.size() > max_value){
            SnpProfile::Scope timer(SnpProfile::best);
            checkpoint.improve(vars);
            max_value = vars.sum_of_nodes / vars.current_nb_set.size();
        }
        if(SnpProfile::enabled){++SnpProfile::iterations;SnpProfile::nodes=vars.current_node_set.size();
            SnpProfile::neighbors=vars.current_nb_set.size();SnpProfile::affected_count=affected_nbs.size();}
    }

    accNeighborValues = vars.acc_neighbor_values;
    return checkpoint.finish(max_value,vars);
}

namespace Algorithms {

Solution greedyPeelingUniParallel(const MultipartiteSetGraph& graph){
    SnpProfile::Reporter reporter;
    MPGraphAsGreedyGraph G;
    { SnpProfile::Scope timer(SnpProfile::convert); G=mpGraphToGreedyGraph(&graph, false); }
    if(SnpProfile::enabled)SnpProfile::active=SnpProfile::graph_copy;
    std::vector<double> acc_neighbor_values;
    GreedySolution sol = greedyAlgorithmParallel(G.greedyGraph, acc_neighbor_values);
    { SnpProfile::Scope timer(SnpProfile::recompute); recomputeGreedySolution(G.greedyGraph, sol); }
    std::set<VertexIndex> nodes, nbs;
    for(auto v : sol.nodes) nodes.insert(G.intToVertexIndex[v]);
    for(auto v : sol.nbs)   nbs.insert(G.intToVertexIndex[v]);
    return {static_cast<float>(sol.value), nodes, nbs, true};
}

Solution greedyPeelingBiParallel(const MultipartiteSetGraph& graph){
    SnpProfile::Reporter reporter;
    MPGraphAsGreedyGraph G;
    { SnpProfile::Scope timer(SnpProfile::convert); G=mpGraphToGreedyGraph(&graph, true); }
    if(SnpProfile::enabled)SnpProfile::active=SnpProfile::graph_copy;
    std::vector<double> acc_neighbor_values;
    GreedySolution sol = greedyAlgorithmParallel(G.greedyGraph, acc_neighbor_values);
    { SnpProfile::Scope timer(SnpProfile::recompute); recomputeGreedySolution(G.greedyGraph, sol); }
    std::set<VertexIndex> nodes, nbs;
    for(auto v : sol.nodes) nodes.insert(G.intToVertexIndex[v]);
    for(auto v : sol.nbs)   nbs.insert(G.intToVertexIndex[v]);
    return {static_cast<float>(sol.value), nodes, nbs, true};
}

}  // namespace Algorithms
