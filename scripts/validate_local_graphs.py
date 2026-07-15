#!/usr/bin/env python3
"""Validate that DRS input graphs use layer-local edge ids."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

GRAPH_FILES = {
    "AML": ROOT / "datasets/AML/processed/aml_HI-Small_bfs_k4_knb_ndrs_local.txt",
    "CFD": ROOT / "datasets/CFD/cfd_tripartite_pertx_ndrs_local.txt",
    "Patents": ROOT / "datasets/Patents/processed/patents_k4_knb_log-citations_ndrs_local.txt",
    "Wikipedia_Clickstream": ROOT / "datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt",
    "XBlock-ETH": ROOT / "datasets/XBlock-ETH/processed/xblock_eth_k4_knb_amount_ndrs_local.txt",
    "dblp": ROOT / "datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt",
}


def read_header(f):
    seed = next(f).strip()
    layers = int(next(f))
    first = next(f).split()
    if len(first) == layers:
        sizes = [int(x) for x in first]
    else:
        sizes = [int(first[0])] + [int(next(f)) for _ in range(layers - 1)]
    edges = int(next(f))
    return seed, layers, sizes, edges


def validate(path: Path) -> dict:
    with path.open() as f:
        seed, layers, sizes, edges = read_header(f)
        for _ in range(sum(sizes)):
            next(f)
        bad = []
        checked = 0
        for line in f:
            parts = line.split()
            if not parts:
                continue
            checked += 1
            if len(parts) != 3:
                bad.append((checked, line.strip(), "wrong_column_count"))
                continue
            layer, src, dst = map(int, parts)
            if not (0 <= layer < layers - 1):
                bad.append((checked, line.strip(), "bad_layer"))
            elif not (0 <= src < sizes[layer]) or not (0 <= dst < sizes[layer + 1]):
                bad.append((checked, line.strip(), "not_layer_local"))
            if len(bad) >= 10:
                break
    return {
        "path": str(path.relative_to(ROOT)),
        "seed": seed,
        "layers": layers,
        "sizes": sizes,
        "nodes": sum(sizes),
        "declared_edges": edges,
        "checked_edges": checked,
        "bad_edges": bad,
        "ok": not bad and checked == edges,
    }


def main() -> None:
    failed = False
    for name, path in GRAPH_FILES.items():
        if not path.exists():
            print(f"{name}: MISSING {path.relative_to(ROOT)}")
            failed = True
            continue
        result = validate(path)
        status = "OK" if result["ok"] else "FAIL"
        print(f"{name}: {status} {result['path']} nodes={result['nodes']} edges={result['declared_edges']}")
        if result["bad_edges"]:
            failed = True
            for bad in result["bad_edges"]:
                print(f"  bad: {bad}")
        if result["checked_edges"] != result["declared_edges"]:
            failed = True
            print(f"  checked_edges={result['checked_edges']} declared_edges={result['declared_edges']}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
