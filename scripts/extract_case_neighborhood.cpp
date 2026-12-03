// Exact two-pass induced neighborhood extraction; no weight or edge edits.
#include <fstream>
#include <iostream>
#include <vector>
#include <set>
#include <tuple>
#include <iomanip>
#include <stdexcept>
int main(int argc,char**argv){
 try{
  if(argc!=4)throw std::runtime_error("usage: GRAPH SEED_GLOBAL_IDS OUTPUT_PREFIX");
  std::ifstream seed(argv[2]);std::set<long long> seeds;long long q;while(seed>>q)seeds.insert(q);
  if(seeds.empty())throw std::runtime_error("no seeds");
  std::ifstream in(argv[1]);int tag,k;in>>tag>>k;if(tag!=-1||k<2)throw std::runtime_error("header");
  std::vector<long long> size(k),off(k+1,0);for(int l=0;l<k;l++){in>>size[l];off[l+1]=off[l]+size[l];}
  long long m;in>>m;std::vector<double>w(off[k]);for(auto&z:w)in>>z;
  auto edgeStart=in.tellg();std::vector<char>isSeed(off[k],0),keep(off[k],0);
  for(auto a:seeds){if(a<0||a>=off[k])throw std::runtime_error("seed id");isSeed[a]=keep[a]=1;}
  for(long long i=0;i<m;i++){int l;long long a,b;in>>l>>a>>b;a+=off[l];b+=off[l+1];if(isSeed[a]||isSeed[b])keep[a]=keep[b]=1;}
  if(!in)throw std::runtime_error("first pass truncated");
  std::vector<long long>ns(k,0),local(off[k],-1);
  std::ofstream map(std::string(argv[3])+"_mapping.csv");map<<"layer,local_id,parent_local_id,parent_global_id,weight,seed\n"<<std::setprecision(17);
  for(int l=0;l<k;l++)for(long long a=off[l];a<off[l+1];a++)if(keep[a]){local[a]=ns[l]++;map<<l<<","<<local[a]<<","<<a-off[l]<<","<<a<<","<<w[a]<<","<<int(isSeed[a])<<"\n";}
  in.clear();in.seekg(edgeStart);std::vector<std::tuple<int,long long,long long>>edges;
  for(long long i=0;i<m;i++){int l;long long a,b;in>>l>>a>>b;a+=off[l];b+=off[l+1];if(keep[a]&&keep[b])edges.emplace_back(l,local[a],local[b]);}
  if(!in)throw std::runtime_error("second pass truncated");
  std::ofstream out(std::string(argv[3])+"_graph.txt");out<<"-1\n"<<k<<"\n";for(auto n:ns)out<<n<<"\n";out<<edges.size()<<"\n"<<std::setprecision(17);
  for(long long a=0;a<off[k];a++)if(keep[a])out<<w[a]<<"\n";
  for(auto [l,a,b]:edges)out<<l<<" "<<a<<" "<<b<<"\n";
  std::cout<<"source_nodes="<<off[k]<<" source_edges="<<m<<" pool_edges="<<edges.size()<<"\n";
 }catch(std::exception const&e){std::cerr<<e.what()<<"\n";return 1;}
}
