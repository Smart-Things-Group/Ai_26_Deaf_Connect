# -*- coding: utf-8 -*-
"""Gửi ảnh mới nhất, nhận sự kiện và tự kết nối lại."""
import http.client
import json
import ssl
import threading
import time
import uuid
from urllib.parse import urlsplit

from .camera import FrameSlot, encode_jpeg
from .log import log

TIMEOUT_S = 2.0
MAX_RESPONSE_BYTES = 2000000
MAX_FRAME_AGE_S = 0.5
MAX_RETRY_S = 3.0


class HttpError(Exception):
    def __init__(self, status):
        super(HttpError, self).__init__("HTTP {}".format(status))
        self.status = status


class ApiClient(object):
    """Mỗi đối tượng chỉ dùng trong một luồng (riêng download() mở kết nối mới nên dùng ở đâu cũng được)."""

    def __init__(self, config):
        parsed = urlsplit(config["server_url"])
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path not in ("", "/"):
            raise ValueError("server_url must be an HTTP(S) origin")
        self._address = parsed.netloc
        self._tls_context = (ssl.create_default_context(cafile=config.get("tls_ca_file"))
                             if parsed.scheme == "https" else None)
        self._token = config["token"]
        self._connection = None

    def _connect(self):
        # http.client không dùng proxy hệ thống nên ảnh chỉ đi trong mạng LAN.
        if self._tls_context:
            return http.client.HTTPSConnection(self._address, timeout=TIMEOUT_S, context=self._tls_context)
        return http.client.HTTPConnection(self._address, timeout=TIMEOUT_S)

    def _exchange(self, connection, method, path, body, headers):
        all_headers = {"Authorization": "Bearer " + self._token}
        all_headers.update(headers or {})
        connection.request(method, path, body, all_headers)
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise ValueError("response too large")
        if response.status >= 400:
            raise HttpError(response.status)
        return data

    def request(self, method, path, body=None, headers=None):
        if self._connection is None:
            self._connection = self._connect()
        try:
            data = self._exchange(self._connection, method, path, body, headers)
        except HttpError:
            raise
        except Exception:
            self.close()  # không tự gửi lại: ảnh cũ bỏ luôn, sự kiện sẽ được hỏi lại bằng after=
            raise
        return json.loads(data.decode("utf-8"))

    def download(self, path):
        connection = self._connect()
        try:
            return self._exchange(connection, "GET", path, None, None)
        finally:
            connection.close()

    def close(self):
        if self._connection is not None:
            self._connection.close()
            self._connection = None


class EncoderWorker(threading.Thread):
    """Nén sẵn đúng một ảnh trong lúc ảnh trước đang được gửi.

    Chỉ nén khi luồng mạng yêu cầu, nên server chậm hay mất mạng không làm Pi nén thừa.
    """

    def __init__(self, slot, encode):
        super(EncoderWorker, self).__init__(name="encoder")
        self.daemon = True
        self._slot = slot
        self._encode = encode
        self._wanted = threading.Event()
        self._stopping = threading.Event()
        self._ready = FrameSlot()

    def prepare(self):
        self._wanted.set()

    def discard(self):
        self._ready.take(0)

    def take(self, timeout):
        """(ảnh gốc, JPEG, số ms nén) hoặc None. Lỗi nén được báo lại ở luồng mạng."""
        item = self._ready.take(timeout)
        if item is not None and isinstance(item[1], Exception):
            raise item[1]
        return item

    def finish(self):
        self._stopping.set()
        self._wanted.set()
        self.join(2)

    def run(self):
        while True:
            self._wanted.wait()
            if self._stopping.is_set():
                return
            frame = self._slot.take(0.1)
            if frame is None:
                continue
            self._wanted.clear()
            started = time.perf_counter()
            try:
                data = self._encode(frame.image)
            except Exception as exc:
                data = exc
            self._ready.put((frame, data, (time.perf_counter() - started) * 1000.0))


class NetworkWorker(threading.Thread):
    def __init__(self, config, slot, state, stop, on_event, encode=None, retry_s=0.2, poll_s=0.5):
        super(NetworkWorker, self).__init__(name="network")
        self.daemon = True
        self.api = ApiClient(config)
        self._state = state
        self._stop_event = stop
        self._on_event = on_event
        self.encode = encode or (lambda image: encode_jpeg(image, config["jpeg_quality"]))
        self._encoder = EncoderWorker(slot, lambda image: self.encode(image))
        self._period = 1.0 / config["send_fps"]
        self._retry_s = retry_s
        self._poll_s = poll_s
        self._client_id = uuid.uuid4().hex
        self._session = None
        self._cursor = 0
        self._next_send = 0.0
        self.metrics_s = 10.0
        self.last_metrics = None  # (FPS thực gửi, RTT trung bình ms)
        self.camera_fps = None
        self.encode_ms = None
        self._window = []

    def run(self):
        self._encoder.start()
        try:
            self._communicate()
        finally:
            self._encoder.finish()

    def _communicate(self):
        failures = 0
        while not self._stop_event.is_set():
            try:
                self._step()
                failures = 0
                continue
            except HttpError as exc:
                if exc.status == 409:
                    self._session = None  # server khởi động lại hoặc phiên đã bị thay
                    if failures == 0:
                        failures = 1
                        continue
                status = {401: "auth", 423: "busy"}.get(exc.status, "lost")
                problem = str(exc)
            except Exception as exc:
                status = "lost"
                problem = "{}: {}".format(type(exc).__name__, exc)
            failures += 1
            self._state.update(connection=status, hands_visible=False)
            log("NETWORK {} ({})".format(status, problem))
            self._stop_event.wait(min(MAX_RETRY_S, self._retry_s * 2 ** min(failures - 1, 5)))
        self._leave()

    def _step(self):
        if self._session is None:
            body = json.dumps({"client_id": self._client_id}).encode("utf-8")
            self._session = self.api.request("POST", "/v1/sessions", body)["session_id"]
            self._cursor = 0
            self._state.update(phase="waiting_frame")
            self._state.end_session()
            self._encoder.discard()  # không gửi ảnh của phiên trước
            self._encoder.prepare()
            self._window = []
            log("NETWORK session opened")
        # Nhịp gửi tối đa send_fps. Ảnh nén sẵn vẫn phải qua kiểm tra tuổi trước khi gửi.
        delay = self._next_send - time.monotonic()
        if delay > 0 and self._stop_event.wait(delay):
            return
        try:
            prepared = self._encoder.take(self._poll_s)
        except Exception:
            self._encoder.prepare()
            raise
        if self._stop_event.is_set():
            return
        path = "/v1/sessions/{}/{{}}?after={}".format(self._session, self._cursor)
        started = time.monotonic()
        if prepared is None:
            reply = self.api.request("GET", path.format("events"))
        else:
            frame, data, encode_ms = prepared
            self._encoder.prepare()
            # Tính theo lịch, để mỗi lần thức dậy trễ không làm giảm FPS; trễ quá một nhịp thì bỏ phần trễ.
            self._next_send = max(self._next_send + self._period, started)
            age = started - frame.at
            if age > MAX_FRAME_AGE_S:
                return
            reply = self.api.request("POST", path.format("frames"), data, {
                "Content-Type": "image/jpeg",
                "X-Frame-Seq": str(frame.seq),
                "X-Capture-Ms": str(int(frame.at * 1000)),
                "X-Frame-Age-Ms": "{:.1f}".format(age * 1000),
            })
        finished = time.monotonic()
        self._receive(reply, finished - started)
        if prepared is not None:
            self._measure(finished, finished - started, frame, encode_ms)

    def _measure(self, now, round_trip, frame, encode_ms):
        # Nhịp ảnh quyết định khả năng tách ký hiệu, nên phải đo được trên robot thật.
        self._window.append((now, round_trip, frame, encode_ms))
        elapsed = now - self._window[0][0]
        if elapsed >= self.metrics_s:
            fps = (len(self._window) - 1) / elapsed
            rtt_ms = 1000.0 * sum(row[1] for row in self._window) / len(self._window)
            # Số thứ tự tăng theo từng ảnh camera đọc được, kể cả ảnh không gửi.
            first = self._window[0][2]
            self.camera_fps = (frame.seq - first.seq) / max(0.001, frame.at - first.at)
            self.encode_ms = sum(row[3] for row in self._window) / len(self._window)
            self.last_metrics = (fps, rtt_ms)
            self._window = []
            log("METRICS sent_fps={:.1f} rtt_avg_ms={:.1f} camera_fps={:.1f} encode_avg_ms={:.1f}".format(
                fps, rtt_ms, self.camera_fps, self.encode_ms))

    def _receive(self, reply, round_trip):
        events = reply["events"]
        self._state.update(connection="ok", phase=reply["phase"], hands_visible=reply["hands_visible"])
        for item in self._state.accept(events):
            self._state.record_latency("received", item)
            # Tuổi = thời gian đo trên server + cả vòng truyền (cận trên), không so hai đồng hồ.
            self._on_event(item, item["age_ms"] / 1000.0 + round_trip)
        self._state.update_phrases(self._session, reply.get("phrases", []))
        if events:
            self._cursor = max(item["cursor"] for item in events)

    def _leave(self):
        if self._session is not None:
            try:
                self.api.request("DELETE", "/v1/sessions/" + self._session)
            except Exception as exc:
                log("NETWORK close session: {}".format(exc))
        self.api.close()
