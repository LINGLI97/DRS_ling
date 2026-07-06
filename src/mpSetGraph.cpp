#include "../include/mpSetGraph.h"


void mpSetEdgeIterator::next(){
    it++;
}

bool mpSetEdgeIterator::has_next() const{
    return it!=edgesRef.end();
}

std::pair<VertexIndex,VertexIndex> mpSetEdgeIterator::current() const{
    return *it;
}


int MultipartiteSetGraph::getLayers() const {
    return layers;
}

int MultipartiteSetGraph::getElementsInLayer(int layer) const {
    return elementsPerLayer[layer];
}

float MultipartiteSetGraph::getValue(const VertexIndex& v) const {
    return values[v.layer][v.element];
}


void display_graph(const MultipartiteSetGraph& G){
    std::cout << "Number of layers: " << G.layers << std::endl;
    std::cout << "Values, starting with layer 1:\n";
    for(int layer=1; layer<G.layers; layer++){
        std::cout << "Layer " << layer << ":\n";
        for(int j=0; j<G.elementsPerLayer[layer]; j++){
            std::cout << G.values[layer][j] << " ";
        }
        std::cout << std::endl;
    }
    std::cout << "Edges:\n";
    for(auto& e : G.edges){
        VertexIndex v1 = e.first;
        VertexIndex v2 = e.second;
        printf("(%d,%d)->(%d,%d)\n",v1.layer,v1.element,v2.layer,v2.element);
    }
}
