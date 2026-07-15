#!/usr/bin/env python3
"""Audit real-dataset DRS outputs against mapping files and labels.

The goal is intentionally practical: a "solution" is meaningful when the
selected small subgraph can be mapped back to real entities and contains
real graph edges. Ground-truth labels strengthen the evidence when they
exist, but are not required for semantic datasets such as patents,
clickstream, or DBLP.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple


ROOT = Path(__file__).resolve().parents[1]


@dataclass
class DatasetSpec:
    name: str
    mapping_files: List[Path]
    label_field: Optional[str]
    positive_values: set[str]
    id_field: str
    semantic_fields: List[str]
    graph_file: Optional[Path] = None


SPECS = {
    "AML": DatasetSpec(
        name="AML",
        mapping_files=[ROOT / f"datasets/AML/mapping/aml_HI-Small_layer{i}.csv" for i in range(4)],
        label_field="is_laundering",
        positive_values={"1"},
        id_field="account",
        semantic_fields=["role", "account", "in_flow", "out_flow", "weight", "is_laundering"],
        graph_file=ROOT / "datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt",
    ),
    "CFD": DatasetSpec(
        name="CFD",
        mapping_files=[ROOT / f"datasets/CFD/mapping/cfd_layer{i}.csv" for i in range(3)],
        label_field="loan_status",
        positive_values={"C", "D"},
        id_field="node",
        semantic_fields=["role", "node", "in_flow", "out_flow", "b_v", "weight", "loan_status"],
        graph_file=ROOT / "datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt",
    ),
    "XBlock-ETH": DatasetSpec(
        name="XBlock-ETH",
        mapping_files=[ROOT / f"datasets/XBlock-ETH/mapping/eth_layer{i}.csv" for i in range(4)],
        label_field="isp",
        positive_values={"1"},
        id_field="address",
        semantic_fields=["role", "address", "isp", "strength", "weight"],
        graph_file=ROOT / "datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt",
    ),
    "Patents": DatasetSpec(
        name="Patents",
        mapping_files=[ROOT / f"datasets/Patents/mapping/patents_layer{i}.csv" for i in range(5)],
        label_field=None,
        positive_values=set(),
        id_field="patent",
        semantic_fields=["role", "patent", "cat", "gyear", "creceive", "weight"],
        graph_file=ROOT / "datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt",
    ),
    "Wikipedia_Clickstream": DatasetSpec(
        name="Wikipedia_Clickstream",
        mapping_files=[ROOT / f"datasets/Wikipedia_Clickstream/mapping/clickstream_layer{i}.csv" for i in range(5)],
        label_field=None,
        positive_values=set(),
        id_field="title",
        semantic_fields=["role", "title", "strength", "weight"],
        graph_file=ROOT / "datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt",
    ),
    "dblp": DatasetSpec(
        name="dblp",
        mapping_files=[
            ROOT / "datasets/dblp/mapping/topic_layer0_topics_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer1_authors_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer2_papers_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer3_venues_knb.csv",
        ],
        label_field=None,
        positive_values=set(),
        id_field="topic",
        semantic_fields=["role", "topic", "author_id", "name", "paper_id", "venue", "weight"],
        graph_file=ROOT / "datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt",
    ),
}


def parse_output(path: Path) -> Tuple[Dict[str, str], List[Tuple[int, int]]]:
    meta: Dict[str, str] = {}
    nodes: List[Tuple[int, int]] = []
    if not path.exists() or path.stat().st_size == 0:
        return meta, nodes
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
            continue
        parts = line.split()
        if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
            nodes.append((int(parts[0]), int(parts[1])))
    return meta, nodes


def load_mapping(spec: DatasetSpec, wanted: Optional[set[Tuple[int, int]]] = None) -> Dict[Tuple[int, int], Dict[str, str]]:
    out: Dict[Tuple[int, int], Dict[str, str]] = {}
    for layer, fp in enumerate(spec.mapping_files):
        if not fp.exists():
            continue
        wanted_layer = None
        if wanted is not None:
            wanted_layer = {local for lyr, local in wanted if lyr == layer}
            if not wanted_layer:
                continue
        with fp.open(newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    key = (int(row.get("layer") or layer), int(row["local_id"]))
                except (KeyError, ValueError):
                    continue
                if wanted_layer is not None and key[1] not in wanted_layer:
                    continue
                out[key] = row
                if wanted_layer is not None and len(out) >= len(wanted):
                    break
    return out


def graph_stats(path: Optional[Path]) -> Dict[str, object]:
    if not path or not path.exists():
        return {}
    with path.open() as f:
        seed = f.readline().strip()
        layers = int(f.readline())
        first = f.readline().strip().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        edges = int(f.readline())
    return {"seed": seed, "layers": layers, "sizes": sizes, "nodes": sum(sizes), "edges": edges}


def candidate_edges(nodes: List[Tuple[int, int]]) -> set[Tuple[int, int, int]]:
    selected = set(nodes)
    out = set()
    for layer, src in selected:
        for _, dst in selected:
            if (layer + 1, dst) in selected:
                out.add((layer, src, dst))
    return out


def find_edges_once(graph_file: Optional[Path], needed: set[Tuple[int, int, int]]) -> set[Tuple[int, int, int]]:
    if not graph_file or not graph_file.exists() or not needed:
        return set()
    found: set[Tuple[int, int, int]] = set()
    with graph_file.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().strip().split()
        if len(first) == layers:
            sizes = [int(x) for x in first]
        else:
            sizes = [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        edge_count = int(f.readline())
        for _ in range(sum(sizes)):
            next(f)
        remaining = set(needed)
        for line in f:
            parts = line.split()
            if len(parts) != 3:
                continue
            layer, src, dst = map(int, parts)
            edge = (layer, src, dst)
            if edge in remaining:
                found.add(edge)
                remaining.remove(edge)
                if not remaining:
                    break
    return found


def dataset_from_path(path: Path) -> Optional[str]:
    s = str(path)
    if "/CFD_" in s or "/CFD/" in s:
        return "CFD"
    if "/XBlock-ETH" in s:
        return "XBlock-ETH"
    if "/Patents" in s:
        return "Patents"
    if "/Wikipedia_Clickstream" in s:
        return "Wikipedia_Clickstream"
    if "/dblp" in s:
        return "dblp"
    if "/AML_" in s or "/AML/" in s:
        return "AML"
    return None


def output_files() -> Iterable[Path]:
    for fp in sorted((ROOT / "results/real_parallel").glob("**/*.out")):
        yield fp


def compact_row(row: Dict[str, str], spec: DatasetSpec) -> Dict[str, str]:
    keep = {"global_id": row.get("global_id", ""), "local_id": row.get("local_id", ""), "layer": row.get("layer", "")}
    for field in spec.semantic_fields:
        if field in row:
            keep[field] = row[field]
    return keep


def main() -> None:
    report_dir = ROOT / "results/real_solution_audit"
    report_dir.mkdir(parents=True, exist_ok=True)
    summary_path = report_dir / "summary.csv"
    detail_path = report_dir / "mapped_solutions.md"

    stats = {name: graph_stats(spec.graph_file) for name, spec in SPECS.items()}

    records = []
    details = []
    entries = []
    needed_by_dataset: Dict[str, set[Tuple[int, int, int]]] = {name: set() for name in SPECS}
    nodes_by_dataset: Dict[str, set[Tuple[int, int]]] = {name: set() for name in SPECS}

    for fp in output_files():
        ds = dataset_from_path(fp)
        if not ds:
            continue
        spec = SPECS[ds]
        meta, nodes = parse_output(fp)
        entries.append((fp, ds, meta, nodes))
        needed_by_dataset[ds].update(candidate_edges(nodes))
        nodes_by_dataset[ds].update(nodes)

    mappings = {
        name: load_mapping(SPECS[name], nodes)
        for name, nodes in nodes_by_dataset.items()
    }

    found_by_dataset = {
        ds: find_edges_once(SPECS[ds].graph_file, needed)
        for ds, needed in needed_by_dataset.items()
    }

    # Include datasets with no outputs as audited absences.
    seen = set()
    for fp, ds, meta, nodes in entries:
        seen.add(ds)
        spec = SPECS[ds]
        mapped = [mappings[ds].get(n) for n in nodes]
        mapped_ok = all(x is not None for x in mapped)
        positives = 0
        if spec.label_field:
            positives = sum(
                1
                for row in mapped
                if row is not None and row.get(spec.label_field, "") in spec.positive_values
            )
        has_label = spec.label_field is not None
        cand = candidate_edges(nodes)
        edges = sorted(cand & found_by_dataset[ds])
        small = 0 < len(nodes) <= 30
        meaningful = small and mapped_ok and bool(edges)
        if meaningful and has_label and positives > 0:
            status = "meaningful_label_supported"
        elif meaningful:
            status = "meaningful_semantic"
        elif nodes and mapped_ok:
            status = "mapped_but_no_selected_edges"
        else:
            status = "invalid_unmapped_or_empty"
        rec = {
            "dataset": ds,
            "algorithm": fp.parent.name,
            "output_file": str(fp.relative_to(ROOT)),
            "objective": meta.get("ObjectiveValue", ""),
            "time_elapsed": meta.get("TimeElapsed", ""),
            "nr_nodes": meta.get("NrNodes", str(len(nodes)) if nodes else ""),
            "mapped_ok": str(mapped_ok),
            "label_field": spec.label_field or "",
            "positive_selected": str(positives),
            "status": status,
        }
        records.append(rec)

        if nodes and mapped_ok:
            details.append(f"## {ds} / {fp.parent.name}\n")
            details.append(f"- Status: `{status}`")
            details.append(f"- Output: `{fp.relative_to(ROOT)}`")
            details.append(f"- Objective: `{meta.get('ObjectiveValue', '')}`, nodes: `{len(nodes)}`")
            if stats[ds]:
                details.append(f"- Graph: `{stats[ds]}`")
            if spec.label_field:
                details.append(f"- Label hit: `{positives}` selected `{spec.label_field}` positives")
            if edges:
                details.append(f"- Selected edges: `{edges[:20]}`")
            details.append("")
            details.append("| layer | local_id | fields |")
            details.append("|---:|---:|---|")
            for (layer, local), row in zip(nodes, mapped):
                detail = compact_row(row or {}, spec)
                details.append(f"| {layer} | {local} | `{detail}` |")
            details.append("")

    for ds, spec in SPECS.items():
        if ds not in seen:
            records.append({
                "dataset": ds,
                "algorithm": "",
                "output_file": "",
                "objective": "",
                "time_elapsed": "",
                "nr_nodes": "",
                "mapped_ok": "False",
                "label_field": spec.label_field or "",
                "positive_selected": "",
                "status": "not_run_or_no_output",
            })

    with summary_path.open("w", newline="") as f:
        fieldnames = [
            "dataset", "algorithm", "output_file", "objective", "time_elapsed", "nr_nodes",
            "mapped_ok", "label_field", "positive_selected", "status",
        ]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(records)

    detail_path.write_text("\n".join(details), encoding="utf-8")
    print(summary_path)
    print(detail_path)


if __name__ == "__main__":
    main()
