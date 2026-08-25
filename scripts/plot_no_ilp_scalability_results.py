#!/usr/bin/env python3
"""Plot merged no-ILP NDRS scalability results."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


METHODS = ["SLP", "SNP", "DPA", "CGP"]
COLORS = {
    "SLP": "#4c78a8",
    "SNP": "#f58518",
    "DPA": "#54a24b",
    "CGP": "#b279a2",
}
MARKERS = {
    "SLP": "o",
    "SNP": "s",
    "DPA": "^",
    "CGP": "D",
}


def graph_x_value(dataset: str, graph: str, graph_edges: float, graph_nodes: float, graph_layers: float) -> float:
    if dataset == "varyE":
        return graph_edges / 1_000_000.0
    if dataset == "varyV":
        return graph_nodes / 1_000_000.0
    if dataset == "varyK":
        match = re.search(r"k(\\d+)", graph)
        return float(match.group(1)) if match else graph_layers
    return graph_edges


def x_label(dataset: str) -> str:
    return {
        "varyE": "Edges (millions)",
        "varyV": "Nodes (millions)",
        "varyK": "Layers",
    }[dataset]


def plot_metric(df: pd.DataFrame, dataset: str, metric: str, ylabel: str, out_base: Path, log_y: bool = False) -> None:
    subset = df[df["dataset"] == dataset].copy()
    subset["x"] = subset.apply(
        lambda r: graph_x_value(dataset, r["graph"], r["graph_edges"], r["graph_nodes"], r["graph_layers"]),
        axis=1,
    )
    subset = subset.sort_values("x")

    fig, ax = plt.subplots(figsize=(6.2, 4.0), constrained_layout=True)
    for method in METHODS:
        col = f"{method}_{metric}"
        ax.plot(
            subset["x"],
            pd.to_numeric(subset[col], errors="coerce"),
            label=method,
            marker=MARKERS[method],
            linewidth=1.8,
            markersize=5,
            color=COLORS[method],
        )

    ax.set_xlabel(x_label(dataset))
    ax.set_ylabel(ylabel)
    ax.set_title(f"{dataset}: {ylabel}")
    ax.grid(True, alpha=0.25)
    if log_y:
        ax.set_yscale("log")
    ax.legend(frameon=False, ncol=2)

    for ext in ("pdf", "png"):
        fig.savefig(out_base.with_suffix(f".{ext}"), dpi=180)
    plt.close(fig)


def plot_combined_objective(df: pd.DataFrame, out_base: Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(14, 3.8), constrained_layout=True)
    for ax, dataset in zip(axes, ["varyE", "varyK", "varyV"]):
        subset = df[df["dataset"] == dataset].copy()
        subset["x"] = subset.apply(
            lambda r: graph_x_value(dataset, r["graph"], r["graph_edges"], r["graph_nodes"], r["graph_layers"]),
            axis=1,
        )
        subset = subset.sort_values("x")
        for method in METHODS:
            ax.plot(
                subset["x"],
                pd.to_numeric(subset[f"{method}_objective"], errors="coerce"),
                label=method,
                marker=MARKERS[method],
                linewidth=1.6,
                markersize=4,
                color=COLORS[method],
            )
        ax.set_title(dataset)
        ax.set_xlabel(x_label(dataset))
        ax.set_ylabel("Objective")
        ax.grid(True, alpha=0.25)
    axes[-1].legend(frameon=False, bbox_to_anchor=(1.02, 1), loc="upper left")
    for ext in ("pdf", "png"):
        fig.savefig(out_base.with_suffix(f".{ext}"), dpi=180)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="results/syn_ndrs_scalability_no_ilp/combined_objective_pivot.csv",
    )
    parser.add_argument("--out-dir", default="results/syn_ndrs_scalability_no_ilp/plots")
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    plot_combined_objective(df, out_dir / "objective_all_sweeps")
    for dataset in ["varyE", "varyK", "varyV"]:
        plot_metric(df, dataset, "objective", "Objective", out_dir / f"{dataset}_objective")
        plot_metric(df, dataset, "time_elapsed", "Time elapsed (s)", out_dir / f"{dataset}_runtime_log", log_y=True)
        plot_metric(df, dataset, "nr_nodes", "Selected nodes", out_dir / f"{dataset}_nr_nodes_log", log_y=True)

    print(out_dir)


if __name__ == "__main__":
    main()
