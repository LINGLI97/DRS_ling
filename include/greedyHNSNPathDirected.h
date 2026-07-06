#ifndef GREEDY_HNSN_PATH_DIRECTED_H
#define GREEDY_HNSN_PATH_DIRECTED_H

#include <list>
#include <vector>
#include <set>
#include <unordered_set>
#include <unordered_map>
#include <map>
#include <iostream>
#include "mpGraphInterface.h"

typedef int Vertex;

struct GreedyGraph {
    int nr_nodes;
    std::vector<std::unordered_set<Vertex>> forward_arcs;
    std::vector<std::unordered_set<Vertex>> backward_arcs;
    std::vector<float> node_values;

    int nr_neighbors;
    std::vector<std::unordered_set<Vertex>> nb_to_nodes;
    std::vector<std::unordered_set<Vertex>> node_to_nbs;

    std::vector<Vertex> first_layer;
    std::vector<Vertex> last_layer;
};

struct GreedyAlgorithmVariables {
    std::unordered_map<Vertex,float> nb_values_map;
    std::set<std::pair<float,Vertex>> nb_values_set;
    float sum_of_nodes;

    std::set<Vertex> current_nb_set;
    std::set<Vertex> current_node_set;

    std::vector<float> acc_neighbor_values;

    // pre-allocated scratch buffers for implicationDFS (avoids per-call allocation)
    std::vector<int> _fwd_count;
    std::vector<int> _bwd_count;
    std::vector<Vertex> _touched;
};

struct GreedySolution{
    float value;
    std::set<Vertex> nodes;
    std::set<Vertex> nbs;
};

struct MPGraphAsGreedyGraph{
    GreedyGraph greedyGraph;
    std::map<VertexIndex,Vertex> vertexIndexToInt;
    std::vector<VertexIndex> intToVertexIndex;
};

// Stores the graph in the right data structure for the greedy peeling algorithm.
// forwardNeighborConstraints=false for PDRS, true for NDRS.
MPGraphAsGreedyGraph mpGraphToGreedyGraph(const MPGraphInterface* mpGraphPointer, bool forwardNeighborConstraints);

// Finds nodes that can never be part of a reachable subset.
std::list<Vertex> find_unreachables(const GreedyGraph& graph);

// Internal helpers — exposed so parallel implementations can reuse them.
std::unordered_set<Vertex> implicationDFS(Vertex current_nb, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
void update_nb_value(Vertex nb, float diff, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
void removeNode(Vertex chosen_node, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
void removeNeighbor(Vertex chosen_nb, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph, const std::vector<float>& acc_neighbor_values);
GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph);

// update_nb_sets: only runs DFS for neighbors in affected_nbs.
void update_nb_sets(GreedyGraph& graph, GreedyAlgorithmVariables& vars,
                    const std::unordered_set<Vertex>& affected_nbs);

GreedySolution greedyAlgorithm(GreedyGraph graph, std::vector<float>& accNeighborValues);

#endif //GREEDY_HNSN_PATH_DIRECTED_H
