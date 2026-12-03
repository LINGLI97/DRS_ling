"""Convert AMLSim balances and transactions to a four-layer NDRS graph.

Nodes are (account, layer) states. Three disjoint chronological windows supply
the three edge layers; all observed neighbors are retained, including nodes
outside the complete-path core. Labels never affect construction or weights.
"""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def construct(accounts_path, transactions_path, steps):
    accounts = {}
    with accounts_path.open() as f:
        for row in csv.DictReader(f):
            aid = row['ACCOUNT_ID']
            b = Decimal(row['INIT_BALANCE'])
            if aid in accounts or not b.is_finite() or b <= 0:
                raise ValueError('Duplicate account or nonpositive/invalid initial balance')
            accounts[aid] = dict(initial=b, incoming=Decimal(0), outgoing=Decimal(0),
                                 label=row['IS_SAR'].lower() == 'true', bank=row['BANK_ID'])
    previous = {a: float(s['initial']) for a, s in accounts.items()}
    pairs = {}
    counts = Counter()
    max_error = dict(debit=0., credit=0., continuity=0.)
    violations = []
    last_step = -1
    with transactions_path.open() as f:
        for line, row in enumerate(csv.DictReader(f), 2):
            t, u, v = int(row['step']), row['nameOrig'], row['nameDest']
            amount = Decimal(row['amount'])
            if not (last_step <= t < steps) or t < 0 or u not in accounts or v not in accounts:
                raise ValueError(f'Invalid time or non-account endpoint at line {line}')
            if not amount.is_finite() or amount < 0 or u == v:
                raise ValueError(f'Invalid amount or self-transfer at line {line}')
            last_step = t
            before_u, after_u, before_v, after_v = [float(row[k]) for k in
                ('oldbalanceOrig', 'newbalanceOrig', 'oldbalanceDest', 'newbalanceDest')]
            if not all(math.isfinite(x) and x >= 0 for x in (before_u, after_u, before_v, after_v)):
                raise ValueError(f'Invalid logged balance at line {line}')
            errors = dict(debit=abs(before_u-float(amount)-after_u),
                          credit=abs(before_v+float(amount)-after_v),
                          continuity=max(abs(previous[u]-before_u), abs(previous[v]-before_v)))
            # AMLSim writes balances as float32, then truncates cents. Allow
            # float32 representation error, not unbacked transfers.
            tolerance = .03 + 2e-7*max(before_u, after_u, before_v, after_v)
            for key, error in errors.items():
                max_error[key] = max(max_error[key], error)
            if max(errors.values()) > tolerance:
                counts['balance_violations'] += 1
                if len(violations) < 10:
                    violations.append(dict(csv_line=line, tolerance=tolerance, **errors))
            previous[u], previous[v] = after_u, after_v
            accounts[u]['outgoing'] += amount
            accounts[v]['incoming'] += amount
            counts['transactions'] += 1
            counts['sar_transactions'] += int(row['isSAR'])
            if amount == 0:
                counts['zero_amount_transactions'] += 1
                continue
            l = t*3//steps
            key = (l, u, v)
            if key not in pairs:
                pairs[key] = dict(count=0, amount=Decimal(0), sar_count=0,
                                  first_step=t, last_step=t, alert_ids=set())
            e = pairs[key]
            e['count'] += 1
            e['amount'] += amount
            e['sar_count'] += int(row['isSAR'])
            e['last_step'] = t
            if int(row['alertID']) >= 0:
                e['alert_ids'].add(int(row['alertID']))
    audit = dict(counts=counts, maximum_logged_balance_error=max_error,
                 balance_violation_examples=violations,
                 float32_and_cent_rounding_tolerance='0.03 + 2e-7 * largest balance in transaction')
    if violations:
        raise ValueError('AMLSim balance audit failed: '+json.dumps(audit))
    layers = [set() for _ in range(4)]
    adj = defaultdict(set)
    for l, u, v in pairs:
        layers[l].add(u); layers[l+1].add(v)
        adj[l,u].add((l+1,v)); adj[l+1,v].add((l,u))
    layers = [sorted(layer, key=int) for layer in layers]
    forward = {(0,u) for u in layers[0]}
    for l in range(1, 4):
        forward.update((l,v) for v in layers[l] if any(x in forward for x in adj[l,v] if x[0]==l-1))
    backward = {(3,u) for u in layers[3]}
    for l in range(2, -1, -1):
        backward.update((l,v) for v in layers[l] if any(x in backward for x in adj[l,v] if x[0]==l+1))
    core = forward & backward
    if not core or not all(layers):
        raise ValueError('No complete four-layer path')
    weights = {}
    for l, layer in enumerate(layers):
        for a in layer:
            s = accounts[a]
            denominator = s['initial'] + (s['incoming'] if l else 0)
            weights[l,a] = float(s['outgoing']/denominator)
            assert math.isfinite(weights[l,a]) and weights[l,a] >= 0 and adj[l,a]
    return accounts, pairs, layers, weights, adj, core, audit


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dataset', type=Path, required=True)
    args = ap.parse_args()
    root = args.dataset.resolve()
    conf = json.loads((root/'config.json').read_text())
    name, steps = conf['general']['simulation_name'], conf['general']['total_steps']
    account_file = root/'generator'/name/'accounts.csv'
    transaction_file = root/'raw'/name/'tx_log.csv'
    accounts, pairs, layers, weights, adj, core, audit = construct(account_file, transaction_file, steps)
    maps = [{a:i for i,a in enumerate(layer)} for layer in layers]
    ordered_edges = sorted(pairs, key=lambda e:(e[0],maps[e[0]][e[1]],maps[e[0]+1][e[2]]))
    graph = root/'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n4\n'+''.join(f'{len(layer)}\n' for layer in layers)+f'{len(pairs)}\n')
        for l, layer in enumerate(layers):
            for a in layer:
                f.write(f'{weights[l,a]:.17g}\n')
        for l,u,v in ordered_edges:
            f.write(f'{l} {maps[l][u]} {maps[l+1][v]}\n')
    with (root/'node_mapping.csv').open('x',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['layer','local_id','account_id','initial_balance','total_in','total_out',
                         'weight','is_sar','bank_id','on_complete_path'])
        for l,layer in enumerate(layers):
            for i,a in enumerate(layer):
                s = accounts[a]
                writer.writerow([l,i,a,s['initial'],s['incoming'],s['outgoing'],weights[l,a],
                                 int(s['label']),s['bank'],int((l,a) in core)])
    with (root/'account_totals.csv').open('x',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['account_id','initial_balance','total_in','total_out','is_sar'])
        writer.writerows([a,s['initial'],s['incoming'],s['outgoing'],int(s['label'])] for a,s in accounts.items())
    with (root/'edge_attributes.csv').open('x',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['source_layer','source_local_id','target_local_id','transaction_count',
                         'total_amount','sar_transaction_count','first_step','last_step','alert_ids'])
        for l,u,v in ordered_edges:
            e = pairs[l,u,v]
            writer.writerow([l,maps[l][u],maps[l+1][v],e['count'],e['amount'],e['sar_count'],
                             e['first_step'],e['last_step'],';'.join(map(str,sorted(e['alert_ids'])))])
    info = dict(dataset='AMLSim', kind='synthetic', original_accounts=len(accounts),
        original_sar_accounts=sum(s['label'] for s in accounts.values()),
        graph_nodes=sum(map(len,layers)), graph_edges=len(pairs), layers=4,
        nodes_per_layer=list(map(len,layers)),
        edges_per_layer=[sum(e[0]==l for e in pairs) for l in range(3)],
        distinct_accounts_in_graph=len(set().union(*map(set,layers))),
        maximum_degree=max(map(len,adj.values())), isolated_nodes=0,
        complete_path_core_nodes=len(core),
        sar_nodes_per_layer=[sum(accounts[a]['label'] for a in layer) for layer in layers],
        sar_core_nodes_per_layer=[sum(accounts[a]['label'] and (l,a) in core for a in layer)
                                  for l,layer in enumerate(layers)],
        weight_ranges=[[min(weights[l,a] for a in layer),max(weights[l,a] for a in layer)]
                       for l,layer in enumerate(layers)],
        zero_weight_nodes_per_layer=[sum(weights[l,a]==0 for a in layer) for l,layer in enumerate(layers)],
        edge_windows=[[math.ceil(l*steps/3),math.ceil((l+1)*steps/3)-1] for l in range(3)],
        weighting_window=[0,steps-1],
        weight_definition={'V0':'total_out / initial_balance',
                           'V1_V2_V3':'total_out / (initial_balance + total_in)'},
        audit=audit,
        construction_notes=[
            'A node denotes an account at a layer; the same account may occur in several layers.',
            'Only positive-amount observed account transfers create edges; repeated pairs within a window are aggregated.',
            'All incident nodes and edges are retained. Non-core neighbors remain in the NDRS denominator.',
            'Weights use the entire simulation, not per-window balances; this is retrospective scoring.',
            'SAR and alert membership labels are preserved but not used to build or weight the graph.',
            'A complete path has strictly ordered transfer windows. It does not prove the same money was passed on.',
        ])
    (root/'summary.json').write_text(json.dumps(info,indent=2)+'\n')
    manifest = {str(p.relative_to(root)):digest(p) for p in sorted(root.rglob('*'))
                if p.is_file() and 'logs' not in p.parts and p.name!='sha256.json'}
    (root/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(info,indent=2))


if __name__ == '__main__':
    main()
