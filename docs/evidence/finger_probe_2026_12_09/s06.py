from feat import *
import pickle,collections
B=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/sign_region_review_8_12_2026'
rows=list(csv.DictReader(open(B/'sign_region_review.csv',encoding='utf-8-sig')))
clips={c['path']:c for c in json.load(open(B/'manifest.json',encoding='utf-8'))['clips']}
out={}
for r in rows:
    cid=clips[r['path']]['id']
    with np.load(B/'ai_boundary_v2/hands'/(cid+'.npz')) as z: h,hs,t=z['points'],z['seen'],z['times']
    with np.load('batch_pose/'+cid+'.npz') as z: p,shape=z['p'],z['shape']
    H,W=shape;px=np.array([W,H]); s,e=float(r['reviewed_sign_start_s']),float(r['reviewed_sign_end_s'])
    fr=[]
    for i in np.where((t>=s-1e-6)&(t<=e+1e-6))[0]:
        q=p[i];vis=q[:,4]>.5
        if not(vis[11] and vis[12]):continue
        P=q[:,:2]*px;mid=(P[11]+P[12])/2;u=np.linalg.norm(P[11]-P[12]);Bq=(P-mid)/u
        lm={'eye':(Bq[2]+Bq[5])/2,'nose':Bq[0],'mouth':(Bq[9]+Bq[10])/2,'earL':Bq[7],'earR':Bq[8],'chest':CHEST,'belly':BELLY,'elbowL':Bq[13],'elbowR':Bq[14]}
        for side in range(2):
            if hs[i,side]: fr.append((cid,side,(h[i,side,:,:2]*px-mid)/u,lm))
    out[cid]=(dict(label=r['label_code'],person='S06',id=cid),fr)
pickle.dump(out,open('s06.pkl','wb'))
# interpretable: per clip, min distance over sign frames (any hand)
names=['thumb','index','middle','ring','pinky']
def stats(fr):
    d=collections.defaultdict(list)
    for _,s,X,lm in fr:
        for k,tip in zip(names,TIPS):
            d[k+'-eye'].append(np.linalg.norm(X[tip]-lm['eye'])); d[k+'-mouth'].append(np.linalg.norm(X[tip]-lm['mouth']))
        d['palm-eye'].append(np.linalg.norm(X[PALM].mean(0)-lm['eye'])); d['palm-mouth'].append(np.linalg.norm(X[PALM].mean(0)-lm['mouth']))
    return {k:min(v) for k,v in d.items()}
for lab in ('K09','K14','K13'):
    S=[stats(f) for c,(r,f) in out.items() if r['label']==lab and f]
    keys=['palm-eye','palm-mouth','index-eye','index-mouth','thumb-eye','thumb-mouth','middle-eye','pinky-mouth']
    print(lab,len(S),' '.join(f"{k}={np.median([s[k] for s in S]):.2f}" for k in keys))
