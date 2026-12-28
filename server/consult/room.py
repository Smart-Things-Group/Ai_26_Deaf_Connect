"""Phiên khám bác sĩ <-> bệnh nhân trong RAM (22-12-2026).

Mỗi lúc một phiên; chỉ bác sĩ mở/kết thúc; không mã ghép đôi; mỗi vai trò một máy. Không ghi nội dung khám ra log
hay đĩa. Đồng bộ bằng nhật ký sự kiện có seq + long-poll trên một Condition.
"""
import hmac
import logging
import re
import secrets
import time
from collections import OrderedDict, deque
from threading import Condition

from server.language import signs

log = logging.getLogger("deafconnect.consult")

COMMAND_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
MAX_TEXT = 500
MAX_WORDS = 16
MAX_WORD = 40
MAX_ORDER = 64  # số vị trí tối đa trong thứ tự NNKH bác sĩ gửi kèm
MAX_ITEMS = 20
MAX_FIELD = 120
MAX_ITEM_TEXT = 800
CLOSED_MEMORY = 16
# Mã ghép đôi máy tính bảng (chủ dự án 22-12, thay quyết định "không mã"): 4 số, hiện ở màn bác sĩ khi ghế trống.
# Đổi sau mỗi lần ghép, khi bác sĩ cho máy khác vào, và sau 5 lần sai liên tiếp (khi đó khóa 30 s).
CODE_DIGITS = 4
MAX_WRONG = 5
LOCK_S = 30.0
ROLE_KINDS = {
    "doctor": {"message", "danger_ack"},
    # phrase: Câu nhanh (23-12); report, danger: trình báo công an (DCV-107, 29-12)
    "patient": {"sign", "sign_status", "avatar", "ack", "symptoms", "status", "phrase", "report", "danger"},
}
# Lĩnh vực của phiên: khám bệnh (bác sĩ - bệnh nhân) hoặc trình báo (cán bộ - người dân). Vai trò trong mã vẫn là doctor/patient.
AREAS = ("health", "police")
DANGERS = ("now", "hurt", "here", "follow", "aid", "safe")
REPORT_FIELDS = ("event", "items", "place", "time")


class RoomError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def _bad(field):
    return RoomError(400, "invalid_" + field)


def _text(value, field="text", limit=MAX_TEXT, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise _bad(field)
    return value.strip()


def _int(value, field):
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise _bad(field)
    return value


def _choice(value, field, options):
    if value not in options:
        raise _bad(field)
    return value


def _payload(kind, body):
    """Kiểm tra và chuẩn hóa payload; chỉ giữ trường đã biết."""
    if not isinstance(body, dict):
        raise _bad("body")
    if kind == "message":
        out = {"text": _text(body.get("text")), "mode": _choice(body.get("mode"), "mode", ("sign", "text"))}
        order = body.get("order")
        if order is not None:  # thứ tự NNKH bác sĩ đã xem trước (vsl_order); kiểm là hoán vị khi tạo gloss
            if (out["mode"] != "sign" or not isinstance(order, list) or len(order) > MAX_ORDER
                    or not all(isinstance(n, int) and not isinstance(n, bool) for n in order)):
                raise _bad("order")
            out["order"] = order
        return out
    if kind == "sign":
        words = body.get("words")
        if not isinstance(words, list) or len(words) > MAX_WORDS or not all(
                isinstance(w, str) and 0 < len(w) <= MAX_WORD for w in words):
            raise _bad("words")
        return {"ref": _text(body.get("ref"), "ref", 64), "text": _text(body.get("text")), "words": words}
    if kind == "sign_status":
        out = {"sign": _int(body.get("sign"), "sign"),
               "value": _choice(body.get("value"), "value", ("confirmed", "edited", "discarded"))}
        if body.get("text") is not None:
            out["text"] = _text(body.get("text"))
        if out["value"] == "edited" and "text" not in out:
            raise _bad("text")
        return out
    if kind == "avatar":
        return {"message": _int(body.get("message"), "message"),
                "state": _choice(body.get("state"), "state", ("playing", "done", "failed")),
                "index": _int(body.get("index", 0), "index"), "count": _int(body.get("count", 0), "count")}
    if kind == "ack":
        return {"message": _int(body.get("message"), "message"),
                "value": _choice(body.get("value"), "value", ("understood", "not_understood", "replay"))}
    if kind == "symptoms":
        items = body.get("items")
        if not isinstance(items, list) or not 0 < len(items) <= MAX_ITEMS or not all(isinstance(i, dict) for i in items):
            raise _bad("items")
        try:
            return {"items": [{"place": _text(i.get("place", ""), "items", MAX_FIELD, False),
                               "label": _text(i.get("label", ""), "items", MAX_FIELD, False),
                               "text": _text(i.get("text"), "items", MAX_ITEM_TEXT)} for i in items]}
        except RoomError:
            raise _bad("items")
    if kind == "phrase":
        # source: chọn trong Câu nhanh hay tự gõ (Gõ chữ, DCV-109); chỉ để ghi đúng nhãn ở Diễn biến
        return {"text": _text(body.get("text")), "source": _choice(body.get("source", "quick"), "source", ("quick", "typed"))}
    if kind == "report":
        out = {k: _text(body.get(k, ""), k, MAX_FIELD * 2, k == "event") for k in REPORT_FIELDS}
        out["text"] = _text(body.get("text"), "text", MAX_ITEM_TEXT)
        return out
    if kind == "danger":
        return {"value": _choice(body.get("value"), "value", DANGERS)}
    if kind == "danger_ack":
        return {"danger": _int(body.get("danger"), "danger")}
    if kind == "status":
        return {"activity": _choice(body.get("activity"), "activity", ("idle", "signing", "watching", "symptoms", "report")),
                "camera": _choice(body.get("camera"), "camera", ("on", "off", "paused", "error"))}
    raise _bad("kind")


class _Room:
    def __init__(self, now, max_events, area="health"):
        self.id = secrets.token_hex(4)
        self.area = area
        self.dangers = set()   # seq các lần báo nguy hiểm: danger_ack chỉ nhận các seq này
        self.open = True
        self.seq = 0
        self.log = deque(maxlen=max_events)
        self.commands = OrderedDict()
        self.tokens = {"doctor": None, "patient": None}
        self.clients = {"doctor": None, "patient": None}
        self.seen = {"doctor": None, "patient": None}
        self.status = None
        self.touched = now
        # Máy nhận token bằng tiếp quản, hoặc iPad vào sau khi bác sĩ cho iPad khác vào, chỉ thấy sự kiện từ lúc đó:
        # nội dung khám trước đó không lộ sang máy mới (không có mã ghép đôi theo quyết định 22-12).
        self.floor = {"doctor": 0, "patient": 0}
        self.had_patient = False
        self.code = None
        self.wrong = 0
        self.locked_until = 0.0
        self.new_code()

    def new_code(self):
        self.code = "%0*d" % (CODE_DIGITS, secrets.randbelow(10 ** CODE_DIGITS))
        self.wrong = 0


class ConsultRooms:
    def __init__(self, clock=time.monotonic, idle_s=1800.0, peer_timeout_s=5.0, max_events=500,
                 max_commands=200, max_waiters=8):
        self.clock = clock
        self.idle_s = idle_s
        self.peer_timeout_s = peer_timeout_s
        self.max_events = max_events
        self.max_commands = max_commands
        self.max_waiters = max_waiters
        self.cond = Condition()
        self.room = None
        self.closed = deque(maxlen=CLOSED_MEMORY)  # token của phiên đã đóng -> 410 thay vì 401
        self.waiters = 0

    # --- nội bộ, gọi khi đang giữ self.cond ---
    def _add(self, room, kind, source, payload=None):
        room.seq += 1
        event = {"seq": room.seq, "kind": kind, "from": source, "t": self.clock()}
        event.update(payload or {})
        room.log.append(event)
        room.touched = event["t"]
        self.cond.notify_all()
        return room.seq

    def _new_token(self, room, role, client_id):
        room.tokens[role] = secrets.token_urlsafe(32)
        room.clients[role] = client_id
        room.seen[role] = self.clock()
        return room.tokens[role]

    def _auth(self, token):
        if not isinstance(token, str) or not token:
            raise RoomError(401, "invalid_token")
        room = self.room
        if room and room.open:
            for role, value in room.tokens.items():
                if value and hmac.compare_digest(value, token):
                    now = self.clock()
                    room.seen[role] = now
                    room.touched = now
                    return room, role
        if any(t and hmac.compare_digest(t, token) for t in self.closed):
            raise RoomError(410, "room_closed")
        raise RoomError(401, "invalid_token")

    def _close(self, room):
        self._add(room, "room_closed", "server")
        room.open = False
        self.closed.extend(t for t in room.tokens.values() if t)
        if self.room is room:
            self.room = None
        log.info("consult_closed events=%d", room.seq)

    def _sweep(self):
        room = self.room
        if room and self.clock() - room.touched > self.idle_s:
            self._close(room)

    def _client(self, client_id):
        if not isinstance(client_id, str) or not COMMAND_ID.match(client_id):
            raise _bad("client_id")
        return client_id

    # --- API ---
    def open(self, client_id, takeover=False, area="health"):
        client_id = self._client(client_id)
        _choice(area, "area", AREAS)
        with self.cond:
            self._sweep()
            room = self.room
            if room is None:
                room = self.room = _Room(self.clock(), self.max_events, area)
                token = self._new_token(room, "doctor", client_id)
                self._add(room, "room_opened", "server")
                log.info("consult_opened")
            elif room.clients["doctor"] == client_id:
                token = room.tokens["doctor"]
                room.seen["doctor"] = room.touched = self.clock()
            elif takeover:
                token = self._new_token(room, "doctor", client_id)
                room.floor["doctor"] = room.seq
                self._add(room, "doctor_takeover", "server")
            else:
                raise RoomError(409, "room_open_elsewhere")
            return {"room": room.id, "doctor_token": token, "seq": room.seq, "area": room.area,
                    "pair_code": None if room.tokens["patient"] else room.code}

    def end(self, doctor_token):
        with self.cond:
            room, role = self._auth(doctor_token)
            if role != "doctor":
                raise RoomError(403, "wrong_role")
            self._close(room)

    def claim_patient(self, client_id, code=None, wait_s=20.0):
        client_id = self._client(client_id)
        deadline = time.monotonic() + max(0.0, wait_s)
        with self.cond:
            while True:
                self._sweep()
                room = self.room
                if room is not None:
                    break
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self.cond.wait(left)
            if room.clients["patient"] == client_id and room.tokens["patient"]:
                token = room.tokens["patient"]
                room.seen["patient"] = room.touched = self.clock()
            elif room.tokens["patient"]:
                raise RoomError(409, "patient_taken")
            else:
                self._check_code(room, code)
                room.new_code()   # mã chỉ dùng một lần
                token = self._new_token(room, "patient", client_id)
                room.floor["patient"] = room.seq if room.had_patient else 0  # iPad đầu tiên thấy câu bác sĩ gửi trước
                room.had_patient = True
                room.status = None
                self._add(room, "patient_joined", "server")
            return {"room": room.id, "patient_token": token, "seq": room.seq, "area": room.area}

    def release_patient(self, doctor_token):
        with self.cond:
            room, role = self._auth(doctor_token)
            if role != "doctor":
                raise RoomError(403, "wrong_role")
            if room.tokens["patient"]:
                room.tokens["patient"] = None
                room.clients["patient"] = None
                room.seen["patient"] = None
                room.status = None
                room.new_code()
                self._add(room, "patient_released", "server")

    def _check_code(self, room, code):
        now = self.clock()
        if now < room.locked_until:
            raise RoomError(429, "code_locked")
        if not isinstance(code, str) or not code:
            raise RoomError(403, "code_required")
        if hmac.compare_digest(code.strip().encode(), room.code.encode()):
            return
        room.wrong += 1
        if room.wrong >= MAX_WRONG:
            room.new_code()
            room.locked_until = now + LOCK_S
            self.cond.notify_all()   # màn bác sĩ hiện mã mới
        raise RoomError(403, "code_wrong")

    def post(self, token, kind, command_id, payload):
        with self.cond:
            room, role = self._auth(token)
            if not isinstance(command_id, str) or not COMMAND_ID.match(command_id):
                raise _bad("command_id")
            if kind not in ROLE_KINDS["doctor"] | ROLE_KINDS["patient"]:
                raise _bad("kind")
            if kind not in ROLE_KINDS[role]:
                raise RoomError(403, "wrong_role")
            key = role + ":" + command_id
            if key in room.commands:
                return room.commands[key]
            body = _payload(kind, payload)
            if kind in ("report", "danger", "danger_ack") and room.area != "police":
                raise RoomError(409, "wrong_area")
            if kind == "danger_ack" and body["danger"] not in room.dangers:
                raise _bad("danger")
            if kind == "status":
                state = (body["activity"], body["camera"])
                if state == room.status:
                    return room.seq
                room.status = state
            elif kind == "message" and body["mode"] == "sign":
                gloss = signs.coverage(body["text"])
                order = body.pop("order", None)
                if order is not None:
                    if sorted(order) != list(range(len(gloss["signs"]))):
                        raise _bad("order")
                    gloss = dict(gloss, signs=[gloss["signs"][n] for n in order],
                                 order_source="nnkh_ai" if order != sorted(order) else "unchanged")
                body["gloss"] = gloss
            elif kind == "sign":
                body["status"] = "unconfirmed"
                body["replay"] = signs.from_words(body["words"])   # cho nút Xem lại trên máy người ký
            seq = self._add(room, kind, role, body)
            if kind == "danger":
                room.dangers.add(seq)
            room.commands[key] = seq
            while len(room.commands) > self.max_commands:
                room.commands.popitem(last=False)
            return seq

    def events(self, token, after, wait_s=2.0):
        with self.cond:
            room, role = self._auth(token)
            after = after if isinstance(after, int) and after >= 0 else 0
            if after == room.seq and wait_s > 0 and self.waiters < self.max_waiters:
                self.waiters += 1
                try:
                    deadline = time.monotonic() + wait_s
                    while room.open and room.seq == after and self.room is room:
                        left = deadline - time.monotonic()
                        if left <= 0:
                            break
                        self.cond.wait(left)
                finally:
                    self.waiters -= 1
            view = self._view(room, after, room.floor[role])
            if role == "doctor":
                view["pair_code"] = None if room.tokens["patient"] else room.code
            return view

    def _view(self, room, after, floor=0):
        now = self.clock()
        oldest = room.log[0]["seq"] if room.log else room.seq + 1
        reset = after > room.seq or after < oldest - 1
        picked = [e for e in room.log if (reset or e["seq"] > after) and e["seq"] > floor]
        out = []
        for event in picked:
            item = {k: v for k, v in event.items() if k != "t"}
            item["age_ms"] = int(max(0.0, now - event["t"]) * 1000)
            out.append(item)
        peers = {role: room.open and room.tokens[role] is not None and room.seen[role] is not None
                 and now - room.seen[role] <= self.peer_timeout_s for role in ("doctor", "patient")}
        return {"room": room.id, "seq": room.seq, "reset": reset, "open": room.open, "area": room.area, "events": out,
                "peers": peers}

    def role(self, token):
        """Vai trò của token ("doctor"|"patient"); token lạ -> 401, phiên đã đóng -> 410."""
        with self.cond:
            return self._auth(token)[1]

    def sweep(self):
        with self.cond:
            self._sweep()
