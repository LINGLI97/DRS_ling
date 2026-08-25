#!/usr/bin/env python3
"""Plot NDRS structural preference benchmark results."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


METHODS = ["SLP", "DPA", "SNP", "CGP"]
COLORS = {
    "SLP": "#4c78a8",
    "DPA": "#54a24b",
    "SNP": "#f58518",
    "CGP": "#b279a2",
}
GRAPH_ORDER = [
    "sparse_heavytail",
    "medium_midtail",
    "dense_smooth",
    "community_sparse_heavytail",
    "community_medium_midtail",
    "community_dense_smooth",
]
GRAPH_LABELS = {
    "sparse_heavytail": "ER\nsparse-heavy",
    "medium_midtail": "ER\nmedium-mid",
    "dense_smooth": "ER\ndense-smooth",
    "community_sparse_heavytail": "Comm.\nsparse-heavy",
    "community_medium_midtail": "Comm.\nmedium-mid",
    "community_dense_smooth": "Comm.\ndense-smooth",
}


def save(fig: plt.Figure, out_base: Path) -> None:
    for ext in ("pdf", "png"):
        fig.savefig(out_base.with_suffix(f".{ext}"), dpi=180)
    plt.close(fig)


def ordered(df: pd.DataFrame) -> pd.DataFrame:
    out = df[df["graph_name"].isin(GRAPH_ORDER)].copy()
    out["graph_name"] = pd.Categorical(out["graph_name"], GRAPH_ORDER, ordered=True)
    return out.sort_values(["graph_name", "method"])


def grouped_bars(
    df: pd.DataFrame,
    metric: str,
    ylabel: str,
    out_base: Path,
    *,
    log_y: bool = False,
    title: str | None = None,
) -> None:
    pivot = ordered(df).pivot(index="graph_name", columns="method", values=metric).reindex(GRAPH_ORDER)
    x = list(range(len(pivot.index)))
    width = 0.19

    fig, ax = plt.subplots(figsize=(9.2, 4.2), constrained_layout=True)
    offsets = {
        "SLP": -1.5 * width,
        "DPA": -0.5 * width,
        "SNP": 0.5 * width,
        "CGP": 1.5 * width,
    }
    for method in METHODS:
        ax.bar(
            [v + offsets[method] for v in x],
            pd.to_numeric(pivot[method], errors="coerce"),
            width,
            label=method,
            color=COLORS[method],
            edgecolor="white",
            linewidth=0.5,
        )

    ax.set_xticks(x)
    ax.set_xticklabels([GRAPH_LABELS[g] for g in pivot.index])
    ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    if log_y:
        ax.set_yscale("log")
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.13))
    save(fig, out_base)


def shape_dashboard(df: pd.DataFrame, out_base: Path) -> None:
    metrics = [
        ("picked_nodes", "Selected nodes", True),
        ("picked_shadow_ratio", "Picked / shadow", False),
        ("avg_weight", "Average picked weight", False),
        ("top10_weight_share", "Top 10% weight share", False),
    ]
    ordered_df = ordered(df)
    x = list(range(len(GRAPH_ORDER)))
    width = 0.18
    offsets = {
        "SLP": -1.5 * width,
        "DPA": -0.5 * width,
        "SNP": 0.5 * width,
        "CGP": 1.5 * width,
    }

    fig, axes = plt.subplots(2, 2, figsize=(11.0, 7.0), constrained_layout=True)
    for ax, (metric, ylabel, log_y) in zip(axes.ravel(), metrics):
        pivot = ordered_df.pivot(index="graph_name", columns="method", values=metric).reindex(GRAPH_ORDER)
        for method in METHODS:
            ax.bar(
                [v + offsets[method] for v in x],
                pd.to_numeric(pivot[method], errors="coerce"),
                width,
                label=method,
                color=COLORS[method],
                edgecolor="white",
                linewidth=0.4,
            )
        ax.set_xticks(x)
        ax.set_xticklabels([GRAPH_LABELS[g] for g in GRAPH_ORDER], fontsize=8)
        ax.set_ylabel(ylabel)
        if log_y:
            ax.set_yscale("log")
        ax.grid(True, axis="y", alpha=0.25)
    axes[0, 0].legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(1.1, 1.24))
    save(fig, out_base)


def dpa_snp_comparison(df: pd.DataFrame, out_base: Path) -> None:
    pivot = ordered(df).pivot(index="graph_name", columns="method", values=["objective", "picked_nodes"])
    pivot = pivot.reindex(GRAPH_ORDER)
    objective_ratio = pivot["objective"]["SNP"] / pivot["objective"]["DPA"]
    size_ratio = pivot["picked_nodes"]["SNP"] / pivot["picked_nodes"]["DPA"]

    x = list(range(len(GRAPH_ORDER)))
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 3.8), constrained_layout=True)
    axes[0].plot(x, objective_ratio, marker="o", color="#2f4b7c", linewidth=1.8)
    axes[0].axhline(1.0, color="#777777", linestyle="--", linewidth=1.0)
    axes[0].set_ylabel("SNP objective / DPA objective")
    axes[0].set_xticks(x)
    axes[0].set_xticklabels([GRAPH_LABELS[g] for g in GRAPH_ORDER], fontsize=8)
    axes[0].grid(True, alpha=0.25)

    axes[1].plot(x, size_ratio, marker="s", color="#a05195", linewidth=1.8)
    axes[1].axhline(1.0, color="#777777", linestyle="--", linewidth=1.0)
    axes[1].set_yscale("log")
    axes[1].set_ylabel("SNP selected nodes / DPA selected nodes")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels([GRAPH_LABELS[g] for g in GRAPH_ORDER], fontsize=8)
    axes[1].grid(True, alpha=0.25)
    save(fig, out_base)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--summary",
        default="results/syn_structural_preference_ndrs_snp_dpa/summary.csv",
    )
    parser.add_argument(
        "--shape",
        default="results/syn_structural_preference_ndrs_snp_dpa/solution_shape.csv",
    )
    parser.add_argument(
        "--out-dir",
        default="results/syn_structural_preference_ndrs_snp_dpa/plots",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = pd.read_csv(args.summary)
    shape = pd.read_csv(args.shape)
    for col in ["objective", "time_elapsed", "nr_nodes"]:
        summary[col] = pd.to_numeric(summary[col], errors="coerce")
    for col in [
        "objective",
        "time_elapsed",
        "picked_nodes",
        "picked_shadow_ratio",
        "avg_weight",
        "top10_weight_share",
    ]:
        shape[col] = pd.to_numeric(shape[col], errors="coerce")

    grouped_bars(
        summary,
        "objective",
        "Objective",
        out_dir / "objective_by_graph",
        title="NDRS objective under graph structure and weight changes",
    )
    grouped_bars(
        summary,
        "time_elapsed",
        "Time elapsed (s)",
        out_dir / "runtime_by_graph_log",
        log_y=True,
    )
    grouped_bars(
        summary,
        "nr_nodes",
        "Reported selected nodes",
        out_dir / "selected_nodes_by_graph_log",
        log_y=True,
    )
    shape_dashboard(shape, out_dir / "solution_shape_metrics")
    dpa_snp_comparison(shape, out_dir / "snp_vs_dpa_ratios")

    print(out_dir)


if __name__ == "__main__":
    main()
