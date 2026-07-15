#!/usr/bin/env python3
"""Iteratively remove best solutions and pack them into a larger subgraph.

Each iteration runs a C++ DRS executable on a local-id graph. The selected
nodes are then masked out by setting their weights to zero and removing
incident edges while keeping all original local ids stable. The union of
accepted iterations forms a displayable multi-node subgraph.
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]

DATASETS = {
    "CFD": {
        "graph": ROOT / "datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/CFD/mapping/cfd_layer{i}.csv" for i in range(3)],
        "fields": ["role", "node", "in_flow", "out_flow", "b_v", "weight", "loan_status"],
        "label": "loan_status",
        "positive": {"C", "D"},
    },
    "AML": {
        "graph": ROOT / "datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/AML/mapping/aml_HI-Small_layer{i}.csv" for i in range(4)],
        "fields": ["role", "account", "in_flow", "out_flow", "weight", "is_laundering"],
        "label": "is_laundering",
        "positive": {"1"},
    },
    "Patents": {
        "graph": ROOT / "datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/Patents/mapping/patents_layer{i}.csv" for i in range(4)],
        "fields": ["role", "patent", "cat", "gyear", "creceive", "weight"],
        "label": None,
        "positive": set(),
    },
    "Wikipedia_Clickstream": {
        "graph": ROOT / "datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/Wikipedia_Clickstream/mapping/clickstream_layer{i}.csv" for i in range(5)],
        "fields": ["role", "title", "strength", "weight"],
        "label": None,
        "positive": set(),
    },
    "XBlock-ETH": {
        "graph": ROOT / "datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt",
        "mapping": [ROOT / f"datasets/XBlock-ETH/mapping/eth_layer{i}.csv" for i in range(4)],
        "fields": ["role", "address", "isp", "strength", "weight"],
        "label": "isp",
        "positive": {"1"},
    },
}


def read_graph(path: Path):
    def tokens():
        with path.open() as f:
            for line in f:
                yield from line.split()

    toks = tokens()
    seed = next(toks)
    layers = int(next(toks))
    sizes = [int(next(toks)) for _ in range(layers)]
    edge_count = int(next(toks))
    weights = []
    for size in sizes:
        weights.append([float(next(toks)) for _ in range(size)])
    edges = []
    for _ in range(edge_count):
        layer = int(next(toks)); src = int(next(toks)); dst = int(next(toks))
        edges.append((layer, src, dst))
    return seed, layers, sizes, weights, edges


def write_graph(path: Path, seed: str, layers: int, sizes: List[int], weights, edges):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        f.write(f"{seed}\n{layers}\n")
        for size in sizes:
            f.write(f"{size}\n")
        f.write(f"{len(edges)}\n")
        for layer_weights in weights:
            for value in layer_weights:
                f.write(f"{value}\n")
        for layer, src, dst in edges:
            f.write(f"{layer} {src} {dst}\n")


def masked_graph(seed, layers, sizes, base_weights, base_edges, banned):
    weights = [list(w) for w in base_weights]
    for layer, node in banned:
        if 0 <= layer < layers and 0 <= node < sizes[layer]:
            weights[layer][node] = 0.0
    edges = [
        (layer, src, dst)
        for layer, src, dst in base_edges
        if (layer, src) not in banned and (layer + 1, dst) not in banned
    ]
    return seed, layers, sizes, weights, edges


def parse_output(path: Path):
    meta = {}
    nodes = []
    if not path.exists():
        return meta, nodes
    for line in path.read_text(errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        if ":" in s:
            k, v = s.split(":", 1)
            meta[k.strip()] = v.strip()
            continue
        parts = s.split()
        if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
            nodes.append((int(parts[0]), int(parts[1])))
    return meta, nodes


def run_solver(executable: str, graph: Path, out: Path, timeout_s: int):
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = (
        "module load gurobi/9.5.2-gcc-13.2.0 && "
        f"timeout {timeout_s} {ROOT / 'build/bin' / (executable + '.exe')} "
        f"-i {graph} -o {out}"
    )
    proc = subprocess.run(
        ["bash", "-lc", cmd],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    (out.with_suffix(".stdout")).write_text(proc.stdout + proc.stderr, encoding="utf-8")
    return proc.returncode


def find_union_edges(edges, selected):
    selected = set(selected)
    return [
        (layer, src, dst)
        for layer, src, dst in edges
        if (layer, src) in selected and (layer + 1, dst) in selected
    ]


def load_mapping(files: List[Path], nodes: List[Tuple[int, int]]) -> Dict[Tuple[int, int], Dict[str, str]]:
    wanted = {}
    for layer, node in nodes:
        wanted.setdefault(layer, set()).add(node)
    out = {}
    for layer, path in enumerate(files):
        if layer not in wanted:
            continue
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    local = int(row["local_id"])
                except (KeyError, ValueError):
                    continue
                if local in wanted[layer]:
                    out[(layer, local)] = row
    return out


def compact(row, fields):
    result = {"global_id": row.get("global_id", ""), "local_id": row.get("local_id", ""), "layer": row.get("layer", "")}
    for field in fields:
        if field in row:
            result[field] = row[field]
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", choices=DATASETS, default="CFD")
    ap.add_argument("--executable", default="dynSinglePathPDRSParallel")
    ap.add_argument("--min-per-layer", type=int, default=3)
    ap.add_argument("--max-iters", type=int, default=20)
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args()

    cfg = DATASETS[args.dataset]
    seed, layers, sizes, weights, edges = read_graph(cfg["graph"])
    out_dir = ROOT / "results/iterative_packing" / f"{args.dataset}_{args.executable}_m{args.min_per_layer}"
    out_dir.mkdir(parents=True, exist_ok=True)

    banned = set()
    accepted = []
    union_nodes = set()
    iteration_records = []

    for i in range(1, args.max_iters + 1):
        graph_path = out_dir / f"iter_{i:02d}.txt"
        solver_out = out_dir / f"iter_{i:02d}.out"
        write_graph(graph_path, *masked_graph(seed, layers, sizes, weights, edges, banned))
        code = run_solver(args.executable, graph_path, solver_out, args.timeout)
        meta, nodes = parse_output(solver_out)
        layer_counts = Counter(layer for layer, _ in nodes)
        iteration_records.append({
            "iteration": i,
            "returncode": code,
            "objective": meta.get("ObjectiveValue", ""),
            "nodes": nodes,
            "layer_counts": dict(layer_counts),
        })
        if code != 0 or not nodes:
            continue
        accepted.append((i, meta, nodes))
        union_nodes.update(nodes)
        banned.update(nodes)
        union_counts = Counter(layer for layer, _ in union_nodes)
        if all(union_counts[layer] >= args.min_per_layer for layer in range(layers)):
            break

    union_nodes_sorted = sorted(union_nodes)
    union_edges = find_union_edges(edges, union_nodes_sorted)
    rows = load_mapping(cfg["mapping"], union_nodes_sorted)
    label = cfg["label"]
    positives = 0
    if label:
        positives = sum(1 for node in union_nodes_sorted if rows.get(node, {}).get(label, "") in cfg["positive"])

    md = []
    md.append(f"# Iterative Packed Subgraph: {args.dataset}")
    md.append("")
    md.append(f"- Local graph: `{cfg['graph'].relative_to(ROOT)}`")
    md.append(f"- Executable: `{args.executable}`")
    md.append(f"- Min nodes per layer target: `{args.min_per_layer}`")
    md.append(f"- Accepted iterations: `{[i for i, _, _ in accepted]}`")
    md.append(f"- Union layer counts: `{dict(Counter(layer for layer, _ in union_nodes_sorted))}`")
    md.append(f"- Union nodes: `{len(union_nodes_sorted)}`")
    md.append(f"- Union edges: `{len(union_edges)}`")
    if label:
        md.append(f"- Positive `{label}` labels in union: `{positives}`")
    else:
        md.append("- Positive labels in union: `n/a`")
    md.append("")
    md.append("## Iterations")
    md.append("")
    md.append("| iter | objective | nodes | layer_counts |")
    md.append("|---:|---:|---:|---|")
    for i, meta, nodes in accepted:
        md.append(f"| {i} | {meta.get('ObjectiveValue', '')} | {len(nodes)} | `{dict(Counter(layer for layer, _ in nodes))}` |")
    md.append("")
    md.append("## Union Edges")
    md.append("")
    for edge in union_edges:
        md.append(f"- `{edge}`")
    md.append("")
    md.append("## Mapped Nodes")
    md.append("")
    md.append("| layer | local_id | fields |")
    md.append("|---:|---:|---|")
    for node in union_nodes_sorted:
        md.append(f"| {node[0]} | {node[1]} | `{compact(rows.get(node, {}), cfg['fields'])}` |")
    md.append("")
    md.append("## All Iteration Records")
    md.append("")
    for rec in iteration_records:
        md.append(f"- `{rec}`")

    report = out_dir / "packed_subgraph.md"
    report.write_text("\n".join(md), encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
