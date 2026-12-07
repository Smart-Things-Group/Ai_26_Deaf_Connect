"""Feasibility spike only: one existing Hub per independent camera session.

This module is deliberately outside server/ and is not wired into the demo.
It tests isolation with the existing recognizer; it is not a capacity result.
"""

import threading

from server.recognition.hub import SessionBusy, SessionGone


class SessionPoolSpike:
    def __init__(self, hub_factory, max_sessions=2):
        if max_sessions < 1:
            raise ValueError("max_sessions must be positive")
        self._hub_factory = hub_factory
        self._max_sessions = max_sessions
        self._hubs = {}
        self._lock = threading.Lock()

    def open_session(self, client_id):
        with self._lock:
            if len(self._hubs) >= self._max_sessions:
                raise SessionBusy()
            hub = self._hub_factory(client_id)
            session_id = hub.open_session(client_id)
            try:
                hub.start()
            except BaseException:
                hub.close_session(session_id)
                raise
            self._hubs[session_id] = hub
            return session_id

    def _for(self, session_id):
        with self._lock:
            hub = self._hubs.get(session_id)
        if hub is None:
            raise SessionGone()
        return hub

    def submit(self, session_id, seq, captured_ms, jpeg, received=None):
        return self._for(session_id).submit(session_id, seq, captured_ms, jpeg, received)

    def poll(self, session_id, after):
        return self._for(session_id).poll(session_id, after)

    def close_session(self, session_id):
        with self._lock:
            hub = self._hubs.pop(session_id, None)
        if hub is None:
            raise SessionGone()
        try:
            hub.close_session(session_id)
        finally:
            hub.stop()

    def stop(self):
        with self._lock:
            sessions = list(self._hubs.items())
            self._hubs.clear()
        for session_id, hub in sessions:
            try:
                hub.close_session(session_id)
            finally:
                hub.stop()
