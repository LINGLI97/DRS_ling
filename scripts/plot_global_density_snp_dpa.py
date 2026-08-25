#!/usr/bin/env python3
"""Plot SNP vs DPA for the global graph-density NDRS sweep."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt


LABELS = {
    "greedyPeelingNDRSParallel": "SNP",
    "greedySinglePathsNDRSParallel": "DPA",
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary_csv")
    parser.add_argument("--out", default=None)
    parser.add_argument(
        "--x",
        choices=["graph_edges", "graph_density", "avg_interlayer_degree"],
        default="graph_edges",
    )
    args = parser.parse_args()

    summary = Path(args.summary_csv)
    rows = []
    with summary.open() as f:
        for row in csv.DictReader(f):
            if row["status"] == "ok":
                rows.append(row)

    by_method = {}
    for row in rows:
        method = row["executable"]
        by_method.setdefault(method, []).append(
            (float(row[args.x]), float(row["objective"]), float(row["wall_seconds"]))
        )

    fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.2), constrained_layout=True)
    for method, points in sorted(by_method.items()):
        points.sort()
        xs = [p[0] for p in points]
        objective = [p[1] for p in points]
        wall = [p[2] for p in points]
        label = LABELS.get(method, method)
        axes[0].plot(xs, objective, marker="o", linewidth=1.8, label=label)
        axes[1].plot(xs, wall, marker="o", linewidth=1.8, label=label)

    xlabels = {
        "graph_edges": "Total graph edges",
        "graph_density": "Global graph density",
        "avg_interlayer_degree": "Average inter-layer degree",
    }
    axes[0].set_xlabel(xlabels[args.x])
    axes[0].set_ylabel("NDRS objective")
    axes[0].set_title("Quality")
    axes[1].set_xlabel(xlabels[args.x])
    axes[1].set_ylabel("Wall seconds")
    axes[1].set_title("Runtime")
    for ax in axes:
        ax.grid(True, alpha=0.25)
        ax.legend(frameon=False)

    out = Path(args.out) if args.out else summary.with_suffix(".pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    print(out)


if __name__ == "__main__":
    main()
