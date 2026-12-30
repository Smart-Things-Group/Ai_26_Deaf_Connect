"""Opt-in, bounded recognition sessions. Each camera owns its own Hub/tracker/composer."""

import hmac
import secrets
import threading
import time
from dataclasses import dataclass

from .hub import SessionBusy, SessionGone


@dataclass
class _Entry:
    hub: object
    client_id: str
    source: str
    token: str | None
    last_contact: float


class LockedClassifier:
    """Serialize ONNX calls while sharing one hash-checked model across sessions."""

    def __init__(self, classifier):
        self._classifier = classifier
        self._lock = threading.Lock()

    def __getattr__(self, name):
        return getattr(self._classifier, name)

    def predict(self, times, tensor):
        with self._lock:
            return self._classifier.predict(times, tensor)

    def probabilities(self, tensor, *window):
        with self._lock:
            return self._classifier.probabilities(tensor, *window)

    def probabilities_many(self, items):
        with self._lock:
            return self._classifier.probabilities_many(items)


class SessionPool:
    def __init__(self, hub_factory, max_sessions=2, idle_s=15.0):
        if max_sessions < 1 or idle_s <= 0:
            raise ValueError("invalid session limits")
        self._hub_factory = hub_factory
        self._max_sessions = max_sessions
        self._idle_s = idle_s
        self._entries = {}
        self._lock = threading.RLock()
        self._usb_session = None
        self._processed_total = 0
        self._replaced_total = 0

    def _sweep(self):
        now = time.monotonic()
        with self._lock:
            expired = [(sid, entry) for sid, entry in self._entries.items()
                       if now - entry.last_contact > self._idle_s]
            for sid, _ in expired:
                self._entries.pop(sid, None)
                if self._usb_session == sid:
                    self._usb_session = None
        for sid, entry in expired:
            self._stop_one(sid, entry)

    def _stop_one(self, session_id, entry):
        try:
            entry.hub.close_session(session_id)
        except SessionGone:
            pass
        finally:
            entry.hub.stop()
            with self._lock:
                self._processed_total += entry.hub.processed
                self._replaced_total += entry.hub.replaced

    def open_session(self, client_id, source="usb"):
        if source not in ("usb", "phone"):
            raise ValueError("invalid camera source")
        self._sweep()
        with self._lock:
            replaced = [(sid, entry) for sid, entry in self._entries.items()
                        if source == "usb" and entry.client_id == client_id and entry.source == source]
            for sid, _ in replaced:
                self._entries.pop(sid, None)
                if self._usb_session == sid:
                    self._usb_session = None
        for sid, entry in replaced:
            self._stop_one(sid, entry)
        with self._lock:
            if len(self._entries) >= self._max_sessions:
                raise SessionBusy()
            hub = self._hub_factory(source)
            sid = hub.open_session(client_id)
            try:
                hub.start()
            except BaseException:
                hub.stop()
                raise
            token = secrets.token_urlsafe(32) if source == "phone" else None
            self._entries[sid] = _Entry(hub, client_id, source, token, time.monotonic())
            if source == "usb":
                self._usb_session = sid
            return sid

    def open_phone_session(self, client_id):
        sid = self.open_session(client_id, "phone")
        with self._lock:
            return sid, self._entries[sid].token

    def _entry(self, session_id):
        with self._lock:
            entry = self._entries.get(session_id)
            if entry is None:
                raise SessionGone()
            entry.last_contact = time.monotonic()
            return entry

    def authorize(self, session_id, token):
        with self._lock:
            entry = self._entries.get(session_id)
            return bool(entry and entry.token and hmac.compare_digest(entry.token, token))

    def submit(self, session_id, seq, captured_ms, jpeg, received=None):
        return self._entry(session_id).hub.submit(session_id, seq, captured_ms, jpeg, received)

    def poll(self, session_id, after):
        return self._entry(session_id).hub.poll(session_id, after)

    def close_session(self, session_id):
        with self._lock:
            entry = self._entries.pop(session_id, None)
            if self._usb_session == session_id:
                self._usb_session = None
        if entry is None:
            raise SessionGone()
        self._stop_one(session_id, entry)

    def _usb(self):
        with self._lock:
            entry = self._entries.get(self._usb_session)
            return entry.hub if entry else None

    def watch(self, after):
        hub = self._usb()
        return hub.watch(after) if hub else {
            "session": None, "events": [], "phase": "waiting_frame", "hands_visible": False,
            "phrases": [], "connected": False, "camera_fps": 0.0, "processed_fps": 0.0,
        }

    def latest_frame(self, after_seq=-1, timeout=1.0):
        hub = self._usb()
        if hub:
            return hub.latest_frame(after_seq, timeout)
        time.sleep(timeout)
        return None

    @property
    def processed(self):
        with self._lock:
            return self._processed_total + sum(entry.hub.processed for entry in self._entries.values())

    @property
    def replaced(self):
        with self._lock:
            return self._replaced_total + sum(entry.hub.replaced for entry in self._entries.values())

    def stop(self):
        with self._lock:
            entries = list(self._entries.items())
            self._entries.clear()
            self._usb_session = None
        for sid, entry in entries:
            self._stop_one(sid, entry)
