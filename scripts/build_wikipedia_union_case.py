#!/usr/bin/env python3
"""Build a multi-node Wikipedia case by unioning existing meaningful outputs."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_ROOT = ROOT / "results/iterative_packing/Wikipedia_Clickstream_union_existing_m3"
GRAPH = ROOT / "datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt"
MAPPING = [ROOT / f"datasets/Wikipedia_Clickstream/mapping/clickstream_layer{i}.csv" for i in range(5)]


def parse_output(path: Path):
    nodes = []
    meta = {}
    for line in path.read_text(errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        if ":" in s:
            k, v = s.split(":", 1)
            meta[k.strip()] = v.strip()
        else:
            parts = s.split()
            if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
                nodes.append((int(parts[0]), int(parts[1])))
    return meta, nodes


def candidate_outputs():
    selected = []
    for path in sorted((ROOT / "results/real_parallel").glob("Wikipedia_Clickstream*/*/*.out")):
        meta, nodes = parse_output(path)
        if nodes:
            selected.append((path, meta, nodes))
    return selected


def find_edges(selected):
    selected = set(selected)
    needed = set()
    for layer, src in selected:
        for _, dst in selected:
            if (layer + 1, dst) in selected:
                needed.add((layer, src, dst))
    found = []
    with GRAPH.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        f.readline()
        for _ in range(sum(sizes)):
            next(f)
        remaining = set(needed)
        for line in f:
            parts = line.split()
            if len(parts) != 3:
                continue
            edge = tuple(map(int, parts))
            if edge in remaining:
                found.append(edge)
                remaining.remove(edge)
                if not remaining:
                    break
    return found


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


def main():
    outputs = candidate_outputs()
    union = set()
    used = []
    for path, meta, nodes in outputs:
        before = Counter(layer for layer, _ in union)
        union.update(nodes)
        after = Counter(layer for layer, _ in union)
        if after != before:
            used.append((path, meta, nodes))
        if all(after[layer] >= 3 for layer in range(5)):
            break

    nodes = sorted(union)
    edges = find_edges(nodes)
    rows = load_mapping(nodes)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    md = []
    md.append("# Multi-node Wikipedia Clickstream Case")
    md.append("")
    md.append("- Source: union of existing C++ outputs")
    md.append("- Local graph: `datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt`")
    md.append(f"- Used outputs: `{[str(p.relative_to(ROOT)) for p, _, _ in used]}`")
    md.append(f"- Layer counts: `{dict(Counter(layer for layer, _ in nodes))}`")
    md.append(f"- Nodes: `{len(nodes)}`")
    md.append(f"- Edges among selected nodes: `{len(edges)}`")
    md.append("")
    md.append("## Edges")
    md.append("")
    for edge in edges:
        md.append(f"- `{edge}`")
    md.append("")
    md.append("## Mapped Nodes")
    md.append("")
    md.append("| layer | local_id | title | strength |")
    md.append("|---:|---:|---|---:|")
    for layer, local in nodes:
        row = rows.get((layer, local), {})
        md.append(f"| {layer} | {local} | `{row.get('title', '')}` | {row.get('strength', '')} |")
    (OUT_ROOT / "case_study_zh.md").write_text("\n".join(md), encoding="utf-8")
    print(OUT_ROOT / "case_study_zh.md")


if __name__ == "__main__":
    main()
