#!/usr/bin/env python3
"""Extract small, displayable, semantically mapped paths from real NDRS graphs."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple


ROOT = Path(__file__).resolve().parents[1]


DATASETS = {
    "AML": {
        "graph": ROOT / "datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/AML/mapping/aml_HI-Small_layer{i}.csv" for i in range(4)],
        "label": "is_laundering",
        "positive": {"1"},
        "fields": ["role", "account", "in_flow", "out_flow", "weight", "is_laundering"],
        "require_positive": True,
        "beam": 50000,
        "edges_global": False,
    },
    "DBLP": {
        "graph": ROOT / "datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt",
        "mapping": [
            ROOT / "datasets/dblp/mapping/topic_layer0_topics_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer1_authors_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer2_papers_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer3_venues_knb.csv",
        ],
        "label": None,
        "positive": set(),
        "fields": ["role", "topic", "author_id", "name", "paper_id", "venue", "weight"],
        "require_positive": False,
        "beam": 20000,
        "edges_global": False,
    },
}


def read_header(path: Path) -> Tuple[int, List[int], int, int]:
    with path.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().strip().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        edges = int(f.readline())
    header_lines = 2 + (1 if len(first) == layers else layers) + 1
    return layers, sizes, edges, header_lines


def read_weights_and_edge_offset(path: Path) -> Tuple[List[int], List[List[float]], int]:
    with path.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().strip().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        f.readline()
        weights: List[List[float]] = []
        for size in sizes:
            vals = []
            while len(vals) < size:
                vals.extend(float(x) for x in f.readline().split())
            weights.append(vals[:size])
        edge_pos = f.tell()
    return sizes, weights, edge_pos


def mapping_counts(files: List[Path]) -> List[int]:
    counts = []
    for fp in files:
        with fp.open(encoding="utf-8", errors="replace") as f:
            counts.append(max(0, sum(1 for _ in f) - 1))
    return counts


def load_rows(files: List[Path], nodes: List[Tuple[int, int]]) -> Dict[Tuple[int, int], Dict[str, str]]:
    wanted_by_layer: Dict[int, set[int]] = {}
    for layer, local in nodes:
        wanted_by_layer.setdefault(layer, set()).add(local)
    out = {}
    for layer, fp in enumerate(files):
        wanted = wanted_by_layer.get(layer, set())
        if not wanted:
            continue
        with fp.open(newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    local = int(row["local_id"])
                except (KeyError, ValueError):
                    continue
                if local in wanted:
                    out[(layer, local)] = row
                    if len(out) == len(nodes):
                        return out
    return out


def has_positive(row: Optional[Dict[str, str]], label: Optional[str], positive: set[str]) -> bool:
    return bool(label and row and row.get(label, "") in positive)


def extract_path(name: str, cfg: Dict[str, object]) -> Dict[str, object]:
    graph = cfg["graph"]
    map_files = cfg["mapping"]
    sizes, weights, edge_pos = read_weights_and_edge_offset(graph)
    map_counts = mapping_counts(map_files)
    allowed = [min(s, c) for s, c in zip(sizes, map_counts)]
    offsets = [0]
    for size in sizes[:-1]:
        offsets.append(offsets[-1] + size)

    # Dynamic program over adjacent layers. Node score uses log1p to avoid
    # letting a single massive amount/citation dominate the whole path.
    beam = int(cfg.get("beam", 50000))
    best: List[Dict[int, Tuple[float, List[Tuple[int, int]]]]] = [dict() for _ in sizes]
    for local in range(allowed[0]):
        best[0][local] = (math.log1p(max(0.0, weights[0][local])), [(0, local)])
    if len(best[0]) > beam:
        best[0] = dict(sorted(best[0].items(), key=lambda kv: kv[1][0], reverse=True)[:beam])

    def prune(layer: int) -> None:
        if len(best[layer]) > beam:
            best[layer] = dict(sorted(best[layer].items(), key=lambda kv: kv[1][0], reverse=True)[:beam])

    with graph.open() as f:
        f.seek(edge_pos)
        current_layer = 0
        for line in f:
            parts = line.split()
            if len(parts) != 3:
                continue
            layer, src, dst = map(int, parts)
            if layer < 0 or layer >= len(sizes) - 1:
                continue
            if cfg.get("edges_global"):
                src -= offsets[layer]
                dst -= offsets[layer + 1]
            if layer != current_layer:
                prune(current_layer + 1)
                current_layer = layer
            if src >= allowed[layer] or dst >= allowed[layer + 1]:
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
        return {"dataset": name, "status": "no_mapped_full_path"}

    rows_cache = {}
    candidates = sorted(best[-1].values(), key=lambda x: x[0], reverse=True)[:500]
    chosen = None
    for score, path in candidates:
        rows = load_rows(map_files, path)
        rows_cache[tuple(path)] = rows
        positives = sum(
            has_positive(rows.get(n), cfg.get("label"), cfg.get("positive", set()))
            for n in path
        )
        if not cfg.get("require_positive") or positives > 0:
            chosen = (score, path, rows, positives)
            break
    if chosen is None:
        score, path = candidates[0]
        rows = rows_cache.get(tuple(path)) or load_rows(map_files, path)
        chosen = (score, path, rows, 0)

    score, path, rows, positives = chosen
    edges = [(path[i][0], path[i][1], path[i + 1][1]) for i in range(len(path) - 1)]
    return {
        "dataset": name,
        "status": "meaningful_label_supported" if positives else "meaningful_semantic",
        "score": score,
        "path": path,
        "edges": edges,
        "rows": rows,
        "positives": positives,
        "allowed_mapping_counts": allowed,
        "graph_sizes": sizes,
    }


def main() -> None:
    out_dir = ROOT / "results/real_solution_audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    md = []
    for name, cfg in DATASETS.items():
        result = extract_path(name, cfg)
        md.append(f"## {name} fallback path")
        md.append(f"- Status: `{result['status']}`")
        if "path" not in result:
            md.append("")
            continue
        md.append(f"- Score: `{result['score']:.6f}`")
        md.append(f"- Path: `{result['path']}`")
        md.append(f"- Edges: `{result['edges']}`")
        md.append(f"- Positive labels on path: `{result['positives']}`")
        md.append(f"- Mapped node capacity by layer: `{result['allowed_mapping_counts']}`")
        md.append("")
        md.append("| layer | local_id | fields |")
        md.append("|---:|---:|---|")
        fields = cfg["fields"]
        for layer, local in result["path"]:
            row = result["rows"].get((layer, local), {})
            compact = {
                "global_id": row.get("global_id", ""),
                "local_id": row.get("local_id", ""),
                "layer": row.get("layer", str(layer)),
            }
            for field in fields:
                if field in row:
                    compact[field] = row[field]
            md.append(f"| {layer} | {local} | `{compact}` |")
        md.append("")
    path = out_dir / "fallback_meaningful_paths.md"
    path.write_text("\n".join(md), encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
