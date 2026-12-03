#include "../include/greedyHNSNPathDirected.h"
#include <stack>


MPGraphAsGreedyGraph mpGraphToGreedyGraph(const MPGraphInterface* mpGraphPointer, bool forwardNeighborConstraints){
    std::map<VertexIndex,int> vertexIndexToInt;
    std::vector<VertexIndex> intToVertexIndex;
    GreedyGraph graph;

    int layer = 0;
    int elt = 0;
    Vertex index = 0;
    std::vector<int> layerOffsets(mpGraphPointer->getLayers());

    while(layer < mpGraphPointer->getLayers()){
        layerOffsets[layer]=index;
        while(elt<mpGraphPointer->getElementsInLayer(layer)){
            graph.node_values.push_back(mpGraphPointer->getValue({layer,elt}));
            if(layer==0)
                graph.first_layer.push_back(index);
            if(layer==mpGraphPointer->getLayers()-1)
                graph.last_layer.push_back(index);
            if(SnpProfile::baseline) vertexIndexToInt[{layer,elt}] = index;
            else vertexIndexToInt.emplace_hint(vertexIndexToInt.end(),VertexIndex{layer,elt},index);
            intToVertexIndex.push_back({layer,elt});
            elt++;
            index++;
        }
        elt = 0;
        layer += 1;
    }
    graph.nr_nodes = index;
    graph.nr_neighbors = index;
    graph.forward_arcs.resize(graph.nr_nodes);
    graph.backward_arcs.resize(graph.nr_nodes);
    graph.nb_to_nodes.resize(graph.nr_neighbors);
    graph.node_to_nbs.resize(graph.nr_nodes);

    for(Vertex i=0; i<graph.nr_nodes; i++)
        graph.nb_to_nodes[i].insert(i);

    std::unique_ptr<EdgeIterator> it = mpGraphPointer->getEdgeIterator();
    while(it->has_next()){
        Edge edge = it->current();
        int index1 = SnpProfile::baseline ? vertexIndexToInt[edge.first]
            : layerOffsets.at(edge.first.layer)+edge.first.element;
        int index2 = SnpProfile::baseline ? vertexIndexToInt[edge.second]
            : layerOffsets.at(edge.second.layer)+edge.second.element;
        graph.forward_arcs[index1].insert(index2);
        graph.backward_arcs[index2].insert(index1);
        graph.nb_to_nodes[index1].insert(index2);
        if(forwardNeighborConstraints)
            graph.nb_to_nodes[index2].insert(index1);
        it->next();
    }
    for(int nb=0; nb<graph.nr_neighbors; nb++)
        for(int x : graph.nb_to_nodes[nb])
            graph.node_to_nbs[x].insert(nb);

    if(SnpProfile::baseline) return {graph, vertexIndexToInt, intToVertexIndex};
    return {std::move(graph), std::move(vertexIndexToInt), std::move(intToVertexIndex)};
}


void forwardsDfs(int start_node, std::vector<bool>& alreadyReached, const GreedyGraph& graph){
    std::stack<int> stk;
    stk.push(start_node);
    while(!stk.empty()){
        int current_node = stk.top(); stk.pop();
        for(int x : graph.forward_arcs[current_node]){
            if(!alreadyReached[x]){
                alreadyReached[x] = true;
                stk.push(x);
            }
        }
    }
}

void backwardsDFS(int start_node, std::vector<bool>& alreadyReached, const GreedyGraph& graph){
    std::stack<int> stk;
    stk.push(start_node);
    while(!stk.empty()){
        int current_node = stk.top(); stk.pop();
        for(int x : graph.backward_arcs[current_node]){
            if(!alreadyReached[x]){
                alreadyReached[x] = true;
                stk.push(x);
            }
        }
    }
}

std::list<Vertex> find_unreachables(const GreedyGraph& graph){
    std::vector<bool> forwardReached(graph.nr_nodes, false);
    for(int x : graph.first_layer){
        if(!forwardReached[x]){
            forwardReached[x] = true;
            forwardsDfs(x, forwardReached, graph);
        }
    }
    std::vector<bool> backwardReached(graph.nr_nodes, false);
    for(int x : graph.last_layer){
        if(!backwardReached[x]){
            backwardReached[x] = true;
            backwardsDFS(x, backwardReached, graph);
        }
    }
    std::list<int> unreachables;
    for(int i=0; i<graph.nr_nodes; i++)
        if(!(forwardReached[i] && backwardReached[i]))
            unreachables.push_back(i);
    return unreachables;
}


// Core DFS iteration: uses pre-allocated scratch buffers to avoid per-call allocation.
// fwd_count[x] / bwd_count[x] count how many predecessors/successors of x have been visited.
// touched tracks which indices were modified so they can be reset cheaply after the DFS.
static void implicationDFSIteration(
    Vertex start_node,
    std::vector<int>& fwd_count,
    std::vector<int>& bwd_count,
    std::vector<Vertex>& touched,
    const GreedyGraph& graph,
    const std::unordered_set<Vertex>& nb_nodes,
    std::unordered_set<Vertex>& discovered_nodes
) {
    std::stack<Vertex> stk;
    stk.push(start_node);
    while(!stk.empty()){
        Vertex current_node = stk.top(); stk.pop();
        for(Vertex x : graph.forward_arcs[current_node]){
            if(!nb_nodes.count(x) && !discovered_nodes.count(x)){
                if(fwd_count[x] == 0 && bwd_count[x] == 0) touched.push_back(x);
                fwd_count[x]++;
                if(fwd_count[x] == (int)graph.backward_arcs[x].size()){
                    discovered_nodes.insert(x);
                    stk.push(x);
                }
            }
        }
        for(Vertex x : graph.backward_arcs[current_node]){
            if(!nb_nodes.count(x) && !discovered_nodes.count(x)){
                if(fwd_count[x] == 0 && bwd_count[x] == 0) touched.push_back(x);
                bwd_count[x]++;
                if(bwd_count[x] == (int)graph.forward_arcs[x].size()){
                    discovered_nodes.insert(x);
                    stk.push(x);
                }
            }
        }
    }
}

std::unordered_set<Vertex> implicationDFS(Vertex current_nb, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    std::unordered_set<Vertex> discovered_nodes;
    const auto& nb_nodes = graph.nb_to_nodes[current_nb];
    for(Vertex x : nb_nodes)
        implicationDFSIteration(x, vars._fwd_count, vars._bwd_count, vars._touched,
                                 graph, nb_nodes, discovered_nodes);
    for(Vertex t : vars._touched){ vars._fwd_count[t] = 0; vars._bwd_count[t] = 0; }
    vars._touched.clear();
    return discovered_nodes;
}


GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph, const std::vector<double>& acc_neighbor_values){
    GreedyAlgorithmVariables vars;

    vars.acc_neighbor_values = acc_neighbor_values.empty()
        ? std::vector<double>(graph.nr_nodes, 0)
        : acc_neighbor_values;

    for(Vertex nb=0; nb<graph.nr_neighbors; nb++)
        vars.current_nb_set.insert(nb);
    for(Vertex x=0; x<graph.nr_nodes; x++){
        vars.current_node_set.insert(x);
    }

    // Initialize scratch buffers before any implicationDFS call.
    vars._fwd_count.assign(graph.nr_nodes, 0);
    vars._bwd_count.assign(graph.nr_nodes, 0);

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

    // Sum only reachable nodes. Summing the full graph and then subtracting
    // unreachable weights loses precision when the surviving core is small.
    vars.sum_of_nodes = 0;
    for(Vertex x : vars.current_node_set)
        vars.sum_of_nodes += graph.node_values[x];

    // Update nb_to_nodes via implication DFS for all nbs.
    for(Vertex nb : vars.current_nb_set){
        auto new_nodes = implicationDFS(nb, graph, vars);
        graph.nb_to_nodes[nb].insert(new_nodes.begin(), new_nodes.end());
        for(Vertex x : new_nodes)
            graph.node_to_nbs[x].insert(nb);
    }

    for(Vertex nb : vars.current_nb_set){
        double sum = 0;
        for(Vertex x : graph.nb_to_nodes[nb])
            sum += graph.node_values[x];
        vars.nb_values_map[nb] = sum;
    }
    for(Vertex nb : vars.current_nb_set)
        vars.nb_values_set.insert({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});

    return vars;
}

GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph){
    std::vector<double> acc_neighbor_values;
    return greedyInitialize(graph, acc_neighbor_values);
}

void update_nb_value(Vertex nb, double diff, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    vars.nb_values_set.erase({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});
    vars.nb_values_map[nb] += diff;
    vars.nb_values_set.insert({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});
}

void removeNode(Vertex chosen_node, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    if(vars.current_node_set.erase(chosen_node) && vars.track_removed_nodes)
        vars.removed_nodes.push_back(chosen_node);
    vars.sum_of_nodes -= graph.node_values[chosen_node];
    for(Vertex nb : graph.node_to_nbs[chosen_node]){
        graph.nb_to_nodes[nb].erase(chosen_node);
        update_nb_value(nb, -graph.node_values[chosen_node], graph, vars);
    }
    for(Vertex y : graph.forward_arcs[chosen_node])
        graph.backward_arcs[y].erase(chosen_node);
    for(Vertex y : graph.backward_arcs[chosen_node])
        graph.forward_arcs[y].erase(chosen_node);
}

void removeNeighbor(Vertex chosen_nb, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    auto removed_nodes = graph.nb_to_nodes[chosen_nb];  // copy before modification
    for(Vertex x : removed_nodes){
        graph.node_to_nbs[x].erase(chosen_nb);
        removeNode(x, graph, vars);
    }
}

// Incremental update: only runs DFS for the neighbors in affected_nbs.
void update_nb_sets(GreedyGraph& graph, GreedyAlgorithmVariables& vars,
                    const std::unordered_set<Vertex>& affected_nbs){
    for(Vertex nb : affected_nbs){
        if(!vars.current_nb_set.count(nb)) continue;
        auto new_nodes = implicationDFS(nb, graph, vars);
        graph.nb_to_nodes[nb].insert(new_nodes.begin(), new_nodes.end());
        double diff = 0;
        for(Vertex x : new_nodes){
            graph.node_to_nbs[x].insert(nb);
            diff += graph.node_values[x];
        }
        update_nb_value(nb, diff, graph, vars);
    }
}

GreedySolution greedyAlgorithm(GreedyGraph graph, std::vector<double>& accNeighborValues){
    SnpProfile::Reporter reporter;
    GreedyAlgorithmVariables vars;
    { SnpProfile::Scope timer(SnpProfile::initialize); vars=greedyInitialize(graph, accNeighborValues); }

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

        // Collect affected neighbors BEFORE removal so we only re-run DFS where needed.
        std::unordered_set<Vertex> affected_nbs;
        {
        SnpProfile::Scope timer(SnpProfile::affected);
        const auto will_remove = graph.nb_to_nodes[chosen_nb];  // copy, stable across removal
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
        { SnpProfile::Scope timer(SnpProfile::update); update_nb_sets(graph, vars, affected_nbs); }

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

void recomputeGreedySolution(const GreedyGraph& original, GreedySolution& solution){
    solution.nbs.clear();
    long double weight_sum = 0;
    for(Vertex x : solution.nodes){
        weight_sum += original.node_values[x];
        solution.nbs.insert(original.node_to_nbs[x].begin(),
                            original.node_to_nbs[x].end());
    }
    solution.value = solution.nbs.empty() ? 0.0
        : static_cast<double>(weight_sum / solution.nbs.size());
}
