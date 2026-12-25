"""Đối chứng Lite/Full trên đúng 120 ảnh, giữ VIDEO và lịch sử trước ảnh đích."""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','3')
import hashlib,json,time,urllib.request
from pathlib import Path
import cv2,numpy as np,mediapipe as mp
from PIL import Image,ImageDraw
from prepare_visual_check import canvas,crop_portrait,rotate_upright,OUT,OLD

def main():
    cv2.setNumThreads(1)
    target=OUT/'pose_landmarker_full.task'
    url='https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task'
    if not target.exists():urllib.request.urlretrieve(url,target)
    samples=json.loads((OUT/'visual_samples.json').read_text(encoding='utf-8'))['samples']
    models=[OLD/'pose_landmarker_lite.task',target]
    timings=[[],[]];records=[];sheets={g:Image.new('RGB',(2400,1200),'white') for g in ['S01','S02','S03','S04','S05','UNKNOWN']};counts={g:0 for g in sheets}
    for k,s in enumerate(samples):
        tr=[]
        for model in models:
            tr.append([mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=model.read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO,min_pose_detection_confidence=.5,min_pose_presence_confidence=.5,min_tracking_confidence=.5)) for _ in range(2)])
        cap=cv2.VideoCapture(s['path']);cap.set(cv2.CAP_PROP_ORIENTATION_AUTO,1);fps=cap.get(cv2.CAP_PROP_FPS);step=max(1,round(fps/30));n=0;result=None
        while n<=s['source_frame']:
            ok,im=cap.read();assert ok,(s['id'],n)
            if n%step==0:
                at=round(n*1000/fps)
                views=[crop_portrait(canvas(im,1280,720)),rotate_upright(cv2.rotate(canvas(im,720,1280),cv2.ROTATE_90_COUNTERCLOCKWISE),'cw')]
                pp=np.zeros((2,2,33,5),np.float32);lat=np.zeros((2,2))
                for v,frame in enumerate(views):
                    decoded=cv2.imdecode(cv2.imencode('.jpg',frame,[cv2.IMWRITE_JPEG_QUALITY,80])[1],1)
                    image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(decoded,cv2.COLOR_BGR2RGB))
                    for m in ([0,1] if n%2==0 else [1,0]):
                        start=time.perf_counter();r=tr[m][v].detect_for_video(image,at);lat[m,v]=(time.perf_counter()-start)*1000
                        if r.pose_landmarks:pp[m,v]=[[p.x,p.y,p.z,p.visibility,p.presence] for p in r.pose_landmarks[0]]
                result=(views,pp,lat,at)
            n+=1
        cap.release()
        for ts in tr:
            for tracker in ts:tracker.close()
        views,pp,lat,at=result;assert abs(at/1000-s['timestamp_s'])<.002
        for m in range(2):timings[m].extend(lat[m].tolist())
        old=np.load(OLD/'frames'/(s['id']+'.npz'))['p'][s['pose_index'],1:]
        error=float(np.max(abs(old-pp[0])))
        records.append(dict(id=s['id'],group=s['group'],timestamp_s=s['timestamp_s'],lite_cached_max_error=error,points=pp.tolist(),ms=lat.tolist()))
        sheet=sheets[s['group']];j=counts[s['group']];counts[s['group']]+=1;draw=ImageDraw.Draw(sheet)
        for v,frame in enumerate(views):
            for m in range(2):
                shown=frame.copy();h,w=shown.shape[:2]
                for q in [0,2,5,7,8,11,12,13,14,15,16]:
                    point=pp[m,v,q];x,y=int(point[0]*w),int(point[1]*h)
                    cv2.circle(shown,(x,y),4,(0,255,0),-1);cv2.putText(shown,str(q),(x+4,y),cv2.FONT_HERSHEY_SIMPLEX,.35,(0,255,0),1)
                tile=Image.fromarray(cv2.cvtColor(shown,cv2.COLOR_BGR2RGB));tile.thumbnail((115,500))
                x=(j%5)*480+(v*2+m)*120;y=(j//5)*600;sheet.paste(tile,(x,y+45));draw.text((x,y),f'{s["id"]}\n{s["timestamp_s"]:.3f} '+('L' if m==0 else 'F')+(' crop' if v==0 else ' rot'),fill='black')
        print(k+1,s['id'],flush=True)
    for group,sheet in sheets.items():sheet.save(OUT/f'full_check_{group}.jpg',quality=95)
    report=dict(scope='120 target images, VIDEO prefix replay, serial laptop CPU; no training',mediapipe=mp.__version__,source=url,sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in models},timing={name:dict(n=len(t),p50_ms=float(np.median(t)),p95_ms=float(np.percentile(t,95))) for name,t in zip(['lite','full'],timings)},lite_cached_max_error=max(r['lite_cached_max_error'] for r in records),records=records)
    text=json.dumps(report,indent=2,ensure_ascii=False);(OUT/'pose_full_measurement.json').write_text(text,encoding='utf-8');assert (OUT/'pose_full_measurement.json').read_text(encoding='utf-8')==text
    print(report['timing'],flush=True)
if __name__=='__main__':main()
