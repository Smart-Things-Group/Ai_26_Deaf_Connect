"""Research-only nested calibration rerun. Never writes round6 or server artifacts.

Commands: lock, preflight, pair S01 S02, all --workers 2, status, score.
All results are a reanalysis of previously inspected data, not a new blind test.
"""
from pathlib import Path
import argparse
import collections
import hashlib
import itertools
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PRIOR = HERE.parent/'round6_2026_12_10'
PLAN = ROOT/'docs/project/evidence/vsl-paper/nested-split-proposal.json'
sys.path[:0] = [str(PRIOR), str(ROOT/'AI_edge/vsl'), str(ROOT/'AI_edge')]
import build_tensors as bt
import record as recorder
import score as scorer
import torch
from model import VSLBiLSTM

torch.set_num_threads(1)


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)


def write_npz(path,**data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp.npz');np.savez_compressed(tmp,**data);tmp.replace(path)


def locked():
    lock=read(HERE/'protocol_lock.json')
    for path,digest in lock['sources'].items():
        assert sha(ROOT/path)==digest, 'Changed locked input: '+path
    return lock


def lock_protocol():
    if (HERE/'protocol_lock.json').exists():
        locked(); print('Existing protocol lock verified',flush=True); return
    paths={Path(__file__).resolve(),PLAN,PRIOR/'criteria.md',PRIOR/'criteria_lock.json',PRIOR/'result.json',
           bt.DATA/'source_inventory.csv'}
    for mod in list(sys.modules.values()):
        path=getattr(mod,'__file__',None)
        if path and Path(path).is_file() and Path(path).resolve().is_relative_to(ROOT) and Path(path).suffix=='.py': paths.add(Path(path).resolve())
    for p in (PRIOR/'checkpoints').glob('*__S*.pt'): paths.add(p)
    plan=read(PLAN)
    assert sha(bt.DATA/'source_inventory.csv')==plan['inventory_sha256']
    assert len(plan['jobs'])==55 and len(plan['outer_inner_splits'])==110
    save(HERE/'protocol_lock.json',dict(status='LOCKED_FOR_REANALYSIS_NOT_PREREGISTERED',date='2026-12-12',
         source_policy='Reused inspected data. No independent blind-test claim.',
         seed=41,epochs=40,train_guard=.97,arms=['A5','A6'],
         augmentation='Same round6 sampler, filtered training rows only; deterministic pair index 1000+11*a+b.',
         threshold_policy='Same score.search grid, objective and limits as round6; fallback uniform .7 if no valid configuration.',
         branch_selection='Report both arms. No production deployment or acceptance change.',
         sources={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in sorted(paths)}))
    print('Protocol locked before tensors/train',flush=True)


def preflight():
    locked()
    a,b='S01','S02'
    plan=read(PLAN)
    for split in plan['outer_inner_splits']:
        pair=sorted([split['outer'],split['inner']])
        job=next(j for j in plan['jobs'] if j['pair']==pair)
        sets=[set(job['train_ids']),set(split['calibration_ids']),set(split['outer_test_ids'])]
        assert all(not x&y for x,y in itertools.combinations(sets,2))
    # Validate reused recorder on the same first source, frames and checkpoints.
    models=[(size,recorder.load_model(PRIOR/'checkpoints'/f'{arm}__41__S01.pt',size,17))
            for arm,size in [('A5',197),('A6',317)]]
    row=recorder.rows_for('S01','base')[0]
    out=recorder.run_rows([row],'base',0,models,recorder.LABELS6)
    diffs=[]
    with np.load(PRIOR/'records/base__portrait_crop__S01.npz') as z:
        meta=json.loads(str(z['meta']))
        for r in out:
            idx=next(i for i,m in enumerate(meta) if m['id']==r['id'] and m['hz']==r['hz'])
            assert np.array_equal(z[f'{idx}_steps'],r['steps'])
            assert np.array_equal(z[f'{idx}_lengths'],r['lengths'])
            diff=float(np.max(np.abs(z[f'{idx}_probs']-r['probs'])))
            assert diff<1e-6,diff
            diffs.append(diff)
    save(HERE/'preflight.json',dict(status='PASS',splits=110,recorder_conditions=2,
                                  recorder_max_abs_probability_diff=max(diffs),source_id=row['id']))
    print('Preflight PASS',max(diffs),flush=True)


def train_arm(arm,pair,X,y,tensor_hash):
    name=f'{arm}__41__{pair}'
    cp=HERE/'checkpoints'/f'{name}.pt'
    result_path=HERE/'training_results'/f'{name}.json'
    if cp.exists() and result_path.exists():
        r=read(result_path)
        assert r['tensor_sha256']==tensor_hash and r['checkpoint_sha256']==sha(cp)
        assert r['guard_passed'], 'Prior training failed; do not silently retry or change recipe'
        return
    print('TRAIN',name,'samples',len(y),flush=True)
    old=bt.old;k=old.v.k
    old.v.OUT=old.base.OUT=HERE
    old.base.CURRENT_JOB=(arm,41,pair)
    k.new_model=lambda:VSLBiLSTM(input_size=197 if arm=='A5' else 317,num_classes=17)
    k.CLASSES=list(bt.CLASSES);k.LABEL=dict(bt.LABEL);old.v.v2.U=bt.LABEL['UNKNOWN']
    rate=old.v.stable.learning_rate
    started=time.monotonic()
    def progress(epoch,epochs):
        if epoch%5==0: print('EPOCH',name,epoch,'elapsed_s',round(time.monotonic()-started),flush=True)
        return rate(epoch,epochs)
    old.v.stable.learning_rate=progress
    try:
        state,acc=old.base.fit(X[:,:,:197].astype(np.float32) if arm=='A5' else X,y,41,epochs=40)
    finally:
        old.v.stable.learning_rate=rate
    cp.parent.mkdir(exist_ok=True)
    tmp=cp.with_suffix('.tmp.pt')
    torch.save(dict(state_dict=state,job=(arm,41,pair),classes=list(bt.CLASSES),
                    input_size=197 if arm=='A5' else 317,train_accuracy=acc,train_samples=len(y)),tmp)
    tmp.replace(cp)
    save(result_path,dict(arm=arm,pair=pair,samples=len(y),accuracy=acc,guard_passed=bool(acc>=.97),
                         elapsed_s=time.monotonic()-started,tensor_sha256=tensor_hash,checkpoint_sha256=sha(cp)))
    assert acc>=.97, 'Training guard failed; preserve failed result, stop pair'
    print('TRAIN_DONE',name,'accuracy',acc,'seconds',round(time.monotonic()-started),flush=True)


def run_pair(a,b):
    locked()
    assert read(HERE/'preflight.json')['status']=='PASS'
    a,b=sorted([a,b]);pair=a+'_'+b
    plan=read(PLAN);job=next(j for j in plan['jobs'] if j['pair']==[a,b])
    ids=set(job['train_ids']);groups=tuple(job['train_groups'])
    rows=[r for r in bt.round6_rows() if r['id'] in ids]
    assert len(rows)==len(ids)
    for outer,inner in [(a,b),(b,a)]:
        split=next(s for s in plan['outer_inner_splits'] if s['outer']==outer and s['inner']==inner)
        assert not ids & (set(split['calibration_ids'])|set(split['outer_test_ids']))
    tensor=HERE/'tensors'/f'{pair}.npz'
    if not tensor.exists():
        print('BUILD',pair,len(rows),'source rows',flush=True)
        fold_id=1000+int(a[1:])*11+int(b[1:])
        meta,x=bt.make_meta(rows,groups,fold_id)
        X,y,valid,records=bt.build_arrays(meta,x,groups,fold_id,bt.LABEL,bt.features_a6,317)
        assert all(r['id'] in ids for r in records)
        assert set(y[valid].tolist())==set(range(17))
        assert np.isfinite(X[valid]).all()
        save(HERE/'tensors'/f'{pair}.json',records)
        write_npz(tensor,X=X,y=y,valid=valid)
        del X,y,x,meta,records
    with np.load(tensor) as z:
        valid=z['valid'];X=z['X'][valid].copy();y=z['y'][valid].copy()
    tensor_hash=sha(tensor)
    for arm in ('A5','A6'):train_arm(arm,pair,X,y,tensor_hash)
    del X,y
    models=[(size,recorder.load_model(HERE/'checkpoints'/f'{arm}__41__{pair}.pt',size,17))
            for arm,size in [('A5',197),('A6',317)]]
    for outer,inner in [(a,b),(b,a)]:
        split=next(s for s in plan['outer_inner_splits'] if s['outer']==outer and s['inner']==inner)
        keep=set(split['calibration_ids'])
        val=[r for r in recorder.rows_for(inner,'base') if r['id'] in keep]
        assert {r['id'] for r in val}==keep
        for view in (0,1):
            dest=HERE/'records'/f'{outer}__{inner}__{recorder.VIEWS[view]}.npz'
            if dest.exists():continue
            print('RECORD',outer,inner,view,len(val),flush=True)
            out=recorder.run_rows(val,'base',view,models,recorder.LABELS6)
            names=('steps','lengths','probs','hands')
            meta=[{k:v for k,v in r.items() if k not in names} for r in out]
            write_npz(dest,meta=json.dumps(meta),**{f'{i}_{k}':r[k] for i,r in enumerate(out) for k in names})
    save(HERE/'completed'/f'{pair}.json',dict(status='PASS',pair=pair,models=2,record_files=4,
                                            protocol_sha256=sha(HERE/'protocol_lock.json')))
    print('PAIR_DONE',pair,flush=True)


def status():
    completed=list((HERE/'completed').glob('*.json')) if (HERE/'completed').exists() else []
    trained=list((HERE/'training_results').glob('*.json')) if (HERE/'training_results').exists() else []
    print(json.dumps(dict(completed_pairs=len(completed),total_pairs=55,trained_models=len(trained),
                          total_models=110,failed=[p.name for p in trained if not read(p)['guard_passed']])),flush=True)


def all_pairs(workers):
    locked();assert 1<=workers<=2
    assert read(HERE/'preflight.json')['status']=='PASS'
    (HERE/'logs').mkdir(exist_ok=True)
    def work(pair):
        name='_'.join(pair)
        if (HERE/'completed'/f'{name}.json').exists():return name,0
        with (HERE/'logs'/f'{name}.log').open('w',encoding='utf-8') as f:
            r=subprocess.run([sys.executable,'-X','utf8',str(Path(__file__)),'pair',*pair],stdout=f,stderr=subprocess.STDOUT)
        return name,r.returncode
    jobs=[j['pair'] for j in read(PLAN)['jobs']]
    with ThreadPoolExecutor(workers) as pool:
        pending={pool.submit(work,p):p for p in jobs}
        for f in as_completed(pending):
            name,code=f.result();print('JOB_DONE',name,code,flush=True)
            if code:
                for future in pending:future.cancel()
                raise RuntimeError('Pair failed; queued work cancelled, inspect '+name)
    nested_score()


def nested_score():
    locked()
    assert len(list((HERE/'completed').glob('*.json')))==55
    scorer.init()  # old outer predictions; models have direct signer exclusion
    dec=scorer.Decoding(scorer.LABELS6)
    chosen={a:{} for a in ('A5','A6')};scores={a:{} for a in ('A5','A6')}
    for outer in bt.PEOPLE:
        names=[('base',view,inner,HERE/'records'/f'{outer}__{inner}__{view}.npz')
               for inner in bt.PEOPLE if inner!=outer for view in scorer.VIEWS]
        calibration=scorer.load(None,names,dec,(0,1))
        test=[r for r in scorer.BASE if r.fold==outer]
        for index,arm in enumerate(('A5','A6')):
            best,thresholds=scorer.search(calibration,index,scorer.LABELS6[:-1])
            chosen[arm][outer]=dict(valid=best is not None,thresholds=thresholds)
            save(HERE/'thresholds'/f'{arm}__{outer}.json',chosen[arm][outer])
            table=scorer.tally(test,lambda r:r.shown(index,thresholds))
            scores[arm][outer]={f'{v}|{h}':dict(t) for (v,h),t in table.items()}
            print('SCORED',outer,arm,flush=True)
    save(HERE/'nested_result.json',dict(status='CORRECTED_NESTED_REANALYSIS',chosen=chosen,per_signer=scores,
         note='Previously inspected dataset; not an independent blind test. No acceptance or deployment decision.',
         protocol_sha256=sha(HERE/'protocol_lock.json')))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['lock','preflight','pair','all','status','score'])
    p.add_argument('people',nargs='*');p.add_argument('--workers',type=int,default=2);args=p.parse_args()
    if args.command=='lock':lock_protocol()
    elif args.command=='preflight':preflight()
    elif args.command=='pair':run_pair(*args.people)
    elif args.command=='all':all_pairs(args.workers)
    elif args.command=='status':status()
    elif args.command=='score':nested_score()
