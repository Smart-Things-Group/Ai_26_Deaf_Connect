"""HTTP/1.1 API trong mạng LAN. Giao thức mô tả ở docs/protocol.md."""
import hmac
import ipaddress
import json
import re
import logging
import math
import socket
import ssl
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

try:
    from ..consult.room import RoomError
except ImportError:  # bản Demo đóng gói không có phiên khám
    class RoomError(Exception):
        pass
from ..language import signs
from ..language.vsl_grammar import by_rules, question_note
from ..recognition.hub import SessionBusy, SessionGone
from ..speech.offline import MAX_TEXT as MAX_OFFLINE_TEXT, VoiceBusy
from ..speech.stt import MAX_SECONDS as MAX_SPEECH_SECONDS
from ..trace import trace
from ..wifi import WifiError, WifiLocked

log = logging.getLogger(__name__)
MAX_FRAME_BYTES = 1000000
MAX_FRAME_AGE_MS = 500
MAX_INTEGER = 2 ** 53
MAX_CONNECTIONS = 32
DISCARD_LIMIT = 65536  # thân request bị từ chối nhỏ hơn mức này thì đọc bỏ trước khi đóng (tránh RST)
MAX_PREVIEWS = 4  # luồng ảnh xem trước giữ kết nối lâu: giới hạn riêng để không chiếm hết chỗ của camera và API
MAX_VOICE_BODY = 2500
MAX_CONSULT_BODY = 32768
SPEECH_RATES = range(8000, 48001)
PREVIEW_BOUNDARY = "deafconnectframe"
WEB_NAME = re.compile(r"[a-z0-9_-]+\.[a-z0-9]+")  # chỉ tên file phẳng, không có "/" hay ".."
WEB_TYPES = {"html": "text/html; charset=utf-8", "css": "text/css; charset=utf-8",
             "js": "text/javascript; charset=utf-8", "svg": "image/svg+xml", "png": "image/png", "webp": "image/webp",
             "json": "application/json; charset=utf-8", "bin": "application/octet-stream", "vrm": "model/gltf-binary"}
# Tệp lớn, ít đổi của avatar: trình duyệt giữ lại và chỉ hỏi "có đổi không" (ETag). Tệp khác luôn tải mới.
WEB_CACHED = {"avatar.vrm", "signs.bin", "three.js", "threevrm.js", "gltfloader.js", "buffergeometryutils.js"}
CHUNK = 65536  # gửi từng phần: thời hạn 10 s của socket tính cho mỗi phần, không phải cho cả tệp 7 MB qua WiFi chậm


class ApiError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


def _integer(text, name):
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise ApiError(400, "invalid_" + name) from None
    if not 0 <= value <= MAX_INTEGER:
        raise ApiError(400, "invalid_" + name)
    return value


def _seconds(text, limit):
    """Thời gian chờ long-poll (giây, 0..limit)."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise ApiError(400, "invalid_wait") from None
    if not (math.isfinite(value) and 0 <= value <= limit):
        raise ApiError(400, "invalid_wait")
    return value


CONSULT_PAGES = {"ky-hieu": "index.html", "tro-chuyen": "doctor.html"}   # máy người ký, máy người nghe
OLD_PAGES = {"patient": "/ky-hieu", "doctor": "/tro-chuyen"}
PHRASES = {"health": lambda: signs.CLINIC, "police": lambda: signs.POLICE}   # câu nhanh của người nghe theo lĩnh vực


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True
    timeout = 10  # đóng kết nối im lặng

    def log_message(self, *args):
        pass  # không ghi log từng ảnh

    def do_GET(self):
        self._handle()

    do_POST = do_DELETE = do_GET

    def _handle(self):
        self._body_read = False
        try:
            self._route()
        except ApiError as exc:
            self._json(exc.status, {"error": exc.code})
        except SessionGone:
            self._json(409, {"error": "session_gone"})
        except SessionBusy:
            self._json(423, {"error": "another_robot_connected"})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception:
            log.exception("request_failed method=%s", self.command)
            self.close_connection = True
            try:
                self._json(500, {"error": "internal_error"})
            except OSError:
                pass

    def _route(self):
        url = urlsplit(self.path)
        parts = url.path.strip("/").split("/")
        if self.command == "GET" and parts == ["v1", "health"]:
            return self._json(200, {"status": "ok", "protocol": 2})
        if self.command == "GET" and self.server.web_root is not None and parts[0] in ("", "web"):
            return self._web(parts)
        if self.command == "POST" and parts[:2] == ["v1", "voice"] and parts[2:] in (["nova"], ["say"]):
            return self._nova_voice()
        if self.server.extras and self.command == "POST" and parts == ["v1", "signs", "gloss"]:
            return self._sign_gloss()
        if self.server.extras and self.command == "POST" and parts == ["v1", "voice", "offline"]:
            return self._offline_voice()
        if self.server.extras and self.command == "POST" and parts == ["v1", "speech", "recognize"]:
            return self._recognize_speech()
        if self.server.public_view and self.command == "GET" and len(parts) == 3 and parts[:2] == ["v1", "audio"]:
            return self._audio(parts[2])  # chế độ xem công khai: ai vào được mạng cũng nghe được câu đọc
        if (len(parts) == 1 and (parts[0] in CONSULT_PAGES or parts[0] in OLD_PAGES)) or parts[:2] == ["v1", "consult"]:
            if not (self.server.extras and self.server.consult is not None):
                raise ApiError(404, "not_found")
            return self._consult(parts, url)
        if parts == ["cai-dat-wifi"] or parts[:2] == ["v1", "wifi"]:
            if self.server.wifi_admin is None or self.server.web_root is None:
                raise ApiError(404, "not_found")
            return self._wifi(parts)
        hub = self.server.hub
        if self.command == "POST" and parts == ["v1", "phone-sessions"] and hasattr(hub, "open_phone_session"):
            if not self._same_origin_phone():
                raise ApiError(403, "phone_origin_forbidden")
            session_id, token = hub.open_phone_session(self._client_id())
            return self._json(201, {"session_id": session_id, "session_token": token}, cache=False)
        expected = ("Bearer " + self.server.token).encode("utf-8")
        given = (self.headers.get("Authorization") or "").encode("utf-8", "surrogateescape")
        admin = hmac.compare_digest(given, expected)
        phone_route = len(parts) >= 3 and parts[:2] == ["v1", "sessions"]
        phone_token = given[7:].decode("utf-8", "replace") if given.startswith(b"Bearer ") else ""
        if not admin and not (phone_route and hasattr(hub, "authorize")
                              and hub.authorize(parts[2], phone_token)):
            raise ApiError(401, "invalid_token")
        if self.command == "POST" and parts == ["v1", "sessions"]:
            return self._json(201, {"session_id": hub.open_session(self._client_id())})
        if len(parts) >= 3 and parts[:2] == ["v1", "sessions"]:
            session_id, rest = parts[2], parts[3:]
            if self.command == "DELETE" and not rest:
                hub.close_session(session_id)
                return self._json(200, {"status": "closed"})
            if (self.command, rest) in (("POST", ["frames"]), ("GET", ["events"])):
                after = _integer(parse_qs(url.query).get("after", ["0"])[0], "after")
                state = {"frame": self._frame(session_id)} if rest == ["frames"] else {}
                state.update(hub.poll(session_id, after))
                return self._json(200, state)
        if self.command == "GET" and len(parts) == 3 and parts[:2] == ["v1", "audio"]:
            return self._audio(parts[2])
        raise ApiError(404, "not_found")

    def _same_origin_phone(self, allow_trusted=False):
        """Only a browser on this private-IP server origin may request a camera session."""
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin", "")
        if not _literal_host(host):
            return False
        parsed = urlsplit(origin)
        if parsed.scheme not in ("http", "https") or parsed.netloc != host or parsed.path:
            return False
        try:
            address = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        if not (address.is_private or address.is_loopback):
            return False
        if address.is_loopback or (parsed.scheme == "https" and isinstance(self.connection, ssl.SSLSocket)):
            return True
        # allow_trusted: chỉ cho đọc câu. App WebView mở http://<IP Jetson> trong WiFi riêng (--trust-web-network)
        # và không có HTTPS; camera điện thoại vẫn bắt buộc HTTPS.
        return allow_trusted and any(address in network for network in self.server.trusted_networks)

    def _client_id(self):
        try:
            client_id = json.loads(self._read_body(1000).decode("utf-8"))["client_id"]
        except (ValueError, KeyError, TypeError):
            raise ApiError(400, "invalid_client_id") from None
        if not isinstance(client_id, str) or not 0 < len(client_id) <= 64:
            raise ApiError(400, "invalid_client_id")
        return client_id

    def _frame(self, session_id):
        started = time.monotonic()
        try:
            jpeg = self._read_body(MAX_FRAME_BYTES)
        except (ConnectionError, TimeoutError):
            # Trang web huỷ ảnh kẹt trên WiFi (web/frame_post.js): ghi lại để phân biệt lỗi mạng với lỗi nhận diện.
            log.warning("network_slow frame=%s upload_cut_after_ms=%d", self.headers.get("X-Frame-Seq"), (time.monotonic() - started) * 1000)
            raise
        received = time.monotonic()
        seq = _integer(self.headers.get("X-Frame-Seq"), "frame_seq")
        captured = _integer(self.headers.get("X-Capture-Ms"), "capture_ms")
        try:
            # Tuổi ảnh do robot tự tính bằng đồng hồ robot, không trừ hai đồng hồ khác máy.
            age = float(self.headers.get("X-Frame-Age-Ms"))
        except (TypeError, ValueError):
            raise ApiError(400, "invalid_frame_age") from None
        if not math.isfinite(age) or age < 0:
            raise ApiError(400, "invalid_frame_age")
        if not jpeg:
            raise ApiError(400, "empty_frame")
        if age + (received - started) * 1000 > MAX_FRAME_AGE_MS:
            trace("frame_unused", session=session_id, frame=seq, source_ms=captured, reason="stale",
                  age_ms=round(age), read_ms=round((received - started) * 1000))
            return "stale"
        return self.server.hub.submit(session_id, seq, captured, jpeg, received)

    def _read_body(self, limit):
        size = _integer(self.headers.get("Content-Length", "0"), "content_length")
        if size > limit:
            raise ApiError(413, "body_too_large")
        body = self.rfile.read(size)
        if len(body) != size:
            raise ConnectionError("client closed during upload")
        self._body_read = True
        return body

    def _audio(self, name):
        known, data = self.server.find_audio(name[:-4] if name.endswith(".mp3") else "")
        if not known:
            raise ApiError(404, "not_found")
        if data is None:
            raise ApiError(503, "audio_not_ready")
        self._send(200, "audio/mpeg", data)

    def _nova_voice(self):
        """Đọc một câu đã chốt (/v1/voice/say; /v1/voice/nova là tên cũ). Giọng: giọng trên máy
        nếu đã nạp (--extras); không có hoặc lỗi thì NOVA nếu đã cấu hình, rồi tới giọng Edge (hai giọng này cần Internet).
        Header X-Voice cho trang biết giọng nào để ghi đúng thông báo."""
        # Browser same-origin on a private address only; no API key ever reaches the browser.
        if not self._same_origin_phone(allow_trusted=True) or self.headers.get("X-Requested-With") != "DeafConnect":
            raise ApiError(403, "voice_origin_forbidden")
        offline = self.server.offline_voice
        offline = offline if offline is not None and offline.ready else None
        if self.server.nova_synth is None and offline is None:
            raise ApiError(503, "nova_not_configured")
        try:
            body = json.loads(self._read_body(MAX_VOICE_BODY).decode("utf-8"))
            value = body["text"]
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise ApiError(400, "invalid_voice_text") from None
        if not isinstance(value, str) or not 0 < len(value.strip()) <= 500:
            raise ApiError(400, "invalid_voice_text")
        if offline is not None:
            data = None
            try:
                data = offline.wav(value.strip())
            except VoiceBusy:
                raise ApiError(429, "voice_busy") from None
            except Exception as exc:
                log.warning("offline_voice_failed type=%s", type(exc).__name__)
                if self.server.nova_synth is None:
                    raise ApiError(503, "offline_voice_failed") from None
            if data is not None:
                return self._send(200, "audio/wav", data, cache=False, extra={"X-Voice": "offline"})
        address = self.client_address[0]
        with self.server.voice_lock:
            history = self.server.voice_history.setdefault(address, deque())
            current = time.monotonic()
            while history and current - history[0] > 60:
                history.popleft()
            if len(history) >= 10:
                raise ApiError(429, "voice_rate_limited")
            history.append(current)
        if not self.server.voice_slots.acquire(blocking=False):
            raise ApiError(429, "voice_busy")
        try:
            try:
                data = self.server.nova_synth(value.strip())
            except Exception as exc:
                log.warning("voice_failed voice=%s type=%s; text still works", self.server.voice_name, type(exc).__name__)
                raise ApiError(503, "nova_unavailable") from None
            self._send(200, "audio/mpeg", data, cache=False, extra={"X-Voice": self.server.voice_name})
        finally:
            self.server.voice_slots.release()

    def _page_text(self, limit, with_body=False):
        """Câu do trang của chính server gửi lên (cùng nguồn, trong mạng riêng)."""
        self._own_page_only()
        try:
            body = json.loads(self._read_body(limit * 4 + 200).decode("utf-8"))
            value = body["text"]
        except (ValueError, KeyError, TypeError, UnicodeError):
            raise ApiError(400, "invalid_text") from None
        if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
            raise ApiError(400, "invalid_text")
        return (value.strip(), body) if with_body else value.strip()

    def _recognize_speech(self):
        """Một câu nói (PCM int16, một kênh) -> chữ, nhận ngay trên máy. Không lưu và không ghi log âm thanh hay chữ."""
        self._own_page_only()
        rate = _integer(self.headers.get("X-Sample-Rate"), "sample_rate")
        if rate not in SPEECH_RATES:
            raise ApiError(400, "invalid_sample_rate")
        pcm = self._read_body(rate * 2 * MAX_SPEECH_SECONDS)
        if len(pcm) % 2 or len(pcm) < rate // 5:   # ngắn hơn 0,1 s
            raise ApiError(400, "invalid_audio")
        recognizer = self.server.speech_recognizer
        if recognizer is None or not recognizer.ready:
            raise ApiError(503, "speech_recognition_unavailable")
        try:
            text = recognizer.text(pcm, rate)
        except VoiceBusy:
            raise ApiError(429, "speech_busy") from None
        except Exception as exc:
            log.warning("speech_recognition_failed type=%s", type(exc).__name__)
            raise ApiError(503, "speech_recognition_failed") from None
        self._json(200, {"text": text}, cache=False)

    def _own_page_only(self):
        if not self._same_origin_phone(allow_trusted=True) and not self._same_origin_view():
            raise ApiError(403, "origin_forbidden")
        if self.headers.get("X-Requested-With") != "DeafConnect":
            raise ApiError(403, "origin_forbidden")

    def _same_origin_view(self):
        """Chế độ xem công khai trong mạng riêng (--public-view) qua HTTP: đủ cho việc đổi câu chữ, không mở camera."""
        host = self.headers.get("Host", "")
        origin = urlsplit(self.headers.get("Origin", ""))
        return (self.server.public_view and _literal_host(host) and origin.netloc == host
                and ipaddress.ip_address(self.client_address[0]).is_private)

    def _sign_gloss(self):
        """Câu chữ -> chuỗi ký hiệu cho avatar; từ chối thì nói rõ từ nào. Không ghi log nội dung.

        Màn Chữ -> Ký hiệu dùng chung bước sắp thứ tự NNKH với trang bác sĩ/cán bộ (quy tắc + Gemini, vsl_order),
        để avatar ký cùng một ngữ pháp ở mọi nơi (chủ dự án 28-12-2026). Không sắp được thì giữ thứ tự câu chữ.
        Có "words" (Xem lại câu vừa ký, DCV-109): phát lại đúng các từ đã nhận, đúng thứ tự, không sắp lại.
        """
        text, body = self._page_text(signs.MAX_TEXT, with_body=True)
        words = body.get("words")
        if words is not None:
            if not isinstance(words, list) or not 0 < len(words) <= 64 or not all(isinstance(w, str) for w in words):
                raise ApiError(400, "invalid_words")
            found = signs.from_words(words)
            missing = found["missing"]
            return self._json(200, {"status": "ok" if found["signs"] else "reject", "signs": found["signs"], "word": None,
                                    "reason": "Chưa có ký hiệu cho «%s»." % "», «".join(missing) if missing else ""}, cache=False)
        result = signs.parse(text)
        if result.get("status") == "ok" and self.server.vsl_order is not None:
            found = self.server.vsl_order.order(text, result, client=self.client_address[0])
            if found:
                result = dict(result, signs=found["signs"], order_source=found["source"])
        self._json(200, result, cache=False)

    def _offline_voice(self):
        """Đọc mô tả triệu chứng bằng giọng trên máy. Không bao giờ chuyển sang giọng cloud."""
        text, body = self._page_text(MAX_OFFLINE_TEXT, with_body=True)
        voice = self.server.offline_voice
        if voice is None or not voice.ready:
            raise ApiError(503, "offline_voice_unavailable")
        try:
            data = voice.wav(text, slow=body.get("pace") == "slow")   # "slow": câu nhanh của bệnh nhân
        except VoiceBusy:
            raise ApiError(429, "voice_busy") from None
        except Exception as exc:
            log.warning("offline_voice_failed type=%s", type(exc).__name__)
            raise ApiError(503, "offline_voice_failed") from None
        self._send(200, "audio/wav", data, cache=False)

    def _consult(self, parts, url):
        """Phiên trò chuyện người ký <-> người nghe. Không ghi log nội dung.

        Trang: /ky-hieu (máy người ký) và /tro-chuyen (người nghe). Địa chỉ cũ /patient/, /doctor/ chuyển sang địa chỉ mới.
        """
        if self.command == "GET" and len(parts) == 1:
            if parts[0] in OLD_PAGES:
                target = OLD_PAGES[parts[0]] + ("?" + url.query if url.query else "")
                return self._send(302, WEB_TYPES["html"], b"", cache=False, extra={"Location": target})
            path = self.server.web_root / CONSULT_PAGES[parts[0]] if self.server.web_root is not None else None
            if path is None or not path.is_file():
                raise ApiError(404, "not_found")
            return self._send(200, WEB_TYPES["html"], path.read_bytes(), cache=False)
        if len(parts) != 3 or parts[:2] != ["v1", "consult"]:
            raise ApiError(404, "not_found")
        if not self._consult_page():
            raise ApiError(403, "origin_forbidden")
        rooms, action, query = self.server.consult, (self.command, parts[2]), parse_qs(url.query)
        given = self.headers.get("Authorization") or ""
        token = given[7:] if given.startswith("Bearer ") else ""
        try:
            if action == ("GET", "phrases"):
                area = query.get("area", ["health"])[0]
                if area not in PHRASES:
                    raise ApiError(400, "invalid_area")
                return self._json(200, {"phrases": [{k: p[k] for k in ("code", "group", "stage", "say")}
                                                    for p in PHRASES[area]()]})
            if action == ("POST", "open"):
                body = self._consult_body()
                return self._json(201, rooms.open(body.get("client_id"), body.get("area", "health"),
                                                  address=self.client_address[0]), cache=False)
            if action == ("GET", "invite"):
                return self._json(200, self._invite(rooms.invite(token)), cache=False)
            if action == ("POST", "join"):
                body = self._consult_body()
                return self._json(200, rooms.join(body.get("client_id"), body.get("code"), body.get("key"),
                                                  address=self.client_address[0]), cache=False)
            if action == ("POST", "end"):
                self._consult_body()
                rooms.end(token)
                return self._json(200, {"status": "closed"}, cache=False)
            if action == ("POST", "release-partner"):
                self._consult_body()
                rooms.release_partner(token)
                return self._json(200, {"status": "released"}, cache=False)
            if action == ("POST", "events"):
                body = self._consult_body()
                kind, command_id = body.pop("kind", None), body.pop("command_id", None)
                return self._json(200, {"seq": rooms.post(token, kind, command_id, body)}, cache=False)
            if action == ("GET", "events"):
                after = _integer(query.get("after", ["0"])[0], "after")
                wait = _seconds(query.get("wait", ["2"])[0], 2)
                return self._json(200, rooms.events(token, after, wait), cache=False)
            if action == ("POST", "preview"):
                body = self._consult_body()
                if rooms.role(token) != "doctor":
                    raise ApiError(403, "wrong_role")
                text = body.get("text")
                if not isinstance(text, str) or not 0 < len(text.strip()) <= signs.MAX_TEXT:
                    raise ApiError(400, "invalid_text")
                gloss = signs.coverage(text)
                return self._json(200, dict(by_rules(text, gloss), note=question_note(text, gloss)), cache=False)
            if action == ("POST", "order"):
                # Thứ tự NNKH theo quy tắc và Gemini (vsl_order), bác sĩ xem trước rồi mới gửi kèm message.
                body = self._consult_body()
                if rooms.role(token) != "doctor":
                    raise ApiError(403, "wrong_role")
                text = body.get("text")
                if not isinstance(text, str) or not 0 < len(text.strip()) <= signs.MAX_TEXT:
                    raise ApiError(400, "invalid_text")
                gloss = signs.coverage(text)
                found = self.server.vsl_order.order(text, gloss, client=self.client_address[0]) if self.server.vsl_order else None
                return self._json(200, dict(found, available=True) if found else
                                  {"available": False, "signs": gloss["signs"]}, cache=False)
        except RoomError as exc:
            raise ApiError(exc.status, exc.code) from None
        raise ApiError(404, "not_found")

    def _wifi(self, parts):
        """Trang Cài đặt WiFi và hai lệnh của nó, khóa bằng mã PIN. Không ghi log tên hay mật khẩu WiFi.

        PIN và mật khẩu WiFi chỉ đi qua HTTPS (hoặc trong chính máy này), kể cả khi bật --public-view.
        """
        if not self._is_loopback() and not isinstance(self.connection, ssl.SSLSocket):
            raise ApiError(403, "https_required")
        if self.command == "GET" and parts == ["cai-dat-wifi"]:
            return self._send(200, WEB_TYPES["html"], (self.server.web_root / "wifi.html").read_bytes(), cache=False)
        if self.command != "POST" or parts[2:] not in (["status"], ["save"]):
            raise ApiError(404, "not_found")
        if not self._same_origin_phone() or self.headers.get("X-Requested-With") != "DeafConnect":
            raise ApiError(403, "origin_forbidden")
        body = self._consult_body()
        wifi = self.server.wifi_admin
        try:
            if not wifi.check_pin(body.get("pin"), self.client_address[0]):
                raise ApiError(403, "wrong_pin")
        except WifiLocked:
            raise ApiError(429, "pin_locked") from None
        if parts[2] == "save":
            try:
                wifi.save(body.get("ssid"), body.get("password", ""))
            except WifiError as exc:
                raise ApiError(400, str(exc)) from None
        return self._json(200, wifi.status(), cache=False)

    def _invite(self, invite):
        """Địa chỉ và mã QR cho người nghe. Trang người ký mở bằng IP nào thì dùng IP đó (điện thoại cùng WiFi vào được);
        mở bằng 127.0.0.1 (exe) thì dùng địa chỉ WiFi của máy này. url None: máy chưa nối mạng.
        Khóa nằm sau dấu # nên không đi vào log hay header."""
        from ..consult import qr
        host = self.headers.get("Host", "")
        if urlsplit("//" + host).hostname in ("127.0.0.1", "localhost", "::1"):
            base = self.server.lan_url() if self.server.lan_url else None
        else:
            base = ("https://" if isinstance(self.connection, ssl.SSLSocket) else "http://") + host
        out = {"code": invite["code"], "area": invite["area"], "url": base and base + "/tro-chuyen", "qr": None}
        if base:
            out["qr"] = qr.rows(out["url"] + "#k=" + invite["key"])
        return out

    def _consult_page(self):
        """Yêu cầu từ trang /tro-chuyen hoặc /ky-hieu của chính server.

        Có Origin thì phải cùng nguồn (như camera điện thoại). Trình duyệt không gửi Origin với GET cùng nguồn, nên GET
        không có Origin được nhận khi có header riêng X-Requested-With (trang khác không gửi được header này nếu không
        qua preflight, mà server không trả lời preflight) và Sec-Fetch-Site, nếu có, là same-origin.
        """
        if self.headers.get("X-Requested-With") != "DeafConnect":
            return False
        if self.headers.get("Origin") is not None:
            return self._same_origin_phone()
        if self.command != "GET" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return False
        if not _literal_host(self.headers.get("Host", "")):
            return False
        try:
            address = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        return address.is_loopback or (address.is_private and isinstance(self.connection, ssl.SSLSocket))

    def _consult_body(self):
        raw = self._read_body(MAX_CONSULT_BODY)
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except (ValueError, UnicodeError):
            raise ApiError(400, "invalid_body") from None
        if not isinstance(body, dict):
            raise ApiError(400, "invalid_body")
        return body

    def _web(self, parts):
        """Giao diện web. Token chỉ trao cho trình duyệt chạy trên chính máy này."""
        if parts == [""]:
            parts = ["web", "index.html"]
        if parts == ["web", "config.json"]:
            if not self._is_local():
                raise ApiError(403, "token_only_for_local_browser")
            return self._json(200, {"token": self.server.token}, cache=False)
        if parts == ["web", "features.json"]:
            voice, recognizer = self.server.offline_voice, self.server.speech_recognizer
            return self._json(200, {"extras": self.server.extras, "edition": self.server.edition,
                                    "offline_voice": bool(voice and voice.ready),
                                    "offline_stt": bool(recognizer and recognizer.ready),
                                    "vsl_order": self.server.vsl_order is not None}, cache=False)
        if parts in (["web", "state"], ["web", "preview.mjpg"]):
            # Xem kết quả và hình camera: máy này, hoặc máy khác có token trong ?t=.
            query = parse_qs(urlsplit(self.path).query)
            given = query.get("t", [""])[0].encode("utf-8", "surrogateescape")
            if not (self.server.public_view or self._is_local()
                    or hmac.compare_digest(given, self.server.token.encode("utf-8"))):
                raise ApiError(401, "invalid_token")
            if parts[1] == "state":
                return self._json(200, self.server.hub.watch(_integer(query.get("after", ["0"])[0], "after")))
            return self._preview_stream()
        if len(parts) != 2 or not WEB_NAME.fullmatch(parts[1]):
            raise ApiError(404, "not_found")
        content_type = WEB_TYPES.get(parts[1].rsplit(".", 1)[-1])
        path = self.server.web_root / parts[1]
        if content_type is None or not path.is_file():
            raise ApiError(404, "not_found")
        if parts[1] in WEB_CACHED or parts[1].endswith(".webp"):
            info = path.stat()
            tag = '"%x-%x"' % (info.st_mtime_ns, info.st_size)
            fresh = {"ETag": tag, "Cache-Control": "no-cache"}
            if self.headers.get("If-None-Match") == tag:
                return self._send(304, content_type, b"", extra=fresh)
            return self._send(200, content_type, path.read_bytes(), extra=fresh)
        self._send(200, content_type, path.read_bytes(), cache=False)

    def _discard_small_body(self):
        """Đọc bỏ thân request nhỏ chưa đọc (ví dụ bị từ chối vì sai token) trước khi đóng kết nối.

        Đóng socket khi còn dữ liệu chưa đọc làm hệ điều hành gửi RST, client thấy lỗi kết nối thay vì câu trả lời.
        Thân lớn thì vẫn đóng ngay: không để người không có token bắt server đọc nhiều.
        """
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return
        if not 0 < size <= DISCARD_LIMIT:
            return
        try:
            self.connection.settimeout(0.5)
            self.rfile.read(size)
            self._body_read = True
        except OSError:
            pass

    def _is_local(self):
        """Máy này, hoặc máy trong mạng được tin cậy (chỉ khi cấu hình --trust-web-network).

        Host phải là địa chỉ IP hoặc localhost: trang lạ dùng tên miền trỏ về 127.0.0.1 (DNS rebinding)
        không được coi là máy này, nên không lấy được token.
        """
        if not _literal_host(self.headers.get("Host", "")):
            return False
        address = ipaddress.ip_address(self.client_address[0])
        return address.is_loopback or any(address in network for network in self.server.trusted_networks)

    def _is_loopback(self):
        try:
            return ipaddress.ip_address(self.client_address[0]).is_loopback
        except ValueError:
            return False

    def _preview_stream(self):
        """MJPEG: gửi lại đúng ảnh JPEG client đã gửi, không nén lại. Dừng khi trình duyệt đóng."""
        hub = self.server.hub
        if not self.server.preview_slots.acquire(blocking=False):
            raise ApiError(503, "too_many_previews")
        try:
            self._stream_frames(hub)
        finally:
            self.server.preview_slots.release()

    def _stream_frames(self, hub):
        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=" + PREVIEW_BOUNDARY)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        seen = -1
        while not self.server.closing:
            frame = hub.latest_frame(seen, timeout=1.0)
            if frame is None:
                continue
            seen, jpeg = frame
            self.wfile.write(b"--" + PREVIEW_BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                             + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
            self.wfile.flush()

    def _json(self, status, value, cache=True):
        self._send(status, "application/json; charset=utf-8", json.dumps(value, ensure_ascii=False).encode("utf-8"),
                   cache=cache)

    def _send(self, status, content_type, data, cache=True, extra=None):
        # Chưa đọc hết thân request thì không được dùng lại kết nối này.
        has_body = self.headers.get("Content-Length", "0") != "0" or "Transfer-Encoding" in self.headers
        if has_body and not self._body_read:
            self.close_connection = True
            self._discard_small_body()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        # Gộp header và thân vào một lần ghi để không bị trễ do delayed ACK.
        self._headers_buffer.append(b"\r\n" + data[:CHUNK])
        self.flush_headers()
        for start in range(CHUNK, len(data), CHUNK):
            self.wfile.write(data[start:start + CHUNK])


class ApiServer(ThreadingHTTPServer):
    daemon_threads = True
    # Mặc định 5: hai cửa sổ trên cùng laptop tải trang một lúc là Windows từ chối bớt kết nối, trang thiếu app.js.
    request_queue_size = 128
    # Trên Windows, SO_REUSEADDR cho phép hai server cùng mở một cổng.
    allow_reuse_address = False

    def __init__(self, address):
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._open = set()
        self._open_lock = threading.Lock()
        super().__init__(address, Handler)  # sau cùng: nếu không mở được cổng, nó gọi server_close()

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        with self._open_lock:
            self._open.add(request)
        try:
            super().process_request_thread(request, client_address)
        finally:
            with self._open_lock:
                self._open.discard(request)
            self._slots.release()

    closing = False

    def server_close(self):
        self.closing = True  # luồng xem trước MJPEG tự dừng
        super().server_close()
        # Cắt cả kết nối giữ lâu, để robot biết ngay server đã dừng thay vì gửi vào hub đã tắt.
        with self._open_lock:
            for request in self._open:
                try:
                    request.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def handle_error(self, request, client_address):
        log.debug("connection_error", exc_info=True)


def _literal_host(host):
    """Host là localhost hoặc địa chỉ IP (có thể kèm cổng), không phải tên miền."""
    name = host.strip()
    if name.startswith("["):
        name = name[1:name.find("]")] if "]" in name else ""
    elif name.count(":") == 1:
        name = name.split(":", 1)[0]
    if name.lower() == "localhost":
        return True
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return False


def make_server(host, port, hub, find_audio, token, web_root=None, trusted_networks=(), public_view=False,
                max_previews=MAX_PREVIEWS, nova_synth=None, voice_name="nova", extras=False, offline_voice=None,
                speech_recognizer=None, consult=None, edition="full", vsl_order=None, lan_url=None,
                wifi_admin=None):
    """find_audio(id) trả về (có biết id không, MP3 hoặc None nếu đang tạo).

    web_root: thư mục giao diện web, phục vụ ở / và /web/<file>. None thì tắt.
    trusted_networks: dải IP được tự nhận token như trình duyệt trên máy này, ví dụ ["192.168.50.0/24"].
    public_view: ai vào được mạng cũng XEM được (giao diện, /web/state, ảnh xem trước, MP3) không cần token.
        Gửi ảnh camera và mở phiên (/v1/sessions...) vẫn bắt buộc token.
    extras: bật avatar ký hiệu (/v1/signs/gloss) và Mô tả triệu chứng (giọng /v1/voice/offline từ offline_voice).
    consult: ConsultRooms cho phiên trò chuyện (/ky-hieu, /tro-chuyen, /v1/consult/*); chỉ dùng khi extras.
    vsl_order: VslOrderer (Gemini sắp thứ tự ký hiệu theo NNKH cho câu bác sĩ, /v1/consult/order); None thì tắt.
    wifi_admin: WifiControl cho trang /cai-dat-wifi (đổi WiFi nguồn của Jetson, khóa bằng PIN); None thì tắt.
    lan_url: hàm trả về "https://<IP WiFi>:<cổng>" cho mã QR khi trang mở bằng 127.0.0.1, hoặc None.
    """
    if not token:
        raise ValueError("token is required")
    server = ApiServer((host, port))
    server.hub, server.find_audio, server.token = hub, find_audio, token
    server.web_root = web_root
    server.extras, server.offline_voice, server.speech_recognizer = extras, offline_voice, speech_recognizer
    server.trusted_networks = [ipaddress.ip_network(n) for n in trusted_networks]
    server.public_view = public_view
    server.consult = consult
    server.vsl_order = vsl_order
    server.lan_url = lan_url
    server.wifi_admin = wifi_admin
    server.edition = edition  # "demo": giao diện ẩn phần không có trong bản Demo (/web/features.json)
    server.preview_slots = threading.BoundedSemaphore(max_previews)
    server.nova_synth = nova_synth
    server.voice_name = voice_name  # "nova" (OpenAI, giọng AI) hoặc "edge" (giọng đọc của server)
    server.voice_slots = threading.BoundedSemaphore(2)
    server.voice_lock = threading.Lock()
    server.voice_history = {}
    return server
