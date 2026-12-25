import os,sys,csv,json,time,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
os.environ['TF_CPP_MIN_LOG_LEVEL']='3'
ROOT=Path(__file__).resolve().parents[4]; OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'jetson'))
MAN=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv'
def run(row):
 import cv2,numpy as np,mediapipe as mp
 from yanshee_client.camera import crop_portrait,rotate_upright
 cv2.setNumThreads(1)
 dest=OUT/'frames'/ (row['id']+'.npz')
 if dest.exists(): return row['id']
 src=ROOT/row['path']
 if not src.exists(): src=ROOT/'AI_edge/dataset/VSL_2011_12g_5p'/row['path']
 cap=cv2.VideoCapture(str(src));cap.set(cv2.CAP_PROP_ORIENTATION_AUTO,1)
 fps=cap.get(cv2.CAP_PROP_FPS);assert fps>0,(row['id'],src)
 opts=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=(OUT/'pose_landmarker_lite.task').read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO)
 trackers=[mp.tasks.vision.PoseLandmarker.create_from_options(opts) for _ in range(3)]
 points=[];times=[];lat=[];n=0;step=max(1,round(fps/30))
 def canvas(im,w,h):
  s=min(w/im.shape[1],h/im.shape[0]); a=cv2.resize(im,None,fx=s,fy=s,interpolation=cv2.INTER_AREA); b=np.zeros((h,w,3),np.uint8); y=(h-a.shape[0])//2;x=(w-a.shape[1])//2;b[y:y+a.shape[0],x:x+a.shape[1]]=a;return b
 while True:
  ok,im=cap.read()
  if not ok:break
  if n%step==0:
   at=round(n*1000/fps); wide=canvas(im,1280,720); upright=canvas(im,720,1280)
   frames=[cv2.resize(wide,(640,480)),crop_portrait(wide),rotate_upright(cv2.rotate(upright,cv2.ROTATE_90_COUNTERCLOCKWISE),'cw')]
   pp=[];ll=[]
   for tr,frame in zip(trackers,frames):
    frame=cv2.imdecode(cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,80])[1],1)
    image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));t=time.perf_counter();r=tr.detect_for_video(image,at);ll.append((time.perf_counter()-t)*1000)
    p=np.zeros((33,5),np.float32)
    if r.pose_landmarks:p[:]=[[q.x,q.y,q.z,q.visibility,q.presence] for q in r.pose_landmarks[0]]
    pp.append(p)
   points.append(pp);times.append(at);lat.append(ll)
  n+=1
 cap.release()
 for tr in trackers:tr.close()
 np.savez_compressed(dest,p=np.array(points),t=np.array(times),ms=np.array(lat),fps=fps,source_sha256=row['sha256'])
 return row['id']
def summarize(rows):
 import numpy as np
 groups={};total=0
 for row in rows:
  with np.load(OUT/'frames'/(row['id']+'.npz')) as z:p=z['p'];t=z['t']/1000;ms=z['ms']
  sign=row['label']!='UNKNOWN';mask=(t>=float(row['start_s']))&(t<=float(row['end_s'])) if sign else np.ones(len(t),bool)
  total+=len(t)
  for j,view in enumerate(['landscape','portrait_crop','rotated']):
   a=p[mask,j];valid=(a[:,:,3]>=.5)&(a[:,:,4]>=.5)&(a[:,:,0]>=0)&(a[:,:,0]<=1)&(a[:,:,1]>=0)&(a[:,:,1]<=1)
   counts=[len(a),int(valid[:,[11,12]].all(1).sum()),int(valid[:,[13,14]].all(1).sum()),int(valid[:,0].sum()),int(valid[:,[7,8]].all(1).sum())]
   key=(row['group'] if sign else 'UNKNOWN')+'|'+view
   if key not in groups:groups[key]=dict(counts=np.zeros(5,dtype=int),lat=[],videos=0)
   groups[key]['counts']+=counts;groups[key]['lat'].extend(ms[:,j].tolist());groups[key]['videos']+=1
 result={}
 for key,g in groups.items():
  c=g['counts'];result[key]=dict(videos=g['videos'],frames=int(c[0]),both_shoulders_pct=100*c[1]/c[0],both_elbows_pct=100*c[2]/c[0],nose_pct=100*c[3]/c[0],both_ears_pct=100*c[4]/c[0],pose_ms_p50=float(np.median(g['lat'])),pose_ms_p95=float(np.percentile(g['lat'],95)))
 report=dict(videos=len(rows),source_frames=total,pose_inferences=total*3,groups=result,jetson='NOT_RUN',hands_plus_pose='NOT_RUN',model_sha256=hashlib.sha256((OUT/'pose_landmarker_lite.task').read_bytes()).hexdigest(),manifest_sha256=hashlib.sha256(MAN.read_bytes()).hexdigest(),scope='simulated views, CPU concurrent extraction; not live camera or serial throughput')
 (OUT/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
if __name__=='__main__':
 (OUT/'frames').mkdir(exist_ok=True); rows=list(csv.DictReader(MAN.open(encoding='utf-8-sig')))
 import mediapipe as mp
 (OUT/'environment.json').write_text(json.dumps(dict(python=sys.version,mediapipe=mp.__version__)))
 with ProcessPoolExecutor(4) as ex:
  for i,r in enumerate(ex.map(run,rows)):print(i+1,r,flush=True)
 summarize(rows)
