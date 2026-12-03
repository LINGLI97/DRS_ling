"""Frozen BSP/WRP experiment submission and remote input preflight."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from datetime import datetime, timezone
from fullgraph_12h import ROOT, save, sanitized
from submit_ndrs_dlc import CLI

# Verified against DSW dsw-ixw3f8af609rj05q47 on 2026-11-05.
REGION = 'cn-wulanchabu-acdr-1'
ENDPOINT = 'pai-dlc.cn-wulanchabu-acdr-1.aliyuncs.com'
IMAGE = 'dsw-registry-vpc.cn-wulanchabu-acdr-1.cr.aliyuncs.com/pai/training-xpu-pytorch:2.2.0-torch2.11.0-ubuntu24.04-cuda13.0-py312-364243da-836600b4'

CPFS = Path('/mnt/cpfs_A100/ling/DRS_ling')
DATASETS = ['CFD','AML','Patents','Wikipedia_Clickstream','XBlock-ETH']


def request(name, command, cpu=16, memory='1600Gi'):
    return dict(DisplayName=name, WorkspaceId='149',ResourceId='quota1idd2bvkdzu',
        JobType='PyTorchJob',Priority=9,JobMaxRunningTimeMinutes=0,
        Settings={'Tags':{'meta-model':'Others','meta-train-stage':'PostTrain-RL',
                         'meta-teacher-direction':'General','meta-job-type':'Exp-ValidateInfra'}},
        DataSources=[{'DataSourceId':'d-urim8hsi3l7b14j7me','DataSourceVersion':'v1','MountPath':'/mnt/workspace'},
                     {'DataSourceId':'d-qn9fpgzxmkfzjap6tj','DataSourceVersion':'v1','MountPath':'/mnt/spark'}],
        JobSpecs=[{'Type':'Worker','PodCount':1,'Image':IMAGE,
                   'ResourceConfig':{'CPU':str(cpu),'GPU':'0','Memory':memory}}],UserCommand=command)


def submit_once(batch, key, req):
    receipt=batch/(key+'.job.json')
    if receipt.exists():return json.loads(receipt.read_text())
    pending=batch/(key+'.submitting.json')
    if pending.exists():raise RuntimeError('Inspect ambiguous prior submission: '+str(pending))
    save(pending,req)
    p=subprocess.run([CLI,'pai-dlc','CreateJob','--region',REGION,'--endpoint',ENDPOINT,'--body',json.dumps(req)],
                     capture_output=True,text=True,timeout=120)
    (batch/(key+'.submission.log')).write_text(sanitized(p.stdout+'\n'+p.stderr))
    if p.returncode:raise RuntimeError('Submission failed; inspect sanitized log')
    result=json.loads(p.stdout)
    assert result.get('JobId'), result
    save(receipt,result);pending.rename(batch/(key+'.request.json'))
    print(key,result['JobId'],flush=True)
    return result


def probe(batch):
    checks={}
    for dataset in DATASETS:
        path=ROOT/'datasets_preprocessed'/dataset/'graph_ndrs_local.txt'
        checks['full_'+dataset]={'path':str(path),'exists':path.is_file()}
        old='dpa-conditioned-new-20261014-004500' if dataset in ['Patents','Wikipedia_Clickstream'] else 'conditioned-three-all-20261014-155900'
        path=CPFS/'ndrs-bench'/old/'selected'/dataset
        checks['small_'+dataset]={'path':str(path),'manifest':(path/'manifest.json').is_file(),
                                 'graphs':len(list(path.glob('sample_*.txt')))}
    path=CPFS/'datasets_preprocessed/scalability_small_single_20261015'
    checks['scalability']={'path':str(path),'plan':(path/'plan.json').is_file(),'graphs':len(list(path.glob('*.txt')))}
    for name in ['CFD_injected_hnsn_20261103','CFD_injected_hnsn_seed20261105']:
        path=ROOT/'datasets_preprocessed'/name
        checks[name]={'path':str(path),'index':(path/'index.csv').is_file()}
    report={'host':os.uname().nodename,'checks':checks,'utc':datetime.now(timezone.utc).isoformat()}
    save(batch/'input_preflight.json',report);print(json.dumps(report,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['submit-probe','probe'])
    p.add_argument('--batch',type=Path,required=True);a=p.parse_args();a.batch.mkdir(parents=True,exist_ok=True)
    if a.action=='probe':probe(a.batch.resolve())
    else:
        command=shlex.join(['python3',str(Path(__file__).resolve()),'probe','--batch',str(a.batch.resolve())])
        req=request('ndrs-simple-baselines-preflight-20261105',command,1,'4Gi')
        req['JobMaxRunningTimeMinutes']=20
        submit_once(a.batch,'preflight',req)
