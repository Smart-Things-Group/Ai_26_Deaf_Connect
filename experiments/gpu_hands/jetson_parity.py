import sys,time,numpy as np
sys.path[:0]=["/home/proe/Desktop/Deaf_connect","."]
from server.tools.bench_recognition import grab
from server.config import MODELS_PATH
from server.recognition.classifier import task_path
from server.recognition.landmarks import HandTracker,decode_rgb
from hands import Hands
from trt import nets
for clip in ("K01","K02","K12"):
    J=grab("S06_B02_%s_T01.mp4"%clip,150); t=HandTracker(task_path(MODELS_PATH)); A=[];Ta=[]
    for i,j in enumerate(J): s=time.perf_counter(); A.append(t.track(j,i*33)); Ta.append((time.perf_counter()-s)*1000)
    t.close(); A=np.array(A).reshape(-1,2,21,3)
    for k in ("fp32","fp16"):
        H=Hands(*nets(".",k)); H(decode_rgb(J[0])); H.reset(); B=[];Tb=[]
        for j in J: s=time.perf_counter(); B.append(H(decode_rgb(j))); Tb.append((time.perf_counter()-s)*1000)
        B=np.array(B).reshape(-1,2,21,3); a,b=A.any((2,3)),B.any((2,3)); m=a&b; d=np.linalg.norm((A-B)[m][...,:2]*[480,640],axis=-1)
        print(clip,k,"co giai ma JPEG: MediaPipe p50 %.1f p95 %.1f ms | GPU p50 %.1f p95 %.1f ms"%(*np.percentile(Ta,[50,95]),*np.percentile(Tb,[50,95])),"| khac thay tay %d/%d"%((a!=b).sum(),a.size),"lech px med %.3f p95 %.3f p99 %.2f"%tuple(np.percentile(d,[50,95,99])),flush=True)
