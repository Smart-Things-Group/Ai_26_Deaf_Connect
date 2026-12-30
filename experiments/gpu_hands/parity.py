"""So luồng viết lại với MediaPipe của server, trên clip thật. python parity.py <thư mục onnx> <mỗi n clip lấy 1>"""
import csv, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
MAIN = Path("D:/Projects/deaf_connnect_viet_nam/main/DeafConnect"); DATA = MAIN / "AI_edge/dataset/VSL_2011_12g_5p"
sys.path[:0] = [str(Path(__file__).parents[2]), str(Path(__file__).parent)]
sys.dont_write_bytecode = True
MAN = DATA / "outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv"
def frames(row):
    import cv2
    from tests.replay_clips import fit
    src = next((p for p in (MAIN / row["path"], DATA / row["path"]) if p.exists()), None)
    if src is None: return
    v = cv2.VideoCapture(str(src)); fps = v.get(cv2.CAP_PROP_FPS); step = max(1, round(fps / 30)); n = 0
    while True:
        ok, im = v.read()
        if not ok: return
        if n % step == 0: yield int(round(n * 1000 / fps)), cv2.imencode(".jpg", fit(im, "pad"), [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        n += 1
def run(row):
    import cv2; cv2.setNumThreads(1)
    from full import ort
    from server.recognition.gpu_hands import Hands
    from server.config import MODELS_PATH
    from server.recognition.classifier import task_path
    from server.recognition.landmarks import HandTracker, decode_rgb
    tr, mine, A, B = HandTracker(task_path(MODELS_PATH)), Hands(*ort(sys.argv[1])), [], []
    for at, j in frames(row): A.append(tr.track(j, at)); B.append(mine(decode_rgb(j)))
    tr.close(); return row["id"], np.array(A), np.array(B)
if __name__ == "__main__":
    rows = list(csv.DictReader(MAN.open(encoding="utf-8-sig")))[::int(sys.argv[2])]
    with ProcessPoolExecutor(6) as p: R = [r for r in p.map(run, rows) if len(r[1])]
    A = np.concatenate([r[1] for r in R]).reshape(-1, 2, 21, 3); B = np.concatenate([r[2] for r in R]).reshape(-1, 2, 21, 3)
    a, b = A.any((2, 3)), B.any((2, 3)); both = a & b
    print("clip", len(R), "ảnh", len(A)); print("thấy tay (trái, phải) MediaPipe", a.mean(0).round(4), "viết lại", b.mean(0).round(4), "| khác nhau %.2f%% số tay" % (100 * (a != b).mean()))
    d = (A - B)[both] * [640, 480, 640]; e = np.linalg.norm(d[..., :2], axis=-1).ravel()
    print("lệch x,y (điểm ảnh, khung 640x480): trung vị %.2f p95 %.2f p99 %.2f | z trung vị %.2f p95 %.2f" % (*np.percentile(e, [50, 95, 99]), *np.percentile(abs(d[..., 2]), [50, 95])))
    size = np.linalg.norm((A[both][:, 9, :2] - A[both][:, 0, :2]) * [640, 480], axis=-1); print("cỡ bàn tay trung vị %.0f điểm ảnh; tỉ lệ z mine/mp %.3f" % (np.median(size), (A[both][..., 2] * B[both][..., 2]).sum() / (A[both][..., 2] ** 2).sum()))
