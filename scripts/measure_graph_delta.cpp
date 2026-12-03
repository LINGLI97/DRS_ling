// Count in/out degrees of validated simple, adjacent-layer NDRS inputs.
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <numeric>
#include <stdexcept>
#include <vector>
int main(int argc, char** argv) {
  try {
    if (argc != 2) throw std::runtime_error("usage: measure_graph_delta FILE");
    std::ifstream f(argv[1]);
    long long format, m; int k;
    if (!(f >> format >> k) || format != -1 || k < 2)
      throw std::runtime_error("invalid input header");
    std::vector<size_t> sizes(k), offsets(k+1,0);
    for (int i=0;i<k;++i) {
      if (!(f >> sizes[i]) || sizes[i]==0) throw std::runtime_error("invalid layer");
      offsets[i+1]=offsets[i]+sizes[i];
    }
    if (!(f >> m) || m<0) throw std::runtime_error("invalid edge count");
    for (size_t i=0;i<offsets.back();++i) {
      double w;
      if (!(f >> w) || !std::isfinite(w) || w<0) throw std::runtime_error("invalid weight");
    }
    std::vector<unsigned long long> in(offsets.back(),0), out(offsets.back(),0);
    for (long long e=0;e<m;++e) {
      int l; long long u,v;
      if (!(f >> l >> u >> v) || l<0 || l>=k-1 || u<0 || v<0 ||
          static_cast<size_t>(u)>=sizes[l] || static_cast<size_t>(v)>=sizes[l+1])
        throw std::runtime_error("invalid edge");
      ++out[offsets[l]+u]; ++in[offsets[l+1]+v];
    }
    std::string extra; if (f >> extra) throw std::runtime_error("trailing data");
    auto di=*std::max_element(in.begin(),in.end()), dout=*std::max_element(out.begin(),out.end());
    auto si=std::accumulate(in.begin(),in.end(),0ULL), so=std::accumulate(out.begin(),out.end(),0ULL);
    if (si!=static_cast<unsigned long long>(m) || so!=si) throw std::runtime_error("degree sum mismatch");
    std::cout << "{\"nodes\":" << offsets.back() << ",\"edges\":" << m
              << ",\"layers\":" << k << ",\"max_in_degree\":" << di
              << ",\"max_out_degree\":" << dout << ",\"delta\":" << std::max(di,dout)
              << ",\"sum_in_degree\":" << si << ",\"sum_out_degree\":" << so << "}\n";
  } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
