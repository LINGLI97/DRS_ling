#!/usr/bin/env python3
"""Mine strongly interpretable Wikipedia Clickstream paths.

The miner scans the local Wikipedia clickstream graph once, keeps a beam of
high-weight partial paths, then audits each full click path for semantic
coherence. A candidate is accepted only when the page titles make an obvious
navigation story: adjacent pages share meaningful title words and the whole
path has a recurring theme. Rejected candidates are discarded from the final
case and recorded for audit.
"""

from __future__ import annotations

import argparse
import csv
import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple


ROOT = Path(__file__).resolve().parents[1]
GRAPH = ROOT / "datasets/Wikipedia_Clickstream/processed/clickstream_k5_knb_clicks_ndrs_local.txt"
MAPPING = [ROOT / f"datasets/Wikipedia_Clickstream/mapping/clickstream_layer{i}.csv" for i in range(5)]
OUT_DIR = ROOT / "results/iterative_packing/Wikipedia_Clickstream_strong_interpretable_m3"

STOP = {
    "about", "after", "album", "american", "and", "article", "articles",
    "best", "british", "category", "disambiguation", "edit", "english",
    "episode", "film", "films", "first", "from", "have", "history", "into",
    "list", "lists", "main", "more", "music", "other", "page", "pages",
    "people", "redirect", "references", "related", "series", "song", "songs",
    "that", "the", "their", "this", "through", "with", "world", "year",
}

ALIASES = {
    "epl": {"premier", "league"},
}

GENERIC_TITLE_PATTERNS = [
    re.compile(r"^list of ", re.I),
    re.compile(r"\(disambiguation\)", re.I),
    re.compile(r"^index of ", re.I),
    re.compile(r"^outline of ", re.I),
]

PathNode = Tuple[int, int]
Candidate = Tuple[float, List[PathNode]]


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


def prune_state(state: Dict[int, List[Tuple[float, List[PathNode]]]], beam: int):
    total = sum(len(paths) for paths in state.values())
    if total <= beam:
        return state
    keep = sorted(
        ((score, path[-1][1], path) for paths in state.values() for score, path in paths),
        key=lambda item: item[0],
        reverse=True,
    )[:beam]
    pruned: Dict[int, List[Tuple[float, List[PathNode]]]] = {}
    for score, local, path in keep:
        pruned.setdefault(local, []).append((score, path))
    return pruned


def add_state(
    state: Dict[int, List[Tuple[float, List[PathNode]]]],
    dst: int,
    score: float,
    path: List[PathNode],
    per_node: int,
):
    paths = state.setdefault(dst, [])
    path_key = tuple(path)
    if any(tuple(existing_path) == path_key for _, existing_path in paths):
        return
    paths.append((score, path))
    paths.sort(key=lambda item: item[0], reverse=True)
    del paths[per_node:]


def collect_candidates(beam: int, final_keep: int, per_node: int) -> List[Candidate]:
    sizes, weights, edge_pos = read_weights_and_edge_pos()
    allowed = [min(size, mapping_count(path)) for size, path in zip(sizes, MAPPING)]

    best: List[Dict[int, List[Tuple[float, List[PathNode]]]]] = [dict() for _ in sizes]
    for local in range(allowed[0]):
        best[0][local] = [(math.log1p(max(0.0, weights[0][local])), [(0, local)])]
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
            prev_paths = best[layer].get(src)
            if not prev_paths:
                continue
            for prev_score, prev_path in prev_paths:
                score = prev_score + math.log1p(max(0.0, weights[layer + 1][dst]))
                add_state(best[layer + 1], dst, score, prev_path + [(layer + 1, dst)], per_node)
        best[current_layer + 1] = prune_state(best[current_layer + 1], beam)

    final_paths = [item for paths in best[-1].values() for item in paths]
    return sorted(final_paths, key=lambda x: x[0], reverse=True)[:final_keep]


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


def load_rows_for_candidates(candidates: Sequence[Candidate]):
    wanted = {layer: set() for layer in range(len(MAPPING))}
    for _, path in candidates:
        for layer, local in path:
            wanted[layer].add(local)
    return {
        layer: load_layer_rows(mapping_path, wanted[layer])
        for layer, mapping_path in enumerate(MAPPING)
    }


def load_rows_for_nodes(nodes: Iterable[PathNode]):
    wanted = {layer: set() for layer in range(len(MAPPING))}
    for layer, local in nodes:
        wanted[layer].add(local)
    return {
        layer: load_layer_rows(mapping_path, wanted[layer])
        for layer, mapping_path in enumerate(MAPPING)
    }


def merge_rows(base, extra):
    for layer, rows in extra.items():
        base.setdefault(layer, {}).update(rows)
    return base


def clean_title(title: str) -> str:
    title = title.strip().strip('"')
    title = title.replace("_", " ")
    title = title.replace('\\"', '"')
    title = re.sub(r"\s+", " ", title)
    return title.strip()


def words(title: str) -> set[str]:
    title = clean_title(title)
    title = re.sub(r"\([^)]*\)", " ", title)
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9]+", title.lower())
    return {
        token
        for token in tokens
        if len(token) >= 4 and token not in STOP and not token.isdigit()
    }


def alias_words(title: str) -> set[str]:
    normalized = re.sub(r"[^a-z0-9]+", "", clean_title(title).lower())
    return ALIASES.get(normalized, set())


def is_generic(title: str) -> bool:
    clean = clean_title(title)
    return any(pattern.search(clean) for pattern in GENERIC_TITLE_PATTERNS)


def connected_components(items: Iterable[set[str]]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for item in items:
        counts.update(item)
    return counts


def edge_support(left_title: str, right_title: str, left_words: set[str], right_words: set[str]):
    overlap = left_words & right_words
    if overlap:
        return True, f"shared words {sorted(overlap)}"

    left_alias = alias_words(left_title)
    right_alias = alias_words(right_title)
    if left_alias and left_alias <= right_words:
        return True, f"alias `{clean_title(left_title)}` expands to {sorted(left_alias)}"
    if right_alias and right_alias <= left_words:
        return True, f"alias `{clean_title(right_title)}` expands to {sorted(right_alias)}"

    left_norm = re.sub(r"[^a-z0-9]+", "", clean_title(left_title).lower())
    right_norm = re.sub(r"[^a-z0-9]+", "", clean_title(right_title).lower())
    if len(left_norm) >= 6 and len(right_norm) >= 6 and (left_norm in right_norm or right_norm in left_norm):
        return True, "one cleaned title contains the other"

    return False, "no direct title support"


def validate_path(path: Sequence[PathNode], rows) -> Tuple[bool, str, List[Dict[str, str]]]:
    desc = []
    titles = []
    token_sets = []
    for layer, local in path:
        row = rows.get(layer, {}).get(local, {})
        title = clean_title(row.get("title", ""))
        if not title:
            return False, f"missing mapped title at layer {layer}, local {local}", desc
        desc.append({
            "layer": str(layer),
            "local_id": str(local),
            "title": title,
            "strength": row.get("strength", ""),
            "role": row.get("role", ""),
        })
        titles.append(title)
        token_sets.append(words(title))

    generic_titles = [title for title in titles if is_generic(title)]
    if generic_titles:
        return False, f"generic/list/disambiguation page in path: {generic_titles}", desc

    edge_reasons = [
        edge_support(titles[i], titles[i + 1], token_sets[i], token_sets[i + 1])
        for i in range(len(token_sets) - 1)
    ]
    theme_counts = connected_components(token_sets)
    recurring_theme = sorted(token for token, count in theme_counts.items() if count >= 3)

    if all(ok for ok, _ in edge_reasons) and recurring_theme:
        return (
            True,
            f"each click step has direct title support={[reason for _, reason in edge_reasons]}; recurring theme words={recurring_theme}",
            desc,
        )

    if all(ok for ok, _ in edge_reasons):
        return True, f"each click step has direct title support={[reason for _, reason in edge_reasons]}", desc

    return (
        False,
        f"weak title coherence: edge support={edge_reasons}, recurring theme={recurring_theme}",
        desc,
    )


def find_edges(paths: Sequence[Sequence[PathNode]]):
    edges = []
    for path in paths:
        edges.extend((path[i][0], path[i][1], path[i + 1][1]) for i in range(len(path) - 1))
    return sorted(set(edges))


def row_title(rows, node: PathNode) -> str:
    return clean_title(rows.get(node[0], {}).get(node[1], {}).get("title", ""))


def edge_is_explainable(rows, left: PathNode, right: PathNode):
    left_title = row_title(rows, left)
    right_title = row_title(rows, right)
    if not left_title or not right_title or is_generic(left_title) or is_generic(right_title):
        return False, "missing/generic title"
    ok, reason = edge_support(left_title, right_title, words(left_title), words(right_title))
    return ok, reason


def augment_connected_subgraph(
    union_nodes: set[PathNode],
    rows,
    min_per_layer: int,
    max_rounds: int = 8,
):
    sizes, weights, edge_pos = read_weights_and_edge_pos()
    edges: set[Tuple[int, int, int]] = set()
    augment_records = []

    for _ in range(max_rounds):
        counts = Counter(layer for layer, _ in union_nodes)
        if all(counts[layer] >= min_per_layer for layer in range(len(MAPPING))):
            break

        candidates = []
        with GRAPH.open() as f:
            f.seek(edge_pos)
            for line in f:
                parts = line.split()
                if len(parts) != 3:
                    continue
                layer, src, dst = map(int, parts)
                left = (layer, src)
                right = (layer + 1, dst)
                if right in union_nodes and left not in union_nodes and counts[layer] < min_per_layer:
                    candidates.append((weights[layer][src], left, right, (layer, src, dst)))
                if left in union_nodes and right not in union_nodes and counts[layer + 1] < min_per_layer:
                    candidates.append((weights[layer + 1][dst], right, left, (layer, src, dst)))

        if not candidates:
            break

        candidate_nodes = {new for _, new, _, _ in candidates}
        merge_rows(rows, load_rows_for_nodes(candidate_nodes))
        added_this_round = False
        for _, new_node, anchor, edge in sorted(candidates, key=lambda item: item[0], reverse=True):
            counts = Counter(layer for layer, _ in union_nodes)
            if counts[new_node[0]] >= min_per_layer or new_node in union_nodes:
                continue
            left = (edge[0], edge[1])
            right = (edge[0] + 1, edge[2])
            ok, reason = edge_is_explainable(rows, left, right)
            if not ok:
                continue
            union_nodes.add(new_node)
            edges.add(edge)
            augment_records.append((new_node, anchor, edge, reason))
            added_this_round = True
            if all(Counter(layer for layer, _ in union_nodes)[layer] >= min_per_layer for layer in range(len(MAPPING))):
                break
        if not added_this_round:
            break

    return union_nodes, edges, augment_records, rows


def write_report(
    out_dir: Path,
    candidates: Sequence[Candidate],
    accepted,
    rejected,
    min_per_layer: int,
    final_nodes: set[PathNode],
    final_edges: set[Tuple[int, int, int]],
    augment_records,
    rows,
):
    path_edges = set(find_edges([path for _, path, _, _ in accepted]))
    edges = sorted(path_edges | final_edges)
    nodes = sorted(final_nodes)
    layer_counts = Counter(layer for layer, _ in nodes)

    md = []
    md.append("# Wikipedia Clickstream Strongly Interpretable Case Study")
    md.append("")
    md.append("- Source: one-pass beam mining on local Wikipedia Clickstream graph")
    md.append("- Acceptance rule: page-title sequence must have obvious semantic continuity")
    md.append("- Connectivity rule: after the seed path, every accepted path must overlap the existing union and add at least one new node")
    md.append("- Subgraph expansion rule: if a layer is still short, add only adjacent real edges whose endpoint titles directly explain the click")
    md.append("- Rejection behavior: failed or disconnected candidates are discarded, then mining continues through the ranked candidate list")
    md.append(f"- Candidate paths checked: `{len(candidates)}`")
    md.append(f"- Accepted paths: `{len(accepted)}`")
    md.append(f"- Rejected candidates before success: `{len(rejected)}`")
    md.append(f"- Min nodes per layer target: `{min_per_layer}`")
    md.append(f"- Layer counts: `{dict(layer_counts)}`")
    md.append(f"- Nodes: `{len(nodes)}`")
    md.append(f"- Edges: `{len(edges)}`")
    md.append("")
    md.append("## Accepted paths")
    for idx, (score, path, reason, desc) in enumerate(accepted, 1):
        md.append("")
        md.append(f"### Path {idx}")
        md.append(f"- Score: `{score:.4f}`")
        md.append(f"- Local path: `{path}`")
        md.append(f"- Why accepted: {reason}")
        md.append("")
        md.append("| layer | local_id | title | strength | role |")
        md.append("|---:|---:|---|---:|---|")
        for row in desc:
            md.append(f"| {row['layer']} | {row['local_id']} | `{row['title']}` | {row['strength']} | {row['role']} |")
    md.append("")
    md.append("## Edges")
    for edge in edges:
        md.append(f"- `{edge}`")
    md.append("")
    md.append("## Connected Subgraph Nodes")
    md.append("")
    md.append("| layer | local_id | title | strength | role |")
    md.append("|---:|---:|---|---:|---|")
    for node in nodes:
        row = rows.get(node[0], {}).get(node[1], {})
        md.append(f"| {node[0]} | {node[1]} | `{clean_title(row.get('title', ''))}` | {row.get('strength', '')} | {row.get('role', '')} |")
    md.append("")
    md.append("## Augmenting connected edges")
    for new_node, anchor, edge, reason in augment_records:
        md.append(f"- added `{new_node}` via edge `{edge}` anchored at `{anchor}`: {reason}")
    md.append("")
    md.append("## Rejected examples")
    for score, path, reason, desc in rejected[:40]:
        titles = " -> ".join(row["title"] for row in desc)
        md.append(f"- score `{score:.4f}`, path `{path}`: {reason}; titles=`{titles}`")

    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "case_study_zh.md"
    report.write_text("\n".join(md), encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--beam", type=int, default=50000)
    ap.add_argument("--final-keep", type=int, default=5000)
    ap.add_argument("--per-node", type=int, default=8)
    ap.add_argument("--min-per-layer", type=int, default=3)
    ap.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = ap.parse_args()

    candidates = collect_candidates(args.beam, args.final_keep, args.per_node)
    rows = load_rows_for_candidates(candidates)
    accepted = []
    rejected = []
    union_nodes = set()

    for score, path in candidates:
        ok, reason, desc = validate_path(path, rows)
        if not ok:
            rejected.append((score, path, reason, desc))
            continue

        path_nodes = set(path)
        if union_nodes:
            overlap = path_nodes & union_nodes
            new_nodes = path_nodes - union_nodes
            if not overlap:
                rejected.append((score, path, "passes title audit but is disconnected from accepted union", desc))
                continue
            if not new_nodes:
                rejected.append((score, path, "passes title audit but adds no new node to accepted union", desc))
                continue

        accepted.append((score, path, reason, desc))
        union_nodes.update(path)
        counts = Counter(layer for layer, _ in union_nodes)
        if all(counts[layer] >= args.min_per_layer for layer in range(len(MAPPING))):
            break

    final_nodes = set(union_nodes)
    path_edges = set(find_edges([path for _, path, _, _ in accepted]))
    final_nodes, augmented_edges, augment_records, rows = augment_connected_subgraph(
        final_nodes,
        rows,
        args.min_per_layer,
    )
    report = write_report(
        args.out_dir,
        candidates,
        accepted,
        rejected,
        args.min_per_layer,
        final_nodes,
        path_edges | augmented_edges,
        augment_records,
        rows,
    )
    print(report)


if __name__ == "__main__":
    main()
