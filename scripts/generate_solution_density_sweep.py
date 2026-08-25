#!/usr/bin/env python3
"""Generate NDRS synthetic graphs with a planted solution-density sweep.

The experiment keeps graph size, planted-node weights, and background noise
fixed. Only the planted block edge density changes. A high-weight backbone path
is always present, so DPA has a meaningful solution at every density; denser
planted blocks give SNP more opportunity to use the whole local structure.
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path


def add_random_edges(
    rng: random.Random,
    edges: set[tuple[int, int, int]],
    layer: int,
    layer_size: int,
    target_count: int,
) -> None:
    """Add target_count random inter-layer edges for one layer pair."""
    added = 0
    while added < target_count:
        edge = (layer, rng.randrange(layer_size), rng.randrange(layer_size))
        if edge not in edges:
            edges.add(edge)
            added += 1


def write_graph(
    path: Path,
    seed: int,
    layers: int,
    layer_size: int,
    planted_size: int,
    planted_density: float,
    background_edges: int,
    planted_weight: float,
    background_weight: float,
) -> None:
    rng = random.Random(seed)
    sizes = [layer_size] * layers
    edges: set[tuple[int, int, int]] = set()
    planted_counts = [0] * (layers - 1)

    # Sparse background noise across the whole graph. Sampling target edges
    # directly avoids an O(layer_size^2) scan for 100k-node instances.
    base_per_layer = background_edges // (layers - 1)
    remainder = background_edges % (layers - 1)
    for layer in range(layers - 1):
        target = base_per_layer + (1 if layer < remainder else 0)
        add_random_edges(rng, edges, layer, layer_size, target)
    for layer, src, dst in edges:
        if src < planted_size and dst < planted_size:
            planted_counts[layer] += 1

    # A planted high-weight backbone path keeps DPA competitive.
    for layer in range(layers - 1):
        for node in range(planted_size):
            edge = (layer, node, node)
            if edge not in edges:
                edges.add(edge)
                planted_counts[layer] += 1

    # Planted solution block; this is the only varied parameter. The density is
    # measured per adjacent layer pair as:
    #   planted block edges / (planted_size * planted_size)
    target_planted_edges = round(planted_density * planted_size * planted_size)
    if target_planted_edges < planted_size:
        raise ValueError(
            "planted_density is too small to include the mandatory backbone: "
            f"density={planted_density}, planted_size={planted_size}"
        )
    for layer in range(layers - 1):
        while planted_counts[layer] < target_planted_edges:
            edge = (layer, rng.randrange(planted_size), rng.randrange(planted_size))
            if edge not in edges:
                edges.add(edge)
                planted_counts[layer] += 1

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
        f.write(f"{len(edges)}\n\n")
        for layer_weights in weights:
            f.write(" ".join(f"{x:g}" for x in layer_weights) + "\n")
        for layer, src, dst in sorted(edges):
            f.write(f"\n{layer} {src} {dst}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="datasets/syn/solutionDensity")
    parser.add_argument("--layers", type=int, default=4)
    parser.add_argument("--layer-size", type=int, default=25000)
    parser.add_argument("--planted-size", type=int, default=300)
    parser.add_argument("--background-edges", type=int, default=1000000)
    parser.add_argument("--planted-weight", type=float, default=100.0)
    parser.add_argument("--background-weight", type=float, default=1.0)
    parser.add_argument("--seed0", type=int, default=90210)
    parser.add_argument(
        "--densities",
        default="0.01,0.03,0.06,0.12,0.24,0.40",
        help="Comma-separated planted block densities.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    densities = [float(x) for x in args.densities.split(",") if x.strip()]
    for i, density in enumerate(densities):
        tag = int(round(density * 1000))
        path = out_dir / f"solution_density_{tag:03d}.txt"
        write_graph(
            path=path,
            seed=args.seed0 + i,
            layers=args.layers,
            layer_size=args.layer_size,
            planted_size=args.planted_size,
            planted_density=density,
            background_edges=args.background_edges,
            planted_weight=args.planted_weight,
            background_weight=args.background_weight,
        )
        print(f"{path} density={density:g}")


if __name__ == "__main__":
    main()
