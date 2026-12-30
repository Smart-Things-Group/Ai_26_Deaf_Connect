"""Cả luồng nhận diện A6 + --live-signing: MediaPipe hiện tại so với luồng tay viết lại.
Laptop: python full.py ort <thư mục onnx> <mỗi n clip lấy 1>      Jetson: python full.py trt <thư mục engine> clip1.mp4 clip2.mp4 ..."""
import csv, json, os, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent
MAIN = Path("D:/Projects/deaf_connnect_viet_nam/main/DeafConnect"); DATA = MAIN / "AI_edge/dataset/VSL_2011_12g_5p"
JET = Path("/home/proe/Desktop/Deaf_connect") if sys.platform == "linux" else MAIN / "jetson"
sys.path[:0] = [str(JET), str(HERE)]
sys.dont_write_bytecode = True


def tracker(kind, folder):
    from server.config import MODELS_PATH
    from server.recognition.classifier import pose_task_path, task_path
    from server.recognition.landmarks import HAND_SLICES, HandPoseTracker, hand_present
    if kind == "mp":
        return HandPoseTracker(task_path(MODELS_PATH), pose_task_path(MODELS_PATH))
    from hands import Hands, ort

    class Rewritten(HandPoseTracker):
        def _hands(self, image, at):
            x = self.net(image.numpy_view())
            self.overlay_hands = [x[h].reshape(21, 3)[:, :2].tolist() for h in HAND_SLICES if hand_present(x[h])]
            return x
    t = Rewritten(task_path(MODELS_PATH), pose_task_path(MODELS_PATH))
    if kind == "ort":
        t.net = Hands(*ort(folder, 1))
    else:
        from trt import nets
        t.net = Hands(*nets(folder, kind))
    return t


def classifier():
    from server.config import MODELS_PATH
    from server.recognition.classifier import LIVE_CHOOSER, LIVE_FOLDER, LIVE_MODELS, preflight
    from server.recognition.rolling_decoder import live_signing
    c, _ = preflight(MODELS_PATH, "k16_a6")
    c.decoder_config = live_signing(c.decoder_config)
    c.single_hand = True
    c.add_voters(MODELS_PATH / LIVE_FOLDER, LIVE_MODELS, LIVE_CHOOSER)
    return c


def words(kind, folder, model, frames, ms=None):
    from server.recognition.rolling_recognizer import RollingRecognizer
    r, out = RollingRecognizer(tracker(kind, folder), model), []
    try:
        for at, jpeg in frames:
            s = time.perf_counter(); o = r.process(jpeg, at)
            if ms is not None: ms.append((time.perf_counter() - s) * 1000)
            if o: out.append(o.label)
    finally:
        r.close()
    return out


def clip(path):
    import cv2
    from server.tools.bench_recognition import landscape
    from yanshee_client.camera import crop_portrait
    v, out, n = cv2.VideoCapture(str(path)), [], 0
    fps = v.get(cv2.CAP_PROP_FPS); step = max(1, round(fps / 30))
    while True:
        ok, im = v.read()
        if not ok: break
        if n % step == 0:
            out.append((1000 + round(n * 1000 / fps), cv2.imencode(".jpg", crop_portrait(landscape(im)), [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()))
        n += 1
    return out + [(out[-1][0] + 33 * (i + 1), out[-1][1]) for i in range(20)]   # giữ hình cuối để bộ quét kịp chốt


MODEL = None
def one(row):
    global MODEL
    import cv2; cv2.setNumThreads(1)
    MODEL = MODEL or classifier()
    src = next((p for p in (MAIN / row["path"], DATA / row["path"]) if p.exists()), None)
    if src is None: return None
    f = clip(src)
    return row["id"], words("mp", None, MODEL, f), words("mp", None, MODEL, f), words("ort", sys.argv[2], MODEL, f)


if __name__ == "__main__":
    if sys.argv[1] == "trt":
        model = classifier()
        for path in sys.argv[3:]:
            f = clip(path)
            for kind in ("mp", "fp32"):
                ms = []; w = []
                for _ in range(3): w.append(words(kind, sys.argv[2], model, f, ms))
                m = np.array(ms); print(Path(path).stem, kind, "p50 %.1f p95 %.1f ms, %.1f ảnh/s" % (*np.percentile(m, [50, 95]), 1000 / m.mean()), "từ", w[0], flush=True)
    else:
        rows = list(csv.DictReader((DATA / "outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv").open(encoding="utf-8-sig")))[::int(sys.argv[3])]
        with ProcessPoolExecutor(6) as p: R = [r for r in p.map(one, rows) if r]
        print("clip", len(R), "| MediaPipe chạy lại tự khác", sum(a != b for _, a, b, _ in R), "| viết lại khác MediaPipe", sum(a != c for _, a, _, c in R), [r for r in R if r[1] != r[3]], "| clip có từ", sum(bool(r[1]) for r in R))
