"""Vòng 6 (criteria.md mục 4): ghi điểm cửa sổ qua RollingRecognizer thật, như v12_round2_2026_12_06/record.py.

Mỗi fold: video của người bị giấu chấm bằng model fold A5 và A6 của vòng 6 (cùng một lần chạy đường server, xác suất của
cả hai model ghi cho mỗi cửa sổ). Fold S01–S05 có thêm video UNKNOWN của nhóm giấu (như A5). Biến thể vị trí: 259 clip cũ.
Mốc A5: model A5 chính thức (v12_round5 FINAL, 13 lớp) trên toàn bộ clip S06–S11.

python record.py [--jobs 8] [--what base,variants,a5ref]
Ra: records/{variant}__{view}__{fold}.npz, records/a5ref__{view}__{signer}.npz
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
V12 = HERE.parent / 'v12_pose_train_2026_12_05'
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(V12), str(ROOT / 'AI_edge/vsl'), str(ROOT / 'AI_edge'), str(ROOT / 'jetson')]

import numpy as np  # noqa: E402
import torch  # noqa: E402
from model import VSLBiLSTM  # noqa: E402
from pose_features import features_a5, mirror_pose, sample_pose, IDS_A4, SWAP_A4  # noqa: E402
from features_a6 import features_a6  # noqa: E402
from server.recognition import rolling_decoder as rd  # noqa: E402
from server.recognition.hand_policy import canonical  # noqa: E402
from server.recognition.rolling_recognizer import RollingRecognizer  # noqa: E402
from build_tensors import CLASSES, PEOPLE, VAL_UNKNOWN, DATA  # noqa: E402

LABELS6 = tuple(CLASSES)
LABELS5 = tuple(f'K{i:02d}' for i in range(1, 13)) + ('UNKNOWN',)
OLD_POSE = HERE.parent / 'pose_feasibility_2026_12_05/frames'
OFFSET_MS = 1000
VARIANTS = ('zoom_080', 'zoom_120', 'shift_left', 'shift_right')
VIEWS = ('portrait_crop', 'rotated')


class RecordingDecoder(rd.RollingDecoder):
    def __init__(self, score, labels, on_step):
        self.log = []
        super().__init__(score, labels, on_step)

    def reset(self):
        super().reset()
        self.log.append(None)

    def _window_scores(self, now):
        config, scores, windows = self.config, [], []
        for length in rd.LENGTHS_S:
            if now - length < self._first - rd.EARLY_S or length > config.max_length_s + rd.EPS:
                continue
            window = [s for s in self._samples if now - length - rd.EPS < s[0] <= now + rd.EPS]
            if len(window) < rd.MIN_SAMPLES:
                continue
            hands = sum(1 for s in window if any(s[2])) / len(window)
            if hands > 0 and hands + rd.EPS >= config.min_hand_fraction:
                target = np.linspace(window[0][0], window[-1][0], 30)
                stacked = self._score(rd.resample(window), target)
                if stacked is not None:
                    windows.append((length, stacked, hands))
                    scores.append((length, stacked[0], hands))
        self.log.append((now, windows))
        return scores


def inventory():
    return list(csv.DictReader((DATA / 'source_inventory.csv').open(encoding='utf-8-sig')))


def rows_for(fold, variant):
    inv = inventory()
    rows = [dict(id=r['id'], group=r['signer'], label=r['label']) for r in inv if r['role'] == 'sign' and r['signer'] == fold]
    if variant == 'base':
        rows += [dict(id=r['id'], group=r['signer'], label='UNKNOWN') for r in inv
                 if r['role'] == 'unknown_video' and r['signer'] in VAL_UNKNOWN.get(fold, ())]
    return rows


def load_cache(id, variant, view):
    new = DATA / 'replay_base' / (id + '.npz')
    if variant == 'base':
        hp, pp = (new, DATA / 'replay_pose' / (id + '.npz')) if new.exists() else (V12 / 'frames/replay_base' / (id + '.npz'), OLD_POSE / (id + '.npz'))
        with np.load(hp) as z, np.load(pp) as q:
            assert np.array_equal(z['t'], q['t'])
            return z['t'].copy(), z['x'][:, view].copy(), q['p'][:, view + 1].copy()
    with np.load(V12 / 'frames/replay_variants' / variant / (id + '.npz')) as z:
        return z['t'].copy(), z['x'][:, view].copy(), z['p'][:, view].copy()


def load_model(path, size, n):
    ck = torch.load(path, map_location='cpu', weights_only=True)
    m = VSLBiLSTM(input_size=size, num_classes=n)
    m.load_state_dict(ck['state_dict'])
    return m.eval()


def run_rows(rows, variant, view, models, labels):
    """models: [(size, model)]; trả bản ghi giống v12_round2 record.py."""
    def run(model, x):
        with torch.no_grad():
            return torch.softmax(model(torch.from_numpy(np.ascontiguousarray(x[None], np.float32))), 1).numpy()[0]

    out = []
    for k, m in enumerate(rows):
        ms, hands, pose = load_cache(m['id'], variant, view)
        shape = (640, 480) if view == 0 else (640, 360)
        kx = (shape[1] / shape[0]) / rd.TRAIN_ASPECT
        pose[:, :, 0] = (pose[:, :, 0] - .5) * kx + .5
        clock = ms / 1000
        pose_clock = (ms + OFFSET_MS) / 1000

        def stacked_probabilities(x, target=None):
            base = canonical(x)
            flipped = not np.array_equal(base, x)
            xy, seen, ok = sample_pose(pose_clock, pose, target, IDS_A4)
            if flipped:
                xy, seen = mirror_pose(xy, seen, SWAP_A4)
            f = features_a6(base, xy, seen, (640, 360), ok)
            if f is None:
                return None
            # Không lật khi ký hai tay (v12_round3 criteria, giữ ở vòng 5 và server A5).
            stacked = [run(model, f[:, :size]) for size, model in models]
            return np.stack(stacked).astype(np.float32)

        class Model:
            rolling, composes = True, True
            probabilities = staticmethod(stacked_probabilities)
        Model.labels = labels

        class Landmarks:
            def __init__(self, table):
                self.table = table
                self.shape = shape

            def track(self, jpeg, at):
                return self.table[at]

        for hz in (15, 30):
            start = clock[0] + np.random.default_rng([7, k]).random() / hz
            indices = np.unique(np.abs(clock[None] - np.arange(start, clock[-1], 1 / hz)[:, None]).argmin(1))
            table = {int(ms[i]) + OFFSET_MS: hands[i] for i in indices}
            first = min(table)
            for n in range(1, hz // 2 + 1):
                table[first - round(n * 1000 / hz)] = np.zeros(126, np.float32)
            last = max(table)
            for n in range(1, 2 * hz + 1):
                table[last + round(n * 1000 / hz)] = np.zeros(126, np.float32)
            rec = RollingRecognizer(Landmarks(table), Model)
            rec._decoder = RecordingDecoder(Model.probabilities, Model.labels, rec._on_step)
            shown = []
            for at in sorted(table):
                outcome = rec.process(b'', at)
                if outcome:
                    shown.append(outcome.label)
            steps, lengths, probs, hand = [], [], [], []
            for item in rec._decoder.log:
                if item is None:
                    steps.append((-1.0, 0))
                    continue
                now, windows = item
                steps.append((now, len(windows)))
                for length, p, h in windows:
                    lengths.append(length)
                    probs.append(p)
                    hand.append(h)
            out.append(dict(id=m['id'], group=m['group'], expected=m['label'], hz=hz, shown_first=shown,
                            steps=np.array(steps, np.float64).reshape(-1, 2), lengths=np.array(lengths, np.float32),
                            probs=np.array(probs, np.float32).reshape(-1, len(models), len(labels)),
                            hands=np.array(hand, np.float32)))
    return out


def save(name, out):
    dest = HERE / 'records'
    dest.mkdir(exist_ok=True)
    meta_rows = [{k: v for k, v in r.items() if k not in ('steps', 'lengths', 'probs', 'hands')} for r in out]
    arrays = {f'{i}_{key}': r[key] for i, r in enumerate(out) for key in ('steps', 'lengths', 'probs', 'hands')}
    tmp = dest / (name + '.tmp.npz')
    np.savez_compressed(tmp, meta=json.dumps(meta_rows, ensure_ascii=False), **arrays)
    tmp.replace(dest / (name + '.npz'))  # chỉ có file hoàn chỉnh


def job(args):
    kind, variant, view, fold = args
    torch.set_num_threads(1)
    if kind == 'a5ref':
        models = [(197, load_model(HERE.parent / 'v12_round5_2026_12_07/checkpoints/A5__41__FINAL.pt', 197, 13))]
        rows = [dict(id=r['id'], group=r['signer'], label=r['label']) for r in inventory()
                if r['role'] == 'sign' and r['signer'] == fold]
        name = f'a5ref__{VIEWS[view]}__{fold}'
        out = run_rows(rows, 'base', view, models, LABELS5)
    else:
        models = [(197, load_model(HERE / 'checkpoints' / f'A5__41__{fold}.pt', 197, len(LABELS6))),
                  (317, load_model(HERE / 'checkpoints' / f'A6__41__{fold}.pt', 317, len(LABELS6)))]
        name = f'{variant}__{VIEWS[view]}__{fold}'
        out = run_rows(rows_for(fold, variant), variant, view, models, LABELS6)
    save(name, out)
    return name, len(out)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--what', default='base,variants,a5ref')
    ap.add_argument('--folds', help='chỉ các fold/người này, phẩy')
    ap.add_argument('--parity')
    ap.add_argument('--parity-n', type=int, default=12)
    ap.add_argument('--only', help='một job: kind,variant,view,fold (thử)')
    args = ap.parse_args()
    what = args.what.split(',')
    jobs = []
    if 'base' in what:
        jobs += [('fold', 'base', view, f) for f in PEOPLE for view in (0, 1)]
    if 'variants' in what:
        jobs += [('fold', var, view, f) for var in VARIANTS for f in PEOPLE[:5] for view in (0, 1)]
    if 'a5ref' in what:
        jobs += [('a5ref', 'base', view, f) for f in PEOPLE[5:] for view in (0, 1)]
    if args.parity:  # mô hình A5 fold S0x của vòng 5 qua code này phải ra đúng bản ghi vòng 5
        fold = args.parity
        ref = HERE.parent / 'v12_round5_2026_12_07/records' / f'base__portrait_crop__{fold}.npz'
        with np.load(ref) as z:
            meta = json.loads(str(z['meta']))
            ids = list(dict.fromkeys(m['id'] for m in meta))
            label_of = {m['id']: m['expected'] for m in meta}
            rows = [dict(id=i, group='', label=label_of[i]) for i in ids[:args.parity_n]]
            out = run_rows(rows, 'base', 0, [(197, load_model(HERE.parent / f'v12_round5_2026_12_07/checkpoints/A5__41__{fold}.pt', 197, 13))], LABELS5)
            worst, same = 0.0, True
            for i, r in enumerate(out):
                j = next(n for n, m in enumerate(meta) if m['id'] == r['id'] and m['hz'] == r['hz'])
                a, b = r['probs'][:, 0], z[f'{j}_probs'][:, 0]
                same &= a.shape == b.shape and np.array_equal(r['steps'], z[f'{j}_steps'])
                if a.shape == b.shape:
                    worst = max(worst, float(np.abs(a - b).max()) if a.size else 0.0)
            print(json.dumps(dict(parity=fold, records=len(out), steps_equal=bool(same), max_abs_prob_diff=worst)))
        sys.exit(0)
    if args.only:
        k, var, view, f = args.only.split(',')
        jobs = [(k, var, int(view), f)]
    if args.folds:
        jobs = [j for j in jobs if j[3] in args.folds.split(',')]
    def done(j):
        name = (f'a5ref__{VIEWS[j[2]]}__{j[3]}' if j[0] == 'a5ref' else f'{j[1]}__{VIEWS[j[2]]}__{j[3]}')
        return (HERE / 'records' / (name + '.npz')).exists()
    jobs = [j for j in jobs if not done(j)]  # file chỉ được ghi khi job chạy xong
    jobs.sort(key=lambda j: j[3] in PEOPLE[5:])  # fold cũ (nhiều video hơn) chạy trước
    with ProcessPoolExecutor(args.jobs) as pool:
        for name, n in pool.map(job, jobs):
            print(json.dumps({'file': name, 'videos': n}), flush=True)
