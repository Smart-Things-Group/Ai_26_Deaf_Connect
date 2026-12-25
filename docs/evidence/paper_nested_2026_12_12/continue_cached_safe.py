"""Resume the frozen research protocol with validated exact feature caching."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess
import sys
import time

import psutil
import run as original
from cache_io_fix import FeatureCache
import supervise

HERE=original.HERE


def verify():
    original.locked()
    io_validation=original.read(HERE/'cache_io_validation.json')
    assert io_validation['status']=='PASS'
    for name,digest in io_validation['sources'].items():
        assert original.sha(HERE/name)==digest, 'Changed validated cache IO: '+name
    validation=original.read(HERE/'cache_validation.json')
    assert validation['status']=='PASS'
    assert validation['implementation_sha256']==original.sha(HERE/'cached_record.py')
    lock=original.read(HERE/'cache_addendum.json')
    assert lock['protocol_sha256']==original.sha(HERE/'protocol_lock.json')
    for name,digest in lock['sources'].items():
        assert original.sha(HERE/name)==digest, 'Changed cache implementation: '+name


def all_pairs():
    verify()
    def work(pair):
        name='_'.join(pair)
        if (HERE/'completed'/f'{name}.json').exists():return name,0
        with (HERE/'logs'/f'{name}.log').open('a',encoding='utf-8') as stream:
            process=subprocess.run([sys.executable,'-X','utf8','-u',str(HERE/'continue_cached_safe.py'),'pair',*pair],
                                   stdout=stream,stderr=subprocess.STDOUT)
        return name,process.returncode
    with ThreadPoolExecutor(2) as pool:
        pending=[pool.submit(work,job['pair']) for job in original.read(original.PLAN)['jobs']]
        for future in as_completed(pending):
            name,code=future.result();print('JOB_DONE',name,code,flush=True)
            if code:
                for queued in pending:queued.cancel()
                raise RuntimeError('Pair failed: '+name)
    original.nested_score()


def supervise_run(wait_pids):
    verify()
    waiting=[]
    for pid in wait_pids:
        try:
            process=psutil.Process(pid);cmd=process.cmdline()
            assert any(x.replace('\\','/').endswith('paper_nested_2026_12_12/run.py') for x in cmd),cmd
            assert cmd[-3]=='pair',cmd
            waiting.append((process,process.create_time(),'_'.join(cmd[-2:])))
        except psutil.NoSuchProcess:
            pass
    while waiting:
        remaining=[]
        for process,created,pair in waiting:
            try:
                alive=process.is_running() and process.create_time()==created
            except psutil.NoSuchProcess:
                alive=False
            if alive:
                remaining.append((process,created,pair))
            else:
                assert (HERE/'completed'/f'{pair}.json').exists(),'Existing worker incomplete: '+pair
        waiting=remaining
        supervise.update('WAITING_FOR_EXISTING_WORKERS',worker_pids=[p.pid for p,_,_ in waiting],
                         next_runner='continue_cached_safe.py',workers=2)
        if waiting:time.sleep(30)
    with (HERE/'batch-cached.log').open('a',encoding='utf-8') as stream:
        child=subprocess.Popen([sys.executable,'-X','utf8','-u',str(HERE/'continue_cached_safe.py'),'all'],
                               cwd=original.ROOT,stdout=stream,stderr=subprocess.STDOUT,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        while child.poll() is None:
            supervise.update('RUNNING_BATCH_CACHED',batch_pid=child.pid,workers=2)
            time.sleep(30)
    if child.returncode:
        supervise.update('STOPPED_BATCH_ERROR',exit_code=child.returncode,log='batch-cached.log')
        return child.returncode
    assert (HERE/'nested_result.json').exists()
    result=subprocess.run([sys.executable,'-X','utf8',str(original.ROOT/'docs/project/evidence/vsl-paper/build_support.py')],cwd=original.ROOT)
    supervise.update('COMPUTE_FINISHED_REVIEW_REQUIRED',document_refresh_exit=result.returncode)
    return 0


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['pair','all','supervise'])
    parser.add_argument('people',nargs='*')
    parser.add_argument('--wait-pids',nargs='*',type=int,default=[])
    args=parser.parse_args()
    if args.command=='pair':
        verify();cache=FeatureCache(original)
        original.recorder.run_rows=cache.run_rows
        original.run_pair(*args.people)
    elif args.command=='all':all_pairs()
    else:
        try:sys.exit(supervise_run(args.wait_pids))
        except Exception as exc:
            supervise.update('STOPPED_SUPERVISOR_ERROR',error=str(exc));raise
