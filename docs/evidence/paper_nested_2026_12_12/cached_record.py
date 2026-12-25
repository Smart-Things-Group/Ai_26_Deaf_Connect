"""Exact, content-addressed feature memoization for research recording only.

The original recorder, pose sampling, models and decoder still execute. Cache
keys bind every feature argument and the frozen protocol. No synthetic scores.
"""
import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np


class FeatureCache:
    def __init__(self, runner):
        self.r = runner
        self.original_run = runner.recorder.run_rows
        self.original_load = runner.recorder.load_cache
        self.original_features = runner.recorder.features_a6
        self.namespace = runner.sha(runner.HERE/'protocol_lock.json')
        self.directory = runner.HERE/'feature_cache'/self.namespace
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = None
        self.values = {}
        self.dirty = False
        self.hits = self.misses = 0

    def flush(self):
        if not self.dirty or self.path is None:
            return
        # Workers may encounter the same clip. Unique temporary paths + replace
        # prevent partial reads; a last writer can only lose cache hits.
        tmp = self.path.with_name(self.path.stem+f'.{os.getpid()}.tmp.npz')
        np.savez_compressed(tmp, **self.values)
        tmp.replace(self.path)
        self.dirty = False

    def load(self, identifier, variant, view):
        self.flush()
        name = hashlib.sha256(json.dumps([identifier,variant,view]).encode()).hexdigest()
        self.path = self.directory/(name+'.npz')
        self.values = {}
        if self.path.exists():
            with np.load(self.path, allow_pickle=False) as z:
                self.values = {key:z[key] for key in z.files}
        return self.original_load(identifier,variant,view)

    def features(self, hand, xy, seen, shape, has_shoulders=True):
        digest = hashlib.sha256()
        for value in (hand,xy,seen,np.asarray(shape),np.asarray(has_shoulders)):
            value = np.asarray(value)
            digest.update(str((value.dtype.str,value.shape)).encode())
            digest.update(np.ascontiguousarray(value).tobytes())
        key = 'f'+digest.hexdigest()
        if key in self.values:
            self.hits += 1
            value = self.values[key]
            return None if value.size == 0 else value.copy()
        self.misses += 1
        value = self.original_features(hand,xy,seen,shape,has_shoulders)
        self.values[key] = np.empty(0,np.float32) if value is None else value.copy()
        self.dirty = True
        return value

    def run_rows(self, *args, **kwargs):
        recorder = self.r.recorder
        before = (self.hits,self.misses)
        started = time.perf_counter()
        recorder.load_cache,recorder.features_a6 = self.load,self.features
        try:
            return self.original_run(*args,**kwargs)
        finally:
            recorder.load_cache,recorder.features_a6 = self.original_load,self.original_features
            self.flush()
            self.values = {}
            print('FEATURE_CACHE',json.dumps(dict(hits=self.hits-before[0],
                  misses=self.misses-before[1],seconds=round(time.perf_counter()-started,3))),flush=True)


def validate(runner):
    runner.locked()
    cache = FeatureCache(runner)
    models = [(size,runner.recorder.load_model(runner.HERE/'checkpoints'/f'{arm}__41__S01_S02.pt',size,17))
              for arm,size in [('A5',197),('A6',317)]]
    rows = runner.recorder.rows_for('S02','base')
    selected = [rows[0],next(row for row in rows if row['label']=='UNKNOWN')]
    reports=[]
    for view in (0,1):
        for row in selected:
            args=([row],'base',view,models,runner.recorder.LABELS6)
            start=time.perf_counter(); reference=cache.original_run(*args); original_s=time.perf_counter()-start
            cold=cache.run_rows(*args)
            start=time.perf_counter(); warm=cache.run_rows(*args); warm_s=time.perf_counter()-start
            for actual in (cold,warm):
                assert len(actual)==len(reference)
                for a,b in zip(reference,actual):
                    assert a.keys()==b.keys()
                    for key in a:
                        if isinstance(a[key],np.ndarray):
                            assert np.array_equal(a[key],b[key]),(row['id'],view,key)
                        else:
                            assert a[key]==b[key],(row['id'],view,key)
            reports.append(dict(id=row['id'],label=row['label'],view=view,hz=[15,30],
                       windows=sum(len(x['probs']) for x in reference),all_fields_bitwise_equal=True,
                       original_seconds=original_s,warm_seconds=warm_s))
            print('PARITY_CASE_PASS',json.dumps(reports[-1]),flush=True)
    runner.save(runner.HERE/'cache_validation.json',dict(status='PASS',cases=reports,
                protocol_sha256=runner.sha(runner.HERE/'protocol_lock.json'),
                implementation_sha256=runner.sha(Path(__file__)),
                scope='Two source clips, two views, two rates, two trained models; all record fields exact. Not all-data validation.'))


if __name__=='__main__':
    import run
    validate(run)
