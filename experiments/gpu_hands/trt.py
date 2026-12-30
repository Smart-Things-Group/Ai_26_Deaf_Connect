"""Gọi libtrt_run.so. Mỗi Net chỉ dùng cho một luồng tại một thời điểm."""
import ctypes
import numpy as np


class Net:
    def __init__(self, lib, engine, source, outputs):
        self._c = c = ctypes.CDLL(str(lib))
        c.trt_open.restype = c.trt_buffer.restype = ctypes.c_void_p
        c.trt_open.argtypes = [ctypes.c_char_p]
        c.trt_buffer.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.POINTER(ctypes.c_size_t)]
        c.trt_run.argtypes = c.trt_close.argtypes = [ctypes.c_void_p]
        self._n = c.trt_open(str(engine).encode())
        if not self._n:
            raise RuntimeError("cannot load engine %s" % engine)
        self._in, self._out = self._view(source), [self._view(name) for name in outputs]

    def _view(self, name):
        size = ctypes.c_size_t()
        p = self._c.trt_buffer(self._n, name.encode(), ctypes.byref(size))
        if not p:
            raise RuntimeError("no tensor %s" % name)
        return np.ctypeslib.as_array(ctypes.cast(p, ctypes.POINTER(ctypes.c_float)), (size.value // 4,))

    def __call__(self, x):
        self._in[:] = np.asarray(x, np.float32).reshape(-1)
        code = self._c.trt_run(self._n)
        if code:
            raise RuntimeError("TensorRT run failed: %d" % code)
        return [o.copy() for o in self._out]

    def close(self):
        self._in, self._out = None, []
        self._c.trt_close(self._n)
        self._n = None


def nets(folder, kind="fp32"):
    names = ["Identity", "Identity_1", "Identity_2", "Identity_3"]
    return (Net(folder + "/libtrt_run.so", "%s/hand_detector_%s.engine" % (folder, kind), "input_1", names[:2]),
            Net(folder + "/libtrt_run.so", "%s/hand_landmarks_detector_%s.engine" % (folder, kind), "input_1", names))
