"""Cấu hình, đóng gói, gói bàn giao, và giao diện Tkinter thật (nếu máy có màn hình)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

from server.recognition.classifier import HandoffError, load_classifier
from server.config import load_or_create
from server.tools.create_client_config import write_client_config
from server.tools.package_client import build
from server.tools.verify_models import check_hashes
from yanshee_client.config import load_config
from yanshee_client.main import LatencyWriter
from yanshee_client.state import AppState

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "server" / "models"


def event(number, text):
    return {"event_id": "s:%d" % number, "cursor": number, "kind": "sentence", "phrase": number,
            "words": [text], "source": "model", "text": text, "audio": "/v1/audio/G01.mp3",
            "start_ms": 0, "boundary_ms": 0, "ready_ms": 0, "age_ms": 0}


class TempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)


class HandoffTest(TempCase):
    def test_model_files_and_sign_vectors(self):
        self.assertEqual(check_hashes(MODELS), 32)  # gồm k12_a5, k16_a6, k5_demo (3 file mỗi model), k16_live (2 file) và Pose Lite
        self.assertLessEqual(load_classifier(MODELS, "sign_candidate").check_parity(), 1e-6)

    def test_modified_model_is_refused(self):
        target = self.tmp / "models"
        shutil.copytree(MODELS, target)
        model = target / "sign_candidate" / "vsl_g01_g02_unknown.onnx"
        model.write_bytes(model.read_bytes() + b"x")
        with self.assertRaises(HandoffError):
            load_classifier(target, "sign_candidate")

    def test_modified_file_is_found_by_hash_check(self):
        (self.tmp / "a.txt").write_text("changed")
        (self.tmp / "SHA256SUMS.txt").write_text("0" * 64 + "  a.txt\n")
        with self.assertRaises(HandoffError):
            check_hashes(self.tmp)


class ClientConfigCliTest(TempCase):
    """07-12: tạo config web bằng tay mà quên --frame thì ảnh webcam dựng dọc không được xoay (hiện nằm nghiêng)."""

    def run_cli(self, *args):
        from unittest import mock
        from server.tools import create_client_config as tool
        config = {"port": 8090, "token": "t" * 40}
        with mock.patch.object(tool, "load_or_create", return_value=config),                 mock.patch.object(tool, "WEB_CLIENT_CONFIG_PATH", self.tmp / "web.json"),                 mock.patch.object(tool, "CLIENT_CONFIG_PATH", self.tmp / "robot.json"),                 mock.patch.object(sys, "argv", ["x", "--server-ip", "127.0.0.1"] + list(args)),                 mock.patch("builtins.print"):
            tool.main()

    def test_web_config_defaults_to_rotated_upright_webcam(self):
        self.run_cli("--web", "--port", "8090")
        client = json.loads((self.tmp / "web.json").read_text(encoding="utf-8"))
        self.assertEqual((client["frame"], client["rotate"]), ("rotated", "cw"))
        self.assertIs(client["upside_down"], False)

    def test_upside_down_flag_is_written(self):
        self.run_cli("--web", "--frame", "portrait", "--upside-down")
        client = json.loads((self.tmp / "web.json").read_text(encoding="utf-8"))
        self.assertEqual((client["frame"], client["upside_down"]), ("portrait", True))

    def test_explicit_frame_and_robot_default_are_kept(self):
        self.run_cli("--web", "--frame", "portrait")
        self.assertEqual(json.loads((self.tmp / "web.json").read_text(encoding="utf-8"))["frame"], "portrait")
        self.run_cli()
        self.assertEqual(json.loads((self.tmp / "robot.json").read_text(encoding="utf-8"))["frame"], "landscape")


class ConfigTest(TempCase):
    def test_token_is_random_persistent_and_usable_by_the_client(self):
        first = load_or_create(self.tmp / "a.json")
        self.assertEqual(load_or_create(self.tmp / "a.json"), first)
        self.assertNotEqual(load_or_create(self.tmp / "b.json")["token"], first["token"])
        self.assertGreaterEqual(len(first["token"]), 32)
        self.assertEqual(first["model"], "k12_a5")
        path = write_client_config(first, "192.168.1.6", self.tmp / "private/config.json")
        config = load_config(str(path))
        self.assertEqual((config["server_url"], config["token"]),
                         ("http://192.168.1.6:%d" % first["port"], first["token"]))


class ConfigUpgradeTest(TempCase):
    def test_older_config_file_gets_new_settings_and_keeps_its_token(self):
        path = self.tmp / "old.json"
        path.write_text(json.dumps({"host": "0.0.0.0", "port": 8000, "token": "t" * 40, "sample_interval_ms": 25}))
        config = load_or_create(path)
        self.assertEqual((config["token"], config["model"], config["phrase_pause_s"]), ("t" * 40, "k12_a5", 2.0))

    def test_live_pause_is_optional_and_checked(self):
        path = self.tmp / "live.json"
        for value, ok in ((1.5, True), (0.1, False), ("1.5", False), (True, False)):
            path.write_text(json.dumps({"token": "t" * 40, "live_pause_s": value}))
            if ok:
                self.assertEqual(load_or_create(path)["live_pause_s"], value)
            else:
                self.assertRaises(ValueError, load_or_create, path)


class PackageTest(TempCase):
    def test_zip_has_only_client_code_and_no_private_data(self):
        client = self.tmp / "yanshee_client"
        shutil.copytree(ROOT / "yanshee_client", client, ignore=shutil.ignore_patterns("__pycache__", "logs"))
        (client / "config.json").write_text('{"token":"SECRET-VALUE"}')
        (client / "logs").mkdir()
        (client / "logs/latency.csv").write_text("SECRET-VALUE")
        (client / "start.sh").write_bytes(b"#!/bin/sh\r\necho hi\r\n")
        output = build(client, self.tmp / "out.zip")
        with zipfile.ZipFile(output) as archive:
            names = archive.namelist()
            content = {name: archive.read(name) for name in names}
            mode = archive.getinfo("yanshee_client/start.sh").external_attr >> 16
        self.assertTrue(all(name.startswith("yanshee_client/") for name in names))
        self.assertIn("yanshee_client/__main__.py", names)
        self.assertNotIn("yanshee_client/config.json", names)
        self.assertFalse([n for n in names if n.endswith((".onnx", ".task", ".pyc", ".csv"))])
        self.assertNotIn(b"SECRET-VALUE", b"".join(content.values()))
        self.assertNotIn(b"\r", content["yanshee_client/start.sh"])
        self.assertTrue(mode & 0o100)
        example = json.loads(content["yanshee_client/config.example.json"].decode("utf-8"))
        self.assertEqual(example["token"], "")


class ClientEntryTest(TempCase):
    def run_client(self, *args):
        env = dict(os.environ, PYTHONIOENCODING="ascii:strict", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.run([sys.executable, "-m", "yanshee_client"] + list(args), cwd=str(ROOT), env=env,
                              capture_output=True, text=True, timeout=20)

    def test_missing_config_gives_a_clear_error_on_an_ascii_terminal(self):
        result = self.run_client("--config", str(self.tmp / "không-có.json"))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("CONFIG", result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_latency_file_is_written_and_bounded(self):
        state, path = AppState(), self.tmp / "logs/latency.csv"
        writer = LatencyWriter(state, threading.Event(), str(path), max_bytes=200)
        for number in range(50):
            state.record_latency("text", event(number, "x"), now=1.0)
            writer.flush()
        lines = path.read_text().splitlines()
        self.assertEqual(lines[:2], ["event_id,kind,ms_after_boundary,ms_after_ready,robot_ms", "s:0,text,1000,1000,1000"])
        self.assertLess(path.stat().st_size, 300)


def display_available():
    try:
        import tkinter
        tkinter.Tk().destroy()
        return True
    except Exception:
        return False


@unittest.skipUnless(display_available(), "NOT_RUN: không có màn hình đồ họa")
class UiTest(unittest.TestCase):
    def setUp(self):
        import tkinter
        from yanshee_client.ui import MainWindow
        self.state, self.closed = AppState(), []
        self.root = tkinter.Tk()
        self.addCleanup(self.root.destroy)
        self.window = MainWindow(self.root, self.state, on_close=lambda: self.closed.append(1), fullscreen=False)

    def widget_texts(self, widget=None):
        widget = widget or self.root
        found = [str(widget.cget("text"))] if "text" in widget.keys() else []
        for child in widget.winfo_children():
            found += self.widget_texts(child)
        return found

    def test_latest_sentence_history_and_first_display_latency(self):
        self.state.accept([event(1, "Xin chào."), event(2, "Bạn tên gì?")])
        self.window.refresh()
        self.window.refresh()
        self.root.update()
        self.assertEqual(self.window.sentence.cget("text"), "Bạn tên gì?")
        self.assertIn("Xin chào.", self.window.history.cget("text"))
        self.assertEqual([r[0] for r in self.state.take_latency()], ["s:1", "s:2"])
        self.state.clear_history()
        self.window.refresh()
        self.assertNotIn("Bạn tên gì?", self.window.sentence.cget("text") + self.window.history.cget("text"))

    def test_draft_then_gemini_sentence_always_shows_the_original_words(self):
        words = [dict(event(n, text), kind="word", audio=None, phrase=1) for n, text in ((1, "Tôi"), (2, "Đau bụng"))]
        self.state.accept(words)
        self.window.refresh()
        self.window.refresh()
        self.assertIn("Tôi · Đau bụng", self.window.sentence.cget("text"))
        self.assertIn("Đang ghép", self.window.source.cget("text"))
        self.assertEqual([(r[0], r[1]) for r in self.state.take_latency()], [("s:1", "word"), ("s:2", "word")])
        self.state.accept([dict(event(3, "Tôi bị đau bụng."), phrase=1, source="gemini", words=["Tôi", "Đau bụng"])])
        self.window.refresh()
        self.assertEqual(self.window.sentence.cget("text"), "Tôi bị đau bụng.")
        self.assertIn("Tôi · Đau bụng", self.window.source.cget("text"))
        self.assertIn("Gemini", self.window.source.cget("text"))

    def test_safety_notice_is_visible(self):
        self.assertIn("không dùng cho cấp cứu", self.window.banner.cget("text").lower())

    def test_buttons_toggle_speech_clear_and_close(self):
        self.state.accept([event(1, "Xin chào.")])
        self.window.audio_button.invoke()
        self.assertFalse(self.state.audio_enabled)
        self.window.audio_button.invoke()
        self.assertTrue(self.state.audio_enabled)
        self.window.clear_button.invoke()
        self.assertEqual(self.state.snapshot()["history"], [])
        self.window.fullscreen_button.invoke()
        self.assertTrue(self.window.fullscreen)
        self.window.fullscreen_button.invoke()
        self.window.exit_button.invoke()
        self.assertEqual(self.closed, [1])

    def test_text_follows_the_window_size_and_is_not_clipped(self):
        for size in ("1024x640", "800x480"):
            self.root.geometry(size)
            self.root.update()
            self.root.update()
            self.assertGreaterEqual(self.window.sentence.winfo_height(), self.window.sentence.winfo_reqheight(), size)

    def test_screen_fits_800x480_and_1920x1080(self):
        self.state.accept([event(n, "Bạn tên gì?") for n in range(8)])
        for width, height in ((800, 480), (1500, 800)):
            self.window.layout_for(width, height)
            self.root.geometry("%dx%d+0+0" % (width, height))
            self.window.refresh()
            self.root.update()
            for button in (self.window.audio_button, self.window.exit_button):
                bottom = button.winfo_rooty() - self.root.winfo_rooty() + button.winfo_height()
                right = button.winfo_rootx() - self.root.winfo_rootx() + button.winfo_width()
                self.assertGreater(button.winfo_height(), 20)
                self.assertLessEqual(bottom, height)
                self.assertLessEqual(right, width)
            self.assertGreaterEqual(self.window.sentence.winfo_height(), self.window.sentence.winfo_reqheight() * .9)

    def test_demo_is_clearly_marked_as_simulation(self):
        from yanshee_client.ui import start_demo
        start_demo(self.root, self.window, self.state)
        self.window.refresh()
        self.assertIn("MÔ PHỎNG", " ".join(self.widget_texts()))
        self.assertTrue(self.state.snapshot()["phrases"])
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.after_cancel(timer)


if __name__ == "__main__":
    unittest.main()
