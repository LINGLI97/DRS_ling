#include "../include/algorithmWrappers.h"

#include <cmath>
#include <chrono>
#include <cstdlib>
#include <limits>
#include <mutex>
#include <omp.h>
#include <queue>
#include <unordered_set>
#include <vector>

// All helpers are static to avoid ODR conflicts with coneInitializedGreedyPeeling.cpp
namespace {

enum class ShadowModeP {
    PDRS,
    NDRS
};

static double activeWeightP(const std::unordered_set<Vertex>& active, const GreedyGraph& graph) {
    double weight = 0.0;
    for (Vertex v : active)
        weight += graph.node_values[v];
    return weight;
}

static void pruneUnreachableP(std::unordered_set<Vertex>& active, const GreedyGraph& graph) {
    if (active.empty()) return;

    std::vector<char> reachesFromStart(graph.nr_nodes, false);
    std::vector<char> reachesSink(graph.nr_nodes, false);
    std::queue<Vertex> queue;

    for (Vertex v : graph.first_layer) {
        if (active.count(v) == 0 || reachesFromStart[v]) continue;
        reachesFromStart[v] = true;
        queue.push(v);
    }
    while (!queue.empty()) {
        Vertex current = queue.front(); queue.pop();
        for (Vertex next : graph.forward_arcs[current]) {
            if (active.count(next) == 0 || reachesFromStart[next]) continue;
            reachesFromStart[next] = true;
            queue.push(next);
        }
    }

    for (Vertex v : graph.last_layer) {
        if (active.count(v) == 0 || reachesSink[v]) continue;
        reachesSink[v] = true;
        queue.push(v);
    }
    while (!queue.empty()) {
        Vertex current = queue.front(); queue.pop();
        for (Vertex prev : graph.backward_arcs[current]) {
            if (active.count(prev) == 0 || reachesSink[prev]) continue;
            reachesSink[prev] = true;
            queue.push(prev);
        }
    }

    std::vector<Vertex> doomed;
    doomed.reserve(active.size());
    for (Vertex v : active) {
        if (!reachesFromStart[v] || !reachesSink[v])
            doomed.push_back(v);
    }
    for (Vertex v : doomed)
        active.erase(v);
}

static std::unordered_set<Vertex> forwardConeP(Vertex root, const GreedyGraph& graph) {
    std::unordered_set<Vertex> cone;
    std::queue<Vertex> queue;
    cone.insert(root);
    queue.push(root);
    while (!queue.empty()) {
        Vertex current = queue.front(); queue.pop();
        for (Vertex next : graph.forward_arcs[current]) {
            if (cone.insert(next).second)
                queue.push(next);
        }
    }
    return cone;
}

static bool reachesLastLayerP(const std::unordered_set<Vertex>& nodes, const GreedyGraph& graph) {
    for (Vertex v : graph.last_layer) {
        if (nodes.count(v) > 0) return true;
    }
    return false;
}

static std::unordered_set<Vertex> buildShadowSetP(
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    std::unordered_set<Vertex> shadow = active;
    for (Vertex v : active) {
        for (Vertex pred : graph.backward_arcs[v]) shadow.insert(pred);
        if (mode == ShadowModeP::NDRS)
            for (Vertex succ : graph.forward_arcs[v]) shadow.insert(succ);
    }
    return shadow;
}

static double objectiveValueP(
    const std::unordered_set<Vertex>& active,
    const std::unordered_set<Vertex>& shadow,
    const GreedyGraph& graph
) {
    if (shadow.empty()) return 0.0;
    return activeWeightP(active, graph) / static_cast<double>(shadow.size());
}

static double shadowWeightP(
    Vertex shadowNode,
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    double weight = 0.0;
    if (active.count(shadowNode) > 0)
        weight += graph.node_values[shadowNode];
    for (Vertex succ : graph.forward_arcs[shadowNode])
        if (active.count(succ) > 0)
            weight += graph.node_values[succ];
    if (mode == ShadowModeP::NDRS)
        for (Vertex pred : graph.backward_arcs[shadowNode])
            if (active.count(pred) > 0)
                weight += graph.node_values[pred];
    return weight;
}

static std::unordered_set<Vertex> casualtiesFromShadowP(
    Vertex shadowNode,
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    std::unordered_set<Vertex> casualties;
    if (active.count(shadowNode) > 0) casualties.insert(shadowNode);
    for (Vertex succ : graph.forward_arcs[shadowNode])
        if (active.count(succ) > 0) casualties.insert(succ);
    if (mode == ShadowModeP::NDRS)
        for (Vertex pred : graph.backward_arcs[shadowNode])
            if (active.count(pred) > 0) casualties.insert(pred);
    return casualties;
}

static std::unordered_set<Vertex> peelActiveSetP(
    std::unordered_set<Vertex> active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    pruneUnreachableP(active, graph);
    std::unordered_set<Vertex> bestActive = active;
    std::unordered_set<Vertex> shadow = buildShadowSetP(active, graph, mode);
    double bestScore = objectiveValueP(active, shadow, graph);

    while (!shadow.empty() && !active.empty()) {
        Vertex chosenShadow = -1;
        double chosenWeight = std::numeric_limits<double>::max();

        for (Vertex v : shadow) {
            double w = shadowWeightP(v, active, graph, mode);
            if (w + 1e-12 < chosenWeight ||
                (std::abs(w - chosenWeight) <= 1e-12 && (chosenShadow < 0 || v < chosenShadow))) {
                chosenWeight = w;
                chosenShadow = v;
            }
        }
        if (chosenShadow < 0) break;

        auto casualties = casualtiesFromShadowP(chosenShadow, active, graph, mode);
        if (casualties.empty()) {
            shadow.erase(chosenShadow);
            continue;
        }
        for (Vertex v : casualties) active.erase(v);

        pruneUnreachableP(active, graph);
        shadow = buildShadowSetP(active, graph, mode);

        double score = objectiveValueP(active, shadow, graph);
        if (score > bestScore) {
            bestScore = score;
            bestActive = active;
        }
    }
    return bestActive;
}

// Parallel buildShadowSet: each thread collects neighbors into a local vector, then merges.
// Correctness: shadow = active ∪ {backward neighbors of active} [∪ forward neighbors for NDRS].
// Each thread reads graph (read-only) and writes only to its own local_adds. Final merge is
// under a mutex, so insertions into the shared shadow set are serialized correctly.
static std::unordered_set<Vertex> buildShadowSetParallelP(
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    std::unordered_set<Vertex> shadow(active.begin(), active.end());
    std::vector<Vertex> active_vec(active.begin(), active.end());
    int n = (int)active_vec.size();
    std::mutex mtx;

    #pragma omp parallel
    {
        std::vector<Vertex> local_adds;
        #pragma omp for schedule(dynamic) nowait
        for (int i = 0; i < n; i++) {
            Vertex v = active_vec[i];
            for (Vertex pred : graph.backward_arcs[v])
                local_adds.push_back(pred);
            if (mode == ShadowModeP::NDRS)
                for (Vertex succ : graph.forward_arcs[v])
                    local_adds.push_back(succ);
        }
        std::lock_guard<std::mutex> lock(mtx);
        for (Vertex v : local_adds)
            shadow.insert(v);
    }
    return shadow;
}

// Parallel peelActiveSet.
// Outer while loop remains sequential (each step depends on updated active set).
// Two inner operations are parallelized:
//   1. Min-scan over shadow: purely read-only → thread-local min + omp critical merge.
//      Tie-breaking (smaller vertex index) is preserved identically to the serial version.
//   2. Rebuild shadow set after active changes: uses buildShadowSetParallelP above.
static std::unordered_set<Vertex> peelActiveSetParallel(
    std::unordered_set<Vertex> active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    pruneUnreachableP(active, graph);
    std::unordered_set<Vertex> bestActive = active;
    std::unordered_set<Vertex> shadow = buildShadowSetParallelP(active, graph, mode);
    double bestScore = objectiveValueP(active, shadow, graph);

    while (!shadow.empty() && !active.empty()) {
        // Parallel: find the shadow node with minimum shadowWeight.
        // Each thread scans its slice independently (all reads), then critical-section merge.
        std::vector<Vertex> shadow_vec(shadow.begin(), shadow.end());
        int n_shadow = (int)shadow_vec.size();

        Vertex chosenShadow = -1;
        double chosenWeight = std::numeric_limits<double>::max();

        #pragma omp parallel
        {
            Vertex local_chosen = -1;
            double local_weight = std::numeric_limits<double>::max();

            #pragma omp for schedule(dynamic) nowait
            for (int i = 0; i < n_shadow; i++) {
                Vertex v = shadow_vec[i];
                double w = shadowWeightP(v, active, graph, mode);
                if (w + 1e-12 < local_weight ||
                    (std::abs(w - local_weight) <= 1e-12 &&
                     (local_chosen < 0 || v < local_chosen))) {
                    local_weight = w;
                    local_chosen = v;
                }
            }

            // Merge thread-local minimum into global using the same tie-breaking rule.
            #pragma omp critical
            {
                if (local_chosen >= 0) {
                    if (local_weight + 1e-12 < chosenWeight ||
                        (std::abs(local_weight - chosenWeight) <= 1e-12 &&
                         (chosenShadow < 0 || local_chosen < chosenShadow))) {
                        chosenWeight = local_weight;
                        chosenShadow = local_chosen;
                    }
                }
            }
        }

        if (chosenShadow < 0) break;

        auto casualties = casualtiesFromShadowP(chosenShadow, active, graph, mode);
        if (casualties.empty()) {
            shadow.erase(chosenShadow);
            continue;
        }
        for (Vertex v : casualties) active.erase(v);

        pruneUnreachableP(active, graph);
        shadow = buildShadowSetParallelP(active, graph, mode);  // parallel rebuild

        double score = objectiveValueP(active, shadow, graph);
        if (score > bestScore) {
            bestScore = score;
            bestActive = active;
        }
    }
    return bestActive;
}

// Parallel: each root's cone is independent — use thread-local best + mutex reduction.
static std::unordered_set<Vertex> selectBestConeParallel(const GreedyGraph& graph, ShadowModeP mode) {
    std::vector<Vertex> roots(graph.first_layer.begin(), graph.first_layer.end());
    int n_roots = (int)roots.size();

    double bestScore = 0.0;
    std::unordered_set<Vertex> bestActive;
    std::mutex mtx;

    #pragma omp parallel for schedule(dynamic)
    for (int i = 0; i < n_roots; i++) {
        Vertex root = roots[i];
        std::unordered_set<Vertex> cone = forwardConeP(root, graph);
        if (!reachesLastLayerP(cone, graph)) continue;

        std::unordered_set<Vertex> coneShadow = buildShadowSetP(cone, graph, mode);
        double score = objectiveValueP(cone, coneShadow, graph);

        std::lock_guard<std::mutex> lock(mtx);
        if (score > bestScore) {
            bestScore = score;
            bestActive = cone;
            pruneUnreachableP(bestActive, graph);
        }
    }
    return bestActive;
}

static Algorithms::Solution buildSolutionP(
    const MPGraphAsGreedyGraph& mappedGraph,
    const std::unordered_set<Vertex>& active,
    ShadowModeP mode
) {
    std::set<VertexIndex> pickedNodes;
    std::set<VertexIndex> neighbors;
    const GreedyGraph& graph = mappedGraph.greedyGraph;
    std::unordered_set<Vertex> shadow = buildShadowSetP(active, graph, mode);

    for (Vertex v : active)
        pickedNodes.insert(mappedGraph.intToVertexIndex[v]);
    for (Vertex v : shadow)
        neighbors.insert(mappedGraph.intToVertexIndex[v]);

    float value = 0.0f;
    if (!shadow.empty())
        value = static_cast<float>(objectiveValueP(active, shadow, graph));

    return {value, pickedNodes, neighbors, true};
}

}  // namespace

namespace Algorithms {

Solution coneInitializedGreedyPeelingPDRSParallel(const MultipartiteSetGraph& graph) {
    const bool profile = std::getenv("DRS_PROFILE_CGP") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    auto start = std::chrono::steady_clock::now();
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, false);
    double map_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    auto initialActive = selectBestConeParallel(mappedGraph.greedyGraph, ShadowModeP::PDRS);
    double select_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    auto bestActive = peelActiveSetParallel(initialActive, mappedGraph.greedyGraph, ShadowModeP::PDRS);
    double peel_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    Solution sol = buildSolutionP(mappedGraph, bestActive, ShadowModeP::PDRS);
    double build_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "CGP_PROFILE parallel PDRS"
                  << " total=" << total_seconds
                  << " map=" << map_seconds
                  << " select_cone=" << select_seconds
                  << " peel=" << peel_seconds
                  << " build_solution=" << build_seconds
                  << " initial_active=" << initialActive.size()
                  << " best_active=" << bestActive.size()
                  << std::endl;
    }
    return sol;
}

Solution coneInitializedGreedyPeelingNDRSParallel(const MultipartiteSetGraph& graph) {
    const bool profile = std::getenv("DRS_PROFILE_CGP") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    auto start = std::chrono::steady_clock::now();
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, true);
    double map_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    auto initialActive = selectBestConeParallel(mappedGraph.greedyGraph, ShadowModeP::NDRS);
    double select_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    auto bestActive = peelActiveSetParallel(initialActive, mappedGraph.greedyGraph, ShadowModeP::NDRS);
    double peel_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    Solution sol = buildSolutionP(mappedGraph, bestActive, ShadowModeP::NDRS);
    double build_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "CGP_PROFILE parallel NDRS"
                  << " total=" << total_seconds
                  << " map=" << map_seconds
                  << " select_cone=" << select_seconds
                  << " peel=" << peel_seconds
                  << " build_solution=" << build_seconds
                  << " initial_active=" << initialActive.size()
                  << " best_active=" << bestActive.size()
                  << std::endl;
    }
    return sol;
}

}  // namespace Algorithms
