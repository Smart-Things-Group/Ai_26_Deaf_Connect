import csv, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.dont_write_bytecode = True
MAIN = Path("D:/Projects/deaf_connnect_viet_nam/main")
sys.path.insert(0, str(MAIN / "DeafConnect/jetson"))
import numpy as np
OUT = Path(sys.argv[1])
MAN = MAIN / "DeafConnect/AI_edge/dataset/VSL_2011_12g_5p/outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv"
def run(row):
    import cv2
    from server.config import MODELS_PATH
    from server.recognition.classifier import task_path
    from server.recognition.landmarks import HandTracker
    from yanshee_client.camera import crop_portrait
    def webcam(im):
        # Người cao hết khung 1280x720, đứng giữa, như trước webcam ngang; rồi đúng hàm cắt dọc của client.
        s = min(1280 / im.shape[1], 720 / im.shape[0])
        small = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        out = np.zeros((720, 1280, 3), np.uint8)
        y, x = (720 - small.shape[0]) // 2, (1280 - small.shape[1]) // 2
        out[y:y + small.shape[0], x:x + small.shape[1]] = small
        return crop_portrait(out)
    dest = OUT / (row["id"] + ".npz")
    if dest.exists(): return None
    src = next((p for p in (MAIN/"DeafConnect"/row["path"], MAIN/"DeafConnect/AI_edge/dataset/VSL_2011_12g_5p"/row["path"]) if p.exists()), None)
    if src is None: return row["id"] + " missing"
    v = cv2.VideoCapture(str(src)); v.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    fps = v.get(cv2.CAP_PROP_FPS); tr = HandTracker(task_path(MODELS_PATH)); ts, xs, n, shape = [], [], 0, None
    step = max(1, round(fps / 30))  # camera robot 30 FPS
    while True:
        ok, im = v.read()
        if not ok: break
        if n % step == 0:
            shape = im.shape
            at = int(round(n * 1000 / fps))
            frame = webcam(im)
            assert frame.shape[:2] == (640, 480), frame.shape
            jpeg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
            xs.append(tr.track(jpeg, at)); ts.append(at)
        n += 1
    tr.close()
    np.savez_compressed(dest, t=np.array(ts), x=np.array(xs), shape=shape, fps=fps)
if __name__ == "__main__":
    rows = list(csv.DictReader(MAN.open(encoding="utf-8-sig")))
    print(len(rows), "rows")
    OUT.mkdir(parents=True, exist_ok=True); import mediapipe, time; print("mediapipe", mediapipe.__version__); t0 = time.time()
    with ProcessPoolExecutor(4) as p:
        bad = [b for b in p.map(run, rows) if b]
    print("problems", bad[:10], len(bad), "saved", len(list(OUT.glob("*.npz"))), "seconds", round(time.time() - t0))
    d = [np.load(f) for f in sorted(OUT.glob("*.npz"))]
    print("shapes", {tuple(z["shape"]) for z in d}, "fps", sorted({round(float(z["fps"]),1) for z in d}))
