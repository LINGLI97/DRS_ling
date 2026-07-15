#!/usr/bin/env python3
"""Render all multi-node case visualizations together into one PDF.

This avoids external SVG/PDF dependencies by writing a simple vector PDF
directly. It reuses the case definitions and mapping logic from
visualize_multinode_cases.py.
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from visualize_multinode_cases import CASES, extract_edges, load_rows, node_label, wrap_lines


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/iterative_packing/visualizations/all_case_studies.pdf"


def pdf_escape(text: str) -> str:
    text = text.encode("latin-1", errors="replace").decode("latin-1")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def text_cmd(x: float, y: float, text: str, size: int = 10, align: str = "center") -> str:
    escaped = pdf_escape(text)
    if align == "center":
        return f"BT /F1 {size} Tf {x:.2f} {y:.2f} Td ({escaped}) Tj ET\n"
    return f"BT /F1 {size} Tf {x:.2f} {y:.2f} Td ({escaped}) Tj ET\n"


def rect_cmd(x: float, y: float, w: float, h: float, fill: tuple[float, float, float], stroke: tuple[float, float, float]) -> str:
    fr, fg, fb = fill
    sr, sg, sb = stroke
    return (
        f"{fr:.3f} {fg:.3f} {fb:.3f} rg {sr:.3f} {sg:.3f} {sb:.3f} RG "
        f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re B\n"
    )


def line_cmd(x1: float, y1: float, x2: float, y2: float) -> str:
    return f"0.36 0.39 0.45 RG 1.0 w {x1:.2f} {y1:.2f} m {x2:.2f} {y2:.2f} l S\n"


def draw_wrapped_text(x: float, y: float, lines: list[str], size: int = 8, line_h: float = 10.5) -> str:
    out = []
    start = y + (len(lines) - 1) * line_h / 2
    for i, line in enumerate(lines):
        # Approximate centering for Helvetica.
        safe = line.encode("latin-1", errors="replace").decode("latin-1")
        tx = x - len(safe) * size * 0.24
        out.append(text_cmd(tx, start - i * line_h, safe, size, align="left"))
    return "".join(out)


def panel_content(dataset: str, cfg: dict, ox: float, oy: float, pw: float, ph: float) -> str:
    edges = extract_edges(cfg["case_file"])
    nodes = sorted(set((layer, src) for layer, src, _ in edges) | set((layer + 1, dst) for layer, _, dst in edges))
    rows = load_rows(cfg["mapping"], nodes)
    layers = sorted(set(layer for layer, _ in nodes))
    by_layer = defaultdict(list)
    for layer, local in nodes:
        by_layer[layer].append(local)
    for layer in by_layer:
        by_layer[layer].sort()

    node_w = min(150, (pw - 60) / max(1, len(layers)) - 18)
    node_h = 58
    left = ox + 28
    top = oy + ph - 58
    usable_h = ph - 100
    col_gap = (pw - 56 - node_w * len(layers)) / max(1, len(layers) - 1)
    positions = {}

    out = []
    out.append(rect_cmd(ox, oy, pw, ph, (1, 1, 1), (0.78, 0.80, 0.84)))
    out.append(text_cmd(ox + 18, oy + ph - 24, cfg["title"], 13, align="left"))
    out.append(text_cmd(ox + 18, oy + ph - 40, f"{dataset}: {len(nodes)} nodes / {len(edges)} edges", 9, align="left"))

    colors = [
        ((0.914, 0.949, 1.000), (0.251, 0.471, 0.753)),
        ((0.918, 0.969, 0.918), (0.235, 0.549, 0.333)),
        ((1.000, 0.957, 0.847), (0.741, 0.482, 0.000)),
        ((0.957, 0.925, 1.000), (0.463, 0.325, 0.718)),
        ((0.992, 0.925, 0.925), (0.722, 0.290, 0.290)),
    ]

    for col, layer in enumerate(layers):
        x = left + col * (node_w + col_gap)
        header = cfg["layer_names"][layer] if layer < len(cfg["layer_names"]) else f"Layer {layer}"
        out.append(text_cmd(x + node_w * 0.12, oy + ph - 58, header, 8, align="left"))
        layer_nodes = by_layer[layer]
        if len(layer_nodes) == 1:
            ys = [oy + ph / 2 - node_h / 2]
        else:
            step = min(72, (usable_h - node_h) / max(1, len(layer_nodes) - 1))
            total = step * (len(layer_nodes) - 1)
            start_y = oy + 28 + (usable_h - total - node_h) / 2
            ys = [start_y + total - i * step for i in range(len(layer_nodes))]
        for local, y in zip(layer_nodes, ys):
            positions[(layer, local)] = (x, y)

    for layer, src, dst in edges:
        if (layer, src) not in positions or (layer + 1, dst) not in positions:
            continue
        x1, y1 = positions[(layer, src)]
        x2, y2 = positions[(layer + 1, dst)]
        out.append(line_cmd(x1 + node_w, y1 + node_h / 2, x2, y2 + node_h / 2))

    for layer, local in nodes:
        x, y = positions[(layer, local)]
        fill, stroke = colors[layer % len(colors)]
        out.append(rect_cmd(x, y, node_w, node_h, fill, stroke))
        label = node_label(dataset, layer, local, rows.get((layer, local), {}))
        lines = wrap_lines(label, width=20)
        out.append(draw_wrapped_text(x + node_w / 2, y + node_h / 2, lines, size=6 if len(lines) > 4 else 7))
        out.append(text_cmd(x + 4, y + node_h - 10, f"L{layer}:{local}", 6, align="left"))
    return "".join(out)


def make_pdf(content: str, width: float, height: float, out_path: Path) -> None:
    stream = content.encode("latin-1", errors="replace")
    objects = []
    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    objects.append("<< /Type /Pages /Kids [3 0 R] /Count 1 >>")
    objects.append(
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width:.2f} {height:.2f}] "
        f"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>"
    )
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream.decode('latin-1')}\nendstream")

    offsets = []
    pdf = bytearray(b"%PDF-1.4\n")
    for i, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{i} 0 obj\n{obj}\nendobj\n".encode("latin-1"))
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(pdf))


def main() -> None:
    page_w, page_h = 1800.0, 1500.0
    margin = 28.0
    gap = 22.0
    panel_w = (page_w - margin * 2 - gap) / 2
    panel_h = (page_h - margin * 2 - gap * 2) / 3
    order = ["CFD", "AML", "Patents", "Wikipedia_Clickstream", "XBlock-ETH", "DBLP"]
    content = []
    content.append("1 1 1 rg 0 0 1800 1500 re f\n")
    content.append(text_cmd(50, page_h - 30, "Multi-node real-dataset case studies", 18, align="left"))
    for idx, dataset in enumerate(order):
        row = idx // 2
        col = idx % 2
        ox = margin + col * (panel_w + gap)
        oy = page_h - margin - 44 - (row + 1) * panel_h - row * gap
        content.append(panel_content(dataset, CASES[dataset], ox, oy, panel_w, panel_h))
    make_pdf("".join(content), page_w, page_h, OUT)
    print(OUT)


if __name__ == "__main__":
    main()
