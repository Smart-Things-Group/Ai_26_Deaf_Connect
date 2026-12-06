"""Tạo tensor A5 (v12_round5_2026_12_07/criteria.md), cùng sampler/augment với build_tensors.py; vẫn đối chiếu từng bit A0 với V11."""
import sys,json,hashlib
from pathlib import Path
from functools import lru_cache
import numpy as np
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[3]
sys.path.insert(0,str(ROOT/'AI_edge/vsl'))
import k12_v11_demo as old
from pose_features import sample_pose,mirror_pose,geometry_pose,features_a5,IDS_A4,SWAP_A4
v=old.v;PRIOR=old.OUT

@lru_cache(maxsize=512)
def dense(id):
 t,p,s=v.dense(id)
 with np.load(OUT/'frames/original'/(id+'.npz')) as z:
  assert np.array_equal(t,z['t']);pose=z['p'].copy();shape=tuple(z['shape'])
 return t,p,s,pose,shape

def build(fold):
 meta,x=v.dataset(fold);groups=v.ALL_GROUPS if fold=='FINAL' else v.fold_groups(fold)[0]
 outputs=[];records=[];labels=[]
 def add(hand,m,target,flip,g=None,rng=None):
  t,_,_,p,shape=dense(m['id']);pose,seen,ok=sample_pose(t,p,target,IDS_A4)
  if flip:pose,seen=mirror_pose(pose,seen,SWAP_A4)
  if g is not None:pose=geometry_pose(pose,seen,g,rng,v.v4.ASPECT)
  value=features_a5(hand,pose,seen,shape,ok)
  outputs.append((hand,np.zeros((30,197),np.float32) if value is None else value));labels.append(v.k.LABEL[m['label']])
  records.append(dict(id=m['id'],group=m['group'],label=m['label'],start_s=float(target[0]),end_s=float(target[-1]),has_shoulders=value is not None,source_sha256=m['source_sha256']))
 for i,m in enumerate(meta):
  if m['group'] not in groups or m['kind'] not in ('sign','whole','train_window'):continue
  t,p,s,_,_=dense(m['id']);a,b=float(m['start_s']),float(m['end_s']);clock=v.times_for(t,a,b)
  base=x[i].copy();train_flip=m['kind']=='sign' and (m['group'],m['label']) in v.v6.TRAIN_MIRROR
  flip=(m['canonical_mirrored']=='True')^train_flip
  if train_flip:base=v.v4.mirror(base)
  add(base,m,clock,flip)
  for copy in range(v.UNKNOWN_COPIES if m['label']=='UNKNOWN' else v.SIGN_COPIES):
   rng=np.random.default_rng([829,v.ARMS.index('phase_geometry'),i,copy,5 if fold=='FINAL' else v.PEOPLE.index(fold)])
   factors=np.clip(v.v6.durations(base,'phases',rng),.75,1.3);c=np.r_[0,np.cumsum(factors)];pos=np.interp(np.arange(30),c/c[-1]*29,np.arange(30));target=np.interp(pos,np.arange(30),clock)
   hand=v.sample_at(t,p,s,a,b,target)
   if flip:hand=v.v4.mirror(hand)
   hand,g=v.v4.geometry(hand,rng)
   if float(np.sqrt(((hand-base)**2).mean()))>v.k.MIN_RMS:add(hand,m,target,flip,g,rng)
 for i,m in enumerate(meta):
  if m['kind']!='sign' or m['group'] not in groups:continue
  t,p,s,_,_=dense(m['id']);train_flip=(m['group'],m['label']) in v.v6.TRAIN_MIRROR
  for copy in range(4):
   rng=np.random.default_rng([1103,i,copy,5 if fold=='FINAL' else v.PEOPLE.index(fold)])
   pads=(.15,.15) if copy==0 else tuple(rng.uniform(0,.15,2));a,b=old.loose_bounds(t,float(m['start_s']),float(m['end_s']),*pads)
   hand,mirrored=v.v5.canonical(v.k.sample(t,p,s,a,b)[0]);flip=bool(mirrored)^train_flip
   if train_flip:hand=v.v4.mirror(hand)
   target=v.times_for(t,a,b);g=None
   if copy:
    factors=np.clip(v.v6.durations(hand,'phases',rng),.75,1.3);c=np.r_[0,np.cumsum(factors)];pos=np.interp(np.arange(30),c/c[-1]*29,np.arange(30));target=np.interp(pos,np.arange(30),target)
    hand=v.sample_at(t,p,s,a,b,target)
    if flip:hand=v.v4.mirror(hand)
    hand,g=v.v4.geometry(hand,rng)
   add(hand,m,target,flip,g,rng)
 A0=np.stack([z[0] for z in outputs]);A5=np.stack([z[1] for z in outputs]);y=np.array(labels,dtype=np.int64);valid=np.array([r['has_shoulders'] for r in records])
 reference,expected,_=old.build(meta,x,groups,'loose',fold)
 assert np.array_equal(A0,reference) and np.array_equal(y,expected),'A0 differs from V11 builder'
 assert np.isfinite(A5).all() and A5.shape[1:]==(30,197)
 assert {r['group'] for r in records}<=set(groups)
 if fold!='FINAL':assert not set(groups)&set(v.fold_groups(fold)[1])
 for side in range(2):
  flag=A5[:,:,194+side];hand=A5[:,:,side*97:(side+1)*97];assert (hand[flag==0]==0).all()
 dest=OUT/'tensors_a5';dest.mkdir(exist_ok=True)
 np.savez_compressed(dest/(fold+'.npz'),A5=A5,y=y,valid=valid)
 (dest/(fold+'.json')).write_text(json.dumps(records,ensure_ascii=False),encoding='utf-8')
 report=dict(fold=fold,samples=len(y),A0_exact=True,skipped_no_shoulders=int((~valid).sum()),skipped_sign=int(((~valid)&(y!=12)).sum()),skipped_unknown=int(((~valid)&(y==12)).sum()),sha256=hashlib.sha256((dest/(fold+'.npz')).read_bytes()).hexdigest())
 return report
if __name__=='__main__':
 reports=[]
 for fold in ['S01','S02','S03','S04','S05','FINAL']:
  r=build(fold);reports.append(r);print(json.dumps(r),flush=True)
 (OUT/'preprocessing_a5.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
