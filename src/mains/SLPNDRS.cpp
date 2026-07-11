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
#include <chrono>
#include <cmath>
#include <cstdlib>

#include <numeric>
using namespace chrono;

static inline double now_seconds() {
    return chrono::duration<double>(chrono::high_resolution_clock::now().time_since_epoch()).count();
}

struct SLPProfile {
    bool enabled = std::getenv("DRS_PROFILE_SLP") != nullptr;
    double read_input = 0.0;
    double layer_copy = 0.0;
    double build_subgraph = 0.0;
    double gar = 0.0;
    double select_candidate = 0.0;
    double intersect_solution = 0.0;
    double prune_forward = 0.0;
    double prune_backward = 0.0;
    double prune_intersect = 0.0;
    double score = 0.0;
    double write_output = 0.0;
    double gar_init = 0.0;
    double gar_try_push = 0.0;
    double gar_update_mp = 0.0;
    double gar_update_score = 0.0;
    double gar_best_copy = 0.0;
    long long gar_calls = 0;
    long long gar_iterations = 0;
};

static SLPProfile slp_profile;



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

static void try_push_topK_step(int K,
                               double score,
                               int step,
                               vector<double>& topScores,
                               vector<int>& topSteps)
{
    if (K <= 0) return;
    if ((int)topScores.size() >= K && score <= topScores.back()) return;

    auto pos = topScores.begin();
    while (pos != topScores.end() && *pos > score) ++pos;
    size_t idx = (size_t)distance(topScores.begin(), pos);

    topScores.insert(topScores.begin() + idx, score);
    topSteps.insert(topSteps.begin() + idx, step);

    if ((int)topScores.size() > K) {
        topScores.resize(K);
        topSteps.resize(K);
    }
}

static unordered_set<int> reconstruct_sources_at_step(
        const unordered_set<int>& initialSources,
        const vector<int>& removedSources,
        int step)
{
    unordered_set<int> result = initialSources;
    int limit = min(step, (int)removedSources.size());
    for (int i = 0; i < limit; ++i) {
        result.erase(removedSources[i]);
    }
    return result;
}

static unordered_set<int> reconstruct_middles_at_step(
        const unordered_set<int>& initialMiddles,
        const vector<vector<int>>& removedMiddles,
        int step)
{
    unordered_set<int> result = initialMiddles;
    int limit = min(step, (int)removedMiddles.size());
    for (int i = 0; i < limit; ++i) {
        for (int mid : removedMiddles[i]) {
            result.erase(mid);
        }
    }
    return result;
}



GARResult GAR_topK(int& numSource, int& numMiddle,
                   unordered_map<int, double> &score_source,
                   unordered_map<int, double> &score_mid,
                   unordered_map<int, unordered_set<int>> &sourceMid,
                   unordered_map<int, unordered_set<int>> &midSource,
                   int K = 5)
{
    const double gar_start = now_seconds();
    slp_profile.gar_calls++;
    multimap<double, int> sourceScore_id;
    unordered_map<int, double> id_sourceScore;

    unordered_set<int> nodeSet;                 // 当前的 middle 集
    unordered_set<int> pickedSource_tmp;        // 当前的 source 选择

    double phase_start = now_seconds();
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

    double sum_weight = 0.0;
    for(auto &iter: sourceMid) sum_weight += score_source[iter.first];
    for(auto &iter: midSource){
        nodeSet.insert(iter.first);
        sum_weight += score_mid[iter.first];
    }
    unordered_set<int> initialSources = pickedSource_tmp;
    unordered_set<int> initialMiddles = nodeSet;
    vector<int> removedSources;
    vector<vector<int>> removedMiddles;
    removedSources.reserve(sourceMid.size());
    removedMiddles.reserve(sourceMid.size());

    int denominator = (int)sourceMid.size() + (int)midSource.size();
    double max_numerator = sum_weight;
    double maxScore = (denominator? (double)max_numerator/denominator : 0.0);
    double newScore = maxScore;

    // Top-K 容器
    vector<double> topScores;
    vector<int> topSteps;
    topScores.reserve(K);
    topSteps.reserve(K);

    // 初始化：把起始状态作为候选
    slp_profile.gar_init += now_seconds() - phase_start;
    phase_start = now_seconds();
    try_push_topK_step(K, maxScore, 0, topScores, topSteps);
    slp_profile.gar_try_push += now_seconds() - phase_start;

    double max_denominator = denominator;

    while(!sourceScore_id.empty()){
        slp_profile.gar_iterations++;
        unordered_map<int, double> node_affected;
        unordered_set <int> node_erased;

        double min_source_score = sourceScore_id.begin()->first;
        int min_source_node = sourceScore_id.begin()->second;

        vector<int> removed_mids_this_step;
        auto source_mid_it = sourceMid.find(min_source_node);
        if (source_mid_it != sourceMid.end()) {
            removed_mids_this_step.reserve(source_mid_it->second.size());
            for (auto &xx: source_mid_it->second){
                nodeSet.erase(xx);
                removed_mids_this_step.push_back(xx);
            }
        }
        removedSources.push_back(min_source_node);
        removedMiddles.push_back(std::move(removed_mids_this_step));

        sourceScore_id.erase(sourceScore_id.begin());
        pickedSource_tmp.erase(min_source_node);

        phase_start = now_seconds();
        update_mp(midSource, sourceMid, score_source, score_mid,
                  min_source_node, sum_weight, denominator,
                  node_affected, node_erased);
        slp_profile.gar_update_mp += now_seconds() - phase_start;

        phase_start = now_seconds();
        update_score_mp(sourceScore_id, id_sourceScore, node_affected, node_erased);
        slp_profile.gar_update_score += now_seconds() - phase_start;

        newScore = (denominator? (double)sum_weight/denominator : 0.0);

        // 无论是否超过全局 max，都尝试放入 Top-K
        phase_start = now_seconds();
        try_push_topK_step(K, newScore, (int)removedSources.size(), topScores, topSteps);
        slp_profile.gar_try_push += now_seconds() - phase_start;

        // 维护“最佳”（与原逻辑兼容）
        if(newScore > maxScore){
            phase_start = now_seconds();
            max_numerator= sum_weight;
            max_denominator = denominator;
            maxScore = newScore;
            slp_profile.gar_best_copy += now_seconds() - phase_start;
        }
    }

    GARResult res;
    res.bestScore = maxScore;
    res.topScores = topScores;
    for (int step : topSteps) {
        res.topSources.push_back(reconstruct_sources_at_step(initialSources, removedSources, step));
        res.topMiddles.push_back(reconstruct_middles_at_step(initialMiddles, removedMiddles, step));
    }
    if (!res.topSources.empty()) {
        res.bestSources = res.topSources.front();
        res.bestMiddles = res.topMiddles.front();
    }
    slp_profile.gar += now_seconds() - gar_start;
    return res;
}



static bool build_subgraph_from_candidate(
        const unordered_set<int>& candidate_middle,
        const unordered_map<int, unordered_set<int>>& edges_left2right_layer,  // edges_left2right[layer_idx]
        const unordered_map<int, unordered_set<int>>& edges_right2left_layer,  // edges_right2left[layer_idx]
        unordered_map<int, unordered_set<int>>& out_left2right_i,
        unordered_map<int, unordered_set<int>>& out_right2left_i)
{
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
    cmdline::parser parser;
    parser.add<string>("filePath", 'i', "the path to input file", false, "input.txt");
    parser.add<string>("outPut", 'o', "the path to output file", false, "output.txt");
    parser.add<int>("topK", 'k', "how many top solutions to keep", false, 5);

    parser.parse_check(argc, argv);

    string filename = parser.get<string>("filePath");  // 换成你的输入文件路径
    string Output = parser.get<string>("outPut");  // 换成你的输入文件路径
    int topK = parser.get<int>("topK");

//    string filename = "/media/ling/ORICO/HNSN/ACM_MHNSN/ACM.txt";
    double phase_start = now_seconds();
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
    slp_profile.read_input += now_seconds() - phase_start;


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


    auto GAR_start = std::chrono::high_resolution_clock::now();


    for (int i = 0; i < nrLayers-1; ++i) {
        if (i == 0) {
            // === 第一层：直接用全图跑 GAR_topK ===
            phase_start = now_seconds();
            edges_left2right_i = edges_left2right[i];
            edges_right2left_i = edges_right2left[i];
            slp_profile.layer_copy += now_seconds() - phase_start;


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
                phase_start = now_seconds();
                int idSolution = -1;
                for (int index = 0; index < (int)gres.topMiddles.size(); index++) {
                    double build_start = now_seconds();
                    if (build_subgraph_from_candidate(gres.topMiddles[index], edges_left2right[i + 1], edges_right2left[i + 1], edges_left2right_i_plus_1, edges_right2left_i_plus_1)) {
                        slp_profile.build_subgraph += now_seconds() - build_start;
                        idSolution = index;
                        break;
                    }
                    slp_profile.build_subgraph += now_seconds() - build_start;
                }
                slp_profile.select_candidate += now_seconds() - phase_start;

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
            phase_start = now_seconds();
            build_subgraph_from_candidate(pre_picked_middle, edges_left2right[i], edges_right2left[i],edges_left2right_i,edges_right2left_i);
            slp_profile.build_subgraph += now_seconds() - phase_start;


            int leftLayerSize = edges_left2right_i.size();

            int rightLayerSize = edges_right2left_i.size();

            GARResult gres = GAR_topK(leftLayerSize, rightLayerSize, weights[i], weights[i + 1], edges_left2right_i, edges_right2left_i, topK);


            phase_start = now_seconds();
            int idSolution = -1;
            for (int index = 0; index < gres.topMiddles.size(); index++) {
                double build_start = now_seconds();
                if (build_subgraph_from_candidate(gres.topMiddles[index], edges_left2right[i + 1],edges_right2left[i + 1], edges_left2right_i_plus_1, edges_right2left_i_plus_1)) {
                    slp_profile.build_subgraph += now_seconds() - build_start;
                    idSolution = index;
                    break;
                }
                slp_profile.build_subgraph += now_seconds() - build_start;
            }
            slp_profile.select_candidate += now_seconds() - phase_start;

            if (idSolution == -1) {
                cout << "No solution found" << endl;
                return 0;
            } else {

                picked_source = gres.topSources[idSolution];
                picked_middle = gres.topMiddles[idSolution];

                phase_start = now_seconds();
                unordered_set<int> solution_tmp;
                for (const auto &x: pre_picked_middle) {
                    if (picked_source.count(x))  // 查找操作 O(1)
                        solution_tmp.insert(x);
                }
                solution_set.push_back(solution_tmp);
                slp_profile.intersect_solution += now_seconds() - phase_start;

                pre_picked_source = picked_source;
                pre_picked_middle = picked_middle;

                picked_source.clear();
                picked_middle.clear();
            }



        }else{
            //最后一层: 不需要验证后一层了

            phase_start = now_seconds();
            build_subgraph_from_candidate(pre_picked_middle, edges_left2right[i], edges_right2left[i], edges_left2right_i, edges_right2left_i);
            slp_profile.build_subgraph += now_seconds() - phase_start;

            int leftLayerSize = edges_left2right_i.size();

            int rightLayerSize = edges_right2left_i.size();

            GARResult gres = GAR_topK(leftLayerSize, rightLayerSize, weights[i], weights[i + 1], edges_left2right_i, edges_right2left_i, topK);


            picked_source = gres.bestSources;
            picked_middle = gres.bestMiddles;
            phase_start = now_seconds();
            unordered_set<int> solution_tmp;
            for (const auto &x: pre_picked_middle) {
                if (picked_source.count(x))  // 查找操作 O(1)
                    solution_tmp.insert(x);
            }
            solution_set.push_back(solution_tmp);
            solution_set.push_back(picked_middle);
            slp_profile.intersect_solution += now_seconds() - phase_start;


        }
    }

    int L = (int)solution_set.size();

// 前向可达
    phase_start = now_seconds();
    vector<unordered_set<int>> fwd(L);
    for (int s : solution_set[0]) {
        if (!fwd[0].count(s))
            dfs_forward_iter(0, s, edges_left2right, solution_set, fwd);
    }
    slp_profile.prune_forward += now_seconds() - phase_start;

// 后向可达
    phase_start = now_seconds();
    vector<unordered_set<int>> bwd(L);
    for (int t : solution_set[L-1]) {
        if (!bwd[L-1].count(t))
            dfs_backward_iter(L-1, t, edges_right2left, solution_set, bwd);
    }
    slp_profile.prune_backward += now_seconds() - phase_start;

// 取交集得到最终可达子图
    phase_start = now_seconds();
    vector<unordered_set<int>> reachable(L);
    for (int i = 0; i < L; ++i) {
        for (int x : fwd[i]) if (bwd[i].count(x)) reachable[i].insert(x);
    }
    slp_profile.prune_intersect += now_seconds() - phase_start;
    

    auto GAR_end = std::chrono::high_resolution_clock::now();


    double score_DRS_NDRS = 0;

    double weight_sum = 0;
    set<pair<int,int>> DenoNDRS; // (layer, node) to avoid cross-layer index collisions

    phase_start = now_seconds();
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
    slp_profile.score += now_seconds() - phase_start;

    auto time = chrono::duration_cast<chrono::microseconds>(GAR_end - GAR_start).count()* 0.000001;


    phase_start = now_seconds();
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

    slp_profile.write_output += now_seconds() - phase_start;
    if (slp_profile.enabled) {
        std::cerr << "SLP_PROFILE NDRS"
                  << " read_input=" << slp_profile.read_input
                  << " layer_copy=" << slp_profile.layer_copy
                  << " build_subgraph=" << slp_profile.build_subgraph
                  << " select_candidate=" << slp_profile.select_candidate
                  << " intersect_solution=" << slp_profile.intersect_solution
                  << " prune_forward=" << slp_profile.prune_forward
                  << " prune_backward=" << slp_profile.prune_backward
                  << " prune_intersect=" << slp_profile.prune_intersect
                  << " score=" << slp_profile.score
                  << " write_output=" << slp_profile.write_output
                  << " gar=" << slp_profile.gar
                  << " gar_init=" << slp_profile.gar_init
                  << " gar_try_push=" << slp_profile.gar_try_push
                  << " gar_update_mp=" << slp_profile.gar_update_mp
                  << " gar_update_score=" << slp_profile.gar_update_score
                  << " gar_best_copy=" << slp_profile.gar_best_copy
                  << " gar_calls=" << slp_profile.gar_calls
                  << " gar_iterations=" << slp_profile.gar_iterations
                  << std::endl;
    }



//    cout<<"GAR time: "<<std::chrono::duration_cast<std::chrono::milliseconds>(GAR_end - GAR_start).count()* 0.001<<" s"<<endl;

//    cout<<"GAR PDRS score: "<<score_DRS_PDRS<<endl;

//    cout<<"GAR NDRS score: "<<score_DRS_NDRS<<endl;

    return 0;
}
