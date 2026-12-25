import csv,json,numpy as np
from pathlib import Path
ROOT=Path('d:/Projects/deaf_connnect_viet_nam/main/DeafConnect')
DS=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs'
HAND=DS/'k12_candidate_2026_11_29/landmarks'
POSE=ROOT/'jetson/docs/evidence/v12_pose_train_2026_12_05/frames/original'
MAN=DS/'k12_demo_v11_loose_2026_11_30/source_manifest.csv'
TIPS=[4,8,12,16,20]; PALM=[0,5,9,13,17]
CHEST,BELLY=np.array([0.,.45]),np.array([0.,1.10])
def manifest():
    rows=list(csv.DictReader(open(MAN,encoding='utf-8-sig')))
    cur={r['path'].split('/')[-1]:r for r in csv.DictReader(open(DS/'sign_region_review/sign_region_review.csv',encoding='utf-8-sig'))}
    for r in rows:
        c=cur.get(r['path'].split('/')[-1])
        if c and r['label']!='UNKNOWN': r['start_s'],r['end_s']=c['reviewed_sign_start_s'],c['reviewed_sign_end_s']
    return rows
def frames(r):
    with np.load(HAND/(r['id']+'.npz')) as z: t,h,hs,shape=z['times'],z['points'],z['seen'],z['shape']
    with np.load(POSE/(r['id']+'.npz')) as z: p=z['p']
    H,W=shape; px=np.array([W,H])
    if r['label']=='UNKNOWN': m=np.ones(len(t),bool)
    else: m=(t>=float(r['start_s'])-1e-6)&(t<=float(r['end_s'])+1e-6)
    out=[]
    for i in np.where(m)[0]:
        q=p[i]; vis=q[:,4]>.5
        if not (vis[11] and vis[12]): continue
        P=q[:,:2]*px; mid=(P[11]+P[12])/2; u=np.linalg.norm(P[11]-P[12])
        B=(P-mid)/u
        lm={'eye':(B[2]+B[5])/2,'nose':B[0],'mouth':(B[9]+B[10])/2,'earL':B[7],'earR':B[8],'chest':CHEST,'belly':BELLY,
            'elbowL':B[13],'elbowR':B[14]}
        for side in range(2):
            if not hs[i,side]: continue
            X=(h[i,side,:,:2]*px-mid)/u
            out.append((r['id'],side,X,lm))
    return out
def vec(X,lm,which):
    size=np.linalg.norm(X[9]-X[0])+1e-6
    shape=((X[1:]-X[0])/size).ravel()
    palm=X[PALM].mean(0)
    targets=[lm['eye'],lm['nose'],lm['mouth'],min((lm['earL'],lm['earR']),key=lambda e:np.linalg.norm(palm-e)),lm['chest'],lm['belly']]
    pts=[palm,X[8]] if which=='A' else [palm]+[X[k] for k in TIPS]
    pos=np.concatenate([np.concatenate([pt-tg for tg in targets]) for pt in pts])
    f=[shape,pos]
    if which=='B+':
        d=np.array([[np.linalg.norm(X[k]-tg) for tg in targets] for k in TIPS])  # 5x6 distances
        f+= [d.ravel(), (d.min(0)<.25).astype(float), [d.min()]]
    return np.concatenate(f)
