#include "../include/singlePathDynParallel.h"
#include <unordered_map>
#include <cstddef>
#include <omp.h>
#include <chrono>
#include <cstdlib>

static inline double dyn_parallel_now_seconds(){
    return std::chrono::duration<double>(
        std::chrono::high_resolution_clock::now().time_since_epoch()).count();
}

struct DynSinglePathParallelProfile{
    bool enabled = std::getenv("DRS_PROFILE_DYN_SINGLE_PATH") != nullptr;
    double adjacency = 0.0;
    double weights = 0.0;
    double dp_init = 0.0;
    double dp = 0.0;
    double best_scan = 0.0;
    double traceback = 0.0;
    double solution = 0.0;
};

static void print_dyn_parallel_profile(const char* direction,
                                       const DynSinglePathParallelProfile& profile,
                                       double total, int layers, size_t vertices,
                                       size_t edges, bool run_parallel){
    if(!profile.enabled) return;
    std::cerr << "DYN_SINGLE_PATH_PROFILE parallel " << direction
              << " total=" << total
              << " adjacency=" << profile.adjacency
              << " weights=" << profile.weights
              << " dp_init=" << profile.dp_init
              << " dp=" << profile.dp
              << " best_scan=" << profile.best_scan
              << " traceback=" << profile.traceback
              << " solution=" << profile.solution
              << " layers=" << layers
              << " vertices=" << vertices
              << " edges=" << edges
              << " run_parallel=" << (run_parallel ? 1 : 0)
              << " threads=" << omp_get_max_threads()
              << std::endl;
}

static bool use_parallel_ndrs_dp(size_t edge_count, size_t vertex_count){
    return omp_get_max_threads() > 1 && edge_count >= 100000 && edge_count >= vertex_count * 4;
}

static size_t create_adjacency_lists_p(const MPGraphInterface& mpGraph, MPArcList& forwardEdges, MPArcList& backwardEdges){
    for(int layer=0; layer<mpGraph.getLayers(); layer++){
        int eltIntLayer = mpGraph.getElementsInLayer(layer);
        forwardEdges[layer] = std::vector<std::vector<int>>(eltIntLayer);
        backwardEdges[layer] = std::vector<std::vector<int>>(eltIntLayer);
    }
    std::unique_ptr<EdgeIterator> it = mpGraph.getEdgeIterator();
    size_t edge_count = 0;
    while(it->has_next()){
        Edge e = it->current();
        VertexIndex vi1 = e.first;
        VertexIndex vi2 = e.second;
        forwardEdges[vi1.layer][vi1.element].push_back(vi2.element);
        backwardEdges[vi2.layer][vi2.element].push_back(vi1.element);
        edge_count++;
        it->next();
    }
    for(int layer=0; layer<mpGraph.getLayers(); layer++){
        for(int element=0; element<mpGraph.getElementsInLayer(layer); element++){
            sort(forwardEdges[layer][element].begin(),forwardEdges[layer][element].end());
            sort(backwardEdges[layer][element].begin(),backwardEdges[layer][element].end());
        }
    }
    return edge_count;
}


// PDRS: each x in a layer writes only to dp[layer][x] — no conflicts between threads.
SinglePathDynSol singlePathDyn1DirNbsParallel(const MPGraphInterface& mpGraph){
    DynSinglePathParallelProfile profile;
    const double total_start = dyn_parallel_now_seconds();
    double phase_start = dyn_parallel_now_seconds();
    MPArcList forwardEdges(mpGraph.getLayers());
    MPArcList backwardEdges(mpGraph.getLayers());
    size_t edge_count = create_adjacency_lists_p(mpGraph, forwardEdges, backwardEdges);
    profile.adjacency += dyn_parallel_now_seconds() - phase_start;

    int nr_layers = mpGraph.getLayers();
    std::vector<int> eltsPerLayer;
    size_t vertex_count = 0;
    for(int layer=0; layer<nr_layers; layer++)
        eltsPerLayer.push_back(mpGraph.getElementsInLayer(layer));
    for(int elts : eltsPerLayer)
        vertex_count += elts;
    const bool run_parallel = use_parallel_ndrs_dp(edge_count, vertex_count);

    struct FloatInt{
        float sum_of_weights;
        int last_node;
    };

    std::vector<std::vector<float>> weights(nr_layers);
    phase_start = dyn_parallel_now_seconds();
    for(int layer=0; layer<nr_layers; layer++){
        weights[layer].resize(eltsPerLayer[layer]);
        for(int x=0; x<eltsPerLayer[layer]; x++)
            weights[layer][x] = mpGraph.getValue({layer,x});
    }
    profile.weights += dyn_parallel_now_seconds() - phase_start;

    std::vector<std::vector<std::map<int,FloatInt>>> dp(nr_layers);

    dp[0].resize(eltsPerLayer[0]);
    phase_start = dyn_parallel_now_seconds();
    #pragma omp parallel for schedule(static) if(run_parallel)
    for(int x=0; x<eltsPerLayer[0]; x++){
        dp[0][x][1] = {weights[0][x], 0};
    }
    profile.dp_init += dyn_parallel_now_seconds() - phase_start;

    phase_start = dyn_parallel_now_seconds();
    for(int layer=1; layer<nr_layers; layer++){
        dp[layer].resize(eltsPerLayer[layer]);
        #pragma omp parallel for schedule(static) if(run_parallel)
        for(int x=0; x<eltsPerLayer[layer]; x++){
            int xLeftNbs = backwardEdges[layer][x].size();
            float xWeight = weights[layer][x];
            auto& xTable = dp[layer][x];
            for(int y : backwardEdges[layer][x]){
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
    profile.dp += dyn_parallel_now_seconds() - phase_start;

    int best_last_element = -1;
    float best_weight = 0;
    int best_nr_nbs = 1;
    phase_start = dyn_parallel_now_seconds();
    for(int x=0; x<eltsPerLayer[nr_layers-1]; x++){
        for(const auto& mapResult : dp[nr_layers-1][x]){
            float sum_of_weights_cand = mapResult.second.sum_of_weights;
            int nr_nbs_can = mapResult.first;
            if(best_weight/best_nr_nbs < sum_of_weights_cand/nr_nbs_can){
                best_last_element = x;
                best_nr_nbs = nr_nbs_can;
                best_weight = sum_of_weights_cand;
            }
        }
    }
    profile.best_scan += dyn_parallel_now_seconds() - phase_start;

    SinglePathDynSol sol;
    if(best_last_element==-1){
        print_dyn_parallel_profile("PDRS", profile,
                                   dyn_parallel_now_seconds() - total_start,
                                   nr_layers, vertex_count, edge_count, run_parallel);
        return {0,{},{}};
    }

    sol.max_value = best_weight/best_nr_nbs;
    sol.picked_nodes.insert({nr_layers-1, best_last_element});

    int current_element = best_last_element;
    int current_nr_nbs = best_nr_nbs;
    phase_start = dyn_parallel_now_seconds();
    for(int layer=nr_layers-1; layer>0; layer--){
        for(int y : backwardEdges[layer][current_element])
            sol.picked_neighbors.insert({layer-1, y});
        int previous_node = dp[layer][current_element][current_nr_nbs].last_node;
        current_nr_nbs -= backwardEdges[layer][current_element].size();
        current_element = previous_node;
        sol.picked_nodes.insert({layer-1, current_element});
    }
    profile.traceback += dyn_parallel_now_seconds() - phase_start;
    print_dyn_parallel_profile("PDRS", profile,
                               dyn_parallel_now_seconds() - total_start,
                               nr_layers, vertex_count, edge_count, run_parallel);
    return sol;
}


// NDRS: dp[layer][y][z][k].
// Layer 0 and later layers are y-outer, so each thread owns dp[layer][y].
SinglePathDynSol singlePathDynNbsParallel(const MPGraphInterface& mpGraph){
    DynSinglePathParallelProfile profile;
    const double total_start = dyn_parallel_now_seconds();
    double phase_start = dyn_parallel_now_seconds();
    MPArcList forwardEdges(mpGraph.getLayers());
    MPArcList backwardEdges(mpGraph.getLayers());
    size_t edge_count = create_adjacency_lists_p(mpGraph, forwardEdges, backwardEdges);
    profile.adjacency += dyn_parallel_now_seconds() - phase_start;

    int nr_layers = mpGraph.getLayers();
    std::vector<int> eltsPerLayer;
    size_t vertex_count = 0;
    for(int layer=0; layer<nr_layers; layer++)
        eltsPerLayer.push_back(mpGraph.getElementsInLayer(layer));
    for(int elts : eltsPerLayer)
        vertex_count += elts;
    const bool run_parallel = use_parallel_ndrs_dp(edge_count, vertex_count);

    struct FloatInt{
        float sum_of_weights;
        int last_node;
    };

    std::vector<std::vector<float>> weights(nr_layers);
    phase_start = dyn_parallel_now_seconds();
    for(int layer=0; layer<nr_layers; layer++){
        weights[layer].resize(eltsPerLayer[layer]);
        for(int x=0; x<eltsPerLayer[layer]; x++)
            weights[layer][x] = mpGraph.getValue({layer,x});
    }
    profile.weights += dyn_parallel_now_seconds() - phase_start;

    using SparseDPRow = std::unordered_map<int, std::map<int,FloatInt>>;
    std::vector<std::vector<SparseDPRow>> dp;
    dp.resize(nr_layers - 1);
    for(int layer=0; layer<nr_layers-1; layer++)
        dp[layer].resize(eltsPerLayer[layer]);

    // Layer 0 init: y-outer (equivalent to original z-outer, but each thread writes its own dp[0][y]).
    // y in layer 0, z in forwardEdges[0][y] (= layer 1 forward neighbors of y).
    phase_start = dyn_parallel_now_seconds();
    #pragma omp parallel for schedule(dynamic) if(run_parallel)
    for(int y=0; y<eltsPerLayer[0]; y++){
        for(int z : forwardEdges[0][y]){
            int nr_nbs = (int)backwardEdges[1][z].size();
            dp[0][y][z][nr_nbs] = {weights[0][y] + weights[1][z], -1};
        }
    }
    profile.dp_init += dyn_parallel_now_seconds() - phase_start;

    phase_start = dyn_parallel_now_seconds();
    for(int layer=1; layer<nr_layers-1; layer++){
        #pragma omp parallel for schedule(dynamic) if(run_parallel)
        for(int y=0; y<eltsPerLayer[layer]; y++){
            auto& yRow = dp[layer][y];
            for(int x : backwardEdges[layer][y]){
                auto yit = dp[layer-1][x].find(y);
                if(yit == dp[layer-1][x].end()) continue;

                std::vector<int>& nbs_from_left = forwardEdges[layer-1][x];
                for(int z : forwardEdges[layer][y]){
                    std::vector<int>& nbs_from_right = backwardEdges[layer+1][z];
                    int nr_shared_nbs = 0;
                    int i=0, j=0;
                    while(i<(int)nbs_from_left.size() && j<(int)nbs_from_right.size()){
                        if(nbs_from_left[i]==nbs_from_right[j]){ nr_shared_nbs++; i++; j++; }
                        else if(nbs_from_left[i]<nbs_from_right[j]) i++;
                        else j++;
                    }
                    int extra_nbs = (int)nbs_from_left.size() + (int)nbs_from_right.size() - nr_shared_nbs;

                    auto& zTable = yRow[z];
                    for(const auto& fi : yit->second){
                        int new_total_nbs = fi.first + extra_nbs;
                        float new_weight = fi.second.sum_of_weights + weights[layer+1][z];
                        auto entry_it = zTable.find(new_total_nbs);
                        if(entry_it == zTable.end() || entry_it->second.sum_of_weights < new_weight)
                            zTable[new_total_nbs] = {new_weight, x};
                    }
                }
            }
        }
    }
    profile.dp += dyn_parallel_now_seconds() - phase_start;

    float highest_path_value = 0;
    int best_x=-1, best_y=-1, best_z=-1, remaining_nbs=0;
    phase_start = dyn_parallel_now_seconds();
    for(int y=0; y<eltsPerLayer[nr_layers-2]; y++){
        for(int z : forwardEdges[nr_layers-2][y]){
            auto zit = dp[nr_layers-2][y].find(z);
            if(zit == dp[nr_layers-2][y].end()) continue;
            for(const auto& fi : zit->second){
                int nr_nbs = fi.first + (int)forwardEdges[nr_layers-2][y].size();
                float sum_of_weights = fi.second.sum_of_weights;
                if(sum_of_weights/nr_nbs > highest_path_value){
                    best_x = fi.second.last_node;
                    best_y = y;
                    best_z = z;
                    highest_path_value = sum_of_weights/nr_nbs;
                    remaining_nbs = fi.first;
                }
            }
        }
    }
    profile.best_scan += dyn_parallel_now_seconds() - phase_start;
    if(best_z==-1){
        print_dyn_parallel_profile("NDRS", profile,
                                   dyn_parallel_now_seconds() - total_start,
                                   nr_layers, vertex_count, edge_count, run_parallel);
        return {0,{},{}};
    }

    SinglePathDynSol solution;
    solution.max_value = highest_path_value;
    std::vector<int> sequence = {best_z, best_y, best_x};
    int current_x = best_x, current_y = best_y, current_z = best_z;
    phase_start = dyn_parallel_now_seconds();
    for(int layer=nr_layers-3; layer>0; layer--){
        std::vector<int>& nbs_from_left = forwardEdges[layer][current_x];
        std::vector<int>& nbs_from_right = backwardEdges[layer+2][current_z];
        remaining_nbs -= (int)nbs_from_left.size() + (int)nbs_from_right.size();
        int i=0, j=0;
        while(i<(int)nbs_from_left.size() && j<(int)nbs_from_right.size()){
            if(nbs_from_left[i]==nbs_from_right[j]){ remaining_nbs++; i++; j++; }
            else if(nbs_from_left[i]<nbs_from_right[j]) i++;
            else j++;
        }
        int new_elt = dp[layer][current_x].at(current_y).at(remaining_nbs).last_node;
        sequence.push_back(new_elt);
        current_z = current_y;
        current_y = current_x;
        current_x = new_elt;
    }
    profile.traceback += dyn_parallel_now_seconds() - phase_start;

    phase_start = dyn_parallel_now_seconds();
    for(int layer=nr_layers-1; layer>=0; layer--){
        int current_node = sequence[nr_layers-1-layer];
        solution.picked_nodes.insert({layer, current_node});
        if(layer<nr_layers-1)
            for(int elt : forwardEdges[layer][current_node])
                solution.picked_neighbors.insert({layer+1, elt});
        if(layer>0)
            for(int elt : backwardEdges[layer][current_node])
                solution.picked_neighbors.insert({layer-1, elt});
    }
    profile.solution += dyn_parallel_now_seconds() - phase_start;
    print_dyn_parallel_profile("NDRS", profile,
                               dyn_parallel_now_seconds() - total_start,
                               nr_layers, vertex_count, edge_count, run_parallel);
    return solution;
}
