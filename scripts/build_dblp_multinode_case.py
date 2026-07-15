#!/usr/bin/env python3
"""Build a mappable multi-node DBLP semantic case from the local graph."""

from __future__ import annotations

import csv
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt"
MAPPING = [
    ROOT / "datasets/dblp/mapping/topic_layer0_topics_knb.csv",
    ROOT / "datasets/dblp/mapping/topic_layer1_authors_knb.csv",
    ROOT / "datasets/dblp/mapping/topic_layer2_papers_knb.csv",
    ROOT / "datasets/dblp/mapping/topic_layer3_venues_knb.csv",
]
OUT = ROOT / "results/iterative_packing/DBLP_semantic_disjoint_m3/case_study_zh.md"


def read_weights_and_edge_pos():
    with GRAPH.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        f.readline()
        weights = []
        for size in sizes:
            vals = []
            while len(vals) < size:
                vals.extend(float(x) for x in f.readline().split())
            weights.append(vals[:size])
        edge_pos = f.tell()
    return sizes, weights, edge_pos


def mapping_counts():
    out = []
    for path in MAPPING:
        with path.open(encoding="utf-8", errors="replace") as f:
            out.append(sum(1 for _ in f) - 1)
    return out


def best_path(sizes, weights, edge_pos, allowed, banned, beam=20000):
    best = [dict() for _ in sizes]
    for local in range(allowed[0]):
        if (0, local) not in banned:
            best[0][local] = (math.log1p(max(0.0, weights[0][local])), [(0, local)])
    if len(best[0]) > beam:
        best[0] = dict(sorted(best[0].items(), key=lambda kv: kv[1][0], reverse=True)[:beam])

    def prune(layer):
        if len(best[layer]) > beam:
            best[layer] = dict(sorted(best[layer].items(), key=lambda kv: kv[1][0], reverse=True)[:beam])

    current_layer = 0
    with GRAPH.open() as f:
        f.seek(edge_pos)
        for line in f:
            parts = line.split()
            if len(parts) != 3:
                continue
            layer, src, dst = map(int, parts)
            if layer != current_layer:
                prune(current_layer + 1)
                current_layer = layer
            if src >= allowed[layer] or dst >= allowed[layer + 1]:
                continue
            if (layer, src) in banned or (layer + 1, dst) in banned:
                continue
            prev = best[layer].get(src)
            if prev is None:
                continue
            score = prev[0] + math.log1p(max(0.0, weights[layer + 1][dst]))
            cur = best[layer + 1].get(dst)
            if cur is None or score > cur[0]:
                best[layer + 1][dst] = (score, prev[1] + [(layer + 1, dst)])
        prune(current_layer + 1)
    if not best[-1]:
        return None
    return max(best[-1].values(), key=lambda x: x[0])


def load_mapping(nodes):
    wanted = {}
    for layer, local in nodes:
        wanted.setdefault(layer, set()).add(local)
    rows = {}
    for layer, path in enumerate(MAPPING):
        if layer not in wanted:
            continue
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    local = int(row["local_id"])
                except (KeyError, ValueError):
                    continue
                if local in wanted[layer]:
                    rows[(layer, local)] = row
    return rows


def compact(row):
    return {
        "topic": row.get("topic", ""),
        "name": row.get("name", ""),
        "author_id": row.get("author_id", ""),
        "paper_id": row.get("paper_id", ""),
        "venue": row.get("venue", ""),
        "weight": row.get("weight", ""),
    }


def main():
    sizes, weights, edge_pos = read_weights_and_edge_pos()
    allowed = [min(a, b) for a, b in zip(sizes, mapping_counts())]
    banned = set()
    paths = []
    for _ in range(3):
        result = best_path(sizes, weights, edge_pos, allowed, banned)
        if result is None:
            break
        score, path = result
        paths.append((score, path))
        banned.update(path)

    nodes = sorted(set(n for _, path in paths for n in path))
    edges = []
    for _, path in paths:
        for i in range(len(path) - 1):
            edges.append((path[i][0], path[i][1], path[i + 1][1]))
    rows = load_mapping(nodes)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    md = []
    md.append("# Multi-node DBLP Semantic Case")
    md.append("")
    md.append("- Source: fallback disjoint path extraction on local DBLP graph")
    md.append("- Local graph: `datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt`")
    md.append("- Reason: historical DBLP C++ output has layer-0 ids outside the available topic mapping")
    md.append(f"- Layer counts: `{dict(Counter(layer for layer, _ in nodes))}`")
    md.append(f"- Nodes: `{len(nodes)}`")
    md.append(f"- Edges: `{len(edges)}`")
    md.append("")
    md.append("## Paths")
    md.append("")
    for idx, (score, path) in enumerate(paths, 1):
        md.append(f"- Path {idx}, score `{score:.4f}`: `{path}`")
    md.append("")
    md.append("## Edges")
    md.append("")
    for edge in edges:
        md.append(f"- `{edge}`")
    md.append("")
    md.append("## Mapped Nodes")
    md.append("")
    md.append("| layer | local_id | mapped fields |")
    md.append("|---:|---:|---|")
    for layer, local in nodes:
        md.append(f"| {layer} | {local} | `{compact(rows.get((layer, local), {}))}` |")
    OUT.write_text("\n".join(md), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
