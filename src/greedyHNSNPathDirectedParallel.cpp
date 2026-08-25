#include "../include/greedyHNSNPathDirected.h"
#include "../include/algorithmWrappers.h"
#include <omp.h>
#include <stack>
#include <vector>
#include <set>
#include <unordered_set>
#include <chrono>
#include <cstdlib>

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
    std::vector<std::unordered_set<Vertex>> all_new_nodes(n);

    // Phase 1: parallel DFS — purely read-only on shared state.
    #pragma omp parallel for schedule(dynamic)
    for(int i = 0; i < n; i++)
        all_new_nodes[i] = implicationDFS_tl(nb_vec[i], graph);

    // Phase 2: apply results sequentially (node_to_nbs and nb_values_set are shared).
    for(int i = 0; i < n; i++){
        Vertex nb = nb_vec[i];
        float diff = 0;
        for(Vertex x : all_new_nodes[i]){
            if(!vars.current_node_set.count(x))
                continue;
            graph.nb_to_nodes[nb].insert(x);
            graph.node_to_nbs[x].insert(nb);
            diff += graph.node_values[x];
        }
        update_nb_value(nb, diff, graph, vars);
    }
}

// Parallel greedyInitialize: same logic as greedyInitialize but uses
// implicationDFS_tl in the parallel DFS phase.
static GreedyAlgorithmVariables greedyInitializeParallel(
    GreedyGraph& graph, const std::vector<float>& acc_neighbor_values
) {
    GreedyAlgorithmVariables vars;
    vars.acc_neighbor_values = acc_neighbor_values.empty()
        ? std::vector<float>(graph.nr_nodes, 0)
        : acc_neighbor_values;

    for(Vertex nb = 0; nb < graph.nr_neighbors; nb++)
        vars.current_nb_set.insert(nb);
    vars.sum_of_nodes = 0;
    for(Vertex x = 0; x < graph.nr_nodes; x++){
        vars.current_node_set.insert(x);
        vars.sum_of_nodes += graph.node_values[x];
    }

    // Initialize serial scratch (needed if serial greedyAlgorithm path is ever called).
    vars._fwd_count.assign(graph.nr_nodes, 0);
    vars._bwd_count.assign(graph.nr_nodes, 0);

    std::list<Vertex> unreachables = find_unreachables(graph);
    for(Vertex x : unreachables){
        vars.current_node_set.erase(x);
        vars.sum_of_nodes -= graph.node_values[x];
        for(Vertex nb : graph.node_to_nbs[x])
            graph.nb_to_nodes[nb].erase(x);
        for(Vertex y : graph.forward_arcs[x])
            graph.backward_arcs[y].erase(x);
        for(Vertex y : graph.backward_arcs[x])
            graph.forward_arcs[y].erase(x);
    }

    // Phase 1: parallel DFS over all nbs.
    std::vector<Vertex> nb_vec(vars.current_nb_set.begin(), vars.current_nb_set.end());
    int n = (int)nb_vec.size();
    std::vector<std::unordered_set<Vertex>> all_new_nodes(n);

    #pragma omp parallel for schedule(dynamic)
    for(int i = 0; i < n; i++)
        all_new_nodes[i] = implicationDFS_tl(nb_vec[i], graph);

    // Phase 2: apply DFS results sequentially.
    for(int i = 0; i < n; i++){
        Vertex nb = nb_vec[i];
        for(Vertex x : all_new_nodes[i]){
            if(!vars.current_node_set.count(x))
                continue;
            graph.nb_to_nodes[nb].insert(x);
            graph.node_to_nbs[x].insert(nb);
        }
    }

    for(Vertex nb : vars.current_nb_set){
        float sum = 0;
        for(Vertex x : graph.nb_to_nodes[nb])
            sum += graph.node_values[x];
        vars.nb_values_map[nb] = sum;
    }
    for(Vertex nb : vars.current_nb_set)
        vars.nb_values_set.insert({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});

    return vars;
}

// Parallel greedy algorithm: same logic as greedyAlgorithm but uses
// greedyInitializeParallel and update_nb_sets_parallel for the DFS phases.
static GreedySolution greedyAlgorithmParallel(GreedyGraph graph, std::vector<float>& accNeighborValues){
    const bool profile = std::getenv("DRS_PROFILE_GREEDY") != nullptr;
    const auto profile_start = std::chrono::steady_clock::now();
    double init_seconds = 0;
    double collect_seconds = 0;
    double remove_seconds = 0;
    double update_seconds = 0;
    long long iterations = 0;
    long long removed_nodes_total = 0;
    long long affected_nbs_total = 0;

    auto init_start = std::chrono::steady_clock::now();
    GreedyAlgorithmVariables vars = greedyInitializeParallel(graph, accNeighborValues);
    if(profile)
        init_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - init_start).count();

    float max_value = vars.sum_of_nodes / vars.current_nb_set.size();
    const std::set<Vertex> initial_neighbor_set = vars.current_nb_set;
    const std::set<Vertex> initial_node_set = vars.current_node_set;
    std::vector<Vertex> removed_neighbors_order;
    std::vector<Vertex> removed_nodes_order;
    removed_neighbors_order.reserve(vars.current_nb_set.size());
    removed_nodes_order.reserve(vars.current_node_set.size());
    size_t best_removed_neighbors = 0;
    size_t best_removed_nodes = 0;

    while(vars.current_nb_set.size() > 1){
        iterations++;
        std::pair<float,Vertex> chosen_pair = *vars.nb_values_set.begin();
        Vertex chosen_nb = chosen_pair.second;
        vars.acc_neighbor_values[chosen_nb] += vars.nb_values_map[chosen_nb];
        vars.nb_values_set.erase(chosen_pair);
        vars.current_nb_set.erase(chosen_nb);

        // Collect affected neighbors BEFORE removal.
        auto collect_start = std::chrono::steady_clock::now();
        std::unordered_set<Vertex> affected_nbs;
        const auto will_remove = graph.nb_to_nodes[chosen_nb];
        removed_nodes_total += will_remove.size();
        removed_neighbors_order.push_back(chosen_nb);
        removed_nodes_order.insert(removed_nodes_order.end(), will_remove.begin(), will_remove.end());
        for(Vertex r : will_remove){
            for(Vertex nb : graph.node_to_nbs[r])
                if(nb != chosen_nb) affected_nbs.insert(nb);
            for(Vertex y : graph.forward_arcs[r]){
                if(!will_remove.count(y)){
                    for(Vertex p : graph.backward_arcs[y])
                        if(!will_remove.count(p))
                            for(Vertex nb : graph.node_to_nbs[p])
                                if(nb != chosen_nb) affected_nbs.insert(nb);
                }
            }
            for(Vertex y : graph.backward_arcs[r]){
                if(!will_remove.count(y)){
                    for(Vertex p : graph.forward_arcs[y])
                        if(!will_remove.count(p))
                            for(Vertex nb : graph.node_to_nbs[p])
                                if(nb != chosen_nb) affected_nbs.insert(nb);
                }
            }
        }
        affected_nbs_total += affected_nbs.size();
        if(profile)
            collect_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - collect_start).count();

        auto remove_start = std::chrono::steady_clock::now();
        removeNeighbor(chosen_nb, graph, vars);
        if(profile)
            remove_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - remove_start).count();

        auto update_start = std::chrono::steady_clock::now();
        update_nb_sets_parallel(graph, vars, affected_nbs);
        if(profile)
            update_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - update_start).count();

        if(!vars.current_node_set.empty() && vars.sum_of_nodes / vars.current_nb_set.size() > max_value){
            max_value = vars.sum_of_nodes / vars.current_nb_set.size();
            best_removed_neighbors = removed_neighbors_order.size();
            best_removed_nodes = removed_nodes_order.size();
        }
    }

    accNeighborValues = vars.acc_neighbor_values;
    std::set<Vertex> best_neighbor_set = initial_neighbor_set;
    for(size_t i = 0; i < best_removed_neighbors; i++)
        best_neighbor_set.erase(removed_neighbors_order[i]);
    std::set<Vertex> best_node_set = initial_node_set;
    for(size_t i = 0; i < best_removed_nodes; i++)
        best_node_set.erase(removed_nodes_order[i]);
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - profile_start).count();
        std::cerr << "GREEDY_PROFILE parallel"
                  << " total=" << total_seconds
                  << " init=" << init_seconds
                  << " collect_affected=" << collect_seconds
                  << " remove=" << remove_seconds
                  << " update_nb_sets=" << update_seconds
                  << " other=" << (total_seconds - init_seconds - collect_seconds - remove_seconds - update_seconds)
                  << " iterations=" << iterations
                  << " removed_nodes_total=" << removed_nodes_total
                  << " affected_nbs_total=" << affected_nbs_total
                  << std::endl;
    }
    return {max_value, best_node_set, best_neighbor_set};
}

namespace Algorithms {

Solution greedyPeelingUniParallel(const MultipartiteSetGraph& graph){
    MPGraphAsGreedyGraph G = mpGraphToGreedyGraph(&graph, false);
    std::vector<float> acc_neighbor_values;
    GreedySolution sol = greedyAlgorithmParallel(G.greedyGraph, acc_neighbor_values);
    std::set<VertexIndex> nodes, nbs;
    for(auto v : sol.nodes) nodes.insert(G.intToVertexIndex[v]);
    for(auto v : sol.nbs)   nbs.insert(G.intToVertexIndex[v]);
    return {sol.value, nodes, nbs, true};
}

Solution greedyPeelingBiParallel(const MultipartiteSetGraph& graph){
    MPGraphAsGreedyGraph G = mpGraphToGreedyGraph(&graph, true);
    std::vector<float> acc_neighbor_values;
    GreedySolution sol = greedyAlgorithmParallel(G.greedyGraph, acc_neighbor_values);
    std::set<VertexIndex> nodes, nbs;
    for(auto v : sol.nodes) nodes.insert(G.intToVertexIndex[v]);
    for(auto v : sol.nbs)   nbs.insert(G.intToVertexIndex[v]);
    return {sol.value, nodes, nbs, true};
}

}  // namespace Algorithms
