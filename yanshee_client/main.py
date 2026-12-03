# -*- coding: utf-8 -*-
"""Khởi động client trên robot: ./start.sh [--windowed | --demo | --no-ui]"""
import argparse
import os
import signal
import threading

from .audio import AudioWorker
from .camera import CameraWorker, FrameSlot
from .config import ConfigError, load_config
from .log import log
from .net import ApiClient, NetworkWorker
from .state import AppState

HERE = os.path.dirname(os.path.abspath(__file__))


class LatencyWriter(threading.Thread):
    """Ghi độ trễ ra CSV có giới hạn dung lượng; việc ghi thẻ nhớ không làm chậm giao diện."""

    def __init__(self, state, stop, path, max_bytes=1000000):
        super(LatencyWriter, self).__init__(name="latency")
        self.daemon = True
        self._state = state
        self._stop_event = stop
        self._path = path
        self._max_bytes = max_bytes

    def run(self):
        while not self._stop_event.wait(1.0):
            self._try_flush()
        self._try_flush()

    def _try_flush(self):
        try:
            self.flush()
        except OSError as exc:
            log("LATENCY log: {}".format(exc))

    def flush(self):
        rows = self._state.take_latency()
        if not rows:
            return
        size = os.path.getsize(self._path) if os.path.exists(self._path) else 0
        if size >= self._max_bytes:
            return
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "a", encoding="utf-8") as stream:
            if size == 0:
                stream.write("event_id,kind,ms_after_boundary,ms_after_ready,robot_ms\n")
            for row in rows:
                stream.write(",".join(str(value) for value in row) + "\n")


def start_workers(config, state, stop):
    slot = FrameSlot()
    audio = AudioWorker(config, state, stop, ApiClient(config).download)

    def on_event(item, age_s):
        log("EVENT {} {} {}".format(item["kind"], item["source"], item["text"]))
        audio.offer(item, age_s)

    workers = [
        audio,
        NetworkWorker(config, slot, state, stop, on_event),
        CameraWorker(config, slot, state, stop),
        LatencyWriter(state, stop, os.path.join(HERE, "logs", "ui_trace.csv")),
    ]
    for worker in workers:
        worker.start()
    return workers


def stop_workers(workers, stop):
    stop.set()
    for worker in workers:
        worker.join(4)
        if worker.is_alive():
            log("WARNING worker still busy at exit: " + worker.name)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="yanshee_client")
    parser.add_argument("--config", default=os.path.join(HERE, "config.json"))
    parser.add_argument("--windowed", action="store_true", help="do not start in full screen")
    parser.add_argument("--demo", action="store_true", help="UI simulation; no camera, network or recognition")
    parser.add_argument("--no-ui", action="store_true", help="test camera/network/audio without a display")
    args = parser.parse_args(argv)

    config = None
    if not args.demo:
        try:
            config = load_config(args.config)
        except ConfigError as exc:
            log("CONFIG error: {}".format(exc))
            return 2

    state = AppState(config["audio_enabled"] if config else False)
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *unused: stop.set())

    if args.no_ui:
        if config is None:
            log("--demo needs the UI")
            return 2
        workers = start_workers(config, state, stop)
        try:
            while not stop.wait(0.5):
                pass
        finally:
            stop_workers(workers, stop)
        return 0

    try:
        import tkinter
        root = tkinter.Tk()
    except Exception as exc:
        log("DISPLAY error: {}".format(exc))
        log("Open a terminal on the HDMI desktop, then run: python3 -m yanshee_client.check_env")
        return 3

    from .ui import MainWindow, start_demo
    window = MainWindow(root, state, on_close=stop.set, fullscreen=not args.windowed)
    workers = []
    try:
        if args.demo:
            start_demo(root, window, state)
        else:
            workers = start_workers(config, state, stop)
        window.run(stop)
    finally:
        stop_workers(workers, stop)
        try:
            root.destroy()
        except tkinter.TclError:
            pass
    return 0
