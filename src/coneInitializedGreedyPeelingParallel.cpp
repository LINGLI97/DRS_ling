#include "../include/algorithmWrappers.h"
#include "../include/coneReachability.h"
#include <atomic>

#include <cmath>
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
    pruneConeUnreachable(active,graph);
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

// Deterministic shadow construction, without the old mutex-protected merge.
static std::unordered_set<Vertex> buildShadowSetParallelP(
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowModeP mode
) {
    // Hash-set insertion was serialized by a mutex anyway. Preserve serial
    // insertion order and avoid staging/merging thread-local neighbor vectors.
    return buildShadowSetP(active,graph,mode);
}

// Parallel peelActiveSet.
// Outer while loop remains sequential (each step depends on updated active set).
// Shadow weights are evaluated in parallel; selection follows serial order.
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
        // Parallel weight evaluation followed by deterministic selection.
        std::vector<Vertex> shadow_vec(shadow.begin(), shadow.end());
        int n_shadow = (int)shadow_vec.size();

        Vertex chosenShadow = -1;
        double chosenWeight = std::numeric_limits<double>::max();

        std::vector<double> shadow_weights(n_shadow);
        #pragma omp parallel for schedule(dynamic) if(n_shadow >= 4096)
        for(int i=0;i<n_shadow;++i)
            shadow_weights[i]=shadowWeightP(shadow_vec[i],active,graph,mode);

        // Apply the serial comparator in serial iteration order. Its epsilon
        // relation is not transitive, so an unordered parallel reduction is
        // not equivalent for very close weights.
        for(int i=0;i<n_shadow;++i) {
            Vertex v=shadow_vec[i]; double w=shadow_weights[i];
            if(w+1e-12<chosenWeight ||
               (std::abs(w-chosenWeight)<=1e-12 && (chosenShadow<0 || v<chosenShadow))) {
                chosenWeight=w;chosenShadow=v;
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
    std::atomic<double> publishedBest{0.0};
    Vertex bestRoot = -1;
    std::unordered_set<Vertex> bestActive;
    std::mutex mtx;

    #pragma omp parallel for schedule(dynamic)
    for (int i = 0; i < n_roots; i++) {
        Vertex root = roots[i];
        std::unordered_set<Vertex> cone = forwardConeP(root, graph);
        if (!reachesLastLayerP(cone, graph)) continue;

        std::unordered_set<Vertex> coneShadow = buildShadowSetP(cone, graph, mode);
        double score = objectiveValueP(cone, coneShadow, graph);

        // Scores only increase: a stale lower bound may take an unnecessary
        // lock, but can never skip a genuine improvement.
        if(score<publishedBest.load(std::memory_order_relaxed)) continue;
        std::lock_guard<std::mutex> lock(mtx);
        if (score > bestScore || (score == bestScore && bestRoot >= 0 && root < bestRoot)) {
            bestScore = score;
            bestRoot = root;
            bestActive = std::move(cone);
            publishedBest.store(bestScore,std::memory_order_relaxed);
        }
    }
    // Selection compares unpruned cone scores; prune only the final winner.
    pruneUnreachableP(bestActive, graph);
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
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, false);
    auto initialActive = selectBestConeParallel(mappedGraph.greedyGraph, ShadowModeP::PDRS);
    auto bestActive = peelActiveSetParallel(initialActive, mappedGraph.greedyGraph, ShadowModeP::PDRS);
    return buildSolutionP(mappedGraph, bestActive, ShadowModeP::PDRS);
}

Solution coneInitializedGreedyPeelingNDRSParallel(const MultipartiteSetGraph& graph) {
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, true);
    auto initialActive = selectBestConeParallel(mappedGraph.greedyGraph, ShadowModeP::NDRS);
    auto bestActive = peelActiveSetParallel(initialActive, mappedGraph.greedyGraph, ShadowModeP::NDRS);
    return buildSolutionP(mappedGraph, bestActive, ShadowModeP::NDRS);
}

}  // namespace Algorithms
