"""Trích Pose Lite trên video gốc, không dùng khung mô phỏng để train."""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','3')
import csv,json,hashlib,sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[3]
MAN=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv'
TASK=OUT.parent/'pose_feasibility_2026_12_05/pose_landmarker_lite.task'
def run(row):
 import cv2,numpy as np,mediapipe as mp
 cv2.setNumThreads(1);dest=OUT/'frames/original'/(row['id']+'.npz')
 if dest.exists():return row['id']
 src=ROOT/row['path']
 if not src.exists():src=ROOT/'AI_edge/dataset/VSL_2011_12g_5p'/row['path']
 assert hashlib.sha256(src.read_bytes()).hexdigest()==row['sha256']
 # Timestamps are exactly those already extracted for the hand stream.
 hand=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_candidate_2026_11_29/landmarks'/(row['id']+'.npz')
 with np.load(hand) as z:t=z['times'].copy()
 tr=mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=TASK.read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO))
 cap=cv2.VideoCapture(str(src));cap.set(cv2.CAP_PROP_ORIENTATION_AUTO,1);points=[];shape=None
 for at in t:
  ok,im=cap.read();assert ok,(row['id'],len(points));shape=im.shape[:2]
  image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(im,cv2.COLOR_BGR2RGB));r=tr.detect_for_video(image,int(round(at*1000)))
  p=np.zeros((33,5),np.float32)
  if r.pose_landmarks:p[:]=[[q.x,q.y,q.z,q.visibility,q.presence] for q in r.pose_landmarks[0]]
  points.append(p)
 cap.release();tr.close();np.savez_compressed(dest,t=t,p=np.array(points),shape=shape,source_sha256=row['sha256'])
 return row['id']
if __name__=='__main__':
 (OUT/'frames/original').mkdir(parents=True,exist_ok=True);rows=list(csv.DictReader(MAN.open(encoding='utf-8-sig')))
 with ProcessPoolExecutor(4) as pool:
  for i,r in enumerate(pool.map(run,rows)):print(i+1,r,flush=True)
