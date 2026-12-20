"""Tải model giọng đọc và nhận lời nói offline một lần (cần Internet): python -m server.tools.setup_voice

Giọng đọc: Piper vi_VN-vais1000 (63 MB). Nhận lời nói: Zipformer-30M-RNNT-6000h của hynt, bản int8 của sherpa-onnx (34 MB),
giấy phép CC BY-NC-ND 4.0: chỉ dùng phi thương mại, phải ghi nguồn. Phát hiện giọng người: Silero VAD (MIT, 0,6 MB).
"""
import hashlib
import sys
from urllib.request import urlopen

from ..config import MODELS_PATH
from ..speech.stt import MODEL_NAME as STT_FOLDER

HUB = "https://huggingface.co/"
VOICE = HUB + "rhasspy/piper-voices/resolve/c6f97394e50f7b497d4c739188a49a0f1b532767/vi/vi_VN/vais1000/medium/"
STT = HUB + "csukuangfj2/sherpa-onnx-zipformer-vi-30M-int8-2026-02-09/resolve/83e140db6d23fbb8480fd5fb868f74ab80e7092c/"
VAD = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
MODELS = {
    "piper": (VOICE, {
        "vi_VN-vais1000-medium.onnx": "0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471",
        "vi_VN-vais1000-medium.onnx.json": "19240ab1eb13e5eb9c7dd00f9d1de5db08ff88d591c5008cbd24f1a25f51e13a",
        "MODEL_CARD": "30ddb0c918c28fea1af865c7b2e0b23b77a938734e5db8e667dc50b3b80e9993",
    }),
    STT_FOLDER: (STT, {
        "encoder.int8.onnx": "8ef5286dd427eb108055c2ddc1982aa31e544706072d5ea228729292dacade68",
        "decoder.onnx": "cf2aa385b82c9d5d40cd29c3188af52d0249b3b78f0d4b7eb84ad502d50c7e7f",
        "joiner.int8.onnx": "7311d2e17b810ecea515d79c71cc4668af8759256a06fa01d27047772320c821",
        "tokens.txt": "ca8171f8bbd516c050b627582f2125c8f5f1f6ed967ab41b0fa9aae2cf61b492",
        "silero_vad.onnx": "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
    }),
}


def fetch(url, path, expected):
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
        print("OK (da co)", path.name)
        return
    partial = path.with_name(path.name + ".part")
    digest = hashlib.sha256()
    with urlopen(url, timeout=120) as response, partial.open("wb") as out:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != expected:
        partial.unlink()
        sys.exit("SHA256 khong khop: " + path.name)
    partial.replace(path)
    print("OK", path.name)


def main():
    for folder_name, (base, files) in MODELS.items():
        folder = MODELS_PATH / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        for name, expected in files.items():
            fetch((VAD if name.startswith("silero") else base) + name, folder / name, expected)


if __name__ == "__main__":
    main()
