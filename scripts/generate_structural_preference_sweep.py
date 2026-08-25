#!/usr/bin/env python3
"""Generate non-planted synthetic graphs for SNP/DPA preference experiments.

The generator does not embed a target path or a target dense subgraph. It only
changes global graph structure and the node-weight distribution:

- ER graphs vary total edge count.
- Community graphs vary within-community bias while preserving total edge count.
- Weights vary from heavy-tailed to smooth.
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path


PROFILES = {
    "sparse_heavytail": {"edges": 200_000, "sigma": 2.0, "model": "er", "community_bias": 1.0},
    "medium_midtail": {"edges": 500_000, "sigma": 1.0, "model": "er", "community_bias": 1.0},
    "dense_smooth": {"edges": 1_000_000, "sigma": 0.35, "model": "er", "community_bias": 1.0},
    "community_sparse_heavytail": {"edges": 200_000, "sigma": 2.0, "model": "community", "community_bias": 0.90},
    "community_medium_midtail": {"edges": 500_000, "sigma": 1.0, "model": "community", "community_bias": 0.85},
    "community_dense_smooth": {"edges": 1_000_000, "sigma": 0.35, "model": "community", "community_bias": 0.80},
}


def sample_weight(rng: random.Random, sigma: float, cap: float) -> float:
    # Mean is normalized roughly around 1 before capping.
    value = rng.lognormvariate(-0.5 * sigma * sigma, sigma)
    return min(cap, max(0.01, value))


def add_er_edges(
    rng: random.Random,
    edges: set[tuple[int, int]],
    target: int,
    layer_size: int,
) -> None:
    while len(edges) < target:
        edges.add((rng.randrange(layer_size), rng.randrange(layer_size)))


def add_community_edges(
    rng: random.Random,
    edges: set[tuple[int, int]],
    target: int,
    layer_size: int,
    communities: int,
    community_bias: float,
) -> None:
    block = math.ceil(layer_size / communities)
    while len(edges) < target:
        if rng.random() < community_bias:
            c = rng.randrange(communities)
            lo = c * block
            hi = min(layer_size, lo + block)
            src = rng.randrange(lo, hi)
            dst = rng.randrange(lo, hi)
        else:
            src = rng.randrange(layer_size)
            dst = rng.randrange(layer_size)
        edges.add((src, dst))


def write_graph(
    path: Path,
    seed: int,
    layers: int,
    layer_size: int,
    total_edges: int,
    sigma: float,
    weight_cap: float,
    model: str,
    communities: int,
    community_bias: float,
) -> None:
    rng = random.Random(seed)
    sizes = [layer_size] * layers
    base_per_pair = total_edges // (layers - 1)
    remainder = total_edges % (layers - 1)

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        f.write(f"{seed}\n")
        f.write(f"{layers}\n")
        f.write(" ".join(str(x) for x in sizes) + "\n")
        f.write(f"{total_edges}\n\n")

        for _layer in range(layers):
            weights = [sample_weight(rng, sigma, weight_cap) for _ in range(layer_size)]
            f.write(" ".join(f"{w:.6g}" for w in weights) + "\n")

        for layer in range(layers - 1):
            target = base_per_pair + (1 if layer < remainder else 0)
            edges: set[tuple[int, int]] = set()
            if model == "er":
                add_er_edges(rng, edges, target, layer_size)
            elif model == "community":
                add_community_edges(rng, edges, target, layer_size, communities, community_bias)
            else:
                raise ValueError(f"unknown model: {model}")
            for src, dst in edges:
                f.write(f"\n{layer} {src} {dst}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="datasets/syn/structuralPreference")
    parser.add_argument("--layers", type=int, default=4)
    parser.add_argument("--layer-size", type=int, default=5000)
    parser.add_argument("--communities", type=int, default=20)
    parser.add_argument("--weight-cap", type=float, default=100.0)
    parser.add_argument("--seed0", type=int, default=730251)
    args = parser.parse_args()

    max_edges = (args.layers - 1) * args.layer_size * args.layer_size
    for i, (name, cfg) in enumerate(PROFILES.items()):
        path = Path(args.out_dir) / f"{name}.txt"
        write_graph(
            path=path,
            seed=args.seed0 + i,
            layers=args.layers,
            layer_size=args.layer_size,
            total_edges=cfg["edges"],
            sigma=cfg["sigma"],
            weight_cap=args.weight_cap,
            model=cfg["model"],
            communities=args.communities,
            community_bias=cfg["community_bias"],
        )
        avg_degree = cfg["edges"] / ((args.layers - 1) * args.layer_size)
        density = cfg["edges"] / max_edges
        print(
            f"{path} model={cfg['model']} edges={cfg['edges']} "
            f"density={density:.6g} avg_interlayer_degree={avg_degree:.3f} "
            f"weight_sigma={cfg['sigma']}"
        )


if __name__ == "__main__":
    main()
