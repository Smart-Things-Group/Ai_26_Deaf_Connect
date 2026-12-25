"""Trích tay cho hai khung chấm từ video gốc; Pose dùng cache cùng frame, cùng MP."""
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "jetson"))
MAN = ROOT / "AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv"
POSE = HERE.parent / "pose_feasibility_2026_12_05/frames"


def run(row):
    import cv2
    import numpy as np
    from server.config import MODELS_PATH
    from server.recognition.classifier import task_path
    from server.recognition.landmarks import HandTracker
    from yanshee_client.camera import crop_portrait, rotate_upright

    cv2.setNumThreads(1)
    dest = HERE / "frames/replay_base" / (row["id"] + ".npz")
    if dest.exists():
        return row["id"]
    src = ROOT / row["path"]
    if not src.exists():
        src = ROOT / "AI_edge/dataset/VSL_2011_12g_5p" / row["path"]
    with np.load(POSE / (row["id"] + ".npz")) as z:
        expected = z["t"].copy()

    def canvas(im, width, height):
        scale = min(width / im.shape[1], height / im.shape[0])
        small = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        out = np.zeros((height, width, 3), np.uint8)
        y, x = (height-small.shape[0])//2, (width-small.shape[1])//2
        out[y:y+small.shape[0], x:x+small.shape[1]] = small
        return out

    trackers = [HandTracker(task_path(MODELS_PATH)) for _ in range(2)]
    cap = cv2.VideoCapture(str(src));cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    fps = cap.get(cv2.CAP_PROP_FPS);assert fps > 0
    step = max(1, round(fps/30));timestamps=[];values=[];n=0
    while True:
        ok, im = cap.read()
        if not ok:
            break
        if n % step == 0:
            at = round(n*1000/fps)
            wide = canvas(im,1280,720);upright=canvas(im,720,1280)
            frames = [crop_portrait(wide),rotate_upright(cv2.rotate(upright,cv2.ROTATE_90_COUNTERCLOCKWISE),"cw")]
            hands = [tracker.track(cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,80])[1].tobytes(),at)
                     for tracker,frame in zip(trackers,frames)]
            timestamps.append(at);values.append(hands)
        n += 1
    cap.release()
    for tracker in trackers: tracker.close()
    timestamps=np.array(timestamps);values=np.asarray(values,np.float32)
    assert np.array_equal(timestamps,expected),(row["id"],len(timestamps),len(expected))
    assert values.shape==(len(expected),2,126) and np.isfinite(values).all()
    np.savez_compressed(dest,t=timestamps,x=values,source_sha256=row["sha256"])
    return row["id"]


if __name__ == "__main__":
    HERE.joinpath("frames/replay_base").mkdir(parents=True,exist_ok=True)
    rows=list(csv.DictReader(MAN.open(encoding="utf-8-sig")))
    import mediapipe
    print(json.dumps({"videos":len(rows),"mediapipe":mediapipe.__version__}),flush=True)
    with ProcessPoolExecutor(2) as pool:
        for n,id in enumerate(pool.map(run,rows),1):print(n,id,flush=True)
