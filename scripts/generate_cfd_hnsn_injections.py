"""Generate HNSN-paper injection grids on an unchanged CFD background.

This reconstructs the published protocol, not the unavailable original code.
Underspecified choices are recorded in protocol.json before any cases are made.
No solver or label-dependent parameter selection is involved.
"""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import random
import statistics

ROOT = Path(__file__).resolve().parents[1]
GROUP_COUNTS = {'single_target': 110, 'multi_target_fixed': 396,
                'multi_target_random': 500}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write('\n')


def specifications():
    for k in [1, 2, 4, 6, 8, 10, 12, 14, 16, 18]:
        for percent in range(50, 101, 5):
            yield dict(case_id=f'single_k{k:02d}_mu{percent:03d}',
                       group='single_target', sizes=[1, k, 1],
                       mean=percent / 100, std=0.1)
    for u in range(1, 7):
        for w in range(1, 7):
            for percent in range(50, 101, 5):
                yield dict(case_id=f'multi_u{u}_w{w}_weight{percent:03d}',
                           group='multi_target_fixed', sizes=[u, 1, w],
                           fixed_weight=percent / 100)
    for percent in range(70, 91, 5):
        for repetition in range(100):
            yield dict(case_id=f'multi_mu{percent:03d}_rep{repetition:03d}',
                       group='multi_target_random', mean=percent / 100,
                       std=0.1, repetition=repetition)


def make_pattern(spec, seed, inflow):
    case_seed = int.from_bytes(hashlib.sha256(
        f'{seed}:{spec["case_id"]}'.encode()).digest()[:8], 'big')
    rng = random.Random(case_seed)
    sizes = spec.get('sizes')
    if sizes is None:
        sizes = [rng.randint(1, 6), 1, rng.randint(1, 6)]
    weights = []
    rejections = 0
    for _ in range(sizes[1]):
        if 'fixed_weight' in spec:
            weights.append(spec['fixed_weight'])
        else:
            while True:
                value = rng.gauss(spec['mean'], spec['std'])
                if 0 < value <= 1:
                    weights.append(value)
                    break
                rejections += 1
    # Each intermediary gets the same total inflow. Amounts, not labels,
    # determine its weight through o_v / (i_v + b_v), with b_v = 0.
    edges = []
    for v, weight in enumerate(weights):
        for u in range(sizes[0]):
            edges.append((0, u, v, inflow / sizes[0]))
        for w in range(sizes[2]):
            edges.append((1, v, w, inflow * weight / sizes[2]))
    assert all(math.isfinite(a) and a > 0 for _, _, _, a in edges)
    return dict(**spec, pattern_sizes=sizes, middle_weights=weights,
                case_seed=case_seed, rejected_weight_draws=rejections,
                local_weighted_edges=edges)


def load_background(dataset, exported):
    path = dataset / 'graph_ndrs_local.txt'
    manifest = json.loads((dataset / 'manifest.json').read_text())
    assert digest(path) == manifest['graph_sha256']
    assert digest(exported / 'graph_bankClean') == manifest['reference_output_sha256']
    with path.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 3
        sizes = [int(next(f)) for _ in range(3)]
        count = int(next(f))
        weight_lines = [[next(f) for _ in range(n)] for n in sizes]
        edge_text = f.read()
    edges = [tuple(map(int, line.split())) for line in edge_text.splitlines()]
    assert len(edges) == len(set(edges)) == count
    maps = [{} for _ in range(3)]
    with (dataset / 'reference_node_mapping.csv').open() as f:
        for r in csv.DictReader(f):
            maps[int(r['layer'])][int(r['reference_id'])] = int(r['ndrs_local_id'])
    amounts = []
    money_in = [0.0] * sizes[1]
    weighted_text = []
    for layer in range(2):
        buffer = io.StringIO()
        with (exported / f'fs{layer + 1}.csv').open() as f:
            for u, v, amount in csv.reader(f):
                u, v = maps[layer][int(u)], maps[layer + 1][int(v)]
                a = float(amount)
                assert math.isfinite(a) and a > 0
                amounts.append((layer, u, v, a))
                buffer.write(f'{u},{v},{amount}\n')
                if layer == 0:
                    money_in[v] += a
        weighted_text.append(buffer.getvalue())
    assert len(amounts) == count
    assert {(l, u, v) for l, u, v, _ in amounts} == set(edges)
    assert all(x > 0 for x in money_in)
    # Validate the fixed background once. Each output preserves it verbatim.
    prev, nxt = [set() for _ in sizes], [set() for _ in sizes]
    for l, u, v in edges:
        assert 0 <= l < 2 and 0 <= u < sizes[l] and 0 <= v < sizes[l + 1]
        nxt[l].add(u)
        prev[l + 1].add(v)
    assert len(nxt[0]) == sizes[0] and len(prev[2]) == sizes[2]
    assert len(prev[1] & nxt[1]) == sizes[1]
    return dict(sizes=sizes, count=count, weight_lines=weight_lines,
                edge_text=edge_text, weighted_text=weighted_text,
                injection_inflow=statistics.median(money_in),
                graph_sha256=digest(path))


def write_case(root, pattern, bg):
    directory = root / pattern['group'] / pattern['case_id']
    directory.mkdir(parents=True, exist_ok=False)
    additions = pattern['pattern_sizes']
    sizes = [a + b for a, b in zip(bg['sizes'], additions)]
    new_edges = [(l, u + bg['sizes'][l], v + bg['sizes'][l + 1], a)
                 for l, u, v, a in pattern['local_weighted_edges']]
    graph = directory / 'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n3\n' + ''.join(f'{n}\n' for n in sizes))
        f.write(f'{bg["count"] + len(new_edges)}\n')
        for layer in range(3):
            f.writelines(bg['weight_lines'][layer])
            values = pattern['middle_weights'] if layer == 1 else [0.0] * additions[layer]
            f.writelines(f'{w:.17g}\n' for w in values)
        f.write(bg['edge_text'])
        for l, u, v, _ in new_edges:
            f.write(f'{l} {u} {v}\n')
    for layer in range(2):
        with (directory / f'fs{layer + 1}.csv').open('x') as f:
            f.write(bg['weighted_text'][layer])
            for l, u, v, a in new_edges:
                if l == layer:
                    f.write(f'{u},{v},{a:.17g}\n')
    labels = dict(
        meaning='1 = member of the synthetic injected pattern; background is not injected, not verified legitimate',
        injected_nodes=[[l, v] for l in range(3)
                        for v in range(bg['sizes'][l], sizes[l])],
        injected_edges=[[l, u, v] for l, u, v, _ in new_edges],
        intermediary_nodes=[[1, v] for v in range(bg['sizes'][1], sizes[1])],
        initial_balances=[0.0] * additions[1],
        available_to_solvers=False)
    save(directory / 'labels.json', labels)
    metadata = {k: v for k, v in pattern.items() if k != 'local_weighted_edges'}
    metadata.update(total_nodes=sum(sizes), total_edges=bg['count'] + len(new_edges),
                    layer_sizes=sizes, injected_nodes=sum(additions),
                    injected_edges=len(new_edges),
                    complete_paths_in_injection=math.prod(additions),
                    total_inflow_per_intermediary=bg['injection_inflow'],
                    graph_sha256=digest(graph),
                    weighted_input_sha256=[digest(directory / f'fs{i}.csv') for i in [1, 2]])
    save(directory / 'manifest.json', metadata)
    return dict(case_id=pattern['case_id'], group=pattern['group'],
                path=str(directory.relative_to(root)),
                injected_nodes=sum(additions), injected_edges=len(new_edges),
                total_nodes=sum(sizes), total_edges=metadata['total_edges'],
                graph_sha256=metadata['graph_sha256'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, default=ROOT / 'datasets_preprocessed/CFD')
    parser.add_argument('--exported', type=Path, default=ROOT / 'build/flowscope_cfd_20261103')
    parser.add_argument('--seed', type=int, default=20261103)
    args = parser.parse_args()
    bg = load_background(args.dataset, args.exported)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    source = Path('/mnt/workspace/ling/HNSN_latex/journal_for_proofread.tex')
    protocol = dict(
        status='reconstruction from HNSN paper, not original injection implementation',
        paper_source=str(source), paper_sha256=digest(source),
        paper_lines='2566-2587; pattern topology is given by the preceding TikZ figure',
        generator=str(Path(__file__).resolve()), generator_sha256=digest(Path(__file__)),
        seed=args.seed, expected_group_counts=GROUP_COUNTS, expected_cases=1006,
        background=str(args.dataset.resolve()), background_graph_sha256=bg['graph_sha256'],
        background_layer_sizes=bg['sizes'], background_edges=bg['count'],
        weighted_export_source=str(args.exported.resolve()),
        weighted_export_sha256=[digest(args.exported / f'fs{i}.csv') for i in [1, 2]],
        paper_defined=dict(
            single_target='1 source -> k intermediaries -> 1 shared target; k in {1,2,4,6,...,18}; mu in {0.50,0.55,...,1.00}; sigma=0.1; 0<w<=1',
            multi_target_fixed='u sources -> 1 intermediary -> t targets; u,t in {1,...,6}; w in {0.50,0.55,...,1.00}',
            multi_target_random='100 patterns for each mu in {0.70,0.75,...,0.90}; u,t independently uniform integers 1..6; sigma=0.1; 0<w<=1',
            intermediary_initial_balance=0,
            weight_formula='o_v / (i_v + b_v)'),
        explicit_reconstruction_choices=dict(
            insertion='one fresh disjoint pattern per full background copy; no added links to background and no deleted background records',
            endpoints='shared source/target nodes in the injected topology, as in the HNSN pattern figure; do not split these into per-transaction copies',
            truncation='rejection sampling from the stated normal distribution until 0<w<=1; mu is pre-truncation mean',
            random_seed='independent deterministic seed derived from master seed and case ID via SHA256',
            inflow='same inflow per injected intermediary: median incoming amount over the 1496 retained CFD middle accounts, computed from the reference weighted export',
            inflow_value=bg['injection_inflow'],
            edge_amounts='divide inflow equally over incoming edges; outgoing total=w*inflow, divided equally over outgoing edges',
            monetary_units='original CFD amount units; synthetic fractional values are not rounded to cents',
            ndrs_adaptation='keep all three layers even for single-target; endpoint weights zero; use NDRS objective and path constraint, not HNSN objective',
            background_weights='preserve original emitted CFD weights exactly; do not recompute or clip',
            labels='evaluation-only separate files; labels indicate synthetic membership, not verified fraud/legitimacy of original CFD',
            evaluation='no solver run and no detection criterion chosen in this generation step; do not infer detection from membership alone'),
        amounts_warning='The paper does not specify the absolute injected amount scale; this declared choice can affect FlowScope, so its results must not be presented as an exact reproduction of HNSN FlowScope results.')
    save(output / 'protocol.json', protocol)
    rows = []
    for spec in specifications():
        pattern = make_pattern(spec, args.seed, bg['injection_inflow'])
        rows.append(write_case(output, pattern, bg))
        if len(rows) % 50 == 0:
            print(f'Generated {len(rows)}/1006', flush=True)
    assert len(rows) == 1006
    with (output / 'index.csv').open('x', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    assert digest(args.dataset / 'graph_ndrs_local.txt') == bg['graph_sha256']
    save(output / 'generation_summary.json', dict(cases=len(rows), group_counts={
        group: sum(r['group'] == group for r in rows) for group in GROUP_COUNTS},
        original_graph_unchanged=True, solver_runs=0,
        independent_validation='pending; run verify_cfd_hnsn_injections.py'))
    print(f'Generated {len(rows)} cases in {output}', flush=True)


if __name__ == '__main__':
    main()
