#!/usr/bin/env python3
"""Mine strongly interpretable DBLP paths with one graph scan.

The miner keeps a beam of high-scoring partial paths, collects many final
topic-author-paper-venue candidates, then rejects candidates whose topic is
not supported by the paper title or venue. Accepted paths are required to be
node-disjoint so the final case has at least 3 nodes per layer.
"""

from __future__ import annotations

import csv
import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "datasets/dblp/processed/dblp_4layer_topic_knb_drs_local.txt"
MAP_TOPIC = ROOT / "datasets/dblp/mapping/topic_layer0_topics_knb.csv"
MAP_AUTHOR = ROOT / "datasets/dblp/mapping/topic_layer1_authors_knb.csv"
MAP_PAPER = ROOT / "datasets/dblp/mapping/topic_layer2_papers_knb.csv"
MAP_VENUE = ROOT / "datasets/dblp/mapping/topic_layer3_venues_knb.csv"
PAPER_DETAILS = ROOT / "datasets/dblp/mapping/layer1_papers.csv"
OUT_DIR = ROOT / "results/iterative_packing/DBLP_strong_interpretable_m3"

STOP = {
    "about", "after", "also", "among", "analysis", "and", "approach", "based",
    "between", "data", "design", "from", "into", "method", "model", "models",
    "novel", "over", "paper", "problem", "problems", "study", "system",
    "systems", "that", "their", "this", "through", "using", "with",
}


def read_weights_and_edge_pos():
    with GRAPH.open() as f:
        f.readline()
        layers = int(f.readline())
        first = f.readline().split()
        sizes = [int(x) for x in first] if len(first) == layers else [int(first[0])] + [int(f.readline()) for _ in range(layers - 1)]
        f.readline()
        weights = []
        for size in sizes:
            vals = []
            while len(vals) < size:
                vals.extend(float(x) for x in f.readline().split())
            weights.append(vals[:size])
        edge_pos = f.tell()
    return sizes, weights, edge_pos


def mapping_count(path: Path) -> int:
    with path.open(encoding="utf-8", errors="replace") as f:
        return sum(1 for _ in f) - 1


def prune_state(state: Dict[int, Tuple[float, List[Tuple[int, int]]]], beam: int):
    if len(state) <= beam:
        return state
    return dict(sorted(state.items(), key=lambda kv: kv[1][0], reverse=True)[:beam])


def collect_candidates(beam=20000, final_keep=500):
    sizes, weights, edge_pos = read_weights_and_edge_pos()
    allowed = [
        min(sizes[0], mapping_count(MAP_TOPIC)),
        min(sizes[1], mapping_count(MAP_AUTHOR)),
        min(sizes[2], mapping_count(MAP_PAPER)),
        min(sizes[3], mapping_count(MAP_VENUE)),
    ]

    best: List[Dict[int, Tuple[float, List[Tuple[int, int]]]]] = [dict() for _ in sizes]
    for local in range(allowed[0]):
        best[0][local] = (math.log1p(max(0.0, weights[0][local])), [(0, local)])
    best[0] = prune_state(best[0], beam)

    current_layer = 0
    with GRAPH.open() as f:
        f.seek(edge_pos)
        for line in f:
            parts = line.split()
            if len(parts) != 3:
                continue
            layer, src, dst = map(int, parts)
            if layer != current_layer:
                best[current_layer + 1] = prune_state(best[current_layer + 1], beam)
                current_layer = layer
            if src >= allowed[layer] or dst >= allowed[layer + 1]:
                continue
            prev = best[layer].get(src)
            if prev is None:
                continue
            score = prev[0] + math.log1p(max(0.0, weights[layer + 1][dst]))
            cur = best[layer + 1].get(dst)
            if cur is None or score > cur[0]:
                best[layer + 1][dst] = (score, prev[1] + [(layer + 1, dst)])
        best[current_layer + 1] = prune_state(best[current_layer + 1], beam)

    return sorted(best[3].values(), key=lambda x: x[0], reverse=True)[:final_keep]


def load_layer_rows(path: Path, locals_: set[int]) -> Dict[int, Dict[str, str]]:
    rows = {}
    if not locals_:
        return rows
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            try:
                local = int(row["local_id"])
            except (KeyError, ValueError):
                continue
            if local in locals_:
                rows[local] = row
                if len(rows) == len(locals_):
                    break
    return rows


def load_rows_for_candidates(candidates):
    wanted = {0: set(), 1: set(), 2: set(), 3: set()}
    for _, path in candidates:
        for layer, local in path:
            wanted[layer].add(local)
    rows = {
        0: load_layer_rows(MAP_TOPIC, wanted[0]),
        1: load_layer_rows(MAP_AUTHOR, wanted[1]),
        2: load_layer_rows(MAP_PAPER, wanted[2]),
        3: load_layer_rows(MAP_VENUE, wanted[3]),
    }
    paper_ids = {row.get("paper_id", "") for row in rows[2].values()}
    details = {}
    with PAPER_DETAILS.open(newline="", encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            pid = row.get("paper_id", "")
            if pid in paper_ids:
                details[pid] = row
                if len(details) == len(paper_ids):
                    break
    return rows, details


def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-zA-Z][a-zA-Z0-9]+", text.lower()) if len(w) >= 4 and w not in STOP}


def validate_path(path, rows, details):
    topic_row = rows[0].get(path[0][1], {})
    author_row = rows[1].get(path[1][1], {})
    paper_row = rows[2].get(path[2][1], {})
    venue_row = rows[3].get(path[3][1], {})
    topic = topic_row.get("topic", "")
    author = author_row.get("name", "")
    paper_id = paper_row.get("paper_id", "")
    venue = venue_row.get("venue", "")
    title = details.get(paper_id, {}).get("title", "")
    if not all([topic, author, paper_id, venue, title]):
        return False, "missing mapped fields", (topic, author, paper_id, title, venue)
    tw = words(topic)
    title_w = words(title)
    venue_w = words(venue)
    overlap_title = tw & title_w
    overlap_venue = tw & venue_w
    if overlap_title:
        return True, f"topic words {sorted(overlap_title)} appear in paper title", (topic, author, paper_id, title, venue)
    if overlap_venue:
        return True, f"topic words {sorted(overlap_venue)} appear in venue", (topic, author, paper_id, title, venue)
    if tw and len(tw) <= 3 and tw <= (title_w | venue_w):
        return True, "topic phrase covered by title/venue", (topic, author, paper_id, title, venue)
    return False, f"topic '{topic}' not supported by title/venue", (topic, author, paper_id, title, venue)


def main():
    candidates = collect_candidates()
    rows, details = load_rows_for_candidates(candidates)
    accepted = []
    rejected = []
    used_nodes = set()

    for score, path in candidates:
        if any(node in used_nodes for node in path):
            continue
        ok, reason, desc = validate_path(path, rows, details)
        if ok:
            accepted.append((score, path, reason, desc))
            used_nodes.update(path)
            if len(accepted) == 3:
                break
        else:
            rejected.append((score, path, reason, desc))

    nodes = sorted(set(node for _, path, _, _ in accepted for node in path))
    edges = []
    for _, path, _, _ in accepted:
        edges.extend((path[i][0], path[i][1], path[i + 1][1]) for i in range(3))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    md = []
    md.append("# DBLP Strongly Interpretable Case Study")
    md.append("")
    md.append("- Source: one-pass beam mining on local DBLP graph")
    md.append("- Acceptance rule: topic words must appear in paper title or venue")
    md.append(f"- Candidate paths checked: `{len(candidates)}`")
    md.append(f"- Accepted paths: `{len(accepted)}`")
    md.append(f"- Rejected non-overlapping candidates before success: `{len(rejected)}`")
    md.append(f"- Layer counts: `{dict(Counter(layer for layer, _ in nodes))}`")
    md.append(f"- Nodes: `{len(nodes)}`")
    md.append(f"- Edges: `{len(edges)}`")
    md.append("")
    md.append("## Accepted paths")
    for idx, (score, path, reason, desc) in enumerate(accepted, 1):
        topic, author, paper_id, title, venue = desc
        md.append("")
        md.append(f"### Path {idx}")
        md.append(f"- Score: `{score:.4f}`")
        md.append(f"- Local path: `{path}`")
        md.append(f"- Topic: `{topic}`")
        md.append(f"- Author: `{author}`")
        md.append(f"- Paper: `{title}` (`{paper_id}`)")
        md.append(f"- Venue: `{venue}`")
        md.append(f"- Why accepted: {reason}")
    md.append("")
    md.append("## Edges")
    for edge in edges:
        md.append(f"- `{edge}`")
    md.append("")
    md.append("## Rejected examples")
    for score, path, reason, desc in rejected[:20]:
        topic, _, _, title, venue = desc
        md.append(f"- score `{score:.4f}`, path `{path}`: {reason}; title=`{title}`, venue=`{venue}`")
    out = OUT_DIR / "case_study_zh.md"
    out.write_text("\n".join(md), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
