"""Read-only periodic supervisor. Stops after all observed jobs are terminal."""
import argparse
import contextlib
from datetime import datetime,timezone
import fcntl
import os
from pathlib import Path
import time
from fullgraph_12h import save
from monitor_simple_baselines import poll

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--batch',type=Path,required=True)
    a=p.parse_args();batch=a.batch.resolve()
    with (batch/'watcher.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        save(batch/'watcher.json',dict(pid=os.getpid(),host=os.uname().nodename,
            started_utc=datetime.now(timezone.utc).isoformat(),interval_seconds=300))
        while True:
            try:
                with (batch/'watcher.log').open('a',buffering=1) as log,contextlib.redirect_stdout(log):
                    report=poll(batch)
                state=dict(utc=report['utc'],jobs={j['dataset']:j['status'] for j in report['jobs']},
                           counts=report['counts'])
                terminal=bool(report['jobs']) and all(j['status'] in ['Succeeded','Failed','Stopped'] for j in report['jobs'])
                state['all_jobs_terminal']=terminal
                save(batch/'watcher_status.json',state)
                print(state,flush=True)
                if terminal:break
            except Exception as error:
                save(batch/'watcher_observation_error.json',dict(utc=datetime.now(timezone.utc).isoformat(),
                    error_type=type(error).__name__,message=str(error)))
                print('Observation failed; retaining existing jobs:',type(error).__name__,flush=True)
            for _ in range(10):time.sleep(30)
