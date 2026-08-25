#!/usr/bin/env python3
"""Analyze solution shape without assuming planted nodes."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def read_solution(path: Path):
    picked = set()
    objective = ""
    elapsed = ""
    completed = ""
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line.startswith("ObjectiveValue:"):
                objective = line.split(":", 1)[1].strip()
            elif line.startswith("TimeElapsed:"):
                elapsed = line.split(":", 1)[1].strip()
            elif line.startswith("CompletedBeforeMaxTime:"):
                completed = line.split(":", 1)[1].strip()
            elif line and line[0].isdigit():
                layer, element = map(int, line.split())
                picked.add((layer, element))
    return picked, objective, elapsed, completed


def analyze_solution(graph_path: Path, picked: set[tuple[int, int]]):
    with graph_path.open() as f:
        f.readline()
        layers = int(f.readline())
        sizes = list(map(int, f.readline().split()))
        edge_count = int(f.readline())
        f.readline()

        by_layer = [0] * layers
        picked_by_layer = [[] for _ in range(layers)]
        for layer, element in picked:
            by_layer[layer] += 1
            picked_by_layer[layer].append(element)

        picked_weights = []
        for layer in range(layers):
            weights = list(map(float, f.readline().split()))
            for element in picked_by_layer[layer]:
                picked_weights.append(weights[element])

        shadow = set(picked)
        internal_edges = 0
        for line in f:
            if not line.strip():
                continue
            layer, src, dst = map(int, line.split())
            left = (layer, src)
            right = (layer + 1, dst)
            if left in picked:
                shadow.add(right)
                if right in picked:
                    internal_edges += 1
            if right in picked:
                shadow.add(left)

    possible_internal_edges = sum(by_layer[layer] * by_layer[layer + 1] for layer in range(layers - 1))
    total_weight = sum(picked_weights)
    sorted_weights = sorted(picked_weights, reverse=True)
    top10_count = max(1, int(0.1 * len(sorted_weights))) if sorted_weights else 0
    top10_weight_share = sum(sorted_weights[:top10_count]) / total_weight if total_weight else 0.0
    max_edges = (layers - 1) * sizes[0] * sizes[0]

    return {
        "graph_edges": edge_count,
        "graph_density": edge_count / max_edges,
        "avg_interlayer_degree": edge_count / ((layers - 1) * sizes[0]),
        "picked_nodes": len(picked),
        "shadow_nodes": len(shadow),
        "picked_shadow_ratio": len(picked) / len(shadow) if shadow else 0.0,
        "total_weight": total_weight,
        "avg_weight": total_weight / len(picked) if picked else 0.0,
        "max_weight": max(picked_weights) if picked_weights else 0.0,
        "top10_weight_share": top10_weight_share,
        "internal_edges": internal_edges,
        "picked_internal_density": internal_edges / possible_internal_edges if possible_internal_edges else 0.0,
        "picked_by_layer": "/".join(str(x) for x in by_layer),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary_csv")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    summary = Path(args.summary_csv)
    out = Path(args.out) if args.out else summary.with_name("solution_shape.csv")
    fieldnames = None

    with summary.open(newline="") as f, out.open("w", newline="") as g:
        for row in csv.DictReader(f):
            if row["status"] != "ok":
                continue
            picked, objective, elapsed, completed = read_solution(Path(row["output_file"]))
            metrics = analyze_solution(Path(row["graph_file"]), picked)
            out_row = {
                "graph_name": row["graph_name"],
                "method": row["method"],
                "executable": row["executable"],
                "objective": objective or row["objective"],
                "time_elapsed": elapsed or row["time_elapsed"],
                "completed_before_max_time": completed or row["completed_before_max_time"],
                **metrics,
                "output_file": row["output_file"],
            }
            if fieldnames is None:
                fieldnames = list(out_row.keys())
                writer = csv.DictWriter(g, fieldnames=fieldnames)
                writer.writeheader()
            writer.writerow(out_row)

    print(out)


if __name__ == "__main__":
    main()
