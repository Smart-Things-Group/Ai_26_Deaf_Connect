"""Replay khung dọc qua RollingRecognizer thật, thêm đặc trưng Pose tại cùng mốc cửa sổ."""
import argparse
import collections
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path[:0]=[str(ROOT/'AI_edge/vsl'),str(ROOT/'AI_edge'),str(ROOT/'jetson')]

import numpy as np
import torch
import k12_v11_demo as old
from model import VSLBiLSTM
from pose_features import features,features_a4,mirror_pose,sample_pose,IDS,IDS_A4,SWAP,SWAP_A4
from server.recognition import rolling_decoder as rd
from server.recognition.hand_policy import canonical,mirror,two_handed
from server.recognition.rolling_recognizer import RollingRecognizer

LABELS=tuple(old.SIGNS)+('UNKNOWN',)
SIZES={'A0':126,'A1':128,'A2':151,'A3':179,'A4':167}
POSE=HERE.parent/'pose_feasibility_2026_12_05/frames'


class PoseDecoder(rd.RollingDecoder):
    def __init__(self,score,labels,on_step):
        super().__init__(score,labels,on_step)
        self.skipped_no_shoulders=0

    def _window_scores(self,now):
        config,scores=self.config,[]
        for length in rd.LENGTHS_S:
            if now-length<self._first-rd.EARLY_S or length>config.max_length_s+rd.EPS:continue
            window=[s for s in self._samples if now-length-rd.EPS<s[0]<=now+rd.EPS]
            if len(window)<rd.MIN_SAMPLES:continue
            hands=sum(1 for s in window if any(s[2]))/len(window)
            if hands>0 and hands+rd.EPS>=config.min_hand_fraction:
                target=np.linspace(window[0][0],window[-1][0],30)
                probability=self._score(rd.resample(window),target)
                if probability is None:
                    self.skipped_no_shoulders+=1
                else:scores.append((length,probability,hands))
        return scores


def score_fold(job):
    arm,fold,view,limit,variant,mirror2=job  # mirror2=False: bỏ chấm hai chiều khi ký hai tay (v12_round3 criteria)
    torch.set_num_threads(1)
    size=SIZES[arm]
    ck=torch.load(HERE/'checkpoints'/f'{arm}__41__{fold}.pt',map_location='cpu',weights_only=True)
    model=VSLBiLSTM(input_size=size,num_classes=13)
    model.load_state_dict(ck['state_dict']);model.eval()

    def run(x):
        with torch.no_grad():
            t=torch.from_numpy(np.ascontiguousarray(x[None],np.float32))
            return torch.softmax(model(t),1).numpy()[0]

    meta,_=old.v.dataset(fold);groups=old.v.fold_groups(fold)[1]
    rows=[m for m in meta if m['kind'] in ('sign','whole') and m['group'] in groups]
    if variant!='base':rows=[m for m in rows if m['label']!='UNKNOWN']
    cache=HERE/'frames/replay_base' if variant=='base' else HERE/'frames/replay_variants'/variant
    if limit is not None:
        available={p.stem for p in cache.glob('*.npz')}
        rows=[m for m in rows if m['id'] in available][:limit]
    result=[]
    for k,m in enumerate(rows):
        with np.load(cache/(m['id']+'.npz')) as z:
            ms=z['t'].copy();hands=z['x'][:,view].copy()
            if variant!='base':pose=z['p'][:,view].copy()
        if variant=='base':
            with np.load(POSE/(m['id']+'.npz')) as z:pose=z['p'][:,view+1].copy();assert np.array_equal(ms,z['t'])
        shape=(640,480) if view==0 else (640,360)
        # Exactly the server training-view correction: crop 480x640 -> 360x640.
        kx=(shape[1]/shape[0])/rd.TRAIN_ASPECT
        pose[:,:,0]=(pose[:,:,0]-.5)*kx+.5
        clock=ms/1000
        # Sửa 06-12-2026: bảng ảnh bên dưới đặt tay ở mốc ms+1000 nên bộ giải mã chạy theo clock+1 s.
        # Pose phải dùng CÙNG đồng hồ đó; bản cũ dùng clock nên Pose lệch 1 s so với tay và mọi cửa sổ ở giây cuối clip bị bỏ.
        OFFSET_MS=1000
        pose_clock=(ms+OFFSET_MS)/1000

        class Model:
            labels,rolling,composes=LABELS,True,True

            @staticmethod
            def probabilities(x,target=None):
                base=canonical(x);flipped=not np.array_equal(base,x)
                if arm=='A0':
                    p=run(base)
                    if mirror2 and two_handed(base):
                        q=run(mirror(base))
                        if q[:12].max()>p[:12].max():p=q
                    return p
                assert target is not None
                ids,swap=(IDS_A4,SWAP_A4) if arm=='A4' else (IDS,SWAP)
                make=(lambda h,a,b,c:features_a4(h,a,b,(640,360),c)) if arm=='A4' else (lambda h,a,b,c:features(h,a,b,(640,360),arm,c))
                xy,seen,ok=sample_pose(pose_clock,pose,target,ids)
                if flipped:xy,seen=mirror_pose(xy,seen,swap)
                f=make(base,xy,seen,ok)
                if f is None:return None
                p=run(f)
                if mirror2 and two_handed(base):
                    other_xy,other_seen=mirror_pose(xy,seen,swap)
                    other=make(mirror(base),other_xy,other_seen,ok)
                    q=run(other)
                    if q[:12].max()>p[:12].max():p=q
                return p

        class Landmarks:
            def __init__(self,table):self.table=table;self.shape=shape
            def track(self,jpeg,at):return self.table[at]

        for hz in (15,30):
            start=clock[0]+np.random.default_rng([7,k]).random()/hz
            indices=np.unique(np.abs(clock[None]-np.arange(start,clock[-1],1/hz)[:,None]).argmin(1))
            table={int(ms[i])+OFFSET_MS:hands[i] for i in indices}
            first=min(table)
            for n in range(1,hz//2+1):table[first-round(n*1000/hz)]=np.zeros(126,np.float32)
            last=max(table)
            for n in range(1,2*hz+1):table[last+round(n*1000/hz)]=np.zeros(126,np.float32)
            rec=RollingRecognizer(Landmarks(table),Model)
            if arm!='A0':rec._decoder=PoseDecoder(Model.probabilities,Model.labels,rec._on_step)
            labels=[];flagged=False
            for at in sorted(table):
                outcome=rec.process(b'',at)
                if outcome:labels.append(outcome.label)
                flagged|=any(r.signing for r in rec.take_rejections())
            result.append(dict(arm=arm,fold=fold,variant=variant,view=('portrait_crop','rotated')[view],hz=hz,id=m['id'],
                               group=m['group'],expected=m['label'],shown=labels,flagged=flagged,
                               skipped_no_shoulders=getattr(rec._decoder,'skipped_no_shoulders',0)))
    return result


def summarize(rows):
    summary={}
    for r in rows:
        key=f"{r['arm']}|{r['variant']}|{r['view']}|{r['hz']}"
        c=summary.setdefault(key,collections.Counter())
        if r['expected']=='UNKNOWN':
            c['unknown_n']+=1;c['unknown_to_word']+=bool(r['shown'])
            if r['group']=='U-A':c['ua_to_word']+=bool(r['shown'])
        else:
            c['sign_n']+=1;c['correct']+=r['shown']==[r['expected']]
            c['missed']+=not r['shown']
            c['cross_sign']+=sum(x!=r['expected'] for x in r['shown'])
            c['duplicate']+=max(0,r['shown'].count(r['expected'])-1)
            c['correct_'+r['expected']]+=r['shown']==[r['expected']]
        c['skipped_no_shoulders_windows']+=r['skipped_no_shoulders']
    return {k:dict(v) for k,v in summary.items()}


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('arms',nargs='+',choices=SIZES);ap.add_argument('--view',choices=['crop','rotated','both'],default='both');ap.add_argument('--jobs',type=int,default=5);ap.add_argument('--limit',type=int);ap.add_argument('--variant',choices=['base','zoom_080','zoom_120','shift_left','shift_right'],default='base');ap.add_argument('--output');ap.add_argument('--no-two-hand-mirror',action='store_true');args=ap.parse_args()
    views=range(2) if args.view=='both' else ([0] if args.view=='crop' else [1])
    jobs=[(arm,fold,view,args.limit,args.variant,not args.no_two_hand_mirror) for arm in args.arms for view in views for fold in old.v.PEOPLE]
    with ProcessPoolExecutor(args.jobs) as pool:
        rows=[r for part in pool.map(score_fold,jobs) for r in part]
    report={'summary':summarize(rows),'per_video':rows,'mediapipe':'0.10.31'}
    filename=args.output or (f"score_{'_'.join(args.arms).lower()}_{args.variant}"+('_smoke' if args.limit else '')+'.json')
    output=HERE/filename;text=json.dumps(report,ensure_ascii=False,indent=2)
    output.write_text(text,encoding='utf-8');assert output.read_text(encoding='utf-8')==text
    print(json.dumps(report['summary'],ensure_ascii=False),flush=True)
