"""Chuẩn bị --gpu-hands trên Jetson (JetPack 5, không cần sudo): python -m server.tools.setup_gpu_hands

Cần sẵn hai file ONNX trong server/models/gpu_hands/ (cách tạo: docs/evidence/mediapipe_gpu_2026_12_25/result.md).
Biên dịch lớp gọi TensorRT, dựng engine FP32 cho đúng GPU của máy này, lưu kết quả CPU để đối chiếu, rồi thử nạp.
"""
import hashlib
import subprocess
import sys

import numpy as np

from ..config import MODELS_PATH, ROOT
from ..recognition import gpu_hands

CUDA = "/usr/local/cuda-11.4/targets/aarch64-linux"
LIB = "/usr/lib/aarch64-linux-gnu"
TRTEXEC = "/usr/src/tensorrt/bin/trtexec"


def main():
    import onnxruntime
    folder, check = MODELS_PATH / gpu_hands.FOLDER, {}

    def build(path, engine, *extra):
        if not engine.is_file():   # rtmw_m dựng mất vài phút: đã có thì giữ
            subprocess.run([TRTEXEC, "--onnx=%s" % path, "--saveEngine=%s" % engine, "--buildOnly", *extra], check=True, stdout=subprocess.DEVNULL)

    def verified(path, digest):
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit("%s: missing or wrong SHA-256" % path)
        return onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    for name, (digest, size, _) in gpu_hands.MODELS.items():
        path = folder / (name + ".onnx")
        net = verified(path, digest)
        for i, value in enumerate(net.run(None, {"input_1": gpu_hands.probe(size)})):
            check["%s_%d" % (name, i)] = value
        build(path, folder / (name + "_fp32.engine"))
    np.savez_compressed(folder / "check.npz", **check)
    subprocess.run(["g++", "-O2", "-std=c++14", "-shared", "-fPIC", str(ROOT / "server" / "native" / "trt_run.cpp"),
                    "-o", str(folder / gpu_hands.LIBRARY), "-I%s/include" % CUDA, "-L%s/lib" % CUDA, "-Wl,-rpath,%s/lib" % CUDA,
                    "-L" + LIB, "-L%s/tegra" % LIB, "-lnvinfer", "-lcudart"], check=True)
    print("OK, max error %.3g" % gpu_hands.load(MODELS_PATH)[1])
    if not (MODELS_PATH / gpu_hands.RESCUE_FOLDER).is_dir():
        return print("no %s models: --low-light is not prepared" % gpu_hands.RESCUE_FOLDER)
    check = {}
    for name, (digest, source, shape, outputs) in gpu_hands.RESCUE.items():
        path = MODELS_PATH / gpu_hands.RESCUE_FOLDER / (name + ".onnx")
        net = verified(path, digest)
        for i, value in enumerate(net.run(list(outputs), {source: gpu_hands.probe_shape(shape)})):
            check["%s_%d" % (name, i)] = value
        build(path, folder / (name + "_fp32.engine"), "--shapes=%s:%s" % (source, "x".join(map(str, shape))))
    np.savez_compressed(folder / "check_rescue.npz", **check)
    print("low-light OK, max error %.3g" % gpu_hands.load_rescue(MODELS_PATH)[1])


if __name__ == "__main__":
    main()
