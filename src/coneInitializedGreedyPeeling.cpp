#include "../include/algorithmWrappers.h"

#include <cmath>
#include <chrono>
#include <cstdlib>
#include <limits>
#include <queue>
#include <unordered_set>
#include <vector>

namespace {

enum class ShadowMode {
    PDRS,
    NDRS
};

double activeWeight(const std::unordered_set<Vertex>& active, const GreedyGraph& graph) {
    double weight = 0.0;
    for (Vertex v : active) {
        weight += graph.node_values[v];
    }
    return weight;
}

void pruneUnreachable(std::unordered_set<Vertex>& active, const GreedyGraph& graph) {
    if (active.empty()) {
        return;
    }

    std::vector<char> reachesFromStart(graph.nr_nodes, false);
    std::vector<char> reachesSink(graph.nr_nodes, false);
    std::queue<Vertex> queue;

    for (Vertex v : graph.first_layer) {
        if (active.count(v) == 0 || reachesFromStart[v]) {
            continue;
        }
        reachesFromStart[v] = true;
        queue.push(v);
    }

    while (!queue.empty()) {
        Vertex current = queue.front();
        queue.pop();
        for (Vertex next : graph.forward_arcs[current]) {
            if (active.count(next) == 0 || reachesFromStart[next]) {
                continue;
            }
            reachesFromStart[next] = true;
            queue.push(next);
        }
    }

    for (Vertex v : graph.last_layer) {
        if (active.count(v) == 0 || reachesSink[v]) {
            continue;
        }
        reachesSink[v] = true;
        queue.push(v);
    }

    while (!queue.empty()) {
        Vertex current = queue.front();
        queue.pop();
        for (Vertex prev : graph.backward_arcs[current]) {
            if (active.count(prev) == 0 || reachesSink[prev]) {
                continue;
            }
            reachesSink[prev] = true;
            queue.push(prev);
        }
    }

    std::vector<Vertex> doomed;
    doomed.reserve(active.size());
    for (Vertex v : active) {
        if (!reachesFromStart[v] || !reachesSink[v]) {
            doomed.push_back(v);
        }
    }

    for (Vertex v : doomed) {
        active.erase(v);
    }
}

std::unordered_set<Vertex> forwardCone(Vertex root, const GreedyGraph& graph) {
    std::unordered_set<Vertex> cone;
    std::queue<Vertex> queue;
    cone.insert(root);
    queue.push(root);

    while (!queue.empty()) {
        Vertex current = queue.front();
        queue.pop();
        for (Vertex next : graph.forward_arcs[current]) {
            if (cone.insert(next).second) {
                queue.push(next);
            }
        }
    }

    return cone;
}

bool reachesLastLayer(const std::unordered_set<Vertex>& nodes, const GreedyGraph& graph) {
    for (Vertex v : graph.last_layer) {
        if (nodes.count(v) > 0) {
            return true;
        }
    }
    return false;
}

std::unordered_set<Vertex> buildShadowSet(
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowMode mode
) {
    std::unordered_set<Vertex> shadow = active;
    for (Vertex v : active) {
        for (Vertex pred : graph.backward_arcs[v]) {
            shadow.insert(pred);
        }
        if (mode == ShadowMode::NDRS) {
            for (Vertex succ : graph.forward_arcs[v]) {
                shadow.insert(succ);
            }
        }
    }
    return shadow;
}

double objectiveValue(
    const std::unordered_set<Vertex>& active,
    const std::unordered_set<Vertex>& shadow,
    const GreedyGraph& graph
) {
    if (shadow.empty()) {
        return 0.0;
    }
    return activeWeight(active, graph) / static_cast<double>(shadow.size());
}

double shadowWeight(
    Vertex shadowNode,
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowMode mode
) {
    double weight = 0.0;
    if (active.count(shadowNode) > 0) {
        weight += graph.node_values[shadowNode];
    }
    for (Vertex succ : graph.forward_arcs[shadowNode]) {
        if (active.count(succ) > 0) {
            weight += graph.node_values[succ];
        }
    }
    if (mode == ShadowMode::NDRS) {
        for (Vertex pred : graph.backward_arcs[shadowNode]) {
            if (active.count(pred) > 0) {
                weight += graph.node_values[pred];
            }
        }
    }
    return weight;
}

std::unordered_set<Vertex> casualtiesFromShadow(
    Vertex shadowNode,
    const std::unordered_set<Vertex>& active,
    const GreedyGraph& graph,
    ShadowMode mode
) {
    std::unordered_set<Vertex> casualties;
    if (active.count(shadowNode) > 0) {
        casualties.insert(shadowNode);
    }
    for (Vertex succ : graph.forward_arcs[shadowNode]) {
        if (active.count(succ) > 0) {
            casualties.insert(succ);
        }
    }
    if (mode == ShadowMode::NDRS) {
        for (Vertex pred : graph.backward_arcs[shadowNode]) {
            if (active.count(pred) > 0) {
                casualties.insert(pred);
            }
        }
    }
    return casualties;
}

std::unordered_set<Vertex> peelActiveSet(
    std::unordered_set<Vertex> active,
    const GreedyGraph& graph,
    ShadowMode mode
) {
    pruneUnreachable(active, graph);
    std::unordered_set<Vertex> bestActive = active;
    std::unordered_set<Vertex> shadow = buildShadowSet(active, graph, mode);
    double bestScore = objectiveValue(active, shadow, graph);

    // Recompute the current shadow set after each peel step so the state stays
    // faithful to the paper's denominator definition.
    while (!shadow.empty() && !active.empty()) {
        Vertex chosenShadow = -1;
        double chosenWeight = std::numeric_limits<double>::max();

        for (Vertex v : shadow) {
            double currentWeight = shadowWeight(v, active, graph, mode);
            if (currentWeight + 1e-12 < chosenWeight ||
                (std::abs(currentWeight - chosenWeight) <= 1e-12 &&
                 (chosenShadow < 0 || v < chosenShadow))) {
                chosenWeight = currentWeight;
                chosenShadow = v;
            }
        }

        if (chosenShadow < 0) {
            break;
        }

        std::unordered_set<Vertex> casualties =
            casualtiesFromShadow(chosenShadow, active, graph, mode);

        if (casualties.empty()) {
            shadow.erase(chosenShadow);
            continue;
        }

        for (Vertex v : casualties) {
            active.erase(v);
        }

        pruneUnreachable(active, graph);
        shadow = buildShadowSet(active, graph, mode);

        double currentScore = objectiveValue(active, shadow, graph);
        if (currentScore > bestScore) {
            bestScore = currentScore;
            bestActive = active;
        }
    }

    return bestActive;
}

Algorithms::Solution buildSolution(
    const MPGraphAsGreedyGraph& mappedGraph,
    const std::unordered_set<Vertex>& active,
    ShadowMode mode
) {
    std::set<VertexIndex> pickedNodes;
    std::set<VertexIndex> neighbors;
    const GreedyGraph& graph = mappedGraph.greedyGraph;
    std::unordered_set<Vertex> shadow = buildShadowSet(active, graph, mode);

    for (Vertex v : active) {
        pickedNodes.insert(mappedGraph.intToVertexIndex[v]);
    }
    for (Vertex v : shadow) {
        neighbors.insert(mappedGraph.intToVertexIndex[v]);
    }

    float value = 0.0f;
    if (!shadow.empty()) {
        value = static_cast<float>(objectiveValue(active, shadow, graph));
    }

    return {value, pickedNodes, neighbors, true};
}

std::unordered_set<Vertex> selectBestCone(const GreedyGraph& graph, ShadowMode mode) {
    double bestScore = 0.0;
    std::unordered_set<Vertex> bestActive;

    for (Vertex root : graph.first_layer) {
        std::unordered_set<Vertex> cone = forwardCone(root, graph);
        if (!reachesLastLayer(cone, graph)) {
            continue;
        }

        std::unordered_set<Vertex> coneShadow =
            buildShadowSet(cone, graph, mode);
        double score = objectiveValue(cone, coneShadow, graph);
        if (score <= bestScore) {
            continue;
        }

        bestScore = score;
        bestActive = cone;
        pruneUnreachable(bestActive, graph);
    }

    return bestActive;
}

}  // namespace

namespace Algorithms {

Solution coneInitializedGreedyPeelingPDRS(const MultipartiteSetGraph& graph) {
    const bool profile = std::getenv("DRS_PROFILE_CGP") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    auto start = std::chrono::steady_clock::now();
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, false);
    double map_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    std::unordered_set<Vertex> initialActive =
        selectBestCone(mappedGraph.greedyGraph, ShadowMode::PDRS);
    double select_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    std::unordered_set<Vertex> bestActive =
        peelActiveSet(initialActive, mappedGraph.greedyGraph, ShadowMode::PDRS);
    double peel_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    Solution sol = buildSolution(mappedGraph, bestActive, ShadowMode::PDRS);
    double build_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "CGP_PROFILE serial PDRS"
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

Solution coneInitializedGreedyPeelingNDRS(const MultipartiteSetGraph& graph) {
    const bool profile = std::getenv("DRS_PROFILE_CGP") != nullptr;
    const auto total_start = std::chrono::steady_clock::now();
    auto start = std::chrono::steady_clock::now();
    MPGraphAsGreedyGraph mappedGraph = mpGraphToGreedyGraph(&graph, true);
    double map_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    std::unordered_set<Vertex> initialActive =
        selectBestCone(mappedGraph.greedyGraph, ShadowMode::NDRS);
    double select_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    std::unordered_set<Vertex> bestActive =
        peelActiveSet(initialActive, mappedGraph.greedyGraph, ShadowMode::NDRS);
    double peel_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    start = std::chrono::steady_clock::now();
    Solution sol = buildSolution(mappedGraph, bestActive, ShadowMode::NDRS);
    double build_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    if(profile){
        double total_seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - total_start).count();
        std::cerr << "CGP_PROFILE serial NDRS"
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
