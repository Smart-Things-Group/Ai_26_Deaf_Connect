"""Phát lại clip dataset qua API của DeafConnectDemo.exe đang chạy (như camera thật, 15 ảnh/s, thời gian thực)."""
import glob
import json
import os
import sys
import time
import urllib.request

import cv2

B = os.environ.get('REPLAY_URL', 'http://127.0.0.1:8765')
ROOT = sys.argv[1]
TOKEN = json.load(open(os.environ.get('REPLAY_CONFIG') or os.path.join(os.environ['LOCALAPPDATA'], 'DeafConnectDemo/server/config.local.json')))['token']
CLIPS = sys.argv[2:]


def call(method, path, body=b'', headers=None, ctype='application/json'):
    h = {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': ctype}
    h.update(headers or {})
    r = urllib.request.Request(B + path, body, h, method=method)
    with urllib.request.urlopen(r, timeout=20) as x:
        return json.loads(x.read())


def frames(path):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    out, i = [], 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if i % max(1, round(fps / 15)) == 0:
            img = cv2.resize(img, (360, 640))
            out.append(cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
        i += 1
    return out


sid = call('POST', '/v1/sessions', json.dumps({'client_id': 'replay'}).encode())['session_id']
seq, after, t0 = 0, 0, time.monotonic()
for clip in CLIPS:
    found = glob.glob(os.path.join(ROOT, 'AI_edge/dataset/**/clips/**/%s.mp4' % clip), recursive=True)
    path = (found or glob.glob(os.path.join(ROOT, 'AI_edge/dataset/**/%s.mp4' % clip), recursive=True))[0]
    fs = frames(path)
    stream = [fs[0]] * 15 + fs + [fs[-1]] * 45  # 1 s đứng yên trước, 3 s sau
    words = []
    for jpeg in stream:
        seq += 1
        now = int((time.monotonic() - t0) * 1000)
        state = call('POST', '/v1/sessions/%s/frames?after=%d' % (sid, after), jpeg,
                     {'X-Frame-Seq': str(seq), 'X-Capture-Ms': str(now), 'X-Frame-Age-Ms': '5'}, 'image/jpeg')
        for e in state["events"]:
            pass  # print("  EV", json.dumps(e, ensure_ascii=False)[:200], flush=True)
            after = max(after, e['cursor'])
            if e.get('kind') in ('word', 'sentence'):
                words.append(e['kind'] + ': ' + str(e.get('text')))
        if seq % 15 == 0:
            pass  # print("ST', state.get('phase'), state.get('hands_visible'), state.get('processed_fps'), json.dumps(state.get('phrases'), ensure_ascii=False)[:300], flush=True)
        time.sleep(max(0, 1 / 15 - 0.005))
    print(clip, '->', words, flush=True)
    time.sleep(3)
call('DELETE', '/v1/sessions/%s' % sid)
