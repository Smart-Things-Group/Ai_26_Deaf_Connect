"""Phát một file MP3 bằng Windows MCI, thay cho mpg123 khi chạy thử client trên laptop."""
import ctypes
import sys


def play(path):
    winmm = ctypes.WinDLL("winmm")

    def send(command):
        code = winmm.mciSendStringW(command, None, 0, None)
        if code:
            raise OSError("MCI error %d: %s" % (code, command.split()[0]))

    send('open "%s" type mpegvideo alias speech' % path)
    try:
        send("play speech wait")
    finally:
        send("close speech")


if __name__ == "__main__":
    try:
        play(sys.argv[1])
    except OSError as exc:
        sys.exit(str(exc))
