"""DBLP V18 -> Author/Paper/Venue, complete stable author identities only."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import unicodedata

from preprocess_aml_usd import digest

ROOT = Path(__file__).resolve().parents[1]


def clean(value):
    return ' '.join(unicodedata.normalize('NFC', value).split()) if isinstance(value, str) else ''


def parse(record):
    """Reject an entire paper if its full author neighborhood cannot be identified."""
    authors = record.get('authors')
    if not isinstance(authors, list) or not authors:
        return None, 'no_authors'
    if any(not isinstance(a, dict) or not isinstance(a.get('id'), str) or not a['id'].strip() for a in authors):
        return None, 'incomplete_author_ids'
    pairs = {}
    for a in authors:
        pairs.setdefault(a['id'].strip(), clean(a.get('name')))
    venue = clean(record.get('venue'))
    if not venue or venue.casefold() in {'unknown', 'n/a', 'none', 'null', '-'}:
        return None, 'missing_or_invalid_venue'
    citation = record.get('n_citation')
    if citation is None:
        return None, 'missing_citations'
    if isinstance(citation, bool) or not isinstance(citation, int) or citation < 0:
        return None, 'invalid_citations'
    return (sorted(pairs.items()), venue, citation, len(authors)-len(pairs)), None


def verify(graph, papers, used_authors, author_local, used_venues, venue_local, author_edges):
    """Independent streamed format, weight, coverage, and full-path check."""
    author_seen, venue_seen = set(), set()
    paper_author_counts = [0]*len(papers)
    with graph.open() as f:
        assert int(next(f)) == -1 and int(next(f)) == 3
        sizes = [int(next(f)) for _ in range(3)]
        assert sizes == [len(used_authors), len(papers), len(used_venues)]
        assert int(next(f)) == author_edges+len(papers)
        for _ in used_authors: assert float(next(f)) == 0.0
        for paper in papers:
            w = float(next(f))
            assert math.isfinite(w) and w >= 0 and w == math.log1p(paper[3])
        for _ in used_venues: assert float(next(f)) == 0.0
        for p, paper in enumerate(papers):
            assert len(paper[1]) == len(set(paper[1])) > 0
            for a in paper[1]:
                k, x, y = map(int, next(f).split())
                assert (k,x,y) == (0,author_local[a],p)
                author_seen.add(x); paper_author_counts[y] += 1
        for p, paper in enumerate(papers):
            k,x,y = map(int,next(f).split())
            assert (k,x,y) == (1,p,venue_local[paper[2]])
            venue_seen.add(y)
        assert not f.read().strip()
    assert author_seen == set(range(sizes[0])) and venue_seen == set(range(sizes[2]))
    assert all(x > 0 for x in paper_author_counts)
    return dict(passed=True, isolated_nodes=0, duplicate_edges=0, all_nodes_on_complete_paths=True,
                checks=['exact streamed input readback', 'local ID ranges', 'zero endpoint weights',
                        'raw citation weights', 'complete paper author sets', 'one venue per paper',
                        'every node on author-paper-venue path'], algorithm_benchmarks_run=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, default=ROOT/'datasets/dblp/raw/DBLP-Citation-network-V18.jsonl')
    p.add_argument('--output', type=Path, default=ROOT/'datasets_preprocessed/DBLP')
    args = p.parse_args()
    if args.output.exists(): p.error('Output exists; choose a new directory')
    counters, years, venue_types = Counter(), Counter(), Counter()
    seen, conflicts = {}, set()
    author_index, author_ids, author_names = {}, [], []
    venue_index, venues, venue_examples = {}, [], []
    papers = []
    # seen stores (signature, accepted-list position or -1). Conflicting duplicate
    # IDs invalidate all their records, not a preferred high-citation version.
    with args.input.open(encoding='utf-8', errors='strict') as f:
        for line in f:
            r = json.loads(line)
            counters['raw_records'] += 1
            if counters['raw_records'] % 500000 == 0:
                print('Scanned',counters['raw_records'],'records; accepted candidates',len(papers),flush=True)
            venue_types[type(r.get('venue')).__name__] += 1
            pid = r.get('id')
            if not isinstance(pid,str) or not pid.strip():
                counters['excluded_missing_paper_id'] += 1; continue
            pid = pid.strip()
            parsed, reason = parse(r)
            if parsed:
                pairs, venue, citation, duplicate_authors = parsed
                semantic = [[a for a,name in pairs],venue,citation]
            else:
                semantic = ['invalid',reason,r.get('authors'),r.get('venue'),r.get('n_citation')]
            signature = hashlib.sha256(json.dumps(semantic,sort_keys=True,ensure_ascii=False).encode()).digest()
            if pid in conflicts:
                counters['extra_records_of_conflicting_id'] += 1; continue
            if pid in seen:
                previous, position = seen[pid]
                if signature == previous:
                    counters['duplicate_same_model_records'] += 1
                else:
                    counters['conflicting_paper_ids'] += 1
                    conflicts.add(pid)
                    if position >= 0:
                        papers[position] = None
                        counters['accepted_candidates_removed_for_conflict'] += 1
                continue
            seen[pid] = (signature,-1)
            if reason:
                counters['excluded_'+reason] += 1; continue
            aids = []
            for aid,name in pairs:
                if aid not in author_index:
                    author_index[aid] = len(author_ids)
                    author_ids.append(aid); author_names.append(name)
                a = author_index[aid]
                if name and author_names[a] and name != author_names[a]:
                    counters['author_name_differs_from_first_observation'] += 1
                aids.append(a)
            if venue not in venue_index:
                venue_index[venue] = len(venues)
                venues.append(venue); venue_examples.append(r.get('venue'))
            seen[pid] = (signature,len(papers))
            papers.append((pid,aids,venue_index[venue],citation,r.get('title'),r.get('year'),r.get('keywords')))
            counters['deduplicated_author_entries'] += duplicate_authors
            counters['accepted_candidates'] += 1
    papers = [x for x in papers if x is not None]
    if not papers: raise ValueError('No complete author-paper-venue paths')
    del seen, author_index, venue_index
    used_authors = sorted({a for paper in papers for a in paper[1]})
    used_venues = sorted({paper[2] for paper in papers})
    author_local = {a:i for i,a in enumerate(used_authors)}
    venue_local = {v:i for i,v in enumerate(used_venues)}
    author_edges = sum(len(paper[1]) for paper in papers)
    sizes = [len(used_authors),len(papers),len(used_venues)]
    print('Final layers:',sizes,'edges:',author_edges+len(papers),flush=True)
    args.output.mkdir(parents=True,exist_ok=False)
    graph = args.output/'graph_ndrs_local.txt'
    with graph.open('x') as f:
        f.write('-1\n3\n'+''.join(f'{x}\n' for x in sizes)+f'{author_edges+len(papers)}\n')
        for _ in used_authors: f.write('0\n')
        for paper in papers: f.write(f'{math.log1p(paper[3]):.17g}\n')
        for _ in used_venues: f.write('0\n')
        for i,paper in enumerate(papers):
            for a in paper[1]: f.write(f'0 {author_local[a]} {i}\n')
        for i,paper in enumerate(papers): f.write(f'1 {i} {venue_local[paper[2]]}\n')
    with (args.output/'nodes_layer_0_authors.csv').open('x',newline='') as f:
        writer=csv.writer(f); writer.writerow(['local_id','author_id','first_observed_name','weight'])
        writer.writerows((i,author_ids[a],author_names[a],0) for i,a in enumerate(used_authors))
    with gzip.open(args.output/'nodes_layer_1_papers.csv.gz','wt',encoding='utf-8',newline='',compresslevel=1) as f:
        writer=csv.writer(f); writer.writerow(['local_id','paper_id','title','year','n_citation','venue_local','author_count','weight','keywords_json'])
        writer.writerows((i,paper[0],paper[4],paper[5],paper[3],venue_local[paper[2]],len(paper[1]),
                          format(math.log1p(paper[3]),'.17g'),json.dumps(paper[6],ensure_ascii=False)) for i,paper in enumerate(papers))
    with (args.output/'nodes_layer_2_venues.csv').open('x',newline='') as f:
        writer=csv.writer(f); writer.writerow(['local_id','normalized_exact_name','first_raw_name','weight'])
        writer.writerows((i,venues[v],venue_examples[v],0) for i,v in enumerate(used_venues))
    if conflicts:
        (args.output/'excluded_conflicting_paper_ids.txt').write_text(''.join(x+'\n' for x in sorted(conflicts)))
    for paper in papers: years[str(paper[5])] += 1
    validation=verify(graph,papers,used_authors,author_local,used_venues,venue_local,author_edges)
    audit=dict(counters=counters,raw_venue_types=venue_types,layer_sizes=sizes,nodes=sum(sizes),
               edges=author_edges+len(papers),interface_edges=[author_edges,len(papers)],
               core_nodes=sum(sizes),context_nodes=0,isolated_nodes=0,
               retained_papers=len(papers),zero_citation_papers=sum(x[3]==0 for x in papers),
               citation_max=max(x[3] for x in papers),weight_max=max(math.log1p(x[3]) for x in papers),
               max_authors_per_paper=max(len(x[1]) for x in papers),retained_year_counts=years)
    manifest=dict(input=str(args.input.resolve()),input_sha256=digest(args.input),generator_sha256=digest(Path(__file__)),
                  graph_sha256=digest(graph),source_version='DBLP-Citation-network-V18, not V12',
                  layers=['author stable ID','paper stable ID','NFC/whitespace-normalized exact venue name'],
                  authors='complete nonempty stable IDs required; reject whole paper if any ID missing; no name-based merging',
                  venues='NFC and whitespace normalization only; case preserved; no fuzzy/ISSN/ISBN-based merge; no Unknown node',
                  duplicate_papers='same ID and same author-ID set/normalized venue/citations -> first metadata retained; any model conflict -> all copies excluded',
                  weights='author=0, paper=ln(1+n_citation), venue=0; raw nonnegative integer citation counts only',
                  missing_citations='exclude, never fill with zero; real zero retained',
                  pruning='all nodes in accepted APV graph lie on complete paths; R=V and no extra pruning',
                  limitations=['conservative complete-author filter may bias retained population',
                               'venue names are exact-name proxies, not globally resolved venue IDs',
                               'different paper IDs not merged solely by titles or DOI',
                               'raw citation snapshot cutoff not independently verified; retrospective use only'],
                  validation=validation)
    for name,data in [('audit.json',audit),('manifest.json',manifest),('validation.json',validation)]:
        (args.output/name).write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps({k:v for k,v in audit.items() if k!='retained_year_counts'},indent=2),flush=True)


if __name__=='__main__': main()
