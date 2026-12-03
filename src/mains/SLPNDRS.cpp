// Sequential Layer Peeling (SLP)
// g++ -std=c++14 -g -pthread -m64 -fopenmp -fomit-frame-pointer -funroll-loops -msse3 -O3 heuristicGAR_NDRS.cpp -o heuristicGAR_NDRS

#include <iostream>
#include <fstream>
#include <vector>
#include <unordered_set>
#include <set>
#include <map>
#include <unordered_map>
using namespace std;
#include "../../include/cmdline.h"
#include "../../include/benchmarkPhases.h"
#include "../../include/slpProfile.h"
#include <chrono>
#include <cmath>

#include <numeric>
#ifdef SLP_PARALLEL
#include <omp.h>
#endif
using namespace chrono;



#include <stack>

// 前向：layer i 的 u 沿 edges_left2right[i] 走到 i+1；只在 solution_set 内遍历
static void dfs_forward_iter(
        int start_layer, int start_node,
        const vector<unordered_map<int, unordered_set<int>>>& edges_left2right,
        const vector<unordered_set<int>>& solution_set,
        vector<unordered_set<int>>& visited)
{
    struct Item { int layer; int node; };
    stack<Item> st;
    st.push({start_layer, start_node});

    while (!st.empty()) {
        auto [ly, u] = st.top(); st.pop();
        if (visited[ly].count(u)) continue;
        visited[ly].insert(u);

        if (ly + 1 >= (int)solution_set.size()) continue;
        auto it = edges_left2right[ly].find(u);
        if (it == edges_left2right[ly].end()) continue;

        for (int v : it->second) {
            if (solution_set[ly + 1].count(v) && !visited[ly + 1].count(v)) {
                st.push({ly + 1, v});
            }
        }
    }
}

// 反向：layer i 的 v 沿 edges_right2left[i-1] 走到 i-1；只在 solution_set 内遍历
static void dfs_backward_iter(
        int start_layer, int start_node,
        const vector<unordered_map<int, unordered_set<int>>>& edges_right2left,
        const vector<unordered_set<int>>& solution_set,
        vector<unordered_set<int>>& visited)
{
    struct Item { int layer; int node; };
    stack<Item> st;
    st.push({start_layer, start_node});

    while (!st.empty()) {
        auto [ly, v] = st.top(); st.pop();
        if (visited[ly].count(v)) continue;
        visited[ly].insert(v);

        if (ly == 0) continue;
        auto it = edges_right2left[ly - 1].find(v);
        if (it == edges_right2left[ly - 1].end()) continue;

        for (int u : it->second) {
            if (solution_set[ly - 1].count(u) && !visited[ly - 1].count(u)) {
                st.push({ly - 1, u});
            }
        }
    }
}


void update_score_mp(multimap<double, int> &sourceScore_id, unordered_map<int, double> &id_sourceScore,const unordered_map<int, double> &node_affected,const unordered_set<int> &node_erased) {
//    multimap<double, int>::iterator itlow, itup;



    for (auto &i: node_erased) {
        double old_score = id_sourceScore[i];
        pair<multimap<double, int>::iterator, multimap<double, int>::iterator> all_score = sourceScore_id.equal_range(old_score);

        for (auto &iter = all_score.first; iter != all_score.second; ++iter) {
            if (iter->second == i) {
//                    double new_score = get_mid_score(i, score, sorceMid);

                sourceScore_id.erase(iter);
                break;

            }
        }

    }



    for (auto &i: node_affected) {
        int node_id = i.first;
        double old_score = id_sourceScore[node_id];
        pair<multimap<double, int>::iterator, multimap<double, int>::iterator> all_score = sourceScore_id.equal_range(old_score);

        if (all_score.first != all_score.second) { // the elements exsits
            for (auto& iter = all_score.first; iter != all_score.second; ++iter) {
                if (iter->second == node_id) {
                    double new_score = old_score - i.second;
                    sourceScore_id.erase(iter);
                    sourceScore_id.insert({new_score, node_id});
                    id_sourceScore[node_id] = new_score;
                    break;

                }
            }

        }

    }

}


void update_mp(unordered_map <int, unordered_set<int>> &midSource,
               unordered_map <int, unordered_set<int>> &sourceMid,
               unordered_map<int, double> &score_source,
               unordered_map<int, double> &score_mid,
               const int& sourceErase,
               double &sum_weight,
               int &denominator,
               unordered_map<int, double> &node_affected,
               unordered_set <int> &node_erased) {



    unordered_set<int> midNodes = sourceMid[sourceErase];
    denominator -= 1;
//    denominator -= midNodes.size();
//    denominator 大小也要根据 midNodes 减小
    sum_weight -= score_source[sourceErase];
    for (auto &mid : midNodes) {
        int numlink = midSource[mid].size();

        if (numlink != 1) {
            for (auto &i : midSource[mid]) {
                if (i == sourceErase) continue;


                if (sourceMid[i].size() != 1) {
//node_affected, node_erased are set of source nodes
                    node_affected[i] += score_mid[mid];
                    sourceMid[i].erase(mid);
                } else {

                    auto iter = node_affected.find(i);
                    if (iter!= node_affected.end()){
                        node_affected.erase(iter);
                    }

                    node_erased.insert(i);
                    sourceMid.erase(i);
                    denominator -= 1;
                    sum_weight -= score_source[i];
                }
            }
            midSource.erase(mid);
        } else {
            midSource.erase(mid);
        }
        denominator -=1;
        sum_weight -= score_mid[mid];
    }

    sourceMid.erase(sourceErase);
}




double GAR(int& numSource, int& numMiddle, unordered_map<int, double> &score_source, unordered_map<int, double> &score_mid, unordered_map <int, unordered_set<int>> &sourceMid,
           unordered_map <int, unordered_set<int>> &midSource, unordered_set<int> &pickedSource,  unordered_set<int> &pickedMiddle){




    multimap<double, int> sourceScore_id;
    multimap<double, int> MaxScore_id;

    unordered_map<int, double> id_sourceScore;


    unordered_set<int> maxSet;
    unordered_set<int> nodeSet;
    unordered_set<int> pickedSource_tmp;


    for(auto &source2mid: sourceMid){
        int source_id = source2mid.first;

        //sum_source_i = source score 和 所有mid邻居的 score 和
        double sum_source_i = score_source[source_id];
        for (auto &mid_id: source2mid.second){
            sum_source_i += score_mid[mid_id];
        }
        // the sum of weights of each source node (source node itself + its middle neighbours)
        sourceScore_id.insert({sum_source_i,source_id});
        id_sourceScore.insert({source_id,sum_source_i});


        pickedSource_tmp.insert(source_id);

    }

    double sum_weight = 0;


    // weight: all the nodes
    for(auto &iter: sourceMid){
        sum_weight += score_source[iter.first];
    }

    for(auto &iter: midSource){
        nodeSet.insert(iter.first);
        sum_weight += score_mid[iter.first];
    }


    int denominator = sourceMid.size() + midSource.size();
    double max_numerator = sum_weight;
    double maxScore = (double) max_numerator/denominator;

// nodeSet: the right side nodes (middle)

    maxSet = nodeSet;


    double newScore = maxScore;
//    new_score_vec.push_back(log10(newScore));
    double max_denominator = denominator;


    while(!sourceScore_id.empty()){
//        cnt_iter++;
//        cout<<cnt_iter<<endl;

        unordered_map<int, double> node_affected; // node-> the score need to be minus
        unordered_set <int> node_erased;

//        cout<<sourceScore_id.size()<<endl;
        double min_source_score = sourceScore_id.begin()->first;
        int min_source_node = sourceScore_id.begin()->second;


        for (auto &xx:sourceMid[min_source_node]){
            nodeSet.erase(xx);
        }


        // flag = false: we need to remove the min_source_node and its neighbours
        sourceScore_id.erase(sourceScore_id.begin());
        pickedSource_tmp.erase(min_source_node);
        update_mp(midSource, sourceMid, score_source, score_mid, min_source_node, sum_weight, denominator, node_affected, node_erased);
        update_score_mp(sourceScore_id,id_sourceScore, node_affected,node_erased);

        if(denominator!=0){
            newScore = (double) sum_weight/ denominator;
        }
        if(newScore >maxScore){
            maxSet = nodeSet;

            max_numerator= sum_weight;
            max_denominator = denominator;
            maxScore = newScore;
            pickedSource = pickedSource_tmp;
            MaxScore_id = sourceScore_id;

        }

            // flag = true: we cannot remove the min_source_node from the graph
            // we remove it from the map and we do not want to go through it in the future
            // we do not do other deletions





    }

    pickedMiddle = maxSet;


    return maxScore;

}



struct GARResult {
    double bestScore;
    unordered_set<int> bestSources;
    unordered_set<int> bestMiddles;

    // Top-K
    vector<double> topScores;                          // 按分数从高到低
    vector<unordered_set<int>> topSources;             // 与 topScores 对应
    vector<unordered_set<int>> topMiddles;             // 与 topScores 对应
};

// 判等工具：比较两个 unordered_set 是否完全相同
static inline bool same_set(const unordered_set<int>& a, const unordered_set<int>& b){
    if(a.size()!=b.size()) return false;
    for(auto &x:a) if(!b.count(x)) return false;
    return true;
}


// All candidate sets shrink monotonically. A snapshot needs only the lengths
// of the two deletion logs, not a copy of millions of hash-set entries.
struct SlpCheckpoint {
    double score;
    size_t sourcesRemoved;
    size_t middlesRemoved;
};

static void try_push_checkpoint(int K, SlpCheckpoint candidate,
                                vector<SlpCheckpoint>& candidates)
{
    SlpProfile::Scope profile_topk(SlpProfile::topk);
    if (SlpProfile::enabled) ++SlpProfile::topk_calls;
    for (const auto& previous : candidates) {
        if (fabs(previous.score-candidate.score)<1e-12 &&
            previous.sourcesRemoved==candidate.sourcesRemoved &&
            previous.middlesRemoved==candidate.middlesRemoved) return;
    }
    candidates.push_back(candidate);
    // Preserve the original index-sort comparator and tie handling exactly.
    vector<int> idx(candidates.size());
    iota(idx.begin(), idx.end(), 0);
    sort(idx.begin(), idx.end(), [&](int i, int j){
        return candidates[i].score > candidates[j].score;
    });
    vector<SlpCheckpoint> ranked;
    ranked.reserve(std::min(idx.size(), static_cast<size_t>(K)));
    for (int j=0; j<(int)idx.size() && j<K; ++j) ranked.push_back(candidates[idx[j]]);
    candidates.swap(ranked);
}



GARResult GAR_topK(int& numSource, int& numMiddle,
                   unordered_map<int, double> &score_source,
                   unordered_map<int, double> &score_mid,
                   unordered_map<int, unordered_set<int>> &sourceMid,
                   unordered_map<int, unordered_set<int>> &midSource,
                   int K = 5)
{
    if (SlpProfile::enabled) { SlpProfile::active=SlpProfile::gar_init;
        SlpProfile::sources=sourceMid.size(); SlpProfile::middles=midSource.size(); }
    const auto profile_init_start = SlpProfile::enabled ? SlpProfile::Clock::now() : SlpProfile::Clock::time_point{};
    multimap<double, int> sourceScore_id;
    unordered_map<int, double> id_sourceScore;

    unordered_set<int> nodeSet;                 // 当前的 middle 集
    unordered_set<int> pickedSource_tmp;        // 当前的 source 选择

    // Snapshot iteration order so equal-score insertion order is unchanged.
#ifdef SLP_PARALLEL
    vector<int> source_ids;
    for (const auto& item : sourceMid) source_ids.push_back(item.first);
    vector<double> initial_scores(source_ids.size());
    const auto& read_source_mid = sourceMid;
    const auto& read_source_scores = score_source;
    const auto& read_mid_scores = score_mid;
    #pragma omp parallel for schedule(static) if(source_ids.size() >= 4096)
    for (int j = 0; j < (int)source_ids.size(); ++j) {
        int id = source_ids[j];
        auto value = read_source_scores.find(id);
        double sum = value == read_source_scores.end() ? 0.0 : value->second;
        for (int mid : read_source_mid.at(id)) {
            auto weight = read_mid_scores.find(mid);
            if (weight != read_mid_scores.end()) sum += weight->second;
        }
        initial_scores[j] = sum;
    }
    for (size_t j = 0; j < source_ids.size(); ++j) {
        int source_id = source_ids[j];
        double sum_source_i = initial_scores[j];
        sourceScore_id.insert({sum_source_i, source_id});
        id_sourceScore.insert({source_id, sum_source_i});
        pickedSource_tmp.insert(source_id);
    }
#else
    for(auto &source2mid: sourceMid){
        int source_id = source2mid.first;
        double sum_source_i = score_source[source_id];
        for (auto &mid_id: source2mid.second){
            sum_source_i += score_mid[mid_id];
        }
        sourceScore_id.insert({sum_source_i,source_id});
        id_sourceScore.insert({source_id,sum_source_i});
        pickedSource_tmp.insert(source_id);
    }
#endif

    double sum_weight = 0.0;
    for(auto &iter: sourceMid) sum_weight += score_source[iter.first];
    for(auto &iter: midSource){
        nodeSet.insert(iter.first);
        sum_weight += score_mid[iter.first];
    }

    int denominator = (int)sourceMid.size() + (int)midSource.size();
    double max_numerator = sum_weight;
    double maxScore = (denominator? (double)max_numerator/denominator : 0.0);
    double newScore = maxScore;

    const unordered_set<int> initialSources=pickedSource_tmp, initialMiddles=nodeSet;
    vector<int> removedSources, removedMiddles;
    removedSources.reserve(initialSources.size());
    removedMiddles.reserve(initialMiddles.size());
    vector<SlpCheckpoint> candidates;
    SlpCheckpoint best{maxScore,0,0};
    try_push_checkpoint(K,best,candidates);

    double max_denominator = denominator;

    if (SlpProfile::enabled) {
        SlpProfile::total[SlpProfile::gar_init]=SlpProfile::total[SlpProfile::gar_init].load()+std::chrono::duration<double>(SlpProfile::Clock::now()-profile_init_start).count();
        ++SlpProfile::calls[SlpProfile::gar_init];
        SlpProfile::active=SlpProfile::peel;
    }
    while(!sourceScore_id.empty()){
        SlpProfile::Scope profile_iteration(SlpProfile::peel);
        unordered_map<int, double> node_affected;
        unordered_set <int> node_erased;

        double min_source_score = sourceScore_id.begin()->first;
        int min_source_node = sourceScore_id.begin()->second;

        {
        SlpProfile::Scope profile_remove(SlpProfile::remove_node);
        for (auto &xx: sourceMid[min_source_node]){
            if (nodeSet.erase(xx)) removedMiddles.push_back(xx);
        }

        sourceScore_id.erase(sourceScore_id.begin());
        if (pickedSource_tmp.erase(min_source_node)) removedSources.push_back(min_source_node);
        }

        {
        SlpProfile::Scope profile_update(SlpProfile::adjacency_update);
        update_mp(midSource, sourceMid, score_source, score_mid,
                  min_source_node, sum_weight, denominator,
                  node_affected, node_erased);
        }

        {
        SlpProfile::Scope profile_scores(SlpProfile::score_update);
        update_score_mp(sourceScore_id, id_sourceScore, node_affected, node_erased);
        }

        newScore = (denominator? (double)sum_weight/denominator : 0.0);

        // 无论是否超过全局 max，都尝试放入 Top-K
        const SlpCheckpoint current{newScore,removedSources.size(),removedMiddles.size()};
        try_push_checkpoint(K,current,candidates);

        // 维护“最佳”（与原逻辑兼容）
        if(newScore > maxScore){
            SlpProfile::Scope profile_best(SlpProfile::best_copy);
            max_numerator= sum_weight;
            max_denominator = denominator;
            maxScore = newScore;
            best = current;
        }
        if (SlpProfile::enabled) { ++SlpProfile::iterations;
            SlpProfile::sources=sourceScore_id.size(); SlpProfile::middles=nodeSet.size(); }
    }

    GARResult res;
    res.bestScore = maxScore;
    // Materialize only the final K candidates and the strict-best checkpoint.
    // Copy the original hash set then erase, retaining its bucket structure and
    // iteration behavior rather than reinserting survivors in a different order.
    SlpProfile::Scope profile_materialize(SlpProfile::materialize);
    auto restore = [](const unordered_set<int>& initial, const vector<int>& removed, size_t end) {
        unordered_set<int> result=initial;
        for(size_t i=0;i<end;++i) result.erase(removed[i]);
        return result;
    };
    res.bestSources=restore(initialSources,removedSources,best.sourcesRemoved);
    res.bestMiddles=restore(initialMiddles,removedMiddles,best.middlesRemoved);
    res.topSources.resize(candidates.size());
    res.topMiddles.resize(candidates.size());
    res.topScores.resize(candidates.size());
#ifdef SLP_PARALLEL
    #pragma omp parallel for schedule(static) if(initialSources.size()+initialMiddles.size()>=4096)
#endif
    for(int j=0;j<(int)candidates.size();++j) {
        res.topScores[j]=candidates[j].score;
        res.topSources[j]=restore(initialSources,removedSources,candidates[j].sourcesRemoved);
        res.topMiddles[j]=restore(initialMiddles,removedMiddles,candidates[j].middlesRemoved);
    }
    return res;
}



static bool build_subgraph_from_candidate(
        const unordered_set<int>& candidate_middle,
        const unordered_map<int, unordered_set<int>>& edges_left2right_layer,  // edges_left2right[layer_idx]
        const unordered_map<int, unordered_set<int>>& edges_right2left_layer,  // edges_right2left[layer_idx]
        unordered_map<int, unordered_set<int>>& out_left2right_i,
        unordered_map<int, unordered_set<int>>& out_right2left_i)
{
    SlpProfile::Scope profile_subgraph(SlpProfile::subgraph);
    out_left2right_i.clear();
    out_right2left_i.clear();

    // 逻辑与原代码一致：先收 candidate_middle 这侧的所有右邻居；再把这些右邻居的所有左邻居也并入。
    for (auto &edges : edges_left2right_layer) {
        int left = edges.first;
        if (!candidate_middle.count(left)) continue;

        // 1) 保留 left 自己的右邻居
        out_left2right_i[left] = edges.second;

        // 2) 右邻居的“同右相连”的其它左端点也一并纳入
        for (auto &rightnode : edges.second) {
            auto it = edges_right2left_layer.find(rightnode);
            if (it == edges_right2left_layer.end()) continue;
            for (auto &left2 : it->second) {
                if (left2 == left) continue;
                out_left2right_i[left2].insert(rightnode);
            }
        }
    }

    // 反向映射
    for (auto &p : out_left2right_i) {
        int left = p.first;
        for (auto &rightnode : p.second) {
            out_right2left_i[rightnode].insert(left);
        }
    }

    // 判空：必须有至少一条边
    size_t m = out_left2right_i.size();
    return (m > 0);
}



int main(int argc, char* argv[]) {
    SlpProfile::Reporter profile_reporter;
    cmdline::parser parser;
    parser.add<string>("filePath", 'i', "the path to input file", false, "input.txt");
    parser.add<string>("outPut", 'o', "the path to output file", false, "output.txt");
    parser.add<int>("topK", 'k', "how many top solutions to keep", false, 5);

    parser.parse_check(argc, argv);

    string filename = parser.get<string>("filePath");  // 换成你的输入文件路径
    string Output = parser.get<string>("outPut");  // 换成你的输入文件路径
    int topK = parser.get<int>("topK");

//    string filename = "/media/ling/ORICO/HNSN/ACM_MHNSN/ACM.txt";
    NdrsBench::mark("build_start");
    if (SlpProfile::enabled) SlpProfile::active=SlpProfile::input;
    ifstream infile(filename);
    if (!infile.is_open()) {
        cerr << "Error opening file: " << filename << endl;
        return 1;
    }
    int seed; // seed = -1 if the graph is real
    infile >> seed;
    int nrLayers;
    infile >> nrLayers;

    vector<int> elementsPerLayer(nrLayers);
    int totalNodes = 0;
    for (int i = 0; i < nrLayers; ++i) {
        infile >> elementsPerLayer[i];
        totalNodes += elementsPerLayer[i];
    }

    int nrEdges;
    infile >> nrEdges;


    double weight_tmp = 0;
    vector<unordered_map<int,double>> weights(nrLayers);
    for (int i = 0; i < nrLayers; ++i) {
        for (int j = 0; j < elementsPerLayer[i]; ++j) {
            infile >> weight_tmp;
            weights[i][j] = weight_tmp;
        }
    }


    std::vector<unordered_map <int, unordered_set<int>>> edges_left2right(nrLayers-1);
    std::vector<unordered_map <int, unordered_set<int>>> edges_right2left(nrLayers-1);

    std::vector<unordered_set<int>> nodesPerLayer(nrLayers);
    int layer_id = 0;
    int start = 0;
    int end = 0;

    for (int i = 0; i < nrEdges; ++i) {
        infile >> layer_id >> start >> end;
        edges_left2right[layer_id][start].insert(end);
        edges_right2left[layer_id][end].insert(start);

        nodesPerLayer[layer_id].insert(start);
        nodesPerLayer[layer_id+1].insert(end);
//        cout<<i<<layer_id<<" "<<start<<" "<<end<<endl;
    }

    infile.close();


//    cout<<"Now run GAR on "<<filename<<endl;


    unordered_set<int >picked_source;

    unordered_set<int >picked_middle;

    unordered_set<int >pre_picked_source;

    unordered_set<int >pre_picked_middle;


    vector<unordered_set<int >> solution_set;

    unordered_map<int,unordered_set<int>>edges_left2right_i;
    unordered_map<int,unordered_set<int>>edges_right2left_i;

    unordered_map<int,unordered_set<int>>edges_left2right_i_plus_1;;
    unordered_map<int,unordered_set<int>>edges_right2left_i_plus_1;


    NdrsBench::mark("build_end");
    NdrsBench::mark("query_start");
    auto GAR_start = std::chrono::high_resolution_clock::now();


    for (int i = 0; i < nrLayers-1; ++i) {
        if (SlpProfile::enabled) { SlpProfile::layer=i; SlpProfile::active=SlpProfile::layer_copy; }
        if (i == 0) {
            // === 第一层：直接用全图跑 GAR_topK ===
            {
            SlpProfile::Scope profile_layer_copy(SlpProfile::layer_copy);
            edges_left2right_i = edges_left2right[i];
            edges_right2left_i = edges_right2left[i];
            }


            int leftLayerSize = edges_right2left_i.size();

            int rightLayerSize = edges_left2right_i.size();

            GARResult gres = GAR_topK(leftLayerSize, rightLayerSize, weights[i], weights[i + 1], edges_left2right_i,
                                      edges_right2left_i, topK);

            if (i + 1 == nrLayers - 1) {
                // nrLayers==2：右侧已是最后一层，无需验证下一层
                pre_picked_source = gres.bestSources;
                pre_picked_middle = gres.bestMiddles;
                solution_set.push_back(pre_picked_source);
                solution_set.push_back(pre_picked_middle);
            } else {
                int idSolution = -1;
                for (int index = 0; index < (int)gres.topMiddles.size(); index++) {
                    if (build_subgraph_from_candidate(gres.topMiddles[index], edges_left2right[i + 1], edges_right2left[i + 1], edges_left2right_i_plus_1, edges_right2left_i_plus_1)) {
                        idSolution = index;
                        break;
                    }
                }

                if (idSolution == -1) {
                    cout << "No solution found" << endl;
                    return 0;
                } else {
                    pre_picked_source = gres.topSources[idSolution];
                    pre_picked_middle = gres.topMiddles[idSolution];
                    solution_set.push_back(pre_picked_source);

                    picked_source.clear();
                    picked_middle.clear();
                }
            }

        } else if (0< i and i < nrLayers-2) {
            // 第一层之后和最后一层之前
            build_subgraph_from_candidate(pre_picked_middle, edges_left2right[i], edges_right2left[i],edges_left2right_i,edges_right2left_i);


            int leftLayerSize = edges_left2right_i.size();

            int rightLayerSize = edges_right2left_i.size();

            GARResult gres = GAR_topK(leftLayerSize, rightLayerSize, weights[i], weights[i + 1], edges_left2right_i, edges_right2left_i, topK);


            int idSolution = -1;
            for (int index = 0; index < gres.topMiddles.size(); index++) {
                if (build_subgraph_from_candidate(gres.topMiddles[index], edges_left2right[i + 1],edges_right2left[i + 1], edges_left2right_i_plus_1, edges_right2left_i_plus_1)) {
                    idSolution = index;
                    break;
                }
            }

            if (idSolution == -1) {
                cout << "No solution found" << endl;
                return 0;
            } else {

                picked_source = gres.topSources[idSolution];
                picked_middle = gres.topMiddles[idSolution];

                unordered_set<int> solution_tmp;
                for (const auto &x: pre_picked_middle) {
                    if (picked_source.count(x))  // 查找操作 O(1)
                        solution_tmp.insert(x);
                }
                solution_set.push_back(solution_tmp);

                pre_picked_source = picked_source;
                pre_picked_middle = picked_middle;

                picked_source.clear();
                picked_middle.clear();
            }



        }else{
            //最后一层: 不需要验证后一层了

            build_subgraph_from_candidate(pre_picked_middle, edges_left2right[i], edges_right2left[i], edges_left2right_i, edges_right2left_i);

            int leftLayerSize = edges_left2right_i.size();

            int rightLayerSize = edges_right2left_i.size();

            GARResult gres = GAR_topK(leftLayerSize, rightLayerSize, weights[i], weights[i + 1], edges_left2right_i, edges_right2left_i, topK);


            picked_source = gres.bestSources;
            picked_middle = gres.bestMiddles;
            unordered_set<int> solution_tmp;
            for (const auto &x: pre_picked_middle) {
                if (picked_source.count(x))  // 查找操作 O(1)
                    solution_tmp.insert(x);
            }
            solution_set.push_back(solution_tmp);
            solution_set.push_back(picked_middle);


        }
    }

    int L = (int)solution_set.size();
    if (SlpProfile::enabled) SlpProfile::active=SlpProfile::reachability;

// 前向可达
    vector<unordered_set<int>> fwd(L), bwd(L);
#ifdef SLP_PARALLEL
    #pragma omp parallel sections num_threads(2) if(omp_get_max_threads() > 1 && totalNodes >= 4096)
#endif
    {
#ifdef SLP_PARALLEL
    #pragma omp section
#endif
    {
    for (int s : solution_set[0]) {
        if (!fwd[0].count(s))
            dfs_forward_iter(0, s, edges_left2right, solution_set, fwd);
    }
    }

// 后向可达
#ifdef SLP_PARALLEL
    #pragma omp section
#endif
    {
    for (int t : solution_set[L-1]) {
        if (!bwd[L-1].count(t))
            dfs_backward_iter(L-1, t, edges_right2left, solution_set, bwd);
    }
    }
    }

// 取交集得到最终可达子图
    vector<unordered_set<int>> reachable(L);
    for (int i = 0; i < L; ++i) {
        for (int x : fwd[i]) if (bwd[i].count(x)) reachable[i].insert(x);
    }
    

    auto GAR_end = std::chrono::high_resolution_clock::now();
    NdrsBench::mark("query_end");
    if (SlpProfile::enabled) SlpProfile::active=SlpProfile::output;


    double score_DRS_NDRS = 0;

    double weight_sum = 0;
    set<pair<int,int>> DenoNDRS; // (layer, node) to avoid cross-layer index collisions

    int nrNodes = 0;
    for (int i = 0; i < nrLayers; ++i) {
        nrNodes += reachable[i].size();
        for (auto &x : reachable[i]) {
            weight_sum += weights[i][x];
            DenoNDRS.insert({i, x});
            // forward neighbors (NDRS: both directions)
            if (i < nrLayers-1) {
                for (auto &y : edges_left2right[i][x])
                    DenoNDRS.insert({i+1, y});
            }
            // backward neighbors
            if (i > 0) {
                for (auto &y : edges_right2left[i-1][x])
                    DenoNDRS.insert({i-1, y});
            }
        }
    }

    score_DRS_NDRS = (double) weight_sum / DenoNDRS.size();

    auto time = chrono::duration_cast<chrono::microseconds>(GAR_end - GAR_start).count()* 0.000001;


    std::ofstream ofs(Output);

    ofs << "ObjectiveValue: " << score_DRS_NDRS << '\n';
    ofs << "TimeElapsed: " << time << '\n';
    ofs << "CompletedBeforeMaxTime: 1" << '\n';
    ofs << "NrNodes:" << nrNodes << '\n';
    for (int i = 0; i < nrLayers; ++i) {
        for (auto &x : reachable[i]) {
            ofs << i << ' ' << x << '\n';

        }
    }



//    cout<<"GAR time: "<<std::chrono::duration_cast<std::chrono::milliseconds>(GAR_end - GAR_start).count()* 0.001<<" s"<<endl;

//    cout<<"GAR PDRS score: "<<score_DRS_PDRS<<endl;

//    cout<<"GAR NDRS score: "<<score_DRS_NDRS<<endl;

    return 0;
}
