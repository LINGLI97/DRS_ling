// 独立合成图生成器 (不依赖 Gurobi/SFML), 本机可编译:
//   g++ -std=c++14 -O2 -Iinclude src/genGraphs.cpp src/graphGeneration.cpp src/mpSetGraph.cpp -o build/bin/genGraphs
// 用法:
//   ./build/bin/genGraphs test     # 生成小图并验证可达性
//   ./build/bin/genGraphs layers   # 生成 变层数 系列
//   ./build/bin/genGraphs nodes    # 生成 变|V| 系列
//   ./build/bin/genGraphs edges    # 生成 变|E| 系列
#include "../include/graphGeneration.h"
#include <random>
#include <vector>
#include <functional>
#include <string>
#include <iostream>
#include <queue>
#include <map>
#include <set>

// coinflip 均匀权重
static std::function<float(std::mt19937&)> coinUniformWeight(int maxWeight, float odds){
    return [maxWeight, odds](std::mt19937& gen) -> float {
        std::uniform_int_distribution<> dist(0, maxWeight);
        std::bernoulli_distribution distb(odds);
        return distb(gen) ? (float)dist(gen) : 0.0f;
    };
}

// 生成 k 层图, 直接采样边 且【保证可达性】(骨架: 非源点有入边, 非汇点有出边)
static MultipartiteSetGraph genGraphReachable(int nrNodes, int nrLayers, int minLayerSize,
        long long nrEdges, std::function<float(std::mt19937&)> weightFn, unsigned int seed){
    std::mt19937 gen(seed);
    // 均衡分层: 每层 ≈ nrNodes/nrLayers (相差<=1), 使实验只受 k/|V|/|E| 影响
    (void)minLayerSize;
    std::vector<int> partition(nrLayers, nrNodes / nrLayers);
    for(int i = 0; i < nrNodes % nrLayers; i++) partition[i]++;

    MultipartiteSetGraph graph;
    graph.layers = nrLayers;
    graph.elementsPerLayer = partition;
    graph.values.resize(nrLayers);
    std::vector<double> capPer(nrLayers - 1);
    double capTotal = 0;
    std::vector<std::vector<char>> hasOut(nrLayers);
    for(int i = 0; i < nrLayers; i++){
        hasOut[i].assign(partition[i], 0);
        graph.values[i].resize(partition[i]);
        for(int x = 0; x < partition[i]; x++)
            graph.values[i][x] = weightFn(gen);
        if(i < nrLayers - 1){ capPer[i] = (double)partition[i] * partition[i+1]; capTotal += capPer[i]; }
    }
    if((double)nrEdges > capTotal) nrEdges = (long long)capTotal;

    long long added = 0;
    for(int i = 1; i < nrLayers; i++){                       // 骨架(1): 每个非源点一条入边
        std::uniform_int_distribution<int> dprev(0, partition[i-1]-1);
        for(int x = 0; x < partition[i]; x++){
            int p = dprev(gen);
            if(graph.edges.insert({{i-1, p}, {i, x}}).second) added++;
            hasOut[i-1][p] = 1;
        }
    }
    for(int i = 0; i < nrLayers - 1; i++){                   // 骨架(2): 每个非汇点补一条出边
        std::uniform_int_distribution<int> dnext(0, partition[i+1]-1);
        for(int x = 0; x < partition[i]; x++)
            if(!hasOut[i][x]){
                if(graph.edges.insert({{i, x}, {i+1, dnext(gen)}}).second) added++;
                hasOut[i][x] = 1;
            }
    }
    std::discrete_distribution<int> pickIface(capPer.begin(), capPer.end());
    long long attempts = 0, maxAttempts = (nrEdges - added) * 20 + 1000;
    while(added < nrEdges && attempts < maxAttempts){
        attempts++;
        int i = pickIface(gen);
        std::uniform_int_distribution<int> du(0, partition[i]-1), dv(0, partition[i+1]-1);
        if(graph.edges.insert({{i, du(gen)}, {i+1, dv(gen)}}).second) added++;
    }
    return graph;
}

static std::string padNum(long long v, int width){
    std::string s = std::to_string(v);
    while((int)s.length() < width) s = "0" + s;
    return s;
}
static void storeNamed(const MultipartiteSetGraph& g, unsigned int seed, const std::string& folder, const std::string& name){
    storeGraph(g, seed, folder + "/" + name + ".txt");
}

// ---- 可达性验证: 前向(从L0) ∩ 后向(到末层) 是否覆盖全部节点 ----
static bool verifyReachable(const MultipartiteSetGraph& g){
    int L = g.layers;
    std::map<VertexIndex, std::vector<VertexIndex>> succ, pred;
    for(const auto& e : g.edges){ succ[e.first].push_back(e.second); pred[e.second].push_back(e.first); }
    std::set<VertexIndex> fwd, bwd;
    std::queue<VertexIndex> q;
    for(int x = 0; x < g.elementsPerLayer.at(0); x++){ VertexIndex v{0,x}; fwd.insert(v); q.push(v); }
    while(!q.empty()){ VertexIndex v=q.front(); q.pop(); for(auto& w: succ[v]) if(fwd.insert(w).second) q.push(w); }
    for(int x = 0; x < g.elementsPerLayer.at(L-1); x++){ VertexIndex v{L-1,x}; bwd.insert(v); q.push(v); }
    while(!q.empty()){ VertexIndex v=q.front(); q.pop(); for(auto& u: pred[v]) if(bwd.insert(u).second) q.push(u); }
    long long total = 0, core = 0;
    for(int i = 0; i < L; i++){
        int n = g.elementsPerLayer.at(i); total += n;
        for(int x = 0; x < n; x++){ VertexIndex v{i,x}; if(fwd.count(v) && bwd.count(v)) core++; }
    }
    std::cout << "  |V|=" << total << "  |E|=" << g.edges.size()
              << "  reachable-core=" << core << (core==total ? "  [OK 全部可达]" : "  [FAIL]") << "\n";
    return core == total;
}

// ===== 论文三系列 (可行且保证可达; 基准 |E|=10*|V|, 平均度~20) =====
void genVaryLayers(unsigned int seed){
    std::vector<int> ks = {3,4,5,6,7};              // 变量: 层数 k
    int V = 100000; long long E = 4000000;          // 固定 |V|, |E|=4M
    auto wf = coinUniformWeight(1024, 0.50f);
    for(int k : ks){
        std::string name = "graph_k" + std::to_string(k);   // 文件名含 k
        storeNamed(genGraphReachable(V, k, 5, E, wf, seed + k), seed + k, "data/graphs/varyLayers", name);
    }
    std::cout << "Generated " << ks.size() << " graphs in data/graphs/varyLayers\n";
}
void genVaryNodes(unsigned int seed){
    std::vector<long long> Vs = {50000, 100000, 200000, 400000, 800000};  // 变量: |V|
    int k = 5; long long E = 4000000;                                     // 固定 k, |E|=4M
    auto wf = coinUniformWeight(1024, 0.50f);
    for(long long V : Vs){
        std::string name = "graph_V" + padNum(V, 7);         // 文件名含 |V| (7位补零便于排序)
        storeNamed(genGraphReachable((int)V, k, 5, E, wf, seed + (unsigned)V), seed + (unsigned)V, "data/graphs/varyNodes", name);
    }
    std::cout << "Generated " << Vs.size() << " graphs in data/graphs/varyNodes\n";
}
void genVaryEdges(unsigned int seed){
    std::vector<long long> Es = {500000, 1000000, 2000000, 4000000, 8000000};  // 变量: |E|
    int k = 5, V = 200000;                                                     // 固定 k, |V|
    auto wf = coinUniformWeight(1024, 0.50f);
    for(long long E : Es){
        std::string name = "graph_E" + padNum(E, 8);         // 文件名含 |E| (8位补零)
        storeNamed(genGraphReachable(V, k, 5, E, wf, seed + (unsigned)E), seed + (unsigned)E, "data/graphs/varyEdges", name);
    }
    std::cout << "Generated " << Es.size() << " graphs in data/graphs/varyEdges\n";
}

// ===== fastGood: 探索让 greedySinglePaths 又快又好的图参数 =====
// 目标函数是 sum_of_weights/nr_nbs (累计权重 / 累计边界邻居数), 假设:
//  (a) 密度 |E|/|V| 越低越好 (分母增长慢)
//  (b) 层数 k 越少越好 (更少层的边界邻居稀释)
//  (c) 权重越偏态 (少数节点权重很高,其余为0) 收敛越快、比值越高
void genFastGoodCandidates(unsigned int seed){
    const std::string folder = "datasets/syn/fastGood";
    int V = 20000, k = 5;

    // (a) 密度扫描: 固定 V=20000,k=5,默认权重, E/V 比例从 1 到 20
    std::vector<long long> densityEs = {20000, 50000, 100000, 200000, 400000};
    auto wfDefault = coinUniformWeight(1024, 0.50f);
    for(long long E : densityEs){
        std::string name = "density_ratio" + padNum((long long)(100.0*E/V), 5);
        storeNamed(genGraphReachable(V, k, 5, E, wfDefault, seed + (unsigned)E), seed + (unsigned)E, folder, name);
    }

    // (b) 层数扫描: 固定 V=20000, E=100000 (中等密度), 默认权重, k = 3..7
    std::vector<int> ks = {3,4,5,6,7};
    for(int kk : ks){
        std::string name = "layers_k" + std::to_string(kk);
        storeNamed(genGraphReachable(V, kk, 5, 100000, wfDefault, seed + 1000 + kk), seed + 1000 + kk, folder, name);
    }

    // (c) 权重偏态扫描: 固定 V=20000,k=5,E=100000, odds 从 0.5 (基线) 降到 0.05
    std::vector<float> oddsList = {0.50f, 0.30f, 0.15f, 0.05f};
    for(float odds : oddsList){
        auto wf = coinUniformWeight(1024, odds);
        std::string name = "weightskew_odds" + padNum((long long)(100*odds), 3);
        storeNamed(genGraphReachable(V, k, 5, 100000, wf, seed + 2000 + (unsigned)(100*odds)), seed + 2000 + (unsigned)(100*odds), folder, name);
    }
    // 额外一个: 更极端的偏态 + 更大权重上限
    auto wfExtreme = coinUniformWeight(4096, 0.05f);
    storeNamed(genGraphReachable(V, k, 5, 100000, wfExtreme, seed + 3000), seed + 3000, folder, "weightskew_odds005_maxw4096");

    std::cout << "Generated " << (densityEs.size()+ks.size()+oddsList.size()+1) << " graphs in " << folder << "\n";
}

// ===== sparseHeavy: 用 fastGood 里验证过的两条获胜规律,在生产规模(V=200000)上验证 =====
// 规律1: E/V 比例低 (稀疏) 本身就是全场最优,无权衡
// 规律2: 如果密度受限, 用"少而重"权重 (低 odds + 高 maxWeight) 作为第二杠杆
// 两组各测 4 个比例, 一组默认权重(仅验证规律1在大规模下是否依然成立),
// 一组叠加规律2(低odds+高maxWeight), 看能否进一步提升
void genSparseHeavyCandidates(unsigned int seed){
    const std::string folder = "datasets/syn/sparseHeavy";
    int V = 200000, k = 5;
    std::vector<double> ratios = {1.0, 1.5, 2.0, 2.5};

    // 组A: 稀疏 + 默认权重 (对照: 验证规律1在 V=200000 下是否依然成立)
    auto wfDefault = coinUniformWeight(1024, 0.50f);
    for(double r : ratios){
        long long E = (long long)(r * V);
        std::string name = "sparse_ratio" + padNum((long long)(100*r), 5);
        storeNamed(genGraphReachable(V, k, 5, E, wfDefault, seed + (unsigned)E), seed + (unsigned)E, folder, name);
    }

    // 组B: 稀疏 + 少而重权重 (叠加规律1+规律2, 之前未测试过的组合)
    auto wfHeavy = coinUniformWeight(4096, 0.05f);
    for(double r : ratios){
        long long E = (long long)(r * V);
        std::string name = "sparseheavy_ratio" + padNum((long long)(100*r), 5);
        storeNamed(genGraphReachable(V, k, 5, E, wfHeavy, seed + 5000 + (unsigned)E), seed + 5000 + (unsigned)E, folder, name);
    }

    std::cout << "Generated " << (2*ratios.size()) << " graphs in " << folder << "\n";
}

// ===== varyRecipe: 用发现的获胜配方 (稀疏 E/V + 少而重权重) 重做经典的
// vary-E / vary-V / vary-K 三组实验, 验证 greedySinglePaths 在每个维度变化时
// 是否始终是同类里最好的 =====
void genVaryRecipe(unsigned int seed){
    const std::string folder = "datasets/syn/varyRecipe";
    auto wfHeavy = coinUniformWeight(4096, 0.05f);

    // varyE: 固定 V=200000, k=5, 权重=少而重, E/V 比例从 0.5 到 2.5
    {
        int V = 200000, k = 5;
        std::vector<double> ratios = {0.5, 1.0, 1.5, 2.0, 2.5};
        for(double r : ratios){
            long long E = (long long)(r * V);
            std::string name = "varyE_ratio" + padNum((long long)(100*r), 5);
            storeNamed(genGraphReachable(V, k, 5, E, wfHeavy, seed + 100 + (unsigned)E), seed + 100 + (unsigned)E, folder, name);
        }
    }

    // varyV: 固定 E/V 比例=1.0 (最优), k=5, 权重=少而重, V 从 50000 到 800000
    {
        int k = 5; double ratio = 1.0;
        std::vector<long long> Vs = {50000, 100000, 200000, 400000, 800000};
        for(long long V : Vs){
            long long E = (long long)(ratio * V);
            std::string name = "varyV_V" + padNum(V, 7);
            storeNamed(genGraphReachable((int)V, k, 5, E, wfHeavy, seed + 200 + (unsigned)V), seed + 200 + (unsigned)V, folder, name);
        }
    }

    // varyK: 固定 V=200000, E/V 比例=1.0, 权重=少而重, k 从 3 到 7
    {
        int V = 200000; double ratio = 1.0;
        std::vector<int> ks = {3,4,5,6,7};
        for(int kk : ks){
            long long E = (long long)(ratio * V);
            std::string name = "varyK_k" + std::to_string(kk);
            storeNamed(genGraphReachable(V, kk, 5, E, wfHeavy, seed + 300 + kk), seed + 300 + kk, folder, name);
        }
    }

    std::cout << "Generated 15 graphs in " << folder << "\n";
}

// ===== thesis-motivated sweeps: reproduce the qualitative regimes results.tex
// discusses (varAll-fixed-E node sweep -> density drops as |V| grows so DSP
// should catch up to GP; varAll-fixed-V edge sweep -> density rises so GP/GSP
// should diverge and quality should converge; varAll-fixed-V,E layer sweep ->
// wide k range to see GP flatten / DSP sublinear / GSP get erratic at high k).
// Written to datasets/syn/{varyV,varyE,varyK} using default (non-skewed)
// weights, matching the thesis's w1 = Bernoulli(0.5) * Uniform(0, maxWeight).
void genVaryV(unsigned int seed){
    const std::string folder = "datasets/syn/varyV";
    int k = 5; long long E = 2000000;      // fixed |E|, so |E|/|V| (density) drops as V grows
    std::vector<long long> Vs = {50000, 100000, 200000, 300000, 400000, 600000, 800000, 1000000};
    auto wf = coinUniformWeight(1024, 0.50f);
    for(long long V : Vs){
        std::string name = "graph_V" + padNum(V, 7);
        storeNamed(genGraphReachable((int)V, k, 5, E, wf, seed + 10000 + (unsigned)V), seed + 10000 + (unsigned)V, folder, name);
    }
    std::cout << "Generated " << Vs.size() << " graphs in " << folder << "\n";
}
void genVaryE(unsigned int seed){
    const std::string folder = "datasets/syn/varyE";
    int V = 200000, k = 5;                 // fixed |V|, so |E|/|V| (density) rises as E grows
    std::vector<long long> Es = {250000, 500000, 1000000, 2000000, 4000000, 6000000, 8000000, 12000000};
    auto wf = coinUniformWeight(1024, 0.50f);
    for(long long E : Es){
        std::string name = "graph_E" + padNum(E, 8);
        storeNamed(genGraphReachable(V, k, 5, E, wf, seed + 20000 + (unsigned)E), seed + 20000 + (unsigned)E, folder, name);
    }
    std::cout << "Generated " << Es.size() << " graphs in " << folder << "\n";
}
void genVaryK(unsigned int seed){
    const std::string folder = "datasets/syn/varyK";
    int V = 300000; long long E = 3000000; // fixed |V|,|E|; only layer count k changes
    std::vector<int> ks = {3,5,7,9,11,13,16,20,25};
    auto wf = coinUniformWeight(1024, 0.50f);
    for(int kk : ks){
        std::string name = "graph_k" + std::to_string(kk);
        storeNamed(genGraphReachable(V, kk, 5, E, wf, seed + 30000 + kk), seed + 30000 + kk, folder, name);
    }
    std::cout << "Generated " << ks.size() << " graphs in " << folder << "\n";
}

int main(int argc, char** argv){
    std::string mode = argc > 1 ? argv[1] : "test";
    unsigned int seed = 42;
    if(mode == "layers")      genVaryLayers(seed);
    else if(mode == "nodes")  genVaryNodes(seed);
    else if(mode == "edges")  genVaryEdges(seed);
    else if(mode == "fastgood") genFastGoodCandidates(seed);
    else if(mode == "sparseheavy") genSparseHeavyCandidates(seed);
    else if(mode == "varyrecipe") genVaryRecipe(seed);
    else if(mode == "thesis"){ genVaryV(seed); genVaryE(seed); genVaryK(seed); }
    else {
        std::cout << "[test] 生成小图并验证可达性:\n";
        auto wf = coinUniformWeight(1024, 0.50f);
        int Vs[] = {2000, 5000, 10000}, ks[] = {5, 4, 7};
        long long Es[] = {8000, 30000, 50000};
        for(int t = 0; t < 3; t++){
            std::cout << "case: |V|=" << Vs[t] << " k=" << ks[t] << " reqE=" << Es[t] << "\n";
            verifyReachable(genGraphReachable(Vs[t], ks[t], 5, Es[t], wf, seed + t));
        }
    }
    return 0;
}
