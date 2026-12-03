"""Record patent titles and source links for every displayed case node."""
import concurrent.futures
import hashlib
import html
import json
from pathlib import Path
import re
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/'build/case-studies/milp-paper-cases-20261203/Patents_search/case_002/Patents'
r=json.loads((FOLDER/'result.json').read_text())
s={(n['layer'],n['local_id']) for n in r['selected_nodes']};shown=set(s)
for l,u,v in r['edges']:
    if (l,u) in s:shown.add((l+1,v))
    if (l+1,v) in s:shown.add((l,u))
patents=sorted({str(n['metadata']['patent']) for n in r['nodes'] if (n['layer'],n['local_id']) in shown})
def fetch(patent):
    url=f'https://patents.google.com/patent/US{patent}A/en'
    request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
    data=urllib.request.urlopen(request,timeout=40).read()
    text=data.decode('utf-8');match=re.search(r'<title>(.*?)</title>',text,re.S)
    if not match:raise ValueError('No title: '+patent)
    title=' '.join(html.unescape(match.group(1)).split())
    title=re.sub(r'^US\d+[A-Z]\d*\s*-\s*','',title)
    title=re.sub(r'\s*-\s*Google Patents\s*$','',title)
    return patent,dict(label=title,title=title,url=url,response_sha256=hashlib.sha256(data).hexdigest())
found={};failed={}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
    tasks={executor.submit(fetch,p):p for p in patents}
    for future in concurrent.futures.as_completed(tasks):
        p=tasks[future]
        try:
            p,item=future.result();found[p]=item;print(p,item['title'],flush=True)
        except Exception as e:failed[p]=type(e).__name__;print('FAILED',p,type(e).__name__,flush=True)
(FOLDER/'semantic_labels.json').write_text(json.dumps(found,indent=2)+'\n')
(FOLDER/'title_fetch_status.json').write_text(json.dumps(dict(expected=len(patents),retrieved=len(found),failed=failed),indent=2)+'\n')
