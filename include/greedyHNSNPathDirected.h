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
#include "snpProfile.h"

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
    std::unordered_map<Vertex,double> nb_values_map;
    std::set<std::pair<double,Vertex>> nb_values_set;
    double sum_of_nodes;

    std::set<Vertex> current_nb_set;
    std::set<Vertex> current_node_set;
    // Monotone deletion history used to restore only the final best solution.
    std::vector<Vertex> removed_nodes;
    bool track_removed_nodes = false;

    std::vector<double> acc_neighbor_values;

    // pre-allocated scratch buffers for implicationDFS (avoids per-call allocation)
    std::vector<int> _fwd_count;
    std::vector<int> _bwd_count;
    std::vector<Vertex> _touched;
};

struct GreedySolution{
    double value;
    std::set<Vertex> nodes;
    std::set<Vertex> nbs;
};

struct GreedyBestCheckpoint {
    std::set<Vertex> nodes, neighbors;
    std::vector<Vertex> removed_neighbors;
    size_t node_end=0, neighbor_end=0;
    explicit GreedyBestCheckpoint(GreedyAlgorithmVariables& vars)
        :nodes(vars.current_node_set),neighbors(vars.current_nb_set) {
        vars.track_removed_nodes=!SnpProfile::baseline;
    }
    void removed(Vertex nb) { if(!SnpProfile::baseline) removed_neighbors.push_back(nb); }
    void improve(const GreedyAlgorithmVariables& vars) {
        if(SnpProfile::baseline) {nodes=vars.current_node_set;neighbors=vars.current_nb_set;}
        else {node_end=vars.removed_nodes.size();neighbor_end=removed_neighbors.size();}
    }
    GreedySolution finish(double value,const GreedyAlgorithmVariables& vars) {
        SnpProfile::Scope timer(SnpProfile::restore);
        if(!SnpProfile::baseline) {
            for(size_t i=0;i<node_end;++i)nodes.erase(vars.removed_nodes[i]);
            for(size_t i=0;i<neighbor_end;++i)neighbors.erase(removed_neighbors[i]);
        }
        return {value,std::move(nodes),std::move(neighbors)};
    }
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
void update_nb_value(Vertex nb, double diff, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
void removeNode(Vertex chosen_node, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
void removeNeighbor(Vertex chosen_nb, GreedyGraph& graph, GreedyAlgorithmVariables& vars);
GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph, const std::vector<double>& acc_neighbor_values);
GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph);

// update_nb_sets: only runs DFS for neighbors in affected_nbs.
void update_nb_sets(GreedyGraph& graph, GreedyAlgorithmVariables& vars,
                    const std::unordered_set<Vertex>& affected_nbs);

GreedySolution greedyAlgorithm(GreedyGraph graph, std::vector<double>& accNeighborValues);

// Recompute the reported objective and neighborhood from the original graph.
void recomputeGreedySolution(const GreedyGraph& original, GreedySolution& solution);

#endif //GREEDY_HNSN_PATH_DIRECTED_H
