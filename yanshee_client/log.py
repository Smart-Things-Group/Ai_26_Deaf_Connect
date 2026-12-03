# -*- coding: utf-8 -*-
"""Ghi log ra terminal, không bao giờ làm hỏng worker.

Python 3.5 với LANG=C dùng stdout ASCII: in tiếng Việt trực tiếp sẽ gây UnicodeEncodeError.
"""
import time


def log(message):
    text = "{} {}".format(time.strftime("%H:%M:%S"), message)
    try:
        print(text.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
    except (OSError, ValueError):
        pass  # terminal đã đóng
