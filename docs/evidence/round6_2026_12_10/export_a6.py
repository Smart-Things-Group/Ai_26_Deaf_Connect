"""Vòng 6: xuất A6 FINAL (train trên cả 11 người) sang ONNX và kiểm tra ONNX = model gốc (PyTorch).

Chủ dự án duyệt 11-12-2026: "Train A6 bản cuối trên cả 11 người, xuất ONNX và kiểm tra ONNX cho cùng kết quả với
model gốc". KHÔNG chép vào server (server/models), không đổi model chạy (A5 vẫn mặc định).

Parity:
1. Cửa sổ thật qua đường server: tay replay_base + Pose đã trích, lấy mẫu 100 ms, đổi khung như server
   (rolling_decoder.to_training_view / to_training_pose), đặc trưng bằng features_a6 (code lúc train).
   Video gồm người cũ, người mới, 5 từ mới và UNKNOWN; một video lật tay.
2. 3.000 mẫu tensor FINAL (chọn đều).
Đạt khi: sai số xác suất lớn nhất < 1e-5 và nhãn cao nhất trùng 100%.

python export_a6.py  ->  export/k16_a6.onnx, export/candidate_metadata.json, export/parity.npz, export_a6.json
"""
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / 'v12_pose_train_2026_12_05'
ROOT = HERE.parents[3]
JETSON = ROOT / 'jetson'
sys.path[:0] = [str(HERE), str(V12), str(ROOT / 'AI_edge/vsl'), str(ROOT / 'AI_edge'), str(JETSON)]

import numpy as np  # noqa: E402
import torch  # noqa: E402
import onnxruntime as ort  # noqa: E402
from model import VSLBiLSTM  # noqa: E402
from pose_features import IDS_A4, mirror_pose, sample_pose, SWAP_A4  # noqa: E402
from features_a6 import features_a6, SIZE  # noqa: E402
from server.recognition import rolling_decoder as rd  # noqa: E402
from server.recognition.hand_policy import canonical, mirror  # noqa: E402
from build_tensors import CLASSES, DATA  # noqa: E402

OUT = HERE / 'export'
CHECKPOINT = HERE / 'checkpoints/A6__41__FINAL.pt'
OLD_POSE = HERE.parent / 'pose_feasibility_2026_12_05/frames'
VIDEOS = ['S01_K01_T01', 'S02_K02_T01', 'S03_K10_T01', 'S04_K12_T01', 'S05_K04_T01', 'S01_K09_T02',
          'S07_B02_K01_T01', 'S08_B02_K12_T01', 'S09_B02_K09_T01', 'S10_B02_K13_T01', 'S11_B02_K14_T01',
          'S06_B02_K15_T01', 'S08_B02_K16_T01', 'S09_B02_K17_T01', 'A_UNKNOWN_IMG_7550']
FLIP = {'S01_K09_T02'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def meanings():
    v11 = json.loads((JETSON / 'server/models/k12_v11/candidate_metadata.json').read_text(encoding='utf-8'))
    old = dict(zip(v11['labels'], v11['meanings'])) if isinstance(v11['meanings'], list) else dict(v11['meanings'])
    import csv
    new = {r['label']: r['meaning'] for r in csv.DictReader((DATA / 'source_inventory.csv').open(encoding='utf-8-sig'))
           if r['label'] in ('K13', 'K14', 'K15', 'K16', 'K17')}
    return [old.get(c) or new.get(c) or c for c in CLASSES]


def load_frames(video):
    new = DATA / 'replay_base' / (video + '.npz')
    hp, pp = (new, DATA / 'replay_pose' / (video + '.npz')) if new.exists() else (V12 / 'frames/replay_base' / (video + '.npz'), OLD_POSE / (video + '.npz'))
    with np.load(hp) as z, np.load(pp) as q:
        return z['t'].copy(), z['x'][:, 0].copy(), q['p'][:, 1].copy()


def windows(video, flip):
    ms, hands, pose = load_frames(video)
    picks = np.unique(np.abs(ms[None] - np.arange(ms[0], ms[-1], 100)[:, None]).argmin(1))
    samples = [(ms[i] / 1000, rd.to_training_view(hands[i], 480, 640), rd.to_training_pose(pose[i], 480, 640)) for i in picks]
    out = []
    for end in range(3, len(samples), 3):
        for length in rd.LENGTHS_S[::2]:
            window = [s for s in samples[:end + 1] if samples[end][0] - length - rd.EPS < s[0]]
            if len(window) < rd.MIN_SAMPLES:
                continue
            x = rd.resample([(t, v, tuple(rd.hand_present(v[h]) for h in rd.HAND_SLICES)) for t, v, _ in window])
            if not x.any():
                continue
            if flip:
                x = mirror(x)
            base = canonical(x)
            times = np.array([s[0] for s in window])
            poses = np.stack([s[2] for s in window])
            xy, seen, ok = sample_pose(times.astype(np.float64), poses, np.linspace(times[0], times[-1], 30), IDS_A4)
            if not np.array_equal(base, x):
                xy, seen = mirror_pose(xy, seen, SWAP_A4)
            f = features_a6(base, xy, seen, (640, 360), ok)
            if f is not None:
                out.append((x, times, poses, f))
    return out


def main():
    ck = torch.load(CHECKPOINT, map_location='cpu', weights_only=True)
    assert ck['classes'] == list(CLASSES) and ck['input_size'] == SIZE
    model = VSLBiLSTM(input_size=SIZE, num_classes=len(CLASSES))
    model.load_state_dict(ck['state_dict'])
    model.eval()
    OUT.mkdir(exist_ok=True)
    onnx_path = OUT / 'k16_a6.onnx'
    torch.onnx.export(model, torch.zeros(1, 30, SIZE), str(onnx_path), input_names=['input'], output_names=['logits'],
                      opset_version=17, dynamo=False, dynamic_axes={'input': {0: 'batch'}, 'logits': {0: 'batch'}})
    session = ort.InferenceSession(str(onnx_path), providers=['CPUExecutionProvider'])

    def torch_probs(x):
        with torch.no_grad():
            return torch.softmax(model(torch.from_numpy(np.ascontiguousarray(x, np.float32))), 1).numpy()

    def onnx_probs(x):
        logits = session.run(['logits'], {'input': np.ascontiguousarray(x, np.float32)})[0]
        e = np.exp(logits - logits.max(1, keepdims=True))
        return e / e.sum(1, keepdims=True)

    cases = []
    for video in VIDEOS:
        cases += windows(video, video in FLIP)
    feats = np.stack([c[3] for c in cases])
    ref = np.concatenate([torch_probs(feats[i:i + 256]) for i in range(0, len(feats), 256)])
    got = np.concatenate([onnx_probs(feats[i:i + 1]) for i in range(len(feats))])  # batch 1 như server
    with np.load(DATA / 'tensors/FINAL.npz') as z:
        idx = np.flatnonzero(z['valid'])
        idx = idx[np.linspace(0, len(idx) - 1, 3000).astype(int)]
        tx, ty = z['X'][idx], z['y'][idx]
    tref = np.concatenate([torch_probs(tx[i:i + 256]) for i in range(0, len(tx), 256)])
    tgot = np.concatenate([onnx_probs(tx[i:i + 256]) for i in range(0, len(tx), 256)])
    parity = dict(
        real_windows=len(cases), real_videos=len(VIDEOS), flipped=int(sum(not np.array_equal(canonical(c[0]), c[0]) for c in cases)),
        real_max_abs_prob_error=float(np.abs(ref - got).max()), real_label_agreement=float((ref.argmax(1) == got.argmax(1)).mean()),
        tensor_samples=len(tx), tensor_max_abs_prob_error=float(np.abs(tref - tgot).max()),
        tensor_label_agreement=float((tref.argmax(1) == tgot.argmax(1)).mean()),
        tensor_train_accuracy_torch=float((tref.argmax(1) == ty).mean()))
    parity['pass'] = (parity['real_max_abs_prob_error'] < 1e-5 and parity['tensor_max_abs_prob_error'] < 1e-5
                      and parity['real_label_agreement'] == 1 and parity['tensor_label_agreement'] == 1)
    offsets = np.cumsum([0] + [len(c[1]) for c in cases])
    np.savez_compressed(OUT / 'parity.npz', hands=np.stack([c[0] for c in cases]), times=np.concatenate([c[1] for c in cases]),
                        poses=np.concatenate([c[2] for c in cases]), offsets=offsets, features=feats, probabilities=ref)
    result = json.loads((HERE / 'result.json').read_text(encoding='utf-8'))
    thresholds = result['chosen']['A6']['ALL']
    training = json.loads((HERE / 'training_results/A6__41__FINAL.json').read_text(encoding='utf-8'))
    meta = {
        'status': 'CANDIDATE_NOT_DEPLOYED',
        'note': 'Chưa đưa vào server; A5 (k12_a5) vẫn là bản chính thức. Cần duyệt riêng để tích hợp server/câu mẫu/giao diện.',
        'evidence': 'jetson/docs/evidence/round6_2026_12_10 (criteria.md khoá 10-12; result.md: A6 ĐẠT offline, lồng nhau theo người)',
        'train': ['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10', 'S11', 'U-A', 'U-B', 'U-C'],
        'independent_test': None,
        'checkpoint_sha256': sha(CHECKPOINT), 'train_accuracy': training['train_accuracy'],
        'selected': {'arm': 'A6', 'two_pass': False, 'two_hand_mirror': False, 'class_thresholds': thresholds,
                     'threshold_selection': 'quy trình vòng 2 mục 2-3 trên cả 11 người (result.json chosen.A6.ALL)',
                     'decoder': 'rolling_decoder LOCKED trừ class_thresholds (STEP .15 s, LENGTHS .4-2.0 s, mean)'},
        'input': {'name': 'input', 'shape': ['batch', 30, SIZE], 'dtype': 'float32'},
        'output': {'name': 'logits', 'shape': ['batch', len(CLASSES)]},
        'labels': list(CLASSES), 'meanings': meanings(),
        'features': 'round6_2026_12_10/features_a6.py: features_a5 (197) + 5 đầu ngón × 6 mốc, khoảng cách (chặn 3,0) và mức chạm max(0, 1 - d/0,25), mỗi tay',
        'pose_task': {'file': 'mediapipe/pose_landmarker_lite.task',
                      'sha256': '59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a'},
        'canonical_right_hand': 'hand_policy.canonical() ngoài ONNX; Pose lật theo',
        'parity': parity,
    }
    (OUT / 'candidate_metadata.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = dict(parity, **{name: sha(OUT / name) for name in ('k16_a6.onnx', 'candidate_metadata.json', 'parity.npz')})
    (HERE / 'export_a6.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    assert parity['pass'], 'ONNX parity FAILED'


if __name__ == '__main__':
    main()
