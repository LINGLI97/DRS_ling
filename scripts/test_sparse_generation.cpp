#include "../include/graphGeneration.h"
#include "../include/sparseSampling.h"
#include <cassert>
#include <set>
#include <stdexcept>

int main(){
    std::mt19937 rng(42), other(42);
    const std::vector<int> parts{3,0,4,5};
    auto sparse=generateEdges(parts,7,rng);
    assert(sparse==generateEdges(parts,7,other));
    assert(sparse.size()==7 && std::set<Edge>(sparse.begin(),sparse.end()).size()==7);
    for(auto e:sparse) assert(e.first.layer==2 && e.second.layer==3);
    auto full=generateEdges(parts,100,rng);
    auto dense=totalEdgeVector(parts);
    assert(std::set<Edge>(full.begin(),full.end())==std::set<Edge>(dense.begin(),dense.end()));
    assert(generateEdges({},3,rng).empty());
    assert(generateEdgesRatio({2,4},.5,rng).size()==4);
    assert(generateEdgesRatio({2,4},1,rng).size()==8);
    assert(generatePartitionMinSize(0,1,0,rng)==std::vector<int>{0});
    // Candidate edge space exceeds 32 bits, but output is tiny.
    auto big=generateEdges({3000000,3000000,3000000,3000000},100,rng);
    assert(big.size()==100);
    for(auto e:big) {
        assert(e.first.layer>=0 && e.first.layer<3);
        assert(e.first.element>=0 && e.first.element<3000000);
        assert(e.second.element>=0 && e.second.element<3000000);
    }
    int rejected=0;
    try{generateEdges({2,2},-1,rng);}catch(const std::invalid_argument&){++rejected;}
    try{generateEdgesRatio({2,2},-0.1,rng);}catch(const std::invalid_argument&){++rejected;}
    try{generatePartitionMinSize(3,4,1,rng);}catch(const std::invalid_argument&){++rejected;}
    assert(rejected==3);
    // Both sample endpoints, and basic distribution sanity over all small subsets.
    assert(NdrsSampling::sample(0,0,rng).empty());
    std::map<std::set<std::uint64_t>,int> counts;
    for(int i=0;i<6000;++i){auto v=NdrsSampling::sample(4,2,rng);++counts[{v.begin(),v.end()}];}
    assert(counts.size()==6);
    for(const auto& item:counts) assert(item.second>800 && item.second<1200);
    std::cout<<"legacy sparse sampler checks passed\n";
}
