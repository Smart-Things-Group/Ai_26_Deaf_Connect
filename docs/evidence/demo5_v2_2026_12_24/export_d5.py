"""Model Demo 5 từ, lần 2 (K12 ẩn): xuất D5 FINAL sang ONNX và kiểm tra ONNX = model gốc (criteria.md mục 5). Chỉ chạy khi result.json ĐẠT.

Parity như vòng 6 (export_a6.py): cửa sổ thật qua đường server (windows() của vòng 6) và 3.000 mẫu tensor FINAL.
Đạt khi sai số xác suất lớn nhất < 1e-5 và nhãn cao nhất trùng 100%.

python export_d5.py  ->  export/k5_demo.onnx, export/candidate_metadata.json, export/parity.npz, export_d5.json
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUND6 = HERE.parent / 'round6_2026_12_10'
spec = importlib.util.spec_from_file_location('round6_export', ROUND6 / 'export_a6.py')
r6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r6)
sys.path.insert(0, str(HERE))
from train import CLASSES, HIDDEN, SIZE, TENSORS, MAP  # noqa: E402

np, torch, ort = r6.np, r6.torch, r6.ort
OUT = HERE / 'export'
CHECKPOINT = HERE / 'checkpoints/D5H__41__FINAL.pt'
# 5 từ Demo, từ ngoài phạm vi, cử động thường; một video lật tay.
VIDEOS = ['S01_K01_T01', 'S02_K03_T01', 'S03_K07_T01', 'S04_K10_T01', 'S10_B02_K15_T01', 'S07_B02_K01_T01',
          'S05_K04_T01', 'S08_B02_K12_T01', 'S11_B02_K14_T01', 'S01_K09_T02', 'A_UNKNOWN_IMG_7550']
FLIP = {'S01_K09_T02'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    result = json.loads((HERE / 'result.json').read_text(encoding='utf-8'))
    assert result['pass_'], 'result.json không ĐẠT: không xuất FINAL'
    ck = torch.load(CHECKPOINT, map_location='cpu', weights_only=True)
    assert ck['classes'] == list(CLASSES) and ck['input_size'] == SIZE
    model = r6.VSLBiLSTM(input_size=SIZE, num_classes=len(CLASSES))
    model.load_state_dict(ck['state_dict'])
    model.eval()
    OUT.mkdir(exist_ok=True)
    onnx_path = OUT / 'k5_demo.onnx'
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
        cases += r6.windows(video, video in FLIP)
    feats = np.stack([c[3] for c in cases])
    ref = np.concatenate([torch_probs(feats[i:i + 256]) for i in range(0, len(feats), 256)])
    got = np.concatenate([onnx_probs(feats[i:i + 1]) for i in range(len(feats))])  # batch 1 như server
    with np.load(TENSORS / 'FINAL.npz') as z:
        idx = np.flatnonzero(z['valid'])
        idx = idx[np.linspace(0, len(idx) - 1, 3000).astype(int)]
        tx, ty = z['X'][idx], MAP[z['y'][idx]]
    tref = np.concatenate([torch_probs(tx[i:i + 256]) for i in range(0, len(tx), 256)])
    tgot = np.concatenate([onnx_probs(tx[i:i + 256]) for i in range(0, len(tx), 256)])
    parity = dict(
        real_windows=len(cases), real_videos=len(VIDEOS),
        flipped=int(sum(not np.array_equal(r6.canonical(c[0]), c[0]) for c in cases)),
        real_max_abs_prob_error=float(np.abs(ref - got).max()), real_label_agreement=float((ref.argmax(1) == got.argmax(1)).mean()),
        tensor_samples=len(tx), tensor_max_abs_prob_error=float(np.abs(tref - tgot).max()),
        tensor_label_agreement=float((tref.argmax(1) == tgot.argmax(1)).mean()),
        tensor_train_accuracy_torch=float((tref.argmax(1) == ty).mean()))
    parity['pass'] = (parity['real_max_abs_prob_error'] < 1e-5 and parity['tensor_max_abs_prob_error'] < 1e-5
                      and parity['real_label_agreement'] == 1 and parity['tensor_label_agreement'] == 1)
    offsets = np.cumsum([0] + [len(c[1]) for c in cases])
    np.savez_compressed(OUT / 'parity.npz', hands=np.stack([c[0] for c in cases]), times=np.concatenate([c[1] for c in cases]),
                        poses=np.concatenate([c[2] for c in cases]), offsets=offsets, features=feats, probabilities=ref)
    training = json.loads((HERE / 'training_results/D5H__41__FINAL.json').read_text(encoding='utf-8'))
    a6 = json.loads((ROUND6.parents[1] / '../server/models/k16_a6/candidate_metadata.json').resolve().read_text(encoding='utf-8'))
    meanings = dict(zip(a6['labels'], a6['meanings'])) if isinstance(a6['meanings'], list) else a6['meanings']
    meta = {
        'status': 'DEMO_ONLY_NOT_PRODUCT',
        'note': 'Model riêng cho bản Demo laptop (quyết định 23-12-2026, lần 2 ngày 24-12): 5 từ; K12 là lớp ẩn, không bao giờ hiện ra; 10 từ còn lại là không phải từ. Không thay A6 của bản Full.',
        'evidence': 'jetson/docs/evidence/demo5_v2_2026_12_24 (criteria.md khoá 24-12; result.md)',
        'train': ['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10', 'S11', 'U-A', 'U-B', 'U-C'],
        'independent_test': None,
        'checkpoint_sha256': sha(CHECKPOINT), 'train_accuracy': training['train_accuracy'],
        'selected': {'arm': 'A6', 'two_pass': False, 'two_hand_mirror': False,
                     'class_thresholds': result['chosen']['ALL'],
                     'threshold_selection': 'criteria.md mục 2, chọn trên cả 11 người (result.json chosen.ALL)',
                     'decoder': 'rolling_decoder LOCKED trừ class_thresholds (STEP .15 s, LENGTHS .4-2.0 s, mean)'},
        'input': {'name': 'input', 'shape': ['batch', 30, SIZE], 'dtype': 'float32'},
        'output': {'name': 'logits', 'shape': ['batch', len(CLASSES)]},
        'labels': list(CLASSES), 'hidden_labels': list(HIDDEN), 'meanings': {c: meanings[c] for c in CLASSES if c != 'UNKNOWN'},
        'features': a6['features'],
        'pose_task': a6['pose_task'],
        'canonical_right_hand': a6['canonical_right_hand'],
        'parity': parity,
    }
    (OUT / 'candidate_metadata.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = dict(parity, **{name: sha(OUT / name) for name in ('k5_demo.onnx', 'candidate_metadata.json', 'parity.npz')})
    (HERE / 'export_d5.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2))
    assert parity['pass'], 'ONNX parity FAILED'


if __name__ == '__main__':
    main()
