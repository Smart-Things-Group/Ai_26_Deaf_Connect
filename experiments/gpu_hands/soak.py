"""Chạy lâu nhiều phiên qua đúng đường HTTPS như điện thoại: python soak.py <cổng> <số phiên> <giây> <ảnh gửi mỗi giây> <zip ảnh>...  In mỗi phút một dòng."""
import http.client, json, ssl, subprocess, sys, threading, time, zipfile

port, sessions, seconds, rate, clips = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5:]
frames = []
for path in clips:
    with zipfile.ZipFile(path) as z:
        frames.append([z.read(n) for n in sorted(z.namelist())])
stop, sent, words, errors, delay = time.time() + seconds, [0] * sessions, [0] * sessions, [], []


def client(i):
    c = http.client.HTTPSConnection("127.0.0.1", port, timeout=20, context=ssl._create_unverified_context())
    origin = "https://127.0.0.1:%d" % port

    def call(method, path, body, headers):
        c.request(method, path, body, dict(headers, Origin=origin))
        r = c.getresponse(); data = r.read()
        if r.status not in (200, 201, 202):
            raise RuntimeError("%s %d %s" % (path[:30], r.status, data[:80]))
        return json.loads(data)
    try:
        s = call("POST", "/v1/phone-sessions", json.dumps({"client_id": "soak-%d" % i}), {"Content-Type": "application/json"})
        auth = {"Authorization": "Bearer " + s["session_token"]}; cursor = n = 0; begin = time.time()
        while time.time() < stop:
            at = time.time(); k = int((at - begin) * 30); clip = frames[(i + k // 200) % len(frames)]
            state = call("POST", "/v1/sessions/%s/frames?after=%d" % (s["session_id"], cursor), clip[k % len(clip)], dict(auth, **{
                "Content-Type": "image/jpeg", "X-Frame-Seq": str(n + 1), "X-Capture-Ms": str(int((at - begin) * 1000)), "X-Frame-Age-Ms": "1.0"}))
            for e in state.get("events", []):
                cursor = max(cursor, e["cursor"]); words[i] += e["kind"] == "word"
            delay.append(state.get("processed_fps")); n += 1; sent[i] = n
            time.sleep(max(0, begin + n / rate - time.time()) if begin + n / rate > time.time() - 1 else 0)
    except Exception as e:
        errors.append("%d: %r" % (i, e))


def shell(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


pid = shell("pgrep -of '^[^ ]*python -m server --port %d'" % port)
threads = [threading.Thread(target=client, args=(i,)) for i in range(sessions)]
[t.start() for t in threads]
last = list(sent)
while any(t.is_alive() for t in threads):
    time.sleep(60 if seconds > 120 else 6)
    fps = [x for x in delay[-300:] if isinstance(x, (int, float))]
    print(time.strftime("%H:%M:%S"), "gửi", [a - b for a, b in zip(sent, last)], "xử lý ảnh/s", round(sum(fps) / len(fps), 1) if fps else "-", "từ", words, "lỗi", len(errors),
          "RSS MB", int(shell("ps -o rss= -p %s" % pid) or 0) // 1024, "°C", shell("cat /sys/class/thermal/thermal_zone1/temp")[:2], flush=True)
    last = list(sent)
print("XONG", sent, words, errors)
