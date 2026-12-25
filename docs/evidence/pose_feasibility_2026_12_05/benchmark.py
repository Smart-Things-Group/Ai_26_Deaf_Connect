import sys,time,json,csv
from pathlib import Path
import numpy as np,cv2,mediapipe as mp
OUT=Path(__file__).resolve().parent;ROOT=OUT.parents[3];sys.path.insert(0,str(ROOT/'jetson'))
from server.recognition.landmarks import HandTracker
from yanshee_client.camera import rotate_upright
row=next(csv.DictReader((ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv').open(encoding='utf-8-sig')))
cap=cv2.VideoCapture(str(ROOT/row['path']));frames=[]
while len(frames)<120:
 ok,im=cap.read()
 if not ok:break
 im=rotate_upright(cv2.rotate(im,cv2.ROTATE_90_COUNTERCLOCKWISE),'cw');frames.append(cv2.imencode('.jpg',im,[cv2.IMWRITE_JPEG_QUALITY,80])[1].tobytes())
cap.release()
pose=mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=(OUT/'pose_landmarker_lite.task').read_bytes()),running_mode=mp.tasks.vision.RunningMode.VIDEO))
hands=HandTracker(ROOT/'jetson/server/models/mediapipe/hand_landmarker_float16_v1.task')
rows=[]
for i in range(330):
 jpeg=frames[i%len(frames)];at=i*34;t=time.perf_counter();hands.track(jpeg,at);h=time.perf_counter();rgb=cv2.cvtColor(cv2.imdecode(np.frombuffer(jpeg,np.uint8),1),cv2.COLOR_BGR2RGB);im=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb);p=time.perf_counter();pose.detect_for_video(im,at);end=time.perf_counter()
 if i>=30:rows.append([(h-t)*1000,(end-p)*1000,(end-t)*1000])
a=np.array(rows);r=dict(n=len(a),warmup=30,scope='laptop serial CPU repeated real video frames, excludes camera/network; not Jetson',mediapipe=mp.__version__,source=row['id'],metrics={key:dict(p50_ms=float(np.median(a[:,j])),p95_ms=float(np.percentile(a[:,j],95)),mean_ms=float(a[:,j].mean())) for j,key in enumerate(['hands','pose','combined'])},combined_fps=1000/float(a[:,2].mean()))
(OUT/'benchmark.json').write_text(json.dumps(r,indent=2));print(r);hands.close();pose.close()
