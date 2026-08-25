#!/usr/bin/env python3
"""Validate merged no-ILP NDRS scalability results."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="results/syn_ndrs_scalability_no_ilp/combined_summary.csv",
    )
    parser.add_argument(
        "--out",
        default="results/syn_ndrs_scalability_no_ilp/validation_report.csv",
    )
    args = parser.parse_args()

    df = pd.read_csv(args.input)
    for col in ["objective", "time_elapsed", "nr_nodes", "graph_nodes", "graph_edges", "graph_layers"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    issues = []
    for _, row in df.iterrows():
        row_issues = []
        if row["status"] != "ok":
            row_issues.append(f"status={row['status']}")
        if pd.isna(row["objective"]):
            row_issues.append("objective_nan")
        if pd.isna(row["time_elapsed"]):
            row_issues.append("time_elapsed_nan")
        if pd.isna(row["nr_nodes"]):
            row_issues.append("nr_nodes_nan")
        elif row["nr_nodes"] <= 0:
            row_issues.append("empty_solution")
        if pd.notna(row["objective"]) and pd.notna(row["nr_nodes"]):
            if row["objective"] > 0 and row["nr_nodes"] <= 0:
                row_issues.append("positive_objective_with_empty_solution")
            if row["objective"] <= 0 and row["nr_nodes"] > 0:
                row_issues.append("nonpositive_objective_with_nonempty_solution")
        if row_issues:
            issues.append(
                {
                    "dataset": row["dataset"],
                    "graph": row["graph"],
                    "method": row["method"],
                    "objective": row["objective"],
                    "time_elapsed": row["time_elapsed"],
                    "nr_nodes": row["nr_nodes"],
                    "issues": ";".join(row_issues),
                    "output_file": row["output_file"],
                }
            )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(issues).to_csv(out, index=False)
    print(f"rows={len(df)}")
    print(f"valid_rows={len(df) - len(issues)}")
    print(f"issue_rows={len(issues)}")
    print(out)


if __name__ == "__main__":
    main()
