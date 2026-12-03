"""Reproducible account-role CFD graph; never overwrite an existing output."""
import argparse
import csv
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'datasets/CFD/lpetrocelli-czech-financial-dataset-real-anonymized-transactions'
OPERATIONS = {'PREVOD Z UCTU': (0, 'PRIJEM'), 'PREVOD NA UCET': (1, 'VYDAJ')}


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def core_and_context(nodes, edges):
    forward = {v for v in nodes if v[0] == 0}
    backward = {v for v in nodes if v[0] == 2}
    for layer in (0, 1):
        forward.update(v for u, v in edges if u[0] == layer and u in forward)
    for layer in (1, 0):
        backward.update(u for u, v in edges if u[0] == layer and v in backward)
    core = forward & backward
    keep = set(core)
    for u, v in edges:
        if u in core:
            keep.add(v)
        if v in core:
            keep.add(u)
    return core, keep


def structure(nodes, edges):
    adj = {v: set() for v in nodes}
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    pending = set(nodes)
    components = []
    while pending:
        stack = [pending.pop()]
        count = 0
        while stack:
            u = stack.pop()
            count += 1
            for v in adj[u]:
                if v in pending:
                    pending.remove(v)
                    stack.append(v)
        components.append(count)
    return dict(nodes=len(nodes), edges=len(edges),
                layer_sizes=[sum(v[0] == i for v in nodes) for i in range(3)],
                isolated=sum(not a for a in adj.values()), components=len(components),
                largest_component=max(components, default=0),
                max_degree=max(map(len, adj.values()), default=0),
                shared_external_nodes=sum(v[0] != 1 and len(adj[v]) > 1 for v in nodes))


def build(raw, amount_scale=None):
    account_path, trans_path = raw / 'account.csv', raw / 'trans.csv'
    with account_path.open(newline='', encoding='latin-1') as stream:
        accounts = {r['account_id'].strip() for r in csv.DictReader(stream, delimiter=';')}
    counts = Counter()
    ops = Counter()
    dates, accepted_dates, amounts = [], [], []
    seen = set()
    aggregates = {}
    provenance = []
    inflow, outflow = defaultdict(Decimal), defaultdict(Decimal)
    with trans_path.open(newline='', encoding='latin-1') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        required = {'trans_id', 'account_id', 'date', 'type', 'operation', 'amount', 'bank', 'account'}
        if not required <= set(reader.fieldnames or []):
            raise ValueError('Missing required transaction columns')
        for ordinal, row in enumerate(reader, 1):
            counts['parsed_transactions'] += 1
            base_required = {'trans_id', 'account_id', 'date', 'type', 'operation', 'amount'}
            if None in row or any(row[k] is None for k in base_required):
                raise ValueError(f'Malformed CSV record {ordinal}')
            missing_fields = [k for k, v in row.items() if v is None]
            row = {k: v.strip() if v is not None else '' for k, v in row.items()}
            tid, account = row['trans_id'], row['account_id']
            if not tid or tid in seen:
                raise ValueError(f'Missing or repeated transaction ID at record {ordinal}')
            seen.add(tid)
            if account not in accounts:
                raise ValueError(f'Unknown internal account at record {ordinal}')
            date = datetime.strptime(row['date'], '%y%m%d').date().isoformat()
            dates.append(date)
            amount = Decimal(row['amount'])
            if not amount.is_finite() or amount < 0:
                raise ValueError(f'Invalid amount at record {ordinal}')
            op = row['operation']
            ops[op] += 1
            if op not in OPERATIONS:
                counts['excluded_non_transfer'] += 1
                if missing_fields:
                    counts['excluded_non_transfer_with_missing_trailing_fields'] += 1
                continue
            if missing_fields:
                raise ValueError(f'Incomplete transfer record {ordinal}')
            layer, expected_type = OPERATIONS[op]
            if row['type'] != expected_type:
                raise ValueError(f'Transfer direction/type conflict at record {ordinal}')
            if not row['bank'] or not row['account']:
                counts['excluded_missing_partner'] += 1
                continue
            if amount == 0:
                counts['excluded_zero_amount'] += 1
                continue
            # Strings preserve leading zeroes; layer distinguishes source/sink roles.
            external = row['bank'] + ':' + row['account']
            u, v = ((0, external), (1, account)) if layer == 0 else ((1, account), (2, external))
            edge = (u, v)
            if edge not in aggregates:
                aggregates[edge] = dict(amount=Decimal(0), count=0, first=date, last=date)
            a = aggregates[edge]
            a['amount'] += amount
            a['count'] += 1
            a['first'], a['last'] = min(a['first'], date), max(a['last'], date)
            (inflow if layer == 0 else outflow)[account] += amount
            amounts.append(amount)
            accepted_dates.append(date)
            counts['incoming_transfers' if layer == 0 else 'outgoing_transfers'] += 1
            provenance.append((ordinal, tid, date, edge, str(amount)))
    if not amounts:
        raise ValueError('No eligible positive transfers')
    scale = float(statistics.median(amounts)) if amount_scale is None else amount_scale
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('Amount scale must be positive and finite')
    edges = set(aggregates)
    nodes = {v for e in edges for v in e}
    weights = {v: 0.0 for v in nodes}
    for layer, key in nodes:
        if layer == 1:
            incoming, outgoing = float(inflow[key]), float(outflow[key])
            m = min(incoming, outgoing)
            weights[(layer, key)] = math.log1p(m / scale) * (2 * m / (incoming + outgoing))
    core, keep = core_and_context(nodes, edges)
    if not core:
        raise ValueError('No complete three-layer path; do not fabricate a graph')
    kept_edges = {e for e in edges if e[0] in keep and e[1] in keep}
    # Every neighbor of every candidate is preserved, sufficient for all feasible S.
    original_adj = {v: set() for v in core}
    retained_adj = {v: set() for v in core}
    for source, target in edges:
        for u, v in ((source, target), (target, source)):
            if u in core:
                original_adj[u].add(v)
    for source, target in kept_edges:
        for u, v in ((source, target), (target, source)):
            if u in core:
                retained_adj[u].add(v)
    assert original_adj == retained_adj
    assert core_and_context(keep, kept_edges)[0] == core
    assert all(math.isfinite(x) and x >= 0 for x in weights.values())
    assert structure(keep, kept_edges)['isolated'] == 0
    return dict(nodes=nodes, edges=edges, keep=keep, kept_edges=kept_edges,
                core=core, weights=weights, aggregates=aggregates, provenance=provenance,
                inflow=inflow, outflow=outflow, scale=scale, counts=dict(counts),
                operations=dict(ops), raw_dates=[min(dates), max(dates)],
                transfer_dates=[min(accepted_dates), max(accepted_dates)])


def write_csv(path, header, rows):
    with path.open('x', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def export(raw, output, data, manifest_overrides=None):
    output.mkdir(parents=True, exist_ok=False)
    layers = [sorted(v for v in data['keep'] if v[0] == i) for i in range(3)]
    indices = {v: j for layer in layers for j, v in enumerate(layer)}
    edge_list = sorted(data['kept_edges'])
    edge_ids = {e: i for i, e in enumerate(edge_list)}
    graph = output / 'graph_ndrs_local.txt'
    with graph.open('x') as stream:
        stream.write('-1\n3\n' + ''.join(f'{len(x)}\n' for x in layers))
        stream.write(f'{len(edge_list)}\n')
        for layer in layers:
            for v in layer:
                stream.write(f'{data["weights"][v]:.17g}\n')
        for u, v in edge_list:
            stream.write(f'{u[0]} {indices[u]} {indices[v]}\n')
    for i, layer in enumerate(layers):
        write_csv(output / f'nodes_layer_{i}.csv',
                  ['layer', 'local_id', 'original_id', 'role', 'core', 'inflow', 'outflow', 'weight'],
                  ((i, indices[v], v[1], ['external_sender', 'internal_account', 'external_recipient'][i],
                    v in data['core'], str(data['inflow'].get(v[1], 0)) if i == 1 else '',
                    str(data['outflow'].get(v[1], 0)) if i == 1 else '',
                    format(data['weights'][v], '.17g')) for v in layer))
    write_csv(output / 'edge_attributes.csv',
              ['edge_id', 'layer', 'src_local', 'dst_local', 'amount_native', 'transactions', 'first_date', 'last_date'],
              ((edge_ids[e], e[0][0], indices[e[0]], indices[e[1]], str(data['aggregates'][e]['amount']),
                data['aggregates'][e]['count'], data['aggregates'][e]['first'], data['aggregates'][e]['last']) for e in edge_list))
    write_csv(output / 'transaction_provenance.csv',
              ['record_ordinal', 'transaction_id', 'date', 'retained_edge_id', 'amount_native', 'retained'],
              ((ordinal, tid, date, edge_ids.get(e, ''), amount, e in edge_ids)
               for ordinal, tid, date, e, amount in data['provenance']))
    audit = dict(counts=data['counts'], operations=data['operations'],
                 original=structure(data['nodes'], data['edges']),
                 retained=structure(data['keep'], data['kept_edges']),
                 core_nodes=len(data['core']), context_only_nodes=len(data['keep'] - data['core']),
                 retained_transactions=sum(data['aggregates'][e]['count'] for e in edge_list),
                 retained_transfer_amount=str(sum((data['aggregates'][e]['amount'] for e in edge_list), Decimal(0))),
                 original_transfer_amount=str(sum((v['amount'] for v in data['aggregates'].values()), Decimal(0))),
                 weight_sum=sum(data['weights'][v] for v in data['keep']),
                 positive_weight_nodes=sum(data['weights'][v] > 0 for v in data['keep']),
                 weight_max=max(data['weights'][v] for v in data['keep']))
    manifest = dict(dataset='CFD', version='v2', inputs={str((raw / f).resolve()): sha256(raw / f) for f in ('trans.csv', 'account.csv')},
                    generator=str(Path(__file__).resolve()), generator_sha256=sha256(Path(__file__)),
                    graph_sha256=sha256(graph), amount_scale=data['scale'],
                    weight='log1p(min(I,O)/a0) * 2*min(I,O)/(I+O); endpoint weights zero',
                    amount_unit='native amount units from CFD; CSV has no currency column; no FX conversion',
                    raw_date_range=data['raw_dates'], transfer_date_range=data['transfer_dates'],
                    window='all available records; no causal transaction-order claim',
                    identity='internal account_id; external bank:account, role-specific copies',
                    pruning='induced graph on R union N_G(R); weights frozen before pruning',
                    labels_used=False, numeric_output='17 significant decimal digits')
    manifest.update(manifest_overrides or {})
    validation = dict(complete_path_exists=True, core_neighbors_preserved=True,
                      candidate_core_preserved=True, no_isolated_nodes=True,
                      finite_nonnegative_weights=True, independent_readback='pending')
    for name, value in [('audit.json', audit), ('manifest.json', manifest), ('validation.json', validation)]:
        with (output / name).open('x') as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=RAW)
    parser.add_argument('--output', type=Path, default=ROOT / 'datasets/CFD/processed/v2')
    parser.add_argument('--amount-scale', type=float)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Output already exists; choose a new version, never overwrite')
    data = build(args.raw, args.amount_scale)
    audit = export(args.raw, args.output, data)
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
