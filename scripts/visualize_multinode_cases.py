#!/usr/bin/env python3
"""Generate SVG visualizations for multi-node real-dataset case studies."""

from __future__ import annotations

import csv
import html
import re
import textwrap
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results/iterative_packing/visualizations"


CASES = {
    "CFD": {
        "case_file": ROOT / "results/iterative_packing/CFD_dynSinglePathPDRSParallel_m3/packed_subgraph.md",
        "mapping": [ROOT / f"datasets/CFD/mapping/cfd_layer{i}.csv" for i in range(3)],
        "title": "CFD: cross-bank money-flow subgraph",
        "layer_names": ["External source U", "Bank account V", "External target W"],
    },
    "AML": {
        "case_file": ROOT / "results/iterative_packing/AML_dynSinglePathPDRSParallel_m3/packed_subgraph.md",
        "mapping": [ROOT / f"datasets/AML/mapping/aml_HI-Small_layer{i}.csv" for i in range(4)],
        "title": "AML: balanced pass-through money-flow subgraph",
        "layer_names": ["Source", "Relay 1", "Relay 2", "Sink"],
    },
    "Patents": {
        "case_file": ROOT / "results/iterative_packing/Patents_dynSinglePathPDRSParallel_m3/packed_subgraph.md",
        "mapping": [ROOT / f"datasets/Patents/mapping/patents_layer{i}.csv" for i in range(4)],
        "title": "Patents: citation-chain subgraph",
        "layer_names": ["Patent L0", "Patent L1", "Patent L2", "Patent L3"],
    },
    "Wikipedia_Clickstream": {
        "case_file": ROOT / "results/iterative_packing/Wikipedia_Clickstream_strong_interpretable_m3/case_study_zh.md",
        "mapping": [ROOT / f"datasets/Wikipedia_Clickstream/mapping/clickstream_layer{i}.csv" for i in range(5)],
        "title": "Wikipedia Clickstream: connected interpretable navigation subgraph",
        "layer_names": ["Page L0", "Page L1", "Page L2", "Page L3", "Page L4"],
    },
    "XBlock-ETH": {
        "case_file": ROOT / "results/iterative_packing/XBlock-ETH_dynSinglePathPDRSParallel_m3/packed_subgraph.md",
        "mapping": [ROOT / f"datasets/XBlock-ETH/mapping/eth_layer{i}.csv" for i in range(4)],
        "title": "XBlock-ETH: transaction-funnel subgraph",
        "layer_names": ["Address L0", "Address L1", "Address L2", "Address L3"],
    },
    "DBLP": {
        "case_file": ROOT / "results/iterative_packing/DBLP_semantic_disjoint_m3/case_study_zh.md",
        "mapping": [
            ROOT / "datasets/dblp/mapping/topic_layer0_topics_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer1_authors_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer2_papers_knb.csv",
            ROOT / "datasets/dblp/mapping/topic_layer3_venues_knb.csv",
        ],
        "title": "DBLP: topic-author-paper-venue subgraph",
        "layer_names": ["Topic", "Author", "Paper", "Venue"],
    },
}


EDGE_RE = re.compile(r"`\((\d+),\s*(\d+),\s*(\d+)\)`")


def extract_edges(path: Path) -> List[Tuple[int, int, int]]:
    edges = []
    for match in EDGE_RE.finditer(path.read_text(encoding="utf-8", errors="replace")):
        edges.append(tuple(map(int, match.groups())))
    # Preserve order, remove duplicates.
    seen = set()
    out = []
    for edge in edges:
        if edge not in seen:
            out.append(edge)
            seen.add(edge)
    return out


def load_rows(mapping_files: List[Path], nodes: List[Tuple[int, int]]) -> Dict[Tuple[int, int], Dict[str, str]]:
    wanted: Dict[int, set[int]] = {}
    for layer, local in nodes:
        wanted.setdefault(layer, set()).add(local)
    rows = {}
    for layer, path in enumerate(mapping_files):
        if layer not in wanted:
            continue
        with path.open(newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                try:
                    local = int(row["local_id"])
                except (KeyError, ValueError):
                    continue
                if local in wanted[layer]:
                    rows[(layer, local)] = row
    return rows


def short_addr(value: str) -> str:
    if len(value) <= 18:
        return value
    return value[:10] + "..." + value[-6:]


def node_label(dataset: str, layer: int, local: int, row: Dict[str, str]) -> str:
    if dataset == "CFD":
        if layer == 1:
            return (
                f"account {row.get('node', local)}\n"
                f"in {row.get('in_flow', '')} out {row.get('out_flow', '')}\n"
                f"w {row.get('weight', '')} status {row.get('loan_status', '') or '-'}"
            )
        return row.get("node", str(local))
    if dataset == "AML":
        return (
            f"{row.get('account', local)}\n"
            f"in {row.get('in_flow', '')} out {row.get('out_flow', '')}\n"
            f"w {row.get('weight', '')} laundering {row.get('is_laundering', '')}"
        )
    if dataset == "Patents":
        return (
            f"patent {row.get('patent', local)}\n"
            f"year {row.get('gyear', '')} cat {row.get('cat', '')}\n"
            f"cit {row.get('creceive', '')} w {row.get('weight', '')}"
        )
    if dataset == "Wikipedia_Clickstream":
        return f"{row.get('title', local)}\nstrength {row.get('strength', '')}"
    if dataset == "XBlock-ETH":
        return (
            f"{short_addr(row.get('address', str(local)))}\n"
            f"strength {row.get('strength', '')}\n"
            f"isp {row.get('isp', '')}"
        )
    if dataset == "DBLP":
        if layer == 0:
            return f"topic\n{row.get('topic', local)}\nw {row.get('weight', '')}"
        if layer == 1:
            return f"author\n{row.get('name', local)}\nw {row.get('weight', '')}"
        if layer == 2:
            return f"paper\n{short_addr(row.get('paper_id', str(local)))}\nw {row.get('weight', '')}"
        return f"venue\n{row.get('venue', local)}\nw {row.get('weight', '')}"
    return str(local)


def wrap_lines(label: str, width: int = 28) -> List[str]:
    lines = []
    for raw in label.splitlines():
        wrapped = textwrap.wrap(raw, width=width, break_long_words=False, break_on_hyphens=False)
        lines.extend(wrapped or [""])
    return lines[:6]


def svg_text(lines: List[str], x: float, y: float, font_size: int = 12) -> str:
    parts = []
    start = y - (len(lines) - 1) * font_size * 0.55
    for i, line in enumerate(lines):
        parts.append(
            f'<text x="{x}" y="{start + i * font_size * 1.15:.1f}" '
            f'text-anchor="middle" font-size="{font_size}" fill="#172033">{html.escape(line)}</text>'
        )
    return "\n".join(parts)


def generate_svg(dataset: str, cfg: dict) -> Path:
    edges = extract_edges(cfg["case_file"])
    nodes = sorted(set((layer, src) for layer, src, _ in edges) | set((layer + 1, dst) for layer, _, dst in edges))
    rows = load_rows(cfg["mapping"], nodes)
    layers = sorted(set(layer for layer, _ in nodes))
    by_layer = {layer: sorted(node for lyr, node in nodes if lyr == layer) for layer in layers}

    node_w = 230
    node_h = 92
    col_gap = 80
    row_gap = 126
    margin_x = 48
    margin_y = 92
    max_rows = max(len(v) for v in by_layer.values())
    width = margin_x * 2 + len(layers) * node_w + (len(layers) - 1) * col_gap
    height = margin_y * 2 + max_rows * row_gap + 50

    positions = {}
    for col, layer in enumerate(layers):
        layer_nodes = by_layer[layer]
        offset = (max_rows - len(layer_nodes)) * row_gap / 2
        x = margin_x + col * (node_w + col_gap)
        for idx, local in enumerate(layer_nodes):
            y = margin_y + offset + idx * row_gap
            positions[(layer, local)] = (x, y)

    colors = ["#E9F2FF", "#EAF7EA", "#FFF4D8", "#F4ECFF", "#FDECEC"]
    stroke = ["#4078C0", "#3C8C55", "#BD7B00", "#7653B7", "#B84A4A"]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth">',
        '<path d="M0,0 L0,6 L9,3 z" fill="#5B6472" />',
        "</marker>",
        "</defs>",
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        f'<text x="{width/2}" y="32" text-anchor="middle" font-size="22" font-weight="700" fill="#111827">{html.escape(cfg["title"])}</text>',
        f'<text x="{width/2}" y="56" text-anchor="middle" font-size="13" fill="#5B6472">Each layer has at least 3 real mapped nodes</text>',
    ]

    # Layer headers.
    for col, layer in enumerate(layers):
        x = margin_x + col * (node_w + col_gap) + node_w / 2
        name = cfg["layer_names"][layer] if layer < len(cfg["layer_names"]) else f"Layer {layer}"
        parts.append(f'<text x="{x}" y="82" text-anchor="middle" font-size="14" font-weight="700" fill="#374151">{html.escape(name)}</text>')

    # Edges.
    for layer, src, dst in edges:
        x1, y1 = positions[(layer, src)]
        x2, y2 = positions[(layer + 1, dst)]
        parts.append(
            f'<line x1="{x1 + node_w}" y1="{y1 + node_h/2}" x2="{x2}" y2="{y2 + node_h/2}" '
            f'stroke="#5B6472" stroke-width="1.8" marker-end="url(#arrow)" />'
        )

    # Nodes.
    for layer, local in nodes:
        x, y = positions[(layer, local)]
        color = colors[layer % len(colors)]
        edge_color = stroke[layer % len(stroke)]
        label = node_label(dataset, layer, local, rows.get((layer, local), {}))
        lines = wrap_lines(label)
        parts.append(
            f'<rect x="{x}" y="{y}" width="{node_w}" height="{node_h}" rx="7" '
            f'fill="{color}" stroke="{edge_color}" stroke-width="1.5" />'
        )
        parts.append(svg_text(lines, x + node_w / 2, y + node_h / 2 + 4))
        parts.append(
            f'<text x="{x + 8}" y="{y + 16}" font-size="10" fill="#6B7280">L{layer}:{local}</text>'
        )

    parts.append("</svg>")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{dataset}.svg"
    out.write_text("\n".join(parts), encoding="utf-8")
    return out


def main() -> None:
    index = ["# Case Study Visualizations", ""]
    for dataset, cfg in CASES.items():
        out = generate_svg(dataset, cfg)
        index.append(f"## {dataset}")
        index.append("")
        index.append(f"![{dataset}]({out.name})")
        index.append("")
        print(out)
    (OUT_DIR / "index.md").write_text("\n".join(index), encoding="utf-8")
    print(OUT_DIR / "index.md")


if __name__ == "__main__":
    main()
