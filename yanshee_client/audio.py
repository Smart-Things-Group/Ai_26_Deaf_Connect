# -*- coding: utf-8 -*-
"""Tải và phát MP3 trong luồng riêng; không làm chậm camera, mạng hay giao diện."""
import os
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque

from .log import log

MAX_PENDING = 3
MAX_PLAY_S = 15.0
MAX_CACHED = 8


class AudioWorker(threading.Thread):
    def __init__(self, config, state, stop, fetch, retry_s=0.5):
        super(AudioWorker, self).__init__(name="audio")
        self.daemon = True
        self._player = config["audio_player"]
        self._max_age = config["speech_max_age_s"]
        self._state = state
        self._stop_event = stop
        self._fetch = fetch
        self._retry_s = retry_s
        self._condition = threading.Condition()
        self._queue = deque(maxlen=MAX_PENDING)  # đầy thì bỏ lượt cũ nhất
        self._files = {}
        self.playing = False
        self.folder = None

    @property
    def pending(self):
        return len(self._queue)

    def offer(self, item, age_s):
        if not item["audio"] or not self._state.audio_enabled or age_s >= self._max_age:
            return
        with self._condition:
            self._queue.append((item, time.monotonic() + self._max_age - age_s))
            self._condition.notify()

    def run(self):
        self.folder = tempfile.mkdtemp(prefix="deaf_connect_")
        try:
            while not self._stop_event.is_set():
                with self._condition:
                    if not self._state.audio_enabled:
                        self._queue.clear()
                    if not self._queue:
                        self._condition.wait(0.1)
                        continue
                    item, deadline = self._queue.popleft()
                try:
                    self._speak(item, deadline)
                except Exception as exc:
                    self._state.update(audio_note="Chưa phát được âm thanh · chữ vẫn hiển thị")
                    log("AUDIO {}: {}".format(type(exc).__name__, exc))
        finally:
            shutil.rmtree(self.folder, ignore_errors=True)

    def _cancelled(self):
        if not self._state.audio_enabled:
            with self._condition:
                self._queue.clear()
            return True
        return self._stop_event.is_set()

    def _speak(self, item, deadline):
        path = self._get_file(item, deadline)
        if path is None or self._cancelled() or time.monotonic() > deadline:
            return
        with open(os.devnull, "r+b") as null:
            player = subprocess.Popen(self._player + [path], stdin=null, stdout=null, stderr=null)
        self.playing = True
        try:
            self._state.record_latency("audio", item)
            started = time.monotonic()
            while player.poll() is None:
                if self._cancelled():
                    return
                if time.monotonic() - started > MAX_PLAY_S:
                    raise RuntimeError("player timeout")
                self._stop_event.wait(0.05)
            if player.returncode != 0:
                raise RuntimeError("player exit code {}".format(player.returncode))
            self._state.update(audio_note="")
        finally:
            self._kill(player)
            self.playing = False

    @staticmethod
    def _kill(player):
        if player.poll() is None:
            player.terminate()
            try:
                player.wait(timeout=1)
            except subprocess.TimeoutExpired:
                player.kill()
                player.wait()

    def _get_file(self, item, deadline):
        key = (item["audio"], item["text"])
        if key in self._files:
            return self._files[key]
        while True:
            try:
                data = self._fetch(item["audio"])
                break
            except Exception as exc:
                # TTS chưa xong (503) hoặc mất mạng: thử lại tới khi lượt đọc hết hạn.
                if time.monotonic() + self._retry_s > deadline:
                    raise
                if self._cancelled():
                    return None
                log("AUDIO not ready: {}".format(exc))
                self._stop_event.wait(self._retry_s)
        if len(self._files) >= MAX_CACHED:
            for old in self._files.values():
                os.remove(old)
            self._files.clear()
        handle, path = tempfile.mkstemp(suffix=".mp3", dir=self.folder)
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        self._files[key] = path
        return path
