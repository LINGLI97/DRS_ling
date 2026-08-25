#!/usr/bin/env python3
"""Overlay SNP rerun rows onto the no-ILP scalability summary and summarize."""

from __future__ import annotations

import argparse
import glob
from pathlib import Path

import pandas as pd


METHOD_ORDER = ["SLP", "SNP", "DPA", "CGP"]
DATASET_ORDER = ["varyE", "varyK", "varyV"]


def graph_sort_key(name: str) -> tuple[str, int]:
    digits = "".join(ch for ch in name if ch.isdigit())
    return name.rstrip("0123456789"), int(digits) if digits else -1


def read_rerun(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    rerun = pd.read_csv(path, dtype=str)
    if rerun.empty:
        return rerun
    rerun = rerun.copy()
    rerun["method"] = "SNP"
    rerun["program"] = "greedyPeelingNDRSParallel"
    rerun["job_id"] = path.parent.name.removeprefix("job_")
    rerun = rerun.rename(
        columns={
            "out_file": "output_file",
            "log_file": "log_file",
        }
    )
    return rerun


def read_reruns(paths: list[str]) -> pd.DataFrame:
    frames = []
    for item in paths:
        matched = [Path(p) for p in sorted(glob.glob(item))] if any(ch in item for ch in "*?[]") else [Path(item)]
        for path in matched:
            frame = read_rerun(path)
            if not frame.empty:
                frames.append(frame)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True)


def overlay(base: pd.DataFrame, rerun: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    combined = base.copy()
    if rerun.empty:
        return combined, pd.DataFrame()

    replaced_rows = []
    for _, row in rerun.iterrows():
        mask = (
            (combined["dataset"] == row["dataset"])
            & (combined["graph"] == row["graph"])
            & (combined["method"] == "SNP")
        )
        if not mask.any():
            continue
        idx = combined.index[mask][0]
        old = combined.loc[idx].copy()
        for col in [
            "job_id",
            "status",
            "objective",
            "time_elapsed",
            "completed_before_max_time",
            "nr_nodes",
            "output_file",
            "log_file",
        ]:
            combined.loc[idx, col] = row.get(col, combined.loc[idx, col])
        replaced_rows.append(
            {
                "dataset": row["dataset"],
                "graph": row["graph"],
                "old_objective": old["objective"],
                "old_time_elapsed": old["time_elapsed"],
                "old_nr_nodes": old["nr_nodes"],
                "new_objective": row.get("objective", ""),
                "new_time_elapsed": row.get("time_elapsed", ""),
                "new_nr_nodes": row.get("nr_nodes", ""),
                "new_status": row.get("status", ""),
            }
        )
    return combined, pd.DataFrame(replaced_rows)


def validation_report(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    for col in ["objective", "time_elapsed", "nr_nodes", "graph_nodes", "graph_edges", "graph_layers"]:
        work[col] = pd.to_numeric(work[col], errors="coerce")

    issues = []
    for _, row in work.iterrows():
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
    return pd.DataFrame(issues)


def method_summary(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    for col in ["objective", "time_elapsed", "nr_nodes"]:
        work[col] = pd.to_numeric(work[col], errors="coerce")
    work["valid_solution"] = (
        (work["status"] == "ok")
        & work["objective"].notna()
        & work["time_elapsed"].notna()
        & work["nr_nodes"].notna()
        & (work["nr_nodes"] > 0)
    )
    grouped = (
        work.groupby(["dataset", "method"], as_index=False)
        .agg(
            rows=("graph", "count"),
            valid_rows=("valid_solution", "sum"),
            objective_mean=("objective", "mean"),
            objective_min=("objective", "min"),
            objective_max=("objective", "max"),
            runtime_mean_s=("time_elapsed", "mean"),
            runtime_min_s=("time_elapsed", "min"),
            runtime_max_s=("time_elapsed", "max"),
            nodes_mean=("nr_nodes", "mean"),
            nodes_min=("nr_nodes", "min"),
            nodes_max=("nr_nodes", "max"),
        )
        .copy()
    )
    grouped["dataset"] = pd.Categorical(grouped["dataset"], DATASET_ORDER, ordered=True)
    grouped["method"] = pd.Categorical(grouped["method"], METHOD_ORDER, ordered=True)
    return grouped.sort_values(["dataset", "method"])


def pivot_table(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (dataset, graph), group in df.groupby(["dataset", "graph"]):
        first = group.iloc[0]
        row = {
            "dataset": dataset,
            "graph": graph,
            "graph_layers": first["graph_layers"],
            "graph_nodes": first["graph_nodes"],
            "graph_edges": first["graph_edges"],
        }
        for method in METHOD_ORDER:
            m = group[group["method"] == method]
            if m.empty:
                continue
            item = m.iloc[0]
            row[f"{method}_objective"] = item["objective"]
            row[f"{method}_time_elapsed"] = item["time_elapsed"]
            row[f"{method}_nr_nodes"] = item["nr_nodes"]
            row[f"{method}_status"] = item["status"]
        rows.append(row)
    pivot = pd.DataFrame(rows)
    if pivot.empty:
        return pivot
    pivot["_dataset_order"] = pivot["dataset"].map(
        lambda x: DATASET_ORDER.index(x) if x in DATASET_ORDER else len(DATASET_ORDER)
    )
    pivot["_graph_order"] = pivot["graph"].map(lambda x: graph_sort_key(str(x)))
    return (
        pivot.sort_values(["_dataset_order", "_graph_order"])
        .drop(columns=["_dataset_order", "_graph_order"])
        .reset_index(drop=True)
    )


def write_markdown(out: Path, summary: pd.DataFrame, issues: pd.DataFrame, replaced: pd.DataFrame) -> None:
    def csv_block(df: pd.DataFrame) -> str:
        return "```csv\n" + df.to_csv(index=False) + "```"

    with out.open("w") as f:
        f.write("# Scalability Summary With SNP Rerun\n\n")
        f.write("## Replaced SNP rows\n\n")
        f.write(csv_block(replaced) if not replaced.empty else "No rerun rows overlaid yet.")
        f.write("\n\n## Method summary\n\n")
        f.write(csv_block(summary.round(4)))
        f.write("\n\n## Remaining validation issues\n\n")
        f.write(csv_block(issues) if not issues.empty else "No validation issues.")
        f.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="results/syn_ndrs_scalability_no_ilp/combined_summary.csv")
    parser.add_argument("--rerun-summary", required=True, nargs="+")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    base = pd.read_csv(args.base, dtype=str)
    rerun = read_reruns(args.rerun_summary)
    combined, replaced = overlay(base, rerun)
    issues = validation_report(combined)
    summary = method_summary(combined)
    pivot = pivot_table(combined)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    combined.to_csv(out_dir / "combined_summary_with_snp_rerun.csv", index=False)
    pivot.to_csv(out_dir / "combined_objective_pivot_with_snp_rerun.csv", index=False)
    replaced.to_csv(out_dir / "snp_rerun_replacements.csv", index=False)
    issues.to_csv(out_dir / "validation_report_with_snp_rerun.csv", index=False)
    summary.to_csv(out_dir / "method_summary_with_snp_rerun.csv", index=False)
    write_markdown(out_dir / "scalability_summary_with_snp_rerun.md", summary, issues, replaced)

    print(f"rerun_rows={len(rerun)}")
    print(f"replaced_rows={len(replaced)}")
    print(f"remaining_issues={len(issues)}")
    print(out_dir)


if __name__ == "__main__":
    main()
