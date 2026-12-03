"""Paper-described CFD transfer graph and HNSN weights, adapted to NDRS."""
import argparse
import csv
from collections import Counter
from datetime import datetime
from decimal import Decimal
import json
import math
from pathlib import Path

import preprocess_cfd_v2 as base


def opening_balances(raw):
    """Use earliest observed record; same-day ties use original CSV order.

    Assumption: balance is post-transaction and PRIJEM is credit. This is an
    explicit reconstruction convention, not an implementation detail stated
    in the HNSN paper. Cash/interest records participate in this calculation.
    """
    first = {}
    earliest_day_counts = Counter()
    with (raw / 'trans.csv').open(newline='', encoding='latin-1') as stream:
        for ordinal, r in enumerate(csv.DictReader(stream, delimiter=';'), 1):
            account = r['account_id'].strip()
            date = datetime.strptime(r['date'].strip(), '%y%m%d').date().isoformat()
            amount, after = Decimal(r['amount']), Decimal(r['balance'])
            if not amount.is_finite() or not after.is_finite():
                raise ValueError('Non-finite amount or balance')
            typ = r['type'].strip()
            if typ not in ('PRIJEM', 'VYDAJ', 'VYBER'):
                raise ValueError('Unknown credit/debit type: ' + typ)
            before = after - amount if typ == 'PRIJEM' else after + amount
            if account not in first or date < first[account]['date']:
                earliest_day_counts[account] = 1
                first[account] = dict(date=date, record=ordinal, transaction_id=r['trans_id'],
                                      before=before, after=after, operation=r['operation'])
            elif date == first[account]['date']:
                earliest_day_counts[account] += 1
    return first, earliest_day_counts


def paper_weights(data, balances):
    for layer, account in data['nodes']:
        if layer != 1:
            data['weights'][(layer, account)] = 0.0
            continue
        denominator = data['inflow'][account] + balances[account]['before']
        outgoing = data['outflow'][account]
        if denominator <= 0:
            if (layer, account) not in data.get('core', data['nodes']):
                # Cannot occur in any feasible NDRS selection. Keep its adjacency
                # when needed, but assign neutral weight instead of dividing by 0.
                data['weights'][(layer, account)] = 0.0
                continue
            # The paper assumes i+b>0; do not silently clamp or change its formula.
            raise ValueError(f'Paper assumption i+b>0 violated for internal account {account}')
        value = float(outgoing / denominator)
        if not math.isfinite(value) or value < 0:
            raise ValueError('Invalid paper weight')
        data['weights'][(layer, account)] = value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', type=Path, default=base.RAW)
    parser.add_argument('--output', type=Path, default=base.ROOT / 'datasets/CFD/processed/v3_hnsn')
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Existing output is protected; choose a new version')
    data = base.build(args.raw)
    balances, ties = opening_balances(args.raw)
    paper_weights(data, balances)
    metadata = dict(version='v3_hnsn', amount_scale=None,
                    weight='middle layer: O/(I+B); endpoint layers: 0; no log, clipping or normalization',
                    generator=str(Path(__file__).resolve()), generator_sha256=base.sha256(Path(__file__)),
                    shared_generator=str(Path(base.__file__).resolve()), shared_generator_sha256=base.sha256(Path(base.__file__)),
                    paper='HNSN_revisited___TKDE_24.pdf, sections 7, 9.1, 9.6',
                    balance_reconstruction='post-transaction balance minus signed amount at earliest observed date; same-day ties use CSV order; all transaction types included',
                    paper_fidelity='follows stated transfer selection and weight formula; original implementation and source coverage unverified',
                    objective='NDRS on full paths; not the identical HNSN/MHNSN objective selecting middle nodes only',
                    identity_caveat='bank:account merged within each outer layer; paper does not specify exact duplicate handling',
                    undefined_weight_policy='i+b<=0 rejects candidate core nodes; noncandidate nodes get zero because no feasible NDRS solution can select them',
                    currency_caveat='CSV has no currency column; no FX conversion; native CFD units')
    audit = base.export(args.raw, args.output, data, metadata)
    base.write_csv(args.output / 'opening_balances.csv',
                   ['account_id', 'I', 'O', 'B', 'I_plus_B', 'weight', 'first_date',
                    'first_record', 'first_transaction_id', 'first_operation', 'earliest_day_record_count', 'retained'],
                   ((a, str(data['inflow'][a]), str(data['outflow'][a]), str(balances[a]['before']),
                     str(data['inflow'][a] + balances[a]['before']), format(data['weights'][(1, a)], '.17g'),
                     balances[a]['date'], balances[a]['record'], balances[a]['transaction_id'],
                     balances[a]['operation'], ties[a], (1, a) in data['keep'])
                    for l, a in sorted(data['nodes']) if l == 1))
    # Preserve the entire account-role transfer graph too, before NDRS-safe pruning.
    layers = [sorted(v for v in data['nodes'] if v[0] == l) for l in range(3)]
    index = {v: j for layer in layers for j, v in enumerate(layer)}
    full = args.output / 'transfer_graph_before_pruning.txt'
    with full.open('x') as stream:
        stream.write('-1\n3\n' + ''.join(f'{len(layer)}\n' for layer in layers))
        stream.write(f'{len(data["edges"])}\n')
        for layer in layers:
            for v in layer:
                stream.write(f'{data["weights"][v]:.17g}\n')
        for u, v in sorted(data['edges']):
            stream.write(f'{u[0]} {index[u]} {index[v]}\n')
    base.write_csv(args.output / 'unpruned_node_mapping.csv', ['layer', 'local_id', 'original_id'],
                   ((v[0], index[v], v[1]) for layer in layers for v in layer))
    balance_audit = dict(internal_accounts=sum(v[0] == 1 for v in data['nodes']),
                         negative_opening_balances=sum(balances[a]['before'] < 0 for l, a in data['nodes'] if l == 1),
                         earliest_day_ties=sum(ties[a] > 1 for l, a in data['nodes'] if l == 1),
                         zero_opening_balances=sum(balances[a]['before'] == 0 for l, a in data['nodes'] if l == 1),
                         undefined_noncandidate_weights=sum(data['inflow'][a] + balances[a]['before'] <= 0 for l, a in data['nodes'] if l == 1),
                         full_graph_sha256=base.sha256(full),
                         caveat='First observed balance is not independently verified true account-opening balance')
    (args.output / 'balance_audit.json').write_text(json.dumps(balance_audit, indent=2))
    print(json.dumps(dict(audit=audit, balance_audit=balance_audit), indent=2))


if __name__ == '__main__':
    main()
