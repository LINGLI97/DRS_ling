#!/usr/bin/env python3
"""Merge completed no-ILP NDRS scalability results into CSV tables."""

from __future__ import annotations

import csv
from pathlib import Path


BASE = Path("/cephfs/volumes/hpc_data_prj/proj_loukides/bde7318a-93a3-4cd6-90a4-9007857ac4ea/ling/DRS_ling")

RUNS = [
    ("varyE", "36032946", BASE / "datasets/syn/varyE", BASE / "results/syn_ndrs_scalability_no_ilp/varyE/job_36032946"),
    ("varyK", "36032951", BASE / "datasets/syn/varyK", BASE / "results/syn_ndrs_scalability_no_ilp/varyK/job_36032951"),
    ("varyV", "36032866", BASE / "datasets/syn/varyV", BASE / "results/syn_ndrs_scalability_no_ilp/varyV/job_36032866"),
]

METHODS = [
    ("SLP", "SLPNDRS"),
    ("SNP", "greedyPeelingNDRSParallel"),
    ("DPA", "greedySinglePathsNDRSParallel"),
    ("CGP", "CGPNDRSParallel"),
]


def graph_metadata(path: Path) -> tuple[int | None, int | None, int | None]:
    if not path.exists():
        return None, None, None
    with path.open() as f:
        f.readline()
        layers = int(f.readline())
        sizes = list(map(int, f.readline().split()))
        edges = int(f.readline())
    return layers, sum(sizes), edges


def parse_output(path: Path) -> dict[str, str]:
    result = {
        "status": "missing",
        "objective": "",
        "time_elapsed": "",
        "completed_before_max_time": "",
        "nr_nodes": "",
    }
    if not path.exists():
        return result
    if path.stat().st_size == 0:
        result["status"] = "empty"
        return result

    result["status"] = "ok"
    with path.open(errors="replace") as f:
        for line in f:
            line = line.strip()
            if line.startswith("ObjectiveValue:"):
                result["objective"] = line.split(":", 1)[1].strip()
            elif line.startswith("TimeElapsed:"):
                result["time_elapsed"] = line.split(":", 1)[1].strip()
            elif line.startswith("CompletedBeforeMaxTime:"):
                result["completed_before_max_time"] = line.split(":", 1)[1].strip()
            elif line.startswith("NrNodes:"):
                result["nr_nodes"] = line.split(":", 1)[1].strip()
    if not result["objective"]:
        result["status"] = "unparsed"
    return result


def graph_sort_key(name: str) -> tuple[str, int]:
    digits = "".join(ch for ch in name if ch.isdigit())
    return name.rstrip("0123456789"), int(digits) if digits else -1


def main() -> None:
    out_dir = BASE / "results/syn_ndrs_scalability_no_ilp"
    out_dir.mkdir(parents=True, exist_ok=True)
    combined_path = out_dir / "combined_summary.csv"
    pivot_path = out_dir / "combined_objective_pivot.csv"

    rows: list[dict[str, str]] = []
    for dataset, job_id, data_dir, result_dir in RUNS:
        for graph_dir in sorted((p for p in result_dir.iterdir() if p.is_dir()), key=lambda p: graph_sort_key(p.name)):
            graph = graph_dir.name
            graph_file = data_dir / f"{graph}.txt"
            layers, nodes, edges = graph_metadata(graph_file)
            for method, program in METHODS:
                output_file = graph_dir / f"{program}.out"
                log_file = graph_dir / f"{program}.log"
                parsed = parse_output(output_file)
                rows.append(
                    {
                        "dataset": dataset,
                        "job_id": job_id,
                        "graph": graph,
                        "graph_file": str(graph_file),
                        "graph_layers": "" if layers is None else str(layers),
                        "graph_nodes": "" if nodes is None else str(nodes),
                        "graph_edges": "" if edges is None else str(edges),
                        "method": method,
                        "program": program,
                        **parsed,
                        "output_file": str(output_file),
                        "log_file": str(log_file),
                    }
                )

    fieldnames = [
        "dataset",
        "job_id",
        "graph",
        "graph_file",
        "graph_layers",
        "graph_nodes",
        "graph_edges",
        "method",
        "program",
        "status",
        "objective",
        "time_elapsed",
        "completed_before_max_time",
        "nr_nodes",
        "output_file",
        "log_file",
    ]
    with combined_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    grouped: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = (row["dataset"], row["graph"])
        item = grouped.setdefault(
            key,
            {
                "dataset": row["dataset"],
                "graph": row["graph"],
                "graph_layers": row["graph_layers"],
                "graph_nodes": row["graph_nodes"],
                "graph_edges": row["graph_edges"],
            },
        )
        item[f"{row['method']}_objective"] = row["objective"]
        item[f"{row['method']}_time_elapsed"] = row["time_elapsed"]
        item[f"{row['method']}_nr_nodes"] = row["nr_nodes"]
        item[f"{row['method']}_status"] = row["status"]

    pivot_fields = [
        "dataset",
        "graph",
        "graph_layers",
        "graph_nodes",
        "graph_edges",
    ]
    for method, _program in METHODS:
        pivot_fields.extend([f"{method}_objective", f"{method}_time_elapsed", f"{method}_nr_nodes", f"{method}_status"])

    with pivot_path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=pivot_fields)
        writer.writeheader()
        for key in sorted(grouped, key=lambda x: (x[0], graph_sort_key(x[1]))):
            writer.writerow(grouped[key])

    print(combined_path)
    print(pivot_path)
    print(f"rows={len(rows)}")


if __name__ == "__main__":
    main()
