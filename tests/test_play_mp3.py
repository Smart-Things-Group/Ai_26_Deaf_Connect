"""Trình phát MP3 trên Windows để chạy thử client ngay trên laptop."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "server" / "tools" / "play_mp3.py"


@unittest.skipUnless(sys.platform == "win32", "chỉ dùng trên Windows")
class PlayMp3Test(unittest.TestCase):
    def test_missing_file_fails_so_the_client_can_show_an_audio_problem(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(SCRIPT), str(Path(folder) / "none.mp3")],
                                    capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("MCI", result.stderr)


if __name__ == "__main__":
    unittest.main()
