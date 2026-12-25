"""Persist the authorized research run after the interactive pilot.

Wait only for the specified pilot identity, require its completion marker, then
run the locked pipeline. Progress is written atomically for later inspection.
"""
from pathlib import Path
import argparse
import json
import subprocess
import sys
import time

import psutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]


def update(state,**extra):
    reports=list((HERE/'training_results').glob('*.json'))
    data=dict(state=state,trained_models=len(reports),total_models=110,
              completed_pairs=len(list((HERE/'completed').glob('*.json'))),total_pairs=55,
              failed_models=[p.name for p in reports if not json.loads(p.read_text(encoding='utf-8')).get('guard_passed',False)],
              updated_unix_seconds=time.time(),**extra)
    p=HERE/'execution_status.json';tmp=p.with_suffix('.tmp.json')
    tmp.write_text(json.dumps(data,indent=2),encoding='utf-8');tmp.replace(p)
    print(json.dumps(data),flush=True)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pilot-pid',type=int,required=True);args=parser.parse_args()
    try:
        pilot=psutil.Process(args.pilot_pid)
        cmd=pilot.cmdline()
        assert any('paper_nested_2026_12_12/run.py' in x.replace('\\','/') for x in cmd)
        assert cmd[-3:]==['pair','S01','S02'],cmd
        created=pilot.create_time()
        while pilot.is_running() and pilot.create_time()==created:
            update('WAITING_FOR_PILOT',pilot_pid=args.pilot_pid)
            try:pilot.wait(timeout=30)
            except psutil.TimeoutExpired:continue
            break
    except psutil.NoSuchProcess:
        pass
    marker=HERE/'completed/S01_S02.json'
    if not marker.exists() or json.loads(marker.read_text())['status']!='PASS':
        update('STOPPED_PILOT_INCOMPLETE',reason='No passing pair completion marker. No automatic retry.')
        return 1
    log=HERE/'batch.log'
    with log.open('a',encoding='utf-8') as stream:
        process=subprocess.Popen([sys.executable,'-X','utf8','-u',str(HERE/'run.py'),'all','--workers','2'],
                                  cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        while process.poll() is None:
            update('RUNNING_BATCH',batch_pid=process.pid,workers=2)
            time.sleep(30)
    if process.returncode!=0:
        update('STOPPED_BATCH_ERROR',exit_code=process.returncode,log='batch.log')
        return process.returncode
    result=HERE/'nested_result.json'
    if not result.exists():
        update('STOPPED_RESULT_MISSING');return 1
    # Refresh the execution appendix, but do not silently replace reviewed tables.
    rendered=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'docs/project/evidence/vsl-paper/build_support.py')],cwd=ROOT)
    update('COMPUTE_FINISHED_REVIEW_REQUIRED',result='nested_result.json',document_refresh_exit=rendered.returncode)
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except Exception as exc:
        update('STOPPED_SUPERVISOR_ERROR',error=str(exc));raise
