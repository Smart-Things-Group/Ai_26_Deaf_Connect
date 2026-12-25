import csv,json,sys,numpy as np
sys.path.insert(0,'.')
import dataset_sign_review as review
def load(out):
    clips={c['path']:c for c in json.loads((out/'manifest.json').read_text(encoding='utf-8'))['clips']}
    rows=list(csv.DictReader(open(out/'sign_region_review.csv',encoding='utf-8-sig')))
    return clips,rows
def hands(out,c):
    with np.load(out/'ai_boundary_v2/hands'/(c['id']+'.npz')) as z: return z['points'],z['seen'],z['times']
def onset(p,seen,t,drop,first_lost):
    y=np.where(seen,p[:,:,0,1],np.nan)
    base=np.nanmedian(np.nanmin(y[:3],axis=1))
    for i in range(len(t)):
        m=np.nanmin(y[i]) if seen[i].any() else np.nan
        lost=first_lost and seen[:i,1].any() and not seen[i,1]
        if (not np.isnan(m) and m<=base-drop) or lost: return i
    return None
