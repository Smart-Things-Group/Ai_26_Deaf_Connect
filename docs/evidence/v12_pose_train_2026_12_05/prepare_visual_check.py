"""Deterministic visual audit; no training or threshold changes."""
import csv, hashlib, json, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[3]
OLD=OUT.parent/'pose_feasibility_2026_12_05'
sys.path.insert(0,str(ROOT/'jetson'))
from yanshee_client.camera import crop_portrait,rotate_upright

def canvas(im,w,h):
    scale=min(w/im.shape[1],h/im.shape[0])
    a=cv2.resize(im,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
    b=np.zeros((h,w,3),np.uint8);y=(h-a.shape[0])//2;x=(w-a.shape[1])//2
    b[y:y+a.shape[0],x:x+a.shape[1]]=a
    return b

def main():
    # Recover text from numerical evidence, rather than attempting to decode lost '?' characters.
    r=json.loads((OLD/'report.json').read_text());b=json.loads((OLD/'benchmark.json').read_text())
    lines=['# Kết quả khả thi Pose V12 — bước 1','',
        '**EVIDENCE — 05-12-2026.** Nguồn: mục 5 của handoff_v12_pose.md; phụ trách Codex/chủ dự án. Báo cáo được viết lại bằng UTF-8 từ report.json và benchmark.json.','',
        'Đã trích 427/427 video nguồn: 299 video ký và 128 UNKNOWN; 37.613 frame nguồn, ba khung hình, 112.839 lượt Pose Lite CPU, MediaPipe 0.10.31. Kiểm tra artifact: 0 lỗi shape, giá trị hữu hạn và thứ tự timestamp.','',
        'Điểm thấy khi visibility và presence ≥0,5, x/y nằm trong ảnh. Tỷ lệ tracker này chưa chứng minh landmark bám đúng bằng mắt. SIGN dùng mốc đã duyệt; UNKNOWN dùng toàn clip.','',
        '| Người | Khung | Frame | Hai vai % | Hai khuỷu % | Mũi % | Hai tai % |',
        '|---|---|---:|---:|---:|---:|---:|']
    for key,g in r['groups'].items():
        who,view=key.split('|')
        lines.append(f'| {who} | {view} | {g["frames"]} | '+ ' | '.join(f'{g[k]:.2f}' for k in ['both_shoulders_pct','both_elbows_pct','nose_pct','both_ears_pct'])+' |')
    lines+=['','Hai vai đạt mốc khả thi 90% trên 7.861 frame SIGN × ba khung; chưa kết luận chất lượng model.','',
        '| Laptop CPU: 300 lượt, 30 warmup | p50 ms | p95 ms |','|---|---:|---:|']
    for key,v in b['metrics'].items():lines.append(f'| {key} | {v["p50_ms"]:.2f} | {v["p95_ms"]:.2f} |')
    lines+=['',f'Tay + Pose trung bình {b["metrics"]["combined"]["mean_ms"]:.2f} ms; {b["combined_fps"]:.2f} lượt/s. Chạy tuần tự frame video S01_K01_T01 lặp, chưa gồm camera, mạng, ONNX, UI. Thời gian trích song song trong report.json không phải FPS thiết bị.','',
        '**Jetson: NOT_RUN.** Kết nối SSH tới hai địa chỉ trong tài liệu hết thời gian chờ; chưa kiểm tra mốc 12 FPS hoặc MediaPipe 0.10.18.','',
        'Lệnh đã chạy: `python extract_pose.py`, `python benchmark.py` từ thư mục bằng chứng (hoặc dùng đường dẫn đầy đủ từ root). Cached resume của extract_pose.py exit 0; shell lượt redirect ban đầu trả 1, xem execution.json. Benchmark có đủ 300 mẫu trong benchmark.json; không gán exit 0 cho shell lượt đó.','',
        'Pose Lite SHA256: `'+r['model_sha256']+'`. Nguồn tải: https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task','',
        'Phạm vi báo cáo này chỉ là bước 1; tiến trình train mới theo tiêu chí riêng tại ../v12_pose_train_2026_12_05/criteria.md.']
    text='\n'.join(lines)+'\n';(OLD/'result.md').write_text(text,encoding='utf-8')
    assert (OLD/'result.md').read_text(encoding='utf-8')==text
    rows=list(csv.DictReader((ROOT/'AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv').open(encoding='utf-8-sig')))
    picks=[]
    for group in ['S01','S02','S03','S04','S05']:
        for label,count in [('K01',3),('K05',3),('K09',2),('K10',2)]:
            subset=sorted([r for r in rows if r['group']==group and r['label']==label],key=lambda r:r['id'])
            for i in range(count):picks.append((group,subset[i], [.2,.5,.8][i]))
    unknown=sorted([r for r in rows if r['label']=='UNKNOWN'],key=lambda r:r['id'])
    for i in np.linspace(0,len(unknown)-1,10).round().astype(int):picks.append(('UNKNOWN',unknown[i],.5))
    records=[];sheets=[];ids=[0,2,5,7,8,11,12,13,14,15,16]
    for group in ['S01','S02','S03','S04','S05','UNKNOWN']:
        sheet=Image.new('RGB',(2000,1000),'white');draw=ImageDraw.Draw(sheet)
        for j,(_,row,fraction) in enumerate([p for p in picks if p[0]==group]):
            z=np.load(OLD/'frames'/(row['id']+'.npz'));t=z['t']/1000
            a,b=(float(row['start_s']),float(row['end_s'])) if group!='UNKNOWN' else (t[0],t[-1])
            ix=int(np.argmin(abs(t-(a+(b-a)*fraction))));at=float(t[ix])
            src=ROOT/row['path']
            if not src.exists():src=ROOT/'AI_edge/dataset/VSL_2011_12g_5p'/row['path']
            cap=cv2.VideoCapture(str(src));cap.set(cv2.CAP_PROP_ORIENTATION_AUTO,1);fps=cap.get(cv2.CAP_PROP_FPS)
            frame_idx=int(round(at*fps));cap.set(cv2.CAP_PROP_POS_FRAMES,frame_idx);ok,im=cap.read();cap.release();assert ok
            frames=[crop_portrait(canvas(im,1280,720)),rotate_upright(cv2.rotate(canvas(im,720,1280),cv2.ROTATE_90_COUNTERCLOCKWISE),'cw')]
            for v,frame in enumerate(frames):
                h,w=frame.shape[:2];points=z['p'][ix,v+1]
                for q in ids:
                    pt=points[q];x,y=int(pt[0]*w),int(pt[1]*h)
                    color=(0,255,0) if pt[3]>=.5 and pt[4]>=.5 else (0,0,255)
                    cv2.circle(frame,(x,y),4,color,-1);cv2.putText(frame,str(q),(x+4,y),cv2.FONT_HERSHEY_SIMPLEX,.35,color,1)
                tile=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB));tile.thumbnail((195,450))
                x=(j%5)*400+v*200;y=(j//5)*500;sheet.paste(tile,(x,y+42));draw.text((x,y+4),f'{row["id"]}\n{at:.3f}s '+('crop' if v==0 else 'rotated'),fill='black')
            records.append(dict(group=group,id=row['id'],label=row['label'],timestamp_s=at,source_frame=frame_idx,pose_index=ix,path=str(src),views=['portrait_crop','rotated']))
        sheet.save(OUT/f'pose_check_{group}.jpg',quality=95);sheets.append(sheet)
    full=Image.new('RGB',(2000,6000),'white')
    for i,s in enumerate(sheets):full.paste(s,(0,i*1000))
    full.save(OUT/'pose_check.jpg',quality=95)
    (OUT/'visual_samples.json').write_text(json.dumps(dict(criteria_sha256=hashlib.sha256((OUT/'criteria.md').read_bytes()).hexdigest(),selection='first sorted clips per required label; phase fractions .2/.5/.8; UNKNOWN evenly spaced source IDs at midpoint',samples=records),indent=2),encoding='utf-8')
    print('UTF8 report verified; 60 source frames, 120 views rendered')
if __name__=='__main__':main()
