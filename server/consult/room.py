"""Phiên trò chuyện giữa người ký (người Điếc) và người nghe, giữ trong RAM.

29-12-2026 (chủ dự án): người ký mở phiên trên máy của mình; người nghe quét mã QR (khóa dùng một lần) hoặc nhập mã 4 số
trên máy tính. Tên vai trò trong mã vẫn là "patient" (người ký) và "doctor" (người nghe: bác sĩ, cán bộ, nhân viên...).
Không ghi nội dung ra log hay đĩa. Đồng bộ bằng nhật ký sự kiện có seq + long-poll trên một Condition.
"""
import hmac
import logging
import re
import secrets
import time
from collections import OrderedDict, deque
from threading import Condition

from server.language import signs, vsl_grammar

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
# Người nghe vào phiên bằng khóa trong mã QR hoặc mã 4 số. Cả hai đổi sau mỗi lần vào và khi người ký bấm "Hiện mã mới".
# Mã 4 số dễ đoán: mỗi máy sai 5 lần thì máy đó phải chờ 30 giây, lần sau gấp đôi, tối đa 15 phút; nhập đúng không xóa số
# lần sai. Cả mạng sai quá 40 lần trong 10 phút thì tạm ngừng nhập mã. Khóa QR 128 bit và mã của các phiên không bị ảnh hưởng.
CODE_DIGITS = 4
MAX_WRONG = 5
LOCK_S = 30.0
MAX_LOCK_S = 900.0
WRONG_MEMORY_S = 3600.0   # quên số lần sai của một máy sau một giờ không sai thêm
MAX_WRONG_ALL, WRONG_ALL_S = 40, 600.0
MAX_ROOMS = 4
MAX_ROOMS_PER_ADDRESS = 2   # một máy không chiếm hết chỗ của các máy khác
INVITE_IDLE_S = 120.0   # phiên chưa có người nghe mà máy người ký không còn liên lạc thì đóng
ROLE_KINDS = {
    # camera, sign: người nghe dùng camera máy mình quay người ký (29-12); người ký vẫn là người xác nhận câu
    "doctor": {"message", "danger_ack", "camera", "sign", "live"},
    # phrase: Câu nhanh (23-12); report, danger: trình báo công an (DCV-107, 29-12)
    "patient": {"sign", "sign_status", "avatar", "ack", "symptoms", "status", "phrase", "report", "danger"},
}
# Lĩnh vực của phiên -> các loại sự kiện chỉ lĩnh vực đó có. Thêm lĩnh vực: thêm ở đây, PHRASES (http_api.py) và SITUATIONS (consult.js).
AREAS = {"health": frozenset(), "police": frozenset({"report", "danger", "danger_ack"})}
AREA_KINDS = frozenset().union(*AREAS.values())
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
    if kind == "camera":
        if not isinstance(body.get("on"), bool):
            raise _bad("on")
        return {"on": body["on"]}
    if kind == "live":
        # Các từ camera người nghe vừa nhận và câu có đang được ghép không: chỉ để máy người ký hiện lúc chờ, không vào nhật ký.
        words = body.get("words")
        if not isinstance(words, list) or len(words) > MAX_WORDS or not all(
                isinstance(w, str) and 0 < len(w) <= MAX_WORD for w in words):
            raise _bad("words")
        if not isinstance(body.get("waiting"), bool):
            raise _bad("waiting")
        return {"words": words, "waiting": body["waiting"]}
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
        # Người nghe vào sau (sau "Hiện mã mới") chỉ thấy sự kiện từ lúc đó: nội dung trước đó không lộ sang máy mới.
        self.floor = {"doctor": 0, "patient": 0}
        self.had_partner = False
        self.camera = False    # người nghe đang bật camera quay người ký
        self.live = None       # {"words", "waiting"} của câu đang nhận qua camera đó; xem _payload("live")
        self.code = self.key = None
        self.address = None    # IP máy người ký, chỉ để giới hạn số phiên mỗi máy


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
        self.rooms = []
        self.wrong = {}            # IP -> [số lần sai, lần sai cuối, khóa tới]
        self.wrong_all = deque(maxlen=MAX_WRONG_ALL)   # thời điểm các lần sai gần nhất của mọi máy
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

    def _new_invite(self, room):
        used = {r.code for r in self.rooms if r is not room} | {room.code}
        while True:
            code = "%0*d" % (CODE_DIGITS, secrets.randbelow(10 ** CODE_DIGITS))
            if code not in used:
                break
        room.code, room.key = code, secrets.token_urlsafe(16)

    def _auth(self, token):
        if not isinstance(token, str) or not token:
            raise RoomError(401, "invalid_token")
        given = token.encode("utf-8", "replace")
        for room in self.rooms:
            for role, value in room.tokens.items():
                if value and hmac.compare_digest(value.encode(), given):
                    now = self.clock()
                    room.seen[role] = now
                    room.touched = now
                    return room, role
        if any(hmac.compare_digest(t.encode(), given) for t in self.closed):
            raise RoomError(410, "room_closed")
        raise RoomError(401, "invalid_token")

    def _close(self, room):
        self._add(room, "room_closed", "server")
        room.open = False
        self.closed.extend(t for t in room.tokens.values() if t)
        if room in self.rooms:
            self.rooms.remove(room)
        log.info("consult_closed events=%d", room.seq)

    def _sweep(self):
        now = self.clock()
        for room in list(self.rooms):
            lonely = not room.had_partner and now - room.seen["patient"] > INVITE_IDLE_S
            if lonely or now - room.touched > self.idle_s:
                self._close(room)

    def _client(self, client_id):
        if not isinstance(client_id, str) or not COMMAND_ID.match(client_id):
            raise _bad("client_id")
        return client_id

    # --- API ---
    def open(self, client_id, area="health", address=None):
        """Người ký mở phiên. Cùng máy, cùng lĩnh vực thì vào lại phiên cũ; đổi lĩnh vực thì đóng phiên cũ."""
        client_id = self._client(client_id)
        if not isinstance(area, str) or area not in AREAS:
            raise _bad("area")
        with self.cond:
            self._sweep()
            room = next((r for r in self.rooms if r.clients["patient"] == client_id), None)
            if room is not None and room.area != area:
                self._close(room)
                room = None
            if room is None:
                own = sum(1 for r in self.rooms if address and r.address == address)
                if len(self.rooms) >= MAX_ROOMS or own >= MAX_ROOMS_PER_ADDRESS:
                    raise RoomError(503, "rooms_full")
                room = _Room(self.clock(), self.max_events, area)
                room.address = address
                self.rooms.append(room)
                self._new_token(room, "patient", client_id)
                self._new_invite(room)
                self._add(room, "room_opened", "server")
                log.info("consult_opened")
            room.seen["patient"] = room.touched = self.clock()
            return {"room": room.id, "patient_token": room.tokens["patient"], "seq": room.seq, "area": room.area,
                    "pair_code": self._pair_code(room)}

    @staticmethod
    def _pair_code(room):
        return None if room.tokens["doctor"] else room.code

    def invite(self, token):
        """Khóa QR và mã 4 số đang dùng được, chỉ cho máy người ký khi chưa có người nghe."""
        with self.cond:
            room, role = self._auth(token)
            if role != "patient":
                raise RoomError(403, "wrong_role")
            if room.tokens["doctor"]:
                raise RoomError(409, "partner_joined")
            return {"key": room.key, "code": room.code, "area": room.area}

    def end(self, token):
        """Cả hai bên đều kết thúc được phiên."""
        with self.cond:
            self._close(self._auth(token)[0])

    def join(self, client_id, code=None, key=None, address=None):
        """Người nghe vào phiên bằng khóa trong QR hoặc mã 4 số. Máy đang ở trong phiên thì vào lại không cần mã."""
        client_id = self._client(client_id)
        with self.cond:
            self._sweep()
            room = self._invited(code, key, client_id, address)
            if room.clients["doctor"] == client_id and room.tokens["doctor"]:
                room.seen["doctor"] = room.touched = self.clock()
            else:
                self._new_invite(room)   # khóa và mã chỉ dùng một lần
                self._new_token(room, "doctor", client_id)
                room.floor["doctor"] = room.seq if room.had_partner else 0
                room.had_partner = True
                self._add(room, "partner_joined", "server")
            return {"room": room.id, "doctor_token": room.tokens["doctor"], "seq": room.seq, "area": room.area}

    def _invited(self, code, key, client_id, address):
        free = [r for r in self.rooms if not r.tokens["doctor"]]
        seat = next((r for r in self.rooms if r.tokens["doctor"] and r.clients["doctor"] == client_id), None)
        if isinstance(key, str) and key:
            given = key.encode("utf-8", "replace")
            found = next((r for r in free if hmac.compare_digest(r.key.encode(), given)), None) or seat
            if found is None:
                raise RoomError(403, "key_used")
            return found
        if not isinstance(code, str) or not code:
            if seat is None:
                raise RoomError(403, "code_required")
            return seat
        now = self.clock()
        for old in [a for a, w in self.wrong.items() if now - w[1] > WRONG_MEMORY_S]:
            del self.wrong[old]
        mine = self.wrong.get(address, [0, now, 0.0])
        busy = len(self.wrong_all) == MAX_WRONG_ALL and now - self.wrong_all[0] < WRONG_ALL_S
        if now < mine[2] or busy:
            raise RoomError(429, "code_locked")
        given = code.strip().encode("utf-8", "replace")
        found = next((r for r in free if hmac.compare_digest(r.code.encode(), given)), None)
        if found is not None:
            return found
        mine[0], mine[1] = mine[0] + 1, now
        if mine[0] % MAX_WRONG == 0:
            mine[2] = now + min(MAX_LOCK_S, LOCK_S * 2 ** min(mine[0] // MAX_WRONG - 1, 10))
        self.wrong[address] = mine
        self.wrong_all.append(now)
        raise RoomError(403, "code_wrong")

    def release_partner(self, token):
        """Người ký bấm "Hiện mã mới": người nghe hiện tại ra khỏi phiên, có khóa và mã mới."""
        with self.cond:
            room, role = self._auth(token)
            if role != "patient":
                raise RoomError(403, "wrong_role")
            had_partner = bool(room.tokens["doctor"])
            room.tokens["doctor"] = room.clients["doctor"] = room.seen["doctor"] = None
            room.camera, room.live = False, None
            self._new_invite(room)
            if had_partner:
                self._add(room, "partner_released", "server")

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
            if kind in AREA_KINDS and kind not in AREAS[room.area]:
                raise RoomError(409, "wrong_area")
            if kind == "danger_ack" and body["danger"] not in room.dangers:
                raise _bad("danger")
            source = role
            if kind == "camera":
                if body["on"] == room.camera:
                    return room.seq
                room.camera, room.live = body["on"], None
            elif kind == "live":
                if not room.camera:
                    raise RoomError(409, "camera_off")
                room.live = body if body["words"] else None
                self.cond.notify_all()
                return room.seq
            elif kind == "status":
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
                else:   # gửi trước khi trang nhận được thứ tự: vẫn xếp theo quy tắc, không để avatar ký theo tiếng Việt
                    gloss = vsl_grammar.by_rules(body["text"], gloss)
                body["gloss"] = gloss
            elif kind == "sign":
                if role == "doctor":   # nhận từ camera của người nghe: vẫn là lời người ký, chờ người ký xác nhận
                    if not room.camera:
                        raise RoomError(409, "camera_off")
                    source, body["via"] = "patient", "partner"
                    room.live = None
                body["status"] = "unconfirmed"
                body["replay"] = signs.from_words(body["words"])   # cho nút Xem lại trên máy người ký
            seq = self._add(room, kind, source, body)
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
                    code, live = room.code, room.live
                    while room.open and room.seq == after and room.code == code and room.live is live and room.tokens[role]:
                        left = deadline - time.monotonic()
                        if left <= 0:
                            break
                        self.cond.wait(left)
                finally:
                    self.waiters -= 1
            view = self._view(room, after, room.floor[role])
            if role == "patient":
                view["pair_code"] = self._pair_code(room)
                view["live"] = room.live if view["camera"] else None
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
                "peers": peers, "camera": room.camera and peers["doctor"]}

    def role(self, token):
        """Vai trò của token ("doctor"|"patient"); token lạ -> 401, phiên đã đóng -> 410."""
        with self.cond:
            return self._auth(token)[1]

    def sweep(self):
        with self.cond:
            self._sweep()
