#!/usr/bin/env python3
"""Generate non-planted structural preference graphs for NDRS.

This version keeps every graph at least 100k nodes and 1M edges.  It changes
the whole graph topology and the global weight distribution, without inserting
a planted path or a planted dense subgraph.
"""

from __future__ import annotations

import argparse
import math
import random
from pathlib import Path


PROFILES = {
    "banded_sparse_heavytail": {
        "edges": 1_000_000,
        "sigma": 2.0,
        "model": "banded",
        "window": 80,
        "rewire": 0.05,
    },
    "er_sparse_heavytail": {
        "edges": 1_000_000,
        "sigma": 2.0,
        "model": "er",
    },
    "er_medium_midtail": {
        "edges": 2_000_000,
        "sigma": 0.9,
        "model": "er",
    },
    "er_dense_smooth": {
        "edges": 4_000_000,
        "sigma": 0.30,
        "model": "er",
    },
    "community_medium_midtail": {
        "edges": 2_000_000,
        "sigma": 0.9,
        "model": "community",
        "community_bias": 0.85,
    },
    "community_dense_smooth": {
        "edges": 4_000_000,
        "sigma": 0.30,
        "model": "community",
        "community_bias": 0.80,
    },
}


def sample_weight(rng: random.Random, sigma: float, cap: float) -> float:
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


def add_banded_edges(
    rng: random.Random,
    edges: set[tuple[int, int]],
    target: int,
    layer_size: int,
    window: int,
    rewire: float,
) -> None:
    half = max(1, window // 2)
    while len(edges) < target:
        src = rng.randrange(layer_size)
        if rng.random() < rewire:
            dst = rng.randrange(layer_size)
        else:
            offset = rng.randint(-half, half)
            dst = (src + offset) % layer_size
        edges.add((src, dst))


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
    window: int,
    rewire: float,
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
            elif model == "banded":
                add_banded_edges(rng, edges, target, layer_size, window, rewire)
            elif model == "community":
                add_community_edges(rng, edges, target, layer_size, communities, community_bias)
            else:
                raise ValueError(f"unknown model: {model}")
            for src, dst in edges:
                f.write(f"\n{layer} {src} {dst}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="datasets/syn/structuralPreference_v2")
    parser.add_argument("--layers", type=int, default=8)
    parser.add_argument("--layer-size", type=int, default=12500)
    parser.add_argument("--communities", type=int, default=25)
    parser.add_argument("--weight-cap", type=float, default=100.0)
    parser.add_argument("--seed0", type=int, default=940251)
    args = parser.parse_args()

    max_edges = (args.layers - 1) * args.layer_size * args.layer_size
    total_nodes = args.layers * args.layer_size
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
            community_bias=cfg.get("community_bias", 1.0),
            window=cfg.get("window", 80),
            rewire=cfg.get("rewire", 0.0),
        )
        avg_degree = cfg["edges"] / ((args.layers - 1) * args.layer_size)
        density = cfg["edges"] / max_edges
        print(
            f"{path} model={cfg['model']} nodes={total_nodes} edges={cfg['edges']} "
            f"density={density:.6g} avg_interlayer_degree={avg_degree:.3f} "
            f"weight_sigma={cfg['sigma']}"
        )


if __name__ == "__main__":
    main()
