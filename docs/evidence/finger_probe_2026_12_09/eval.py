from feat import *
import pickle,collections,sys
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
data=pickle.load(open('frames.pkl','rb'))
def clipvec(fr,which):
    parts=[]
    for side in range(2):
        V=np.array([vec(X,lm,which) for _,s,X,lm in fr if s==side])
        if len(V)==0: parts+= [np.zeros(DIM[which]*2),[0.]]
        else: parts+= [V.mean(0),V.min(0) if which=='B+' else V.std(0),[len(V)]]
    return np.concatenate([np.ravel(p) for p in parts])
DIM={}
r0,f0=next(iter(data.values()))
for w in ('A','B','B+'): DIM[w]=len(vec(f0[0][2],f0[0][3],w))
def run(which,drop=()):
    ids=[k for k,(r,f) in data.items() if r['label'] not in ('UNKNOWN',)+tuple(drop)]
    X=np.array([clipvec(data[k][1],which) for k in ids]); y=np.array([data[k][0]['label'] for k in ids]); g=np.array([data[k][0]['person'] for k in ids])
    pred=np.empty(len(y),object)
    for p in sorted(set(g)):
        m=make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=3000)).fit(X[g!=p],y[g!=p]); pred[g==p]=m.predict(X[g==p])
    conf=collections.Counter((a,b) for a,b in zip(y,pred) if a!=b)
    per={c:f"{sum((y==c)&(pred==c))}/{sum(y==c)}" for c in sorted(set(y))}
    return (y==pred).sum(),len(y),per,conf.most_common(8)
for w in ('A','B','B+'):
    ok,n,per,conf=run(w); print(w,'dims',DIM[w],'correct',ok,'/',n); print('  ',per); print('  ',conf)
