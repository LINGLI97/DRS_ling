#!/usr/bin/env python3
"""Generate a compact SVG for the connected Wikipedia Clickstream case.

The full connected subgraph has many terminal pages in layer 4. For display,
this view keeps layers 0--3 as real nodes and aggregates layer-4 leaves by
their layer-3 parent. The underlying case study remains unchanged; only the
visual encoding is compressed.
"""

from __future__ import annotations

import ast
import html
import re
import textwrap
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "results/iterative_packing/Wikipedia_Clickstream_strong_interpretable_m3/case_study_zh.md"
OUT = ROOT / "results/iterative_packing/visualizations/Wikipedia_Clickstream_compact.svg"

Node = Tuple[int, int]
Edge = Tuple[int, int, int]


def parse_case():
    text = CASE.read_text(encoding="utf-8", errors="replace")

    edges: List[Edge] = []
    in_edges = False
    for line in text.splitlines():
        if line.startswith("## Edges"):
            in_edges = True
            continue
        if in_edges and line.startswith("## "):
            break
        if in_edges and line.startswith("- `"):
            edges.append(ast.literal_eval(line.split("`")[1]))

    rows: Dict[Node, Dict[str, str]] = {}
    in_nodes = False
    for line in text.splitlines():
        if line.startswith("## Connected Subgraph Nodes"):
            in_nodes = True
            continue
        if in_nodes and line.startswith("## "):
            break
        if not in_nodes or not line.startswith("|") or line.startswith("|---") or "layer" in line:
            continue
        parts = [part.strip() for part in line.strip("|").split("|")]
        if len(parts) < 5:
            continue
        title = parts[2].strip("`")
        rows[(int(parts[0]), int(parts[1]))] = {
            "title": title,
            "strength": parts[3],
            "role": parts[4],
        }

    return edges, rows


def wrap(label: str, width: int = 30, limit: int = 5) -> List[str]:
    lines: List[str] = []
    for raw in label.splitlines():
        lines.extend(textwrap.wrap(raw, width=width, break_long_words=False, break_on_hyphens=False) or [""])
    return lines[:limit]


def svg_text(lines: List[str], x: float, y: float, size: int = 12, fill: str = "#172033") -> str:
    start = y - (len(lines) - 1) * size * 0.55
    return "\n".join(
        f'<text x="{x}" y="{start + i * size * 1.15:.1f}" text-anchor="middle" '
        f'font-size="{size}" fill="{fill}">{html.escape(line)}</text>'
        for i, line in enumerate(lines)
    )


def node_label(node: Node, rows: Dict[Node, Dict[str, str]]) -> str:
    row = rows[node]
    return f"{row['title']}\nstrength {row['strength']}"


def group_label(parent: Node, children: List[Node], rows: Dict[Node, Dict[str, str]]) -> str:
    title = rows[parent]["title"]
    child_titles = [rows[child]["title"] for child in sorted(children, key=lambda n: int(rows[n]["strength"] or 0), reverse=True)]
    sample = "\n".join(f"- {name}" for name in child_titles[:3])
    more = "" if len(child_titles) <= 3 else f"\n+ {len(child_titles) - 3} more"
    return f"{len(children)} terminal pages from\n{title}\n{sample}{more}"


def main() -> None:
    edges, rows = parse_case()

    terminal_groups: Dict[Node, List[Node]] = defaultdict(list)
    compact_edges = []
    for layer, src, dst in edges:
        if layer == 3:
            terminal_groups[(3, src)].append((4, dst))
        else:
            compact_edges.append(((layer, src), (layer + 1, dst)))

    nodes_by_layer: Dict[int, List[object]] = defaultdict(list)
    real_nodes = sorted(
        node for node in rows
        if node[0] < 4 and any(node in edge for edge in compact_edges)
    )
    for node in real_nodes:
        nodes_by_layer[node[0]].append(node)
    for parent in sorted(terminal_groups):
        nodes_by_layer[4].append(("group", parent))
        compact_edges.append((parent, ("group", parent)))

    node_w = 235
    node_h = 96
    col_gap = 72
    row_gap = 126
    margin_x = 44
    margin_y = 112
    layers = [0, 1, 2, 3, 4]
    max_rows = max(len(nodes_by_layer[layer]) for layer in layers)
    width = margin_x * 2 + len(layers) * node_w + (len(layers) - 1) * col_gap
    height = margin_y * 2 + max_rows * row_gap + 30

    positions = {}
    for col, layer in enumerate(layers):
        items = nodes_by_layer[layer]
        offset = (max_rows - len(items)) * row_gap / 2
        x = margin_x + col * (node_w + col_gap)
        for idx, item in enumerate(items):
            positions[item] = (x, margin_y + offset + idx * row_gap)

    colors = ["#EAF2FF", "#EAF7EA", "#FFF4D8", "#F4ECFF", "#F1F5F9"]
    strokes = ["#4078C0", "#3C8C55", "#BD7B00", "#7653B7", "#64748B"]
    headers = ["Aliases", "Leagues", "Seasons", "Competitions", "Terminal groups"]

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth">',
        '<path d="M0,0 L0,6 L9,3 z" fill="#5B6472" />',
        "</marker>",
        "</defs>",
        '<rect width="100%" height="100%" fill="#FFFFFF"/>',
        f'<text x="{width/2}" y="34" text-anchor="middle" font-size="23" font-weight="700" fill="#111827">'
        "Wikipedia Clickstream: compact connected navigation subgraph</text>",
        f'<text x="{width/2}" y="60" text-anchor="middle" font-size="13" fill="#5B6472">'
        "Layer 4 leaves are grouped by their layer-3 parent to keep the layout balanced</text>",
    ]

    for col, layer in enumerate(layers):
        x = margin_x + col * (node_w + col_gap) + node_w / 2
        parts.append(
            f'<text x="{x}" y="90" text-anchor="middle" font-size="14" font-weight="700" fill="#374151">'
            f"{html.escape(headers[layer])}</text>"
        )

    for left, right in compact_edges:
        x1, y1 = positions[left]
        x2, y2 = positions[right]
        parts.append(
            f'<line x1="{x1 + node_w}" y1="{y1 + node_h / 2}" x2="{x2}" y2="{y2 + node_h / 2}" '
            f'stroke="#5B6472" stroke-width="1.7" marker-end="url(#arrow)" />'
        )

    for layer in layers:
        for item in nodes_by_layer[layer]:
            x, y = positions[item]
            if isinstance(item, tuple) and len(item) == 2 and item[0] == "group":
                parent = item[1]
                label = group_label(parent, terminal_groups[parent], rows)
                tag = f"{len(terminal_groups[parent])} pages"
            else:
                label = node_label(item, rows)
                tag = f"L{item[0]}:{item[1]}"
            parts.append(
                f'<rect x="{x}" y="{y}" width="{node_w}" height="{node_h}" rx="7" '
                f'fill="{colors[layer]}" stroke="{strokes[layer]}" stroke-width="1.5" />'
            )
            parts.append(svg_text(wrap(label, width=29, limit=6), x + node_w / 2, y + node_h / 2 + 4))
            parts.append(f'<text x="{x + 8}" y="{y + 16}" font-size="10" fill="#6B7280">{html.escape(tag)}</text>')

    parts.append("</svg>")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(parts), encoding="utf-8")
    print(OUT)


if __name__ == "__main__":
    main()
