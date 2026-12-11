"""Vòng 6 (A5 học lại / A6): kiểm kê dữ liệu và trích mốc tay + Pose cho các đợt mới.

10-12-2026: 16 từ (K01–K17 bỏ K08); K13–K17 là từ, không còn là UNKNOWN.
Chỉ đọc video, CSV duyệt và manifest; ghi vào outputs/round6_2026_12_10. Không tạo tensor, không train.
Cấu hình trích giống hệt 299 clip cũ:
- tay: k12_candidate.extract_one (MediaPipe 0.10.31, hand_landmarker_float16_v1.task, VIDEO, 2 tay, 0,5/0,5/0,5,
  thời điểm = frame_times_s của manifest duyệt, ms = max(trước + 1, round(t*1000)));
- Pose: v12_pose_train_2026_12_05/extract_original_pose.py (Pose Lite, VIDEO, thời điểm = thời điểm tay).
Dùng:  python prepare_data.py inventory   |   python prepare_data.py extract [số tiến trình]   |   python prepare_data.py check
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL', '3')
import csv, collections, hashlib, io, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BASE = ROOT / 'AI_edge/dataset/VSL_2011_12g_5p'
OUT = BASE / 'outputs/round6_2026_12_10'
HAND_TASK = ROOT / 'android_app/app/build/generated/soundAssets/vsl/hand_landmarker_float16_v1.task'
HAND_SHA = 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'
POSE_TASK = ROOT / 'jetson/docs/evidence/pose_feasibility_2026_12_05/pose_landmarker_lite.task'
POSE_SHA = '59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a'
MP_VERSION = '0.10.31'
OLD_HANDS = BASE / 'outputs/k12_candidate_2026_11_29/landmarks'
OLD_POSE = ROOT / 'jetson/docs/evidence/v12_pose_train_2026_12_05/frames/original'
OLD_SOURCES = BASE / 'outputs/k12_demo_v11_loose_2026_11_30/source_manifest.csv'
EXCLUSIONS = BASE / 'outputs/sign_region_review/training_exclusions.json'
BATCHES = ('sign_region_review', 'sign_region_review_8_12_2026', 'sign_region_review_S07', 'sign_region_review_S08',
           'sign_region_review_S09', 'sign_region_review_S10', 'sign_region_review_S11')


def digest(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def write_csv(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def inventory():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'review_snapshots').mkdir(exist_ok=True)
    excl = json.loads(EXCLUSIONS.read_text(encoding='utf-8'))
    excluded = {e['source_sha256']: e['reason'] for e in excl['exclude_clips']}
    rows, snapshots = [], {}
    for b in BATCHES:
        raw = (BASE / 'outputs' / b / 'sign_region_review.csv').read_bytes()
        (OUT / 'review_snapshots' / f'{b}.csv').write_bytes(raw)
        snapshots[b] = hashlib.sha256(raw).hexdigest()
        review = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
        clips = {c['path']: c for c in json.loads((BASE / 'outputs' / b / 'manifest.json').read_text(encoding='utf-8'))['clips']}
        assert len(clips) == len(review), b
        for r in review:
            c = clips[r['path']]
            src = BASE / r['path']
            assert digest(src) == r['source_sha256'] == c['source_sha256'], r['path']
            assert (c['signer_id'], c['label_code']) == (r['signer_id'], r['label_code']), r['path']
            a, e = float(r['reviewed_sign_start_s']), float(r['reviewed_sign_end_s'])
            assert 0 <= a < e <= c['frame_times_s'][-1] + 1e-6, r['path']
            label = r['label_code']
            if label == 'K08':
                role = 'dropped_K08'
            elif r['source_sha256'] in excluded:
                role = 'excluded_' + excluded[r['source_sha256']]
            else:
                role = 'sign'
            # 10-12-2026: chủ dự án cho dùng 10 dòng K09 S04/S05 (AI dời mốc đầu); chuỗi người duyệt giữ nguyên.
            accepted = (b == 'sign_region_review' and label == 'K09' and r['signer_id'] in ('S04', 'S05')
                        and r['review_status'] == 'REVIEW_REQUIRED' and r['reviewer'] == 'AI_ASSIST_NOT_HUMAN')
            pending = r['review_status'] != 'APPROVED' and not accepted
            rows.append(dict(id=c['id'], batch=b, path=src.relative_to(ROOT).as_posix(), sha256=r['source_sha256'],
                             signer=r['signer_id'], label=label, meaning=r['meaning'], role=role,
                             start_s=a, end_s=e, review_status=r['review_status'], reviewer=r['reviewer'],
                             owner_decision_pending=pending, frames=c['frame_count'], fps=c['fps'],
                             hands_file=('old' if b == 'sign_region_review' else 'new')))
    for r in csv.DictReader(OLD_SOURCES.open(encoding='utf-8-sig')):
        if r['label'] != 'UNKNOWN':
            continue
        rows.append(dict(id=r['id'], batch='DeafContact_UNKNOWN', path=r['path'], sha256=r['sha256'], signer=r['group'],
                         label='UNKNOWN', meaning='UNKNOWN', role='unknown_video', start_s='', end_s='',
                         review_status='', reviewer='', owner_decision_pending=False, frames='', fps='', hands_file='old'))
    assert len({r['id'] for r in rows}) == len(rows), 'duplicate id'
    assert len({r['sha256'] for r in rows}) == len(rows), 'duplicate source video'
    write_csv(OUT / 'source_inventory.csv', rows)
    summary = dict(
        status='INVENTORY_ONLY_NO_TENSORS',
        review_snapshot_sha256=snapshots,
        exclusions_sha256=digest(EXCLUSIONS),
        total=len(rows),
        by_role=dict(collections.Counter(r['role'] for r in rows)),
        sign_by_label_signer={lab: dict(sorted(collections.Counter(r['signer'] for r in rows if r['role'] == 'sign' and r['label'] == lab).items()))
                              for lab in sorted({r['label'] for r in rows if r['role'] == 'sign'})},
        unknown_video_by_group=dict(sorted(collections.Counter(r['signer'] for r in rows if r['role'] == 'unknown_video').items())),
        reviewers=dict(collections.Counter(f"{r['reviewer']}|{r['review_status']}" for r in rows if r['reviewer'])),
        owner_decision_pending=[r['id'] for r in rows if r['owner_decision_pending']],
    )
    (OUT / 'inventory_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))


def extract_one(row):
    import cv2
    import numpy as np
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    assert mp.__version__ == MP_VERSION
    hand_dest = OUT / 'landmarks' / (row['id'] + '.npz')
    pose_dest = OUT / 'pose' / (row['id'] + '.npz')
    if hand_dest.exists() and pose_dest.exists():
        return row['id'], 'cached'
    cv2.setNumThreads(1)
    clips = {c['path']: c for c in json.loads((BASE / 'outputs' / row['batch'] / 'manifest.json').read_text(encoding='utf-8'))['clips']}
    known = clips[Path(row['path']).relative_to('AI_edge/dataset/VSL_2011_12g_5p').as_posix()]['frame_times_s']
    src = ROOT / row['path']
    assert digest(src) == row['sha256']
    hopt = vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(HAND_TASK)),
        running_mode=vision.RunningMode.VIDEO, num_hands=2, min_hand_detection_confidence=.5,
        min_hand_presence_confidence=.5, min_tracking_confidence=.5)
    popt = vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=POSE_TASK.read_bytes()),
                                        running_mode=vision.RunningMode.VIDEO)
    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    T, P, S, C, SC, Q = [], [], [], [], [], []
    prev, shape = -1, (0, 0)
    with vision.HandLandmarker.create_from_options(hopt) as det, vision.PoseLandmarker.create_from_options(popt) as pose:
        while True:
            ok, im = cap.read()
            if not ok:
                break
            n, shape = len(T), im.shape[:2]
            if n >= len(known):
                return row['id'], 'EXTRA_FRAME'
            t = float(known[n])
            ms = max(prev + 1, round(t * 1000))
            prev = ms
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(im, cv2.COLOR_BGR2RGB))
            res = det.detect_for_video(image, ms)
            p = np.zeros((2, 21, 3), np.float32)
            s = np.zeros(2, bool)
            sc = np.zeros(2, np.float32)
            sides = []
            for lm, hd in zip(res.hand_landmarks, res.handedness):
                h = {'Left': 0, 'Right': 1}.get(hd[0].category_name)
                if h is None:
                    continue
                sides.append(h)
                if hd[0].score > sc[h]:
                    sc[h] = hd[0].score
                    s[h] = True
                    p[h] = [[v.x, v.y, v.z] for v in lm]
            pr = pose.detect_for_video(image, int(round(t * 1000)))
            q = np.zeros((33, 5), np.float32)
            if pr.pose_landmarks:
                q[:] = [[v.x, v.y, v.z, v.visibility, v.presence] for v in pr.pose_landmarks[0]]
            T.append(t); P.append(p); S.append(s); SC.append(sc); Q.append(q)
            C.append(len(sides) == 2 and sides[0] == sides[1])
    cap.release()
    if len(T) != len(known):
        return row['id'], f'DECODE_COUNT {len(T)}/{len(known)}'
    T = np.array(T)
    if (np.diff(T) <= 0).any():
        return row['id'], 'NON_MONOTONIC_TIME'
    hand_dest.parent.mkdir(exist_ok=True)
    pose_dest.parent.mkdir(exist_ok=True)
    np.savez_compressed(hand_dest, times=T, points=np.stack(P), seen=np.stack(S), score=np.stack(SC),
                        same_side_collision=np.array(C), shape=np.array(shape), sha256=row['sha256'], task_sha256=HAND_SHA)
    np.savez_compressed(pose_dest, t=T, p=np.stack(Q), shape=shape, source_sha256=row['sha256'], task_sha256=POSE_SHA)
    return row['id'], None


def extract(workers):
    assert digest(HAND_TASK) == HAND_SHA and digest(POSE_TASK) == POSE_SHA
    rows = [r for r in csv.DictReader((OUT / 'source_inventory.csv').open(encoding='utf-8-sig')) if r['hands_file'] == 'new']
    errors = {}
    with ProcessPoolExecutor(workers) as pool:
        for i, (id, err) in enumerate(pool.map(extract_one, rows), 1):
            if err and err != 'cached':
                errors[id] = err
            print(i, len(rows), id, err or 'ok', flush=True)
    (OUT / 'extract_errors.json').write_text(json.dumps(errors, indent=1), encoding='utf-8')
    print('ERRORS', len(errors))


def replay_one(row):
    """Khung chấm qua đường server, giống pose_feasibility_2026_12_05/extract_pose.py (Pose 3 khung) và
    v12_pose_train_2026_12_05/extract_replay_base.py (tay 2 khung qua HandTracker của server)."""
    import time
    import cv2
    import numpy as np
    import mediapipe as mp
    sys.path.insert(0, str(ROOT / 'jetson'))
    from server.config import MODELS_PATH
    from server.recognition.classifier import task_path
    from server.recognition.landmarks import HandTracker
    from yanshee_client.camera import crop_portrait, rotate_upright
    pdest = OUT / 'replay_pose' / (row['id'] + '.npz')
    hdest = OUT / 'replay_base' / (row['id'] + '.npz')
    if pdest.exists() and hdest.exists():
        return row['id'], 'cached'
    cv2.setNumThreads(1)
    src = ROOT / row['path']
    assert digest(src) == row['sha256']

    def canvas(im, w, h):
        s = min(w / im.shape[1], h / im.shape[0])
        a = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        b = np.zeros((h, w, 3), np.uint8)
        y, x = (h - a.shape[0]) // 2, (w - a.shape[1]) // 2
        b[y:y + a.shape[0], x:x + a.shape[1]] = a
        return b

    opts = mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_buffer=POSE_TASK.read_bytes()),
                                                 running_mode=mp.tasks.vision.RunningMode.VIDEO)
    ptrackers = [mp.tasks.vision.PoseLandmarker.create_from_options(opts) for _ in range(3)]
    htrackers = [HandTracker(task_path(MODELS_PATH)) for _ in range(2)]
    cap = cv2.VideoCapture(str(src))
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    fps = cap.get(cv2.CAP_PROP_FPS)
    assert fps > 0
    step = max(1, round(fps / 30))
    points, times, lat, hands = [], [], [], []
    n = 0
    while True:
        ok, im = cap.read()
        if not ok:
            break
        if n % step == 0:
            at = round(n * 1000 / fps)
            wide = canvas(im, 1280, 720)
            upright = canvas(im, 720, 1280)
            portrait = crop_portrait(wide)
            rotated = rotate_upright(cv2.rotate(upright, cv2.ROTATE_90_COUNTERCLOCKWISE), 'cw')
            pp, ll = [], []
            for tr, frame in zip(ptrackers, [cv2.resize(wide, (640, 480)), portrait, rotated]):
                frame = cv2.imdecode(cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1], 1)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                t0 = time.perf_counter()
                r = tr.detect_for_video(image, at)
                ll.append((time.perf_counter() - t0) * 1000)
                p = np.zeros((33, 5), np.float32)
                if r.pose_landmarks:
                    p[:] = [[q.x, q.y, q.z, q.visibility, q.presence] for q in r.pose_landmarks[0]]
                pp.append(p)
            hands.append([tr.track(cv2.imencode('.jpg', f, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes(), at)
                          for tr, f in zip(htrackers, (portrait, rotated))])
            points.append(pp)
            times.append(at)
            lat.append(ll)
        n += 1
    cap.release()
    for tr in ptrackers:
        tr.close()
    for tr in htrackers:
        tr.close()
    times = np.array(times)
    hands = np.asarray(hands, np.float32)
    assert hands.shape == (len(times), 2, 126) and np.isfinite(hands).all()
    pdest.parent.mkdir(exist_ok=True)
    hdest.parent.mkdir(exist_ok=True)
    np.savez_compressed(pdest, p=np.array(points), t=times, ms=np.array(lat), fps=fps, source_sha256=row['sha256'])
    np.savez_compressed(hdest, t=times, x=hands, source_sha256=row['sha256'])
    return row['id'], None


def replay(workers):
    rows = [r for r in csv.DictReader((OUT / 'source_inventory.csv').open(encoding='utf-8-sig')) if r['hands_file'] == 'new']
    errors = {}
    with ProcessPoolExecutor(workers) as pool:
        for i, (id, err) in enumerate(pool.map(replay_one, rows), 1):
            if err and err != 'cached':
                errors[id] = err
            print(i, len(rows), id, err or 'ok', flush=True)
    print('ERRORS', len(errors))


def check():
    import numpy as np
    rows = list(csv.DictReader((OUT / 'source_inventory.csv').open(encoding='utf-8-sig')))
    report = collections.defaultdict(lambda: collections.Counter())
    quality = []
    for r in rows:
        if r['hands_file'] == 'new':
            hp, pp = OUT / 'landmarks' / (r['id'] + '.npz'), OUT / 'pose' / (r['id'] + '.npz')
        else:
            hp, pp = OLD_HANDS / (r['id'] + '.npz'), OLD_POSE / (r['id'] + '.npz')
        with np.load(hp) as h, np.load(pp) as p:
            assert str(h['sha256']) == r['sha256'] and str(h['task_sha256']) == HAND_SHA, r['id']
            assert str(p['source_sha256']) == r['sha256'] and np.array_equal(h['times'], p['t']), r['id']
            assert np.all(np.diff(h['times']) > 0) and np.isfinite(h['points']).all() and np.isfinite(p['p']).all()
            t, seen, pose = h['times'], h['seen'], p['p']
            if r['start_s']:
                m = (t >= float(r['start_s']) - 1e-4) & (t <= float(r['end_s']) + 1e-4)
            else:
                m = np.ones(len(t), bool)
            shoulders = (pose[m][:, [11, 12], 3] > .5).all(1)
            q = dict(id=r['id'], signer=r['signer'], label=r['label'], role=r['role'], frames=int(m.sum()),
                     any_hand=round(float(seen[m].any(1).mean()), 3), shoulders=round(float(shoulders.mean()), 3))
            quality.append(q)
            report[r['role']]['clips'] += 1
            report[r['role']]['no_hand_in_region'] += int(q['any_hand'] == 0)
            report[r['role']]['hand_lt_50pct'] += int(q['any_hand'] < .5)
            report[r['role']]['shoulders_lt_90pct'] += int(q['shoulders'] < .9)
    write_csv(OUT / 'landmark_quality.csv', quality)
    out = {k: dict(v) for k, v in report.items()}
    (OUT / 'landmark_quality_summary.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps(out, indent=1))
    low = [q for q in quality if q['any_hand'] < .5 or q['shoulders'] < .9]
    for q in low:
        print('LOW', q)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'inventory':
        inventory()
    elif cmd == 'extract':
        extract(int(sys.argv[2]) if len(sys.argv) > 2 else 6)
    elif cmd == 'replay':
        replay(int(sys.argv[2]) if len(sys.argv) > 2 else 3)
    elif cmd == 'check':
        check()
