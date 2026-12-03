// Independent O(n + maximum row degree) validation of generator output.
// Requires layer-ordered, source-grouped edge rows (the generator's format).
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <unordered_set>
#include <vector>

int main(int argc,char** argv){
    try{
        if(argc!=2) throw std::invalid_argument("usage: validate_streamed_graph FILE");
        std::ifstream in(argv[1]);
        long long seed,m;int layers;
        if(!(in>>seed>>layers) || layers<2) throw std::runtime_error("bad header");
        std::vector<int> sizes(layers);
        std::vector<std::vector<unsigned char>> incoming(layers),outgoing(layers),rows(layers);
        for(int l=0;l<layers;++l){
            if(!(in>>sizes[l]) || sizes[l]<=0) throw std::runtime_error("bad layer size");
            incoming[l].resize(sizes[l]);outgoing[l].resize(sizes[l]);rows[l].resize(sizes[l]);
        }
        if(!(in>>m) || m<0) throw std::runtime_error("bad edge count");
        for(int s:sizes) for(int i=0;i<s;++i){
            double w;
            if(!(in>>w) || !std::isfinite(w) || w<=0) throw std::runtime_error("bad weight");
        }
        int previousLayer=-1,previousSource=-1;
        std::unordered_set<int> targets;
        for(long long i=0;i<m;++i){
            int l,u,v;
            if(!(in>>l>>u>>v) || l<0 || l>=layers-1 || u<0 || u>=sizes[l] || v<0 || v>=sizes[l+1])
                throw std::runtime_error("bad edge");
            if(l!=previousLayer || u!=previousSource){
                if(l<previousLayer || rows[l][u]) throw std::runtime_error("non-grouped source rows");
                rows[l][u]=1;targets.clear();previousLayer=l;previousSource=u;
            }
            if(!targets.insert(v).second) throw std::runtime_error("duplicate edge");
            outgoing[l][u]=1;incoming[l+1][v]=1;
        }
        std::string trailing;
        if(in>>trailing) throw std::runtime_error("unexpected trailing data");
        for(int l=0;l<layers;++l){
            if(l>0 && std::find(incoming[l].begin(),incoming[l].end(),0)!=incoming[l].end())
                throw std::runtime_error("node without predecessor");
            if(l<layers-1 && std::find(outgoing[l].begin(),outgoing[l].end(),0)!=outgoing[l].end())
                throw std::runtime_error("node without successor");
        }
        std::cout<<"{\"passed\":true,\"nodes\":"<<std::accumulate(sizes.begin(),sizes.end(),0LL)
                 <<",\"edges\":"<<m<<",\"layers\":"<<layers
                 <<",\"all_nodes_on_complete_paths\":true,\"duplicate_edges\":0}\n";
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
