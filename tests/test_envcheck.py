"""Báo cáo .env cho log: tìm thấy hay không, thiếu gì; không bao giờ ghi giá trị khóa (giám sát 28-12-2026)."""
import logging
import tempfile
import unittest
from pathlib import Path

from server import envcheck
from server.language.gemini import load_settings as gemini_settings
from server.speech.nova import load_settings as nova_settings

SECRET_GEMINI, SECRET_OPENAI = "AIzaSyFAKE-gemini-secret-0123456789", "sk-FAKE-openai-secret-0123456789"
FULL = ("# ghi chú\nGEMINI_API_KEY=%s\nGEMINI_MODEL=gemini-x\nGEMINI_DATA_PROCESSING_APPROVED=true\n"
        "OPENAI_API_KEY=\"%s\"\nNOVA_TTS_DATA_PROCESSING_APPROVED=true\nOTHER_SECRET=zzz-other\n") % (SECRET_GEMINI, SECRET_OPENAI)


class EnvCheckTest(unittest.TestCase):
    def write(self, text, name=".env", encoding="utf-8"):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and folder.rmdir())
        path = folder / name
        path.write_text(text, encoding=encoding)
        return path

    def logged(self, path):
        with self.assertLogs("t", logging.DEBUG) as captured:
            report = envcheck.log_report(logging.getLogger("t"), path)
        return report, "\n".join(captured.output)

    def test_missing_file_is_reported_with_its_path(self):
        path = Path(tempfile.mkdtemp()) / ".env"
        report, text = self.logged(path)
        self.assertFalse(report["found"])
        self.assertIn("NOT FOUND at " + str(path), text)
        self.assertIn("Gemini and NOVA are OFF", text)
        self.assertIsNone(gemini_settings(path))

    def test_complete_file_agrees_with_the_loaders_and_never_logs_values(self):
        path = self.write(FULL)
        report, text = self.logged(path)
        self.assertEqual((report["gemini"], report["nova"]), ([], []))
        self.assertTrue(gemini_settings(path) and nova_settings(path))
        self.assertIn("FOUND at " + str(path), text)
        self.assertIn("GEMINI_API_KEY", text)
        for secret in (SECRET_GEMINI, SECRET_OPENAI, "zzz-other", "OTHER_SECRET", "gemini-x"):
            self.assertNotIn(secret, text)
            self.assertNotIn(secret, envcheck.console_line(path))
        self.assertIn("other variables: 1", text)

    def test_each_problem_is_named_and_matches_the_loader(self):
        cases = {
            "GEMINI_API_KEY=k\nGEMINI_MODEL=m\n": "GEMINI_DATA_PROCESSING_APPROVED is not true",
            "GEMINI_API_KEY=k\nGEMINI_DATA_PROCESSING_APPROVED=true\n": "GEMINI_MODEL missing or empty",
            "GEMINI_MODEL=m\nGEMINI_DATA_PROCESSING_APPROVED=true\n": "GEMINI_API_KEY missing or empty",
            "GEMINI_API_KEY=\nGEMINI_MODEL=m\nGEMINI_DATA_PROCESSING_APPROVED=true\n": "GEMINI_API_KEY missing or empty",
            "GEMINI_API_KEY=k\nGEMINI_MODEL=m\nGEMINI_DATA_PROCESSING_APPROVED=false\n": "GEMINI_DATA_PROCESSING_APPROVED is not true",
        }
        for body, problem in cases.items():
            with self.subTest(problem=problem, body=body):
                path = self.write(body)
                report, text = self.logged(path)
                self.assertIn(problem, report["gemini"])
                self.assertIn("INCOMPLETE", text)
                self.assertIsNone(gemini_settings(path))

    def test_nova_problems(self):
        path = self.write("OPENAI_API_KEY=sk-x\n")
        report, _ = self.logged(path)
        self.assertEqual(report["nova"], ["NOVA_TTS_DATA_PROCESSING_APPROVED is not true"])
        self.assertIsNone(nova_settings(path))

    def test_bom_and_windows_line_endings(self):
        path = self.write(FULL.replace("\n", "\r\n"), encoding="utf-8-sig")
        self.assertEqual(envcheck.report(path)["gemini"], [])

    def test_hidden_txt_extension_is_explained(self):
        folder = Path(tempfile.mkdtemp())
        (folder / ".env.txt").write_text(FULL)
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and folder.rmdir())
        report, text = self.logged(folder / ".env")
        self.assertFalse(report["found"])
        self.assertIn(".env.txt", text)
        self.assertIn("rename it", text)
        self.assertIn("đổi tên", envcheck.console_line(folder / ".env"))

    def test_unreadable_encoding_is_reported_not_raised(self):
        path = self.write("", encoding="utf-8")
        path.write_bytes(b"\xff\xfe\x00\xd8GEMINI_API_KEY=k\n")
        report, text = self.logged(path)
        self.assertTrue(report["found"] and not report["readable"])
        self.assertIn("cannot read", text)

    def test_console_line_is_vietnamese_and_clean(self):
        self.assertIn("TÌM THẤY", envcheck.console_line(self.write(FULL)))
        self.assertIn("Gemini: đủ", envcheck.console_line(self.write(FULL)))
        self.assertIn("KHÔNG thấy", envcheck.console_line(Path(tempfile.mkdtemp()) / ".env"))
        self.assertIn("thiếu (GEMINI_MODEL missing", envcheck.console_line(self.write("GEMINI_API_KEY=k\n")))


if __name__ == "__main__":
    unittest.main()
