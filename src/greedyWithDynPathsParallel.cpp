#include "../include/greedyWithDynPathsParallel.h"
#include <unordered_map>
#include <cstddef>
#include <chrono>
#include <cstdlib>
#include <omp.h>

static bool use_parallel_greedy_paths_dp(size_t edge_count, size_t vertex_count){
    return omp_get_max_threads() > 1 && edge_count >= 100000 && edge_count >= vertex_count * 2;
}

struct GreedyDynPathsVarsP{
    std::vector<std::vector<std::vector<int>>> forwardEdges;
    std::vector<std::vector<std::vector<int>>> backwardEdges;
    std::vector<std::vector<std::set<int>>> forwardEdgesNbs;
    std::vector<std::vector<std::set<int>>> backwardEdgesNbs;
    std::vector<std::vector<float>> weights;
    std::vector<bool> last_layer_already_nb;
    size_t edge_count = 0;
    size_t vertex_count = 0;
    int nr_layers;
    std::vector<int> eltsPerLayer;
};

struct FloatIntP{
    float sum_of_weights;
    int last_node;
};

using SparseDP2P = std::vector<std::vector<std::unordered_map<int, std::map<int,FloatIntP>>>>;

static GreedyDynPathsVarsP initializeGreedyDynP(const MPGraphInterface& mpGraph){
    GreedyDynPathsVarsP vars;
    vars.nr_layers = mpGraph.getLayers();
    vars.backwardEdges.resize(vars.nr_layers);
    vars.forwardEdges.resize(vars.nr_layers);
    vars.backwardEdgesNbs.resize(vars.nr_layers);
    vars.forwardEdgesNbs.resize(vars.nr_layers);

    for(int layer=0; layer<vars.nr_layers; layer++){
        int eltInLayer = mpGraph.getElementsInLayer(layer);
        vars.eltsPerLayer.push_back(eltInLayer);
        vars.vertex_count += eltInLayer;
        vars.forwardEdges[layer].resize(eltInLayer);
        vars.backwardEdges[layer].resize(eltInLayer);
        vars.forwardEdgesNbs[layer].resize(eltInLayer);
        vars.backwardEdgesNbs[layer].resize(eltInLayer);
    }

    std::unique_ptr<EdgeIterator> it = mpGraph.getEdgeIterator();
    while(it->has_next()){
        Edge e = it->current();
        VertexIndex vi1 = e.first;
        VertexIndex vi2 = e.second;
        vars.forwardEdges[vi1.layer][vi1.element].push_back(vi2.element);
        vars.backwardEdges[vi2.layer][vi2.element].push_back(vi1.element);
        vars.edge_count++;
        it->next();
    }

    for(int layer=0; layer<vars.nr_layers; layer++){
        for(int elt=0; elt<vars.eltsPerLayer[layer]; elt++){
            vars.forwardEdgesNbs[layer][elt].insert(vars.forwardEdges[layer][elt].begin(), vars.forwardEdges[layer][elt].end());
            vars.backwardEdgesNbs[layer][elt].insert(vars.backwardEdges[layer][elt].begin(), vars.backwardEdges[layer][elt].end());
        }
    }

    for(int layer=0; layer<vars.nr_layers; layer++){
        for(int element=0; element<vars.eltsPerLayer[layer]; element++){
            sort(vars.forwardEdges[layer][element].begin(), vars.forwardEdges[layer][element].end());
            sort(vars.backwardEdges[layer][element].begin(), vars.backwardEdges[layer][element].end());
        }
    }

    vars.weights.resize(vars.nr_layers);
    for(int layer=0; layer<vars.nr_layers; layer++){
        vars.weights[layer].resize(vars.eltsPerLayer[layer]);
        for(int x=0; x<vars.eltsPerLayer[layer]; x++)
            vars.weights[layer][x] = mpGraph.getValue({layer,x});
    }
    vars.last_layer_already_nb.resize(vars.eltsPerLayer[vars.nr_layers-1], false);
    return vars;
}

// PDRS: each x writes only to dp[layer][x] — parallel with no conflicts.
static std::vector<std::vector<std::map<int,FloatIntP>>> calcDPTable1dirParallel(const GreedyDynPathsVarsP& vars){
    std::vector<std::vector<std::map<int,FloatIntP>>> dp(vars.nr_layers);
    const bool run_parallel = use_parallel_greedy_paths_dp(vars.edge_count, vars.vertex_count);

    dp[0].resize(vars.eltsPerLayer[0]);
    #pragma omp parallel for schedule(static) if(run_parallel)
    for(int x=0; x<vars.eltsPerLayer[0]; x++){
        dp[0][x][0] = {vars.weights[0][x], 0};
    }

    for(int layer=1; layer<vars.nr_layers; layer++){
        dp[layer].resize(vars.eltsPerLayer[layer]);
        #pragma omp parallel for schedule(static) if(run_parallel)
        for(int x=0; x<vars.eltsPerLayer[layer]; x++){
            int xLeftNbs = (int)vars.backwardEdgesNbs[layer][x].size();
            float xWeight = vars.weights[layer][x];
            auto& xTable = dp[layer][x];
            for(int y : vars.backwardEdges[layer][x]){
                for(const auto& mapResult : dp[layer-1][y]){
                    int totalNeighbors = mapResult.first + xLeftNbs;
                    float sum_of_weights_candidate = mapResult.second.sum_of_weights + xWeight;
                    auto it = xTable.find(totalNeighbors);
                    if(it == xTable.end() || it->second.sum_of_weights < sum_of_weights_candidate)
                        xTable[totalNeighbors] = {sum_of_weights_candidate, y};
                }
            }
        }
    }
    return dp;
}

static PickedSet next_path_p(const std::vector<std::vector<std::map<int,FloatIntP>>>& dp, GreedyDynPathsVarsP& vars, float original_sum_of_weights, int original_nr_nbs){
    PickedSet picked;

    int best_last_element = -1;
    float best_new_value = 0;
    int best_nr_new_nbs = 1;

    for(int x=0; x<vars.eltsPerLayer[vars.nr_layers-1]; x++){
        for(const auto& mapResult : dp[vars.nr_layers-1][x]){
            float sum_of_weights_cand = mapResult.second.sum_of_weights;
            int nr_nbs_can = mapResult.first;
            if(!vars.last_layer_already_nb[x]) nr_nbs_can += 1;
            float new_value = (original_sum_of_weights + sum_of_weights_cand) / (original_nr_nbs + nr_nbs_can);
            if(sum_of_weights_cand!=0 && new_value>best_new_value){
                best_last_element = x;
                best_nr_new_nbs = nr_nbs_can;
                best_new_value = new_value;
            }
        }
    }

    if(best_last_element==-1) return picked;

    picked.nodes.insert({vars.nr_layers-1, best_last_element});
    int current_element = best_last_element;
    int current_nr_nbs = best_nr_new_nbs;
    if(!vars.last_layer_already_nb[best_last_element]){
        current_nr_nbs -= 1;
        picked.nbs.insert({vars.nr_layers-1, best_last_element});
    }
    vars.last_layer_already_nb[best_last_element] = true;

    for(int layer=vars.nr_layers-1; layer>0; layer--){
        for(int y : vars.backwardEdgesNbs[layer][current_element])
            picked.nbs.insert({layer-1, y});
        int previous_node = dp[layer][current_element].at(current_nr_nbs).last_node;
        current_nr_nbs -= (int)vars.backwardEdgesNbs[layer][current_element].size();
        current_element = previous_node;
        picked.nodes.insert({layer-1, current_element});
    }
    return picked;
}

static void update_graph_p(GreedyDynPathsVarsP& vars, const PickedSet& picked){
    for(auto vi : picked.nodes)
        vars.weights[vi.layer][vi.element] = 0;
    for(auto vi : picked.nbs){
        int layer = vi.layer;
        int y = vi.element;
        if(layer!=vars.nr_layers-1){
            for(auto x : vars.forwardEdges[layer][y])
                vars.backwardEdgesNbs[layer+1][x].erase(y);
        }
    }
}

GreedyWithDynPathsSol greedyDynPaths1dirParallel(const MPGraphInterface& mpGraph, bool display_iterations){
    const bool profile = std::getenv("DRS_PROFILE_GREEDY_PATHS") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    double init_seconds = 0, dp_seconds = 0, next_seconds = 0, update_seconds = 0, best_copy_seconds = 0;
    long long iterations = 0;

    auto start = std::chrono::steady_clock::now();
    GreedyDynPathsVarsP vars = initializeGreedyDynP(mpGraph);
    if(profile) init_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();

    float sum_of_weights_total = 0;
    int nr_nbs_total = 0;
    std::set<VertexIndex> picked_nodes_current;
    std::set<VertexIndex> picked_nbs_current;
    GreedyWithDynPathsSol best_solution;
    best_solution.value = 0;

    while(true){
        iterations++;
        start = std::chrono::steady_clock::now();
        auto dp = calcDPTable1dirParallel(vars);
        if(profile) dp_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        start = std::chrono::steady_clock::now();
        PickedSet picked = next_path_p(dp, vars, sum_of_weights_total, nr_nbs_total);
        if(profile) next_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        if(picked.nodes.size()==0) break;

        for(auto vi : picked.nodes){
            sum_of_weights_total += vars.weights[vi.layer][vi.element];
            picked_nodes_current.insert(vi);
        }
        start = std::chrono::steady_clock::now();
        update_graph_p(vars, picked);
        if(profile) update_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        nr_nbs_total += picked.nbs.size();
        picked_nbs_current.insert(picked.nbs.begin(), picked.nbs.end());

        if(nr_nbs_total!=0 && sum_of_weights_total/nr_nbs_total > best_solution.value){
            start = std::chrono::steady_clock::now();
            best_solution.value = sum_of_weights_total/nr_nbs_total;
            best_solution.picked_nodes = picked_nodes_current;
            best_solution.picked_nbs = picked_nbs_current;
            if(profile) best_copy_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        } else {
            break;  // overall score didn't improve; no later path can recover it
        }
    }
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "GREEDY_PATHS_PROFILE parallel PDRS"
                  << " total=" << total_seconds
                  << " init=" << init_seconds
                  << " dp=" << dp_seconds
                  << " next_path=" << next_seconds
                  << " update_graph=" << update_seconds
                  << " best_copy=" << best_copy_seconds
                  << " other=" << (total_seconds - init_seconds - dp_seconds - next_seconds - update_seconds - best_copy_seconds)
                  << " iterations=" << iterations
                  << std::endl;
    }
    return best_solution;
}


// NDRS: dp[layer][y][z][k].
// Each layer is y-outer, so threads write to distinct dp[layer][y] rows.
static SparseDP2P calcDPTable2dirParallel(const GreedyDynPathsVarsP& vars){
    SparseDP2P dp(vars.nr_layers-1);
    const bool run_parallel = use_parallel_greedy_paths_dp(vars.edge_count, vars.vertex_count);
    dp[0].resize(vars.eltsPerLayer[0]);

    #pragma omp parallel for schedule(dynamic) if(run_parallel)
    for(int y=0; y<vars.eltsPerLayer[0]; y++){
        for(int z : vars.forwardEdges[0][y]){
            int nr_nbs = (int)vars.backwardEdgesNbs[1][z].size();
            dp[0][y][z][nr_nbs] = {vars.weights[0][y] + vars.weights[1][z], -1};
        }
    }

    for(int layer=1; layer<vars.nr_layers-1; layer++){
        dp[layer].resize(vars.eltsPerLayer[layer]);
        #pragma omp parallel for schedule(dynamic) if(run_parallel)
        for(int y=0; y<vars.eltsPerLayer[layer]; y++){
            auto& yRow = dp[layer][y];
            for(int x : vars.backwardEdges[layer][y]){
                auto it = dp[layer-1][x].find(y);
                if(it == dp[layer-1][x].end()) continue;

                for(int z : vars.forwardEdges[layer][y]){
                    int nr_shared_nbs = 0;
                    auto nbs_from_left = vars.forwardEdgesNbs[layer-1][x].begin();
                    auto nbs_from_right = vars.backwardEdgesNbs[layer+1][z].begin();
                    while(nbs_from_left!=vars.forwardEdgesNbs[layer-1][x].end() && nbs_from_right!=vars.backwardEdgesNbs[layer+1][z].end()){
                        if(*nbs_from_left==*nbs_from_right){ nr_shared_nbs++; nbs_from_left++; nbs_from_right++; }
                        else if(*nbs_from_left<*nbs_from_right) nbs_from_left++;
                        else nbs_from_right++;
                    }
                    int extra_nbs = (int)vars.forwardEdgesNbs[layer-1][x].size() + (int)vars.backwardEdgesNbs[layer+1][z].size() - nr_shared_nbs;

                    auto& zTable = yRow[z];
                    for(const auto& fi : it->second){
                        int new_total_nbs = fi.first + extra_nbs;
                        float new_weight = fi.second.sum_of_weights + vars.weights[layer+1][z];
                        auto slot_it = zTable.find(new_total_nbs);
                        if(slot_it == zTable.end() || slot_it->second.sum_of_weights < new_weight)
                            zTable[new_total_nbs] = {new_weight, x};
                    }
                }
            }
        }
    }
    return dp;
}

static PickedSet next_path2dir_p(const SparseDP2P& dp, GreedyDynPathsVarsP& vars, float original_sum_of_weights, int original_nr_nbs){
    PickedSet picked;
    float highest_path_value = 0;
    int best_x=0, best_y=0, best_z=-1, remaining_nbs=0;

    for(int y=0; y<vars.eltsPerLayer[vars.nr_layers-2]; y++){
        for(int z : vars.forwardEdges[vars.nr_layers-2][y]){
            auto zit = dp[vars.nr_layers-2][y].find(z);
            if(zit==dp[vars.nr_layers-2][y].end()) continue;
            for(auto& fi : zit->second){
                int nr_nbs = fi.first + (int)vars.forwardEdgesNbs[vars.nr_layers-2][y].size();
                float sum_of_weights = fi.second.sum_of_weights;
                if(sum_of_weights <= 0) continue;
                float overall = (original_sum_of_weights + sum_of_weights) / (original_nr_nbs + nr_nbs);
                if(overall > highest_path_value){
                    best_x = fi.second.last_node;
                    best_y = y;
                    best_z = z;
                    highest_path_value = overall;
                    remaining_nbs = fi.first;
                }
            }
        }
    }

    if(best_z==-1) return picked;

    std::vector<int> sequence = {best_z, best_y, best_x};
    int current_x=best_x, current_y=best_y, current_z=best_z;
    for(int layer=vars.nr_layers-3; layer>0; layer--){
        auto nbs_from_left = vars.forwardEdgesNbs[layer][current_x].begin();
        auto nbs_from_right = vars.backwardEdgesNbs[layer+2][current_z].begin();
        remaining_nbs -= (int)vars.forwardEdgesNbs[layer][current_x].size() + (int)vars.backwardEdgesNbs[layer+2][current_z].size();
        while(nbs_from_left!=vars.forwardEdgesNbs[layer][current_x].end() && nbs_from_right!=vars.backwardEdgesNbs[layer+2][current_z].end()){
            if(*nbs_from_left==*nbs_from_right){ remaining_nbs++; nbs_from_left++; nbs_from_right++; }
            else if(*nbs_from_left<*nbs_from_right) nbs_from_left++;
            else nbs_from_right++;
        }
        int new_elt = dp[layer][current_x].at(current_y).at(remaining_nbs).last_node;
        sequence.push_back(new_elt);
        current_z=current_y; current_y=current_x; current_x=new_elt;
    }

    for(int layer=vars.nr_layers-1; layer>=0; layer--){
        int current_node = sequence[vars.nr_layers-1-layer];
        picked.nodes.insert({layer, current_node});
        if(layer<vars.nr_layers-1)
            for(int elt : vars.forwardEdgesNbs[layer][current_node])
                picked.nbs.insert({layer+1, elt});
        if(layer>0)
            for(int elt : vars.backwardEdgesNbs[layer][current_node])
                picked.nbs.insert({layer-1, elt});
    }
    return picked;
}

static void update_graph2dir_p(GreedyDynPathsVarsP& vars, const PickedSet& picked){
    for(auto vi : picked.nodes)
        vars.weights[vi.layer][vi.element] = 0;
    for(auto vi : picked.nbs){
        int layer = vi.layer;
        int y = vi.element;
        if(layer!=vars.nr_layers-1)
            for(auto x : vars.forwardEdges[layer][y])
                vars.backwardEdgesNbs[layer+1][x].erase(y);
        if(layer!=0)
            for(auto x : vars.backwardEdges[layer][y])
                vars.forwardEdgesNbs[layer-1][x].erase(y);
    }
}

GreedyWithDynPathsSol greedyDynPaths2dirParallel(const MPGraphInterface& mpGraph, bool display_iterations){
    const bool profile = std::getenv("DRS_PROFILE_GREEDY_PATHS") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    double init_seconds = 0, dp_seconds = 0, next_seconds = 0, update_seconds = 0, best_copy_seconds = 0;
    long long iterations = 0;

    auto start = std::chrono::steady_clock::now();
    GreedyDynPathsVarsP vars = initializeGreedyDynP(mpGraph);
    if(profile) init_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();

    float sum_of_weights_total = 0;
    int nr_nbs_total = 0;
    std::set<VertexIndex> picked_nodes_current;
    std::set<VertexIndex> picked_nbs_current;
    GreedyWithDynPathsSol best_solution;
    best_solution.value = 0;

    while(true){
        iterations++;
        start = std::chrono::steady_clock::now();
        auto dp = calcDPTable2dirParallel(vars);
        if(profile) dp_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        start = std::chrono::steady_clock::now();
        PickedSet picked = next_path2dir_p(dp, vars, sum_of_weights_total, nr_nbs_total);
        if(profile) next_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        if(picked.nodes.size()==0) break;

        for(auto vi : picked.nodes){
            sum_of_weights_total += vars.weights[vi.layer][vi.element];
            picked_nodes_current.insert(vi);
        }
        start = std::chrono::steady_clock::now();
        update_graph2dir_p(vars, picked);
        if(profile) update_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        nr_nbs_total += picked.nbs.size();
        picked_nbs_current.insert(picked.nbs.begin(), picked.nbs.end());

        if(nr_nbs_total!=0 && sum_of_weights_total/nr_nbs_total > best_solution.value){
            start = std::chrono::steady_clock::now();
            best_solution.value = sum_of_weights_total/nr_nbs_total;
            best_solution.picked_nodes = picked_nodes_current;
            best_solution.picked_nbs = picked_nbs_current;
            if(profile) best_copy_seconds += std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
        } else {
            break;  // overall score didn't improve; no later path can recover it
        }
    }
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "GREEDY_PATHS_PROFILE parallel NDRS"
                  << " total=" << total_seconds
                  << " init=" << init_seconds
                  << " dp=" << dp_seconds
                  << " next_path=" << next_seconds
                  << " update_graph=" << update_seconds
                  << " best_copy=" << best_copy_seconds
                  << " other=" << (total_seconds - init_seconds - dp_seconds - next_seconds - update_seconds - best_copy_seconds)
                  << " iterations=" << iterations
                  << std::endl;
    }
    return best_solution;
}
