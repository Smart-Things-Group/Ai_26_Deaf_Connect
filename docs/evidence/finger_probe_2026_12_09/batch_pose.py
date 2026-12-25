import os,sys,numpy as np
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','3')
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
ROOT=Path('d:/Projects/deaf_connnect_viet_nam/main/DeafConnect')
B=ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/sign_region_review_8_12_2026'
TASK=ROOT/'jetson/docs/evidence/pose_feasibility_2026_12_05/pose_landmarker_lite.task'
OUT=Path('batch_pose'); OUT.mkdir(exist_ok=True)
def run(cid):
    import cv2,mediapipe as mp
    dest=OUT/(cid+'.npz')
    if dest.exists(): return cid
    with np.load(B/'ai_boundary_v2/hands'/(cid+'.npz')) as z: t=z['times']
    tr=mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=TASK.read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO))
    cap=cv2.VideoCapture(str(B/'video'/(cid+'.mp4'))); pts=[];shape=None;ts=[]
    while True:
        ok,im=cap.read()
        if not ok: break
        ts.append(cap.get(cv2.CAP_PROP_POS_MSEC)/1000); shape=im.shape[:2]
        r=tr.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(im,cv2.COLOR_BGR2RGB)),len(ts)*33)
        p=np.zeros((33,5),np.float32)
        if r.pose_landmarks: p[:]=[[q.x,q.y,q.z,q.visibility,q.presence] for q in r.pose_landmarks[0]]
        pts.append(p)
    tr.close()
    np.savez_compressed(dest,p=np.array(pts),t=t,frames=len(pts),shape=shape)
    return cid,len(pts),len(t)
if __name__=='__main__':
    ids=sorted(f.stem for f in (B/'ai_boundary_v2/hands').glob('*.npz'))
    with ProcessPoolExecutor(4) as pool:
        for r in pool.map(run,ids): print(r,flush=True)
