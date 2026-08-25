#!/usr/bin/env python3
"""Generate NDRS synthetic graphs with a global graph-density sweep.

The graph size and planted signal are fixed. The sweep variable is the total
number of inter-layer edges in the whole graph, so the structure of the full
layered graph changes from sparse to denser.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path


def write_graph(
    path: Path,
    seed: int,
    layers: int,
    layer_size: int,
    planted_size: int,
    planted_density: float,
    target_edges: int,
    planted_weight: float,
    background_weight: float,
) -> None:
    rng = random.Random(seed)
    sizes = [layer_size] * layers
    target_planted_edges = round(planted_density * planted_size * planted_size)
    if target_planted_edges < planted_size:
        raise ValueError("planted_density must be large enough to include the backbone")
    if target_edges < target_planted_edges * (layers - 1):
        raise ValueError(
            f"target_edges={target_edges} is smaller than planted edges="
            f"{target_planted_edges * (layers - 1)}"
        )

    base_per_layer = target_edges // (layers - 1)
    remainder = target_edges % (layers - 1)

    weights = []
    for _layer in range(layers):
        layer_weights = [background_weight] * layer_size
        for node in range(planted_size):
            layer_weights[node] = planted_weight
        weights.append(layer_weights)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        f.write(f"{seed}\n")
        f.write(f"{layers}\n")
        f.write(" ".join(str(x) for x in sizes) + "\n")
        f.write(f"{target_edges}\n\n")
        for layer_weights in weights:
            f.write(" ".join(f"{x:g}" for x in layer_weights) + "\n")
        for layer in range(layers - 1):
            layer_target = base_per_layer + (1 if layer < remainder else 0)
            layer_edges: set[tuple[int, int]] = set()

            # Fixed planted signal. This is not the sweep variable.
            for node in range(planted_size):
                layer_edges.add((node, node))
            while len(layer_edges) < target_planted_edges:
                layer_edges.add((rng.randrange(planted_size), rng.randrange(planted_size)))

            # Global background structure. This is the varied part.
            while len(layer_edges) < layer_target:
                layer_edges.add((rng.randrange(layer_size), rng.randrange(layer_size)))

            for src, dst in layer_edges:
                f.write(f"\n{layer} {src} {dst}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="datasets/syn/globalDensity")
    parser.add_argument("--layers", type=int, default=4)
    parser.add_argument("--layer-size", type=int, default=25000)
    parser.add_argument("--planted-size", type=int, default=300)
    parser.add_argument("--planted-density", type=float, default=0.12)
    parser.add_argument("--planted-weight", type=float, default=100.0)
    parser.add_argument("--background-weight", type=float, default=1.0)
    parser.add_argument("--seed0", type=int, default=120310)
    parser.add_argument(
        "--edge-counts",
        default="1000000,2000000,3000000,4000000,6000000,8000000",
        help="Comma-separated total graph edge counts.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    edge_counts = [int(x) for x in args.edge_counts.split(",") if x.strip()]
    max_possible_edges = (args.layers - 1) * args.layer_size * args.layer_size

    for i, edge_count in enumerate(edge_counts):
        path = out_dir / f"global_edges_{edge_count:09d}.txt"
        write_graph(
            path=path,
            seed=args.seed0 + i,
            layers=args.layers,
            layer_size=args.layer_size,
            planted_size=args.planted_size,
            planted_density=args.planted_density,
            target_edges=edge_count,
            planted_weight=args.planted_weight,
            background_weight=args.background_weight,
        )
        graph_density = edge_count / max_possible_edges
        avg_degree = edge_count / ((args.layers - 1) * args.layer_size)
        print(
            f"{path} edges={edge_count} "
            f"graph_density={graph_density:.6g} avg_interlayer_degree={avg_degree:.3f}"
        )


if __name__ == "__main__":
    main()
