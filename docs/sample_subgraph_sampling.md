# 子图采样流程说明

本文说明真实数据集下 `*_1000_sampled_*` 子图是如何生成的。

对应脚本：

```bash
datasets/sample_subgraph.py
```

以 DBLP 为例，对应提交脚本是：

```bash
jobs/dblp/sample_subgraph.sh
```

其中核心命令是：

```bash
python3 datasets/sample_subgraph.py \
  datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt \
  datasets/dblp/dblp_sample \
  --V 1000 --n 500 --seed0 1
```

含义：

- `--V 1000`：每个 sampled subgraph 目标总节点数是 1000。
- `--n 500`：生成 500 个 sampled subgraphs。
- `--seed0 1`：第 `k` 个样本使用随机种子 `seed0 + k`。

## 总体思想

采样不是 uniform random sampling。它不是从全图里直接随机抽 1000 个节点。

实际方法是 BFS/snowball sampling：

1. 先按每层节点数比例决定每层要采多少节点。
2. 从一个随机起点开始。
3. 沿真实边向相邻层扩展。
4. 新加入的节点继续作为扩展起点。
5. 尽量避免孤立点。
6. 最后只保留 sampled nodes 之间真实存在的边。
7. 对 sampled subgraph 内的节点重新编号。

因此采出来的是一个局部连通性较好的子图，而不是一堆互相没有边的随机节点。

## Step 1: 按层分配采样数量

原始图是 multilayer graph。以 DBLP 为例，原图有 4 层：

```text
Layer 0: 138,485 nodes
Layer 1: 2,136,596 nodes
Layer 2: 6,090,978 nodes
Layer 3: 153,662 nodes
Total:   8,519,721 nodes
```

采样目标是 `V = 1000` 个节点。脚本按照每层在全图中的节点比例分配这 1000 个名额。

DBLP 的实际目标分配是：

```text
Layer 0: 16 nodes
Layer 1: 251 nodes
Layer 2: 715 nodes
Layer 3: 18 nodes
Total:   1000 nodes
```

这一步只决定每层目标数量，还没有真正选节点。

## Step 2: 初始化 sampled set 和 queue

每个样本开始时：

```text
selected = empty
queue = empty
```

其中：

- `selected` 保存已经被采中的节点。
- `queue` 保存后续可以继续扩展的节点。

因为一开始 `queue` 为空，脚本会：

1. 从还没采满的层里随机选一层。
2. 在该层随机选一个节点。
3. 把这个节点加入 `selected`。
4. 把这个节点加入 `queue`。

例如第一次随机选到：

```text
Layer 1, node 500
```

则状态变成：

```text
selected:
Layer 0: []
Layer 1: [500]
Layer 2: []
Layer 3: []

queue:
[(Layer 1, node 500)]
```

## Step 3: 沿真实边扩展

脚本每次从 `queue` 中随机取一个已选节点，然后找它在相邻层中的真实邻居。

例如取出：

```text
Layer 1, node 500
```

由于它在 Layer 1，所以只会看相邻层：

```text
Layer 0
Layer 2
```

假设原图中存在这些边：

```text
Layer 0 node 3   -> Layer 1 node 500
Layer 1 node 500 -> Layer 2 node 20
Layer 1 node 500 -> Layer 2 node 21
Layer 1 node 500 -> Layer 2 node 22
```

那么脚本会尝试把这些邻居加入样本：

```text
Layer 0: node 3
Layer 2: node 20, node 21, node 22
```

加入后：

```text
selected:
Layer 0: [3]
Layer 1: [500]
Layer 2: [20, 21, 22]
Layer 3: []

queue:
[(Layer 0, 3), (Layer 2, 20), (Layer 2, 21), (Layer 2, 22)]
```

这些新加入的节点之后也会继续扩展。

这就是 snowball sampling：一个点带入邻居，邻居再带入更多邻居。

## Step 4: 每层有采样上限

每层只能采到 Step 1 决定的目标数量。

以 DBLP 为例：

```text
Layer 0: at most 16
Layer 1: at most 251
Layer 2: at most 715
Layer 3: at most 18
```

如果某层已经采满，后续即使又遇到该层的邻居，也不会继续加入。

脚本中的逻辑等价于：

```text
if node already selected:
    skip

if layer already reaches its target count:
    skip

otherwise:
    add node to selected and queue
```

## Step 5: 随机 BFS，而不是普通 FIFO BFS

普通 BFS 通常是先进先出。

这里不是。脚本每次从 `queue` 中随机取一个节点继续扩展：

```python
queue.pop(random_index)
```

所以它不是严格一圈一圈扩展，而是在当前 sampled boundary 上随机选一个位置继续长。

这也是为什么它更接近 randomized snowball sampling。

## Step 6: 高度数节点只随机看部分邻居

如果一个节点邻居非常多，脚本不会扫描所有邻居。

参数：

```python
max_neighbors_per_step = 200
```

规则：

```text
if degree <= 200:
    inspect all neighbors
else:
    randomly sample 200 neighbors
```

这样可以避免一个 super high-degree node 一次性主导整个子图，也可以降低采样时间。

## Step 7: 如果 queue 空了但还没采满

有时当前 snowball 已经扩展不动了：

```text
queue = empty
selected nodes < target nodes
```

这时脚本不会立刻随机扔进一个孤立点。

它会优先找一个 connected candidate：

```text
某个还没采满的层中，
还没有被选中，
但和当前 selected nodes 的相邻层节点有真实边相连的节点。
```

例如 Layer 2 还没采满，而 Layer 1 已经有一些 selected nodes。脚本会找：

```text
selected Layer 1 nodes 连接到的、尚未 selected 的 Layer 2 nodes
```

如果找到，就把它加入样本并继续扩展。

这个设计的目的：尽量让新节点接在现有 sampled subgraph 上，而不是产生孤立节点。

## Step 8: 实在找不到才随机重启

如果完全找不到 connected candidate，脚本才会随机选一个新 seed。

这相当于在图的另一个位置重新开始一个新的 snowball。

所以一个 sample 理论上可能包含多个局部连通块，但脚本会尽量避免这种情况。

## Step 9: 构造 induced subgraph

节点采完后，脚本会构造 induced subgraph。

它会保留所有满足下面条件的原图边：

```text
edge source is selected
edge destination is selected
```

也就是说，最终边不是只保留 BFS 过程中走过的边，而是保留 sampled nodes 之间所有真实存在的边。

例如 sampled nodes 中包含：

```text
Layer 1: A, B
Layer 2: X, Y
```

原图中如果有：

```text
A -> X
A -> Y
B -> Y
```

那么这些边都会出现在 sampled subgraph 中。

如果原图中有：

```text
B -> Z
```

但 `Z` 没有被采中，这条边不会保留。

## Step 10: 删除孤立点并尝试补回

构造 induced subgraph 后，脚本会检查每个 sampled node 的度数。

如果某个节点在最终子图中没有任何边：

```text
degree = 0
```

则脚本会：

1. 删除这个孤立节点。
2. 尝试找一个和当前样本有真实边相连的新节点补回来。
3. 重复检查，直到没有孤立点，或者找不到合适替代节点。

这个步骤对应脚本中的 `drop_isolated()`。

它的作用是避免 sampled subgraph 中出现大量无边节点。

## Step 11: 重新编号并写出文件

原图中的节点 ID 是 layer-local ID，但 sampled subgraph 写出时会重新编号。

例如原图 Layer 2 中采到了：

```text
[100, 5821, 99, 800000]
```

在 sampled subgraph 的 Layer 2 中会变成：

```text
[0, 1, 2, 3]
```

边也会相应重映射。

例如原图边：

```text
Layer 1 node 500 -> Layer 2 node 5821
```

如果在 sampled subgraph 中：

```text
Layer 1 node 500  -> new id 0
Layer 2 node 5821 -> new id 1
```

则输出边为：

```text
1 0 1
```

其中第一列 `1` 表示这条边连接 Layer 1 到 Layer 2。

## 一个简化例子

假设有 3 层图：

```text
Layer 0: A0, A1, A2
Layer 1: B0, B1, B2, B3
Layer 2: C0, C1, C2
```

真实边：

```text
A0 -> B0
A0 -> B1
A1 -> B2
B0 -> C0
B1 -> C0
B1 -> C1
B2 -> C2
```

现在目标采 5 个节点，按层比例决定：

```text
Layer 0: 1 node
Layer 1: 2 nodes
Layer 2: 2 nodes
```

一次可能的采样过程：

```text
1. 随机选 Layer 1 的 B1

selected:
Layer 0: []
Layer 1: [B1]
Layer 2: []

2. 扩展 B1，发现它连接 A0, C0, C1

selected:
Layer 0: [A0]
Layer 1: [B1]
Layer 2: [C0, C1]

3. Layer 1 还差 1 个节点，继续从 queue 中随机取节点扩展

4. 扩展 A0，发现它连接 B0 和 B1
   B1 已经被选中，B0 尚未被选中
   加入 B0

selected:
Layer 0: [A0]
Layer 1: [B1, B0]
Layer 2: [C0, C1]
```

达到目标数量后，构造 induced subgraph。

最终保留的边是：

```text
A0 -> B0
A0 -> B1
B0 -> C0
B1 -> C0
B1 -> C1
```

这就是一个沿真实边长出来的小图。

## 和普通随机采样的区别

普通随机采样可能是：

```text
从每层直接随机抽一些节点
```

这种方法很容易抽到互相没有边的节点，尤其在大而稀疏的图中。

本项目使用的方法是：

```text
从随机节点开始，
沿真实边扩展，
尽量保持 sampled nodes 之间有连接，
最后删除孤立点。
```

因此它更适合用来测试 DRS 算法，因为 DRS 需要非平凡的 reachable / connected structure。

## 一句话总结

这些 sampled subgraphs 是通过下面流程生成的：

```text
按原图各层大小比例分配 1000 个节点名额；
从随机节点开始；
沿相邻层真实边随机滚雪球扩展；
每层达到目标数量后停止加入该层节点；
如果扩展断了，优先找和当前样本相连的新节点；
采完后保留 sampled nodes 之间所有真实边；
删除孤立点并尝试补回；
重新编号后写出子图文件。
```
