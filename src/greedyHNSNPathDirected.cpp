#include "../include/greedyHNSNPathDirected.h"
#include <stack>
#include <chrono>
#include <cstdlib>


MPGraphAsGreedyGraph mpGraphToGreedyGraph(const MPGraphInterface* mpGraphPointer, bool forwardNeighborConstraints){
    std::map<VertexIndex,int> vertexIndexToInt;
    std::vector<VertexIndex> intToVertexIndex;
    GreedyGraph graph;

    int layer = 0;
    int elt = 0;
    Vertex index = 0;

    while(layer < mpGraphPointer->getLayers()){
        while(elt<mpGraphPointer->getElementsInLayer(layer)){
            graph.node_values.push_back(mpGraphPointer->getValue({layer,elt}));
            if(layer==0)
                graph.first_layer.push_back(index);
            if(layer==mpGraphPointer->getLayers()-1)
                graph.last_layer.push_back(index);
            vertexIndexToInt[{layer,elt}] = index;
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
        int index1 = vertexIndexToInt[edge.first];
        int index2 = vertexIndexToInt[edge.second];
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

    return {graph, vertexIndexToInt, intToVertexIndex};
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


GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph, const std::vector<float>& acc_neighbor_values){
    GreedyAlgorithmVariables vars;

    vars.acc_neighbor_values = acc_neighbor_values.empty()
        ? std::vector<float>(graph.nr_nodes, 0)
        : acc_neighbor_values;

    for(Vertex nb=0; nb<graph.nr_neighbors; nb++)
        vars.current_nb_set.insert(nb);
    vars.sum_of_nodes = 0;
    for(Vertex x=0; x<graph.nr_nodes; x++){
        vars.current_node_set.insert(x);
        vars.sum_of_nodes += graph.node_values[x];
    }

    // Initialize scratch buffers before any implicationDFS call.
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

    // Update nb_to_nodes via implication DFS for all nbs.
    for(Vertex nb : vars.current_nb_set){
        auto new_nodes = implicationDFS(nb, graph, vars);
        graph.nb_to_nodes[nb].insert(new_nodes.begin(), new_nodes.end());
        for(Vertex x : new_nodes)
            graph.node_to_nbs[x].insert(nb);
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

GreedyAlgorithmVariables greedyInitialize(GreedyGraph& graph){
    std::vector<float> acc_neighbor_values;
    return greedyInitialize(graph, acc_neighbor_values);
}

void update_nb_value(Vertex nb, float diff, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    vars.nb_values_set.erase({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});
    vars.nb_values_map[nb] += diff;
    vars.nb_values_set.insert({vars.nb_values_map[nb] + vars.acc_neighbor_values[nb], nb});
}

void removeNode(Vertex chosen_node, GreedyGraph& graph, GreedyAlgorithmVariables& vars){
    if(!vars.current_node_set.count(chosen_node))
        return;
    vars.current_node_set.erase(chosen_node);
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
        float diff = 0;
        for(Vertex x : new_nodes){
            if(!vars.current_node_set.count(x))
                continue;
            graph.nb_to_nodes[nb].insert(x);
            graph.node_to_nbs[x].insert(nb);
            diff += graph.node_values[x];
        }
        update_nb_value(nb, diff, graph, vars);
    }
}

GreedySolution greedyAlgorithm(GreedyGraph graph, std::vector<float>& accNeighborValues){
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
    GreedyAlgorithmVariables vars = greedyInitialize(graph, accNeighborValues);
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

        // Collect affected neighbors BEFORE removal so we only re-run DFS where needed.
        auto collect_start = std::chrono::steady_clock::now();
        std::unordered_set<Vertex> affected_nbs;
        const auto will_remove = graph.nb_to_nodes[chosen_nb];  // copy, stable across removal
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
        update_nb_sets(graph, vars, affected_nbs);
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
        std::cerr << "GREEDY_PROFILE serial"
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
