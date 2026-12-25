"""Bốn biến thể vị trí trên ảnh gốc trước khung server; tay và Pose cùng ảnh JPEG."""
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','3')
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'jetson'))
MAN=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv'
POSE_TASK=HERE.parent/'pose_feasibility_2026_12_05/pose_landmarker_lite.task'
VARIANTS={'zoom_080':(.8,0.),'zoom_120':(1.2,0.),'shift_left':(1.,-.15),'shift_right':(1.,.15)}


def run(row):
 import cv2,numpy as np,mediapipe as mp
 from server.config import MODELS_PATH
 from server.recognition.classifier import task_path
 from server.recognition.landmarks import HandTracker
 from yanshee_client.camera import crop_portrait,rotate_upright
 cv2.setNumThreads(1)
 src=ROOT/row['path']
 if not src.exists():src=ROOT/'AI_edge/dataset/VSL_2011_12g_5p'/row['path']
 with np.load(HERE.parent/'pose_feasibility_2026_12_05/frames'/(row['id']+'.npz')) as z:expected=z['t'].copy()
 def canvas(im,width,height,zoom,shift):
  scale=min(width/im.shape[1],height/im.shape[0])*zoom
  small=cv2.resize(im,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
  out=np.zeros((height,width,3),np.uint8)
  x=round((width-small.shape[1])/2+shift*width);y=(height-small.shape[0])//2
  xx0=max(0,x);xx1=min(width,x+small.shape[1]);yy0=max(0,y);yy1=min(height,y+small.shape[0])
  if xx1>xx0 and yy1>yy0:out[yy0:yy1,xx0:xx1]=small[yy0-y:yy1-y,xx0-x:xx1-x]
  return out
 for variant,(zoom,shift) in VARIANTS.items():
  dest=HERE/'frames/replay_variants'/variant/(row['id']+'.npz')
  if dest.exists():continue
  hands=[HandTracker(task_path(MODELS_PATH)) for _ in range(2)]
  options=mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=POSE_TASK.read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO,
                min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,min_tracking_confidence=.5)
  poses=[mp.tasks.vision.PoseLandmarker.create_from_options(options) for _ in range(2)]
  cap=cv2.VideoCapture(str(src));cap.set(cv2.CAP_PROP_ORIENTATION_AUTO,1)
  fps=cap.get(cv2.CAP_PROP_FPS);assert fps>0
  step=max(1,round(fps/30));timestamps=[];xx=[];pp=[];n=0
  while True:
   ok,im=cap.read()
   if not ok:break
   if n%step==0:
    at=round(n*1000/fps)
    wide=canvas(im,1280,720,zoom,shift);upright=canvas(im,720,1280,zoom,shift)
    frames=[crop_portrait(wide),rotate_upright(cv2.rotate(upright,cv2.ROTATE_90_COUNTERCLOCKWISE),'cw')]
    hx=[];px=[]
    for hand,pose,frame in zip(hands,poses,frames):
     jpeg=cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,80])[1].tobytes()
     hx.append(hand.track(jpeg,at))
     rgb=cv2.cvtColor(cv2.imdecode(np.frombuffer(jpeg,np.uint8),1),cv2.COLOR_BGR2RGB)
     result=pose.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb),at)
     p=np.zeros((33,5),np.float32)
     if result.pose_landmarks:p[:]=[[q.x,q.y,q.z,q.visibility,q.presence] for q in result.pose_landmarks[0]]
     px.append(p)
    timestamps.append(at);xx.append(hx);pp.append(px)
   n+=1
  cap.release()
  for tracker in hands:tracker.close()
  for tracker in poses:tracker.close()
  timestamps=np.array(timestamps);xx=np.asarray(xx,np.float32);pp=np.asarray(pp,np.float32)
  assert np.array_equal(timestamps,expected)
  assert xx.shape==(len(expected),2,126) and pp.shape==(len(expected),2,33,5)
  assert np.isfinite(xx).all() and np.isfinite(pp).all()
  dest.parent.mkdir(parents=True,exist_ok=True)
  np.savez_compressed(dest,t=timestamps,x=xx,p=pp,source_sha256=row['sha256'])
 return row['id']


if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int);parser.add_argument('--jobs',type=int,default=2);args=parser.parse_args()
 # Positional gate evaluates 299 sign clips; UNKNOWN gate uses the two base views.
 rows=[r for r in csv.DictReader(MAN.open(encoding='utf-8-sig')) if r['label']!='UNKNOWN']
 if args.limit is not None:rows=rows[:args.limit]
 import mediapipe
 print(json.dumps({'videos':len(rows),'variants':list(VARIANTS),'mediapipe':mediapipe.__version__}),flush=True)
 with ProcessPoolExecutor(args.jobs) as pool:
  for i,id in enumerate(pool.map(run,rows),1):print(i,id,flush=True)
