"""Các model đã khóa hash: kiểm tra file, chạy ONNX và áp dụng đúng luật quyết định của từng model."""
import hashlib
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import k12_sampler, resampler
from .hand_policy import canonical, mirror, single_hand, two_handed

log = logging.getLogger(__name__)
TASK_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
# Pose Lite float16 v1, đúng file đã dùng để trích Pose lúc train A5 (pose_feasibility_2026_12_05).
POSE_TASK_SHA256 = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"
MEDIAPIPE_VERSION = "0.10.31"
# Bản khác được chủ dự án chấp nhận kèm mức lệch đã đo. 0.10.31 không có gói ARM64 cho Jetson.
# Xem docs/evidence/mediapipe_parity_2026_12_02 và quyết định 03-12-2026 trong docs/project/decisions.md.
ACCEPTED_MEDIAPIPE = {
    MEDIAPIPE_VERSION: "bản khoá gốc",
    "0.10.18": "Jetson ARM64; lệch 6/854 lượt chấm so với 0.10.31 (KHÔNG ĐẠT tiêu chí 0 lệch, chủ dự án chấp nhận 03-12-2026)",
}
UNKNOWN = "UNKNOWN"
MIN_TRACKED_ROWS = 5  # Android và K12 đều bỏ qua vùng có ít hơn 5 mẫu thấy tay


class HandoffError(RuntimeError):
    """File model không đúng bản đã khóa; server không được khởi động."""


@dataclass(frozen=True)
class ModelSpec:
    onnx: str
    onnx_sha256: str
    metadata: str
    metadata_sha256: str  # khóa cả nhãn, nghĩa và ngưỡng
    parity: str
    tolerance: float
    composes: bool  # True: nhãn là từ, cần ghép thành câu
    resample: Callable
    hand_rules: bool = False  # True: model bắt buộc có canonical() và chấm hai chiều ngoài ONNX
    rolling: bool = False     # True: model phải chạy cùng bộ quét cửa sổ (rolling_decoder.py)
    pose: bool = False        # True: đầu vào là đặc trưng tay + Pose (pose_a5.py/pose_a6.py), ngưỡng riêng trong metadata
    input_size: int = 126
    features: str = "pose_a5"  # module đặc trưng khi pose=True: pose_a5 (197 số) hoặc pose_a6 (317 số)


MODELS = {
    # Model riêng bản Demo laptop (quyết định chủ dự án 23-12-2026): 5 từ, K12 là lớp ẩn không bao giờ hiện ra.
    # Chỉ chạy khi --edition demo. Kết quả: docs/evidence/demo5_v2_2026_12_24/result.md. Không thay A6 của bản Full.
    "k5_demo": ModelSpec(
        "k5_demo.onnx", "2c5df4cf9b4834df83d75eac7ddfbc1a3cb2757858970635693f90d1935d6b9f",
        "candidate_metadata.json", "2df405f3fec8a3fe69cf76c0cd3ed1aaf7d37c07c5b48b084aef7f44494e3450",
        "parity.npz", 1e-5, True, k12_sampler.resample, hand_rules=True, rolling=True, pose=True, input_size=317,
        features="pose_a6"),
    # Vòng 6 (16 từ, train trên 11 người), chủ dự án duyệt đưa vào server 11-12-2026; chỉ chạy khi chọn --model k16_a6.
    # Kết quả: docs/evidence/round6_2026_12_10/result.md. Không có K08 (Chữ viết).
    "k16_a6": ModelSpec(
        "k16_a6.onnx", "28e3e1fe366e9b034131112324f5cc5d71785b89c4c6641e55d25f1ec12cf2db",
        "candidate_metadata.json", "13bb3779eea42dac594ca7e81cda6a90463049c280a4697ef236a651dd4eecfd",
        "parity.npz", 1e-5, True, k12_sampler.resample, hand_rules=True, rolling=True, pose=True, input_size=317,
        features="pose_a6"),
    # Bản chính thức từ 07-12-2026 (chủ dự án quyết định). Kết quả: docs/evidence/v12_round5_2026_12_07/result.md.
    "k12_a5": ModelSpec(
        "k12_a5.onnx", "97736ebcda30bc9e1d30b9031bd3d5ba7435948769660edd7e6d03adbc2ca401",
        "candidate_metadata.json", "b9bf883ca81ad00b402bbfb966d16295ecd5ba3ec829be93cbc07960e4728ec1",
        "parity.npz", 1e-5, True, k12_sampler.resample, hand_rules=True, rolling=True, pose=True, input_size=197),
    "k12_v11": ModelSpec(
        "k12_demo_v11.onnx", "e4c9151a49674be52f6ea2149052ac21ed5a293a6d0fb5032d5e5c3b2a8b4b16",
        "candidate_metadata.json", "4591b82ea6417435cb64e366b80ac670bc11242c7d21ce618fe4b0b7a0fa6603",
        "parity.npz", 1e-5, True, k12_sampler.resample, hand_rules=True, rolling=True),
    "k12_v9b": ModelSpec(
        "k12_v9b_all_five.onnx", "460c376345daa710a1c488b9818a544aa078fd7d772f40dfe017ac2f4831e65d",
        "candidate_metadata.json", "9206f28ed92cae0fabee7c735cce47c987cba10f32c821da3fa33ea2cd7f43b8",
        "parity.npz", 1e-5, True, k12_sampler.resample, hand_rules=True),
    "k12_v4": ModelSpec(
        "k12_candidate_v4.onnx", "1ee5907ccbc5ad778d04482769020600764e789f0f07fc7eae93ccdbfab2a378",
        "candidate_metadata.json", "752e9567474a55ce1ff8bf2cddca16476105cc44f658a7202ec0484d97eb70b7",
        "parity.npz", 1e-5, True, k12_sampler.resample),
    "k12_v2": ModelSpec(
        "k12_candidate_v2.onnx", "a165011a1163cfb62d37dae8dd097a1eb4b26352851bef469a3ac47937dba738",
        "candidate_metadata.json", "27d57b133843cdc0e8f382db24a0d004e4de297bdd534927a29a4403d7e264e3",
        "parity.npz", 1e-5, True, k12_sampler.resample),
    "k12_v3": ModelSpec(
        "k12_candidate_v3.onnx", "cc70401d1811360237ff9d775e101318351d173b217430acc0ea9dcdd626326d",
        "candidate_metadata.json", "e5df238b12679d03e54dba4f8d1195c4a557346196a4ce8b53dfd77e78da234a",
        "parity.npz", 1e-5, True, k12_sampler.resample),
    "sign_candidate": ModelSpec(
        "vsl_g01_g02_unknown.onnx", "740ef7ffccfbd89a531fcd8658ebcb77adda8df52b08d57ec6d84ad5bfe83c1b",
        "vsl_g01_g02_unknown_metadata.json", "5364c6dc05b201a8c48883b0314da86c298b724cb578306492e6bfd2395b79c9",
        "sign_candidate_vectors.json", 1e-6, False, resampler.resample),
}


# --live-signing: hai bản học thêm bên cạnh A6, cùng đầu vào và nhãn: mot_tay (chỉ thấy một tay, mất tay) và doi_vai
# (hai tay đổi vai trò). Số đo trên người không học: experiments/backlight_spike/README.md mục 12.
LIVE_FOLDER, LIVE_CHOOSER = "k16_live", "doi_vai.onnx"
LIVE_MODELS = {"mot_tay.onnx": "620d507bdd70c9a8187fc41a72476b79cc6a090d62161189a61de7dd22335ca1",
               "doi_vai.onnx": "d3010305746ff58c2a9ec9817af024b6a239e8e94db40425d4318534dc1a0b1d"}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def task_path(models):
    return Path(models) / "mediapipe" / "hand_landmarker_float16_v1.task"


def pose_task_path(models):
    return Path(models) / "mediapipe" / "pose_landmarker_lite.task"


def softmax(logits):
    logits = np.asarray(logits, np.float32)
    exp = np.exp(logits - logits.max())
    return exp / exp.sum()


def vote(word, voters):
    """Từ theo `word`; tổng xác suất "là ký hiệu" = trung bình 1 - UNKNOWN của mọi model. UNKNOWN là lớp cuối."""
    known = 1 - float(np.mean([p[-1] for p in voters]))
    signs = float(word[:-1].sum())
    if signs <= 1e-6:
        return word
    out = word * (known / signs)
    out[-1] = 1 - known
    return out


def choose(probabilities):
    """Argmax; hòa thì lấy chỉ số nhỏ hơn (như VslClassDecision.choose)."""
    if not len(probabilities) or not np.all(np.isfinite(probabilities)) or np.any(probabilities < 0):
        raise ValueError("invalid model probability")
    return int(np.argmax(probabilities))


def decide(probabilities, labels, threshold):
    """Argmax; ký hiệu có xác suất dưới ngưỡng đã khóa trở thành UNKNOWN."""
    best = choose(probabilities)
    if labels[best] != UNKNOWN and probabilities[best] < threshold:
        return UNKNOWN
    return labels[best]


@dataclass
class Prediction:
    label: str
    probabilities: list  # chỉ ghi log chẩn đoán trên laptop, không gửi cho robot
    top: str = ""  # nhãn cao nhất trước khi áp dụng ngưỡng, cũng chỉ để chẩn đoán


class Classifier:
    def __init__(self, folder, spec):
        import onnxruntime as ort

        self._folder, self._spec = Path(folder), spec
        model = (self._folder / spec.onnx).read_bytes()
        metadata = (self._folder / spec.metadata).read_bytes()
        if (hashlib.sha256(model).hexdigest() != spec.onnx_sha256
                or hashlib.sha256(metadata).hexdigest() != spec.metadata_sha256):
            raise HandoffError("%s: model or metadata SHA256 does not match the locked version" % self._folder.name)
        meta = json.loads(metadata.decode("utf-8"))
        self.labels = tuple(meta["labels"])
        self.composes = spec.composes
        self.rolling = spec.rolling
        self.resample = spec.resample
        meanings = meta["meanings"] if spec.composes else meta["label_text"]
        # Lớp ẩn (model Demo k5_demo: K12): model và bộ quét dùng, nhưng không bao giờ hiện thành từ.
        self.hidden = tuple(meta.get("hidden_labels", ()))
        if not set(self.hidden) <= set(self.labels) - {UNKNOWN}:
            raise HandoffError("%s: hidden labels are not model signs" % self._folder.name)
        self.texts = {label: meanings[label] for label in self.labels if label != UNKNOWN and label not in self.hidden}
        self.hand_rules = spec.hand_rules
        self.uses_pose = spec.pose
        self.single_hand = False  # --live-signing: chỉ có một tay ở ô Left thì đưa về ô Right như lúc train
        if spec.pose:
            from .rolling_decoder import DecoderConfig

            # Không lật để chấm lần hai khi ký hai tay (v12_round3 criteria); chỉ canonical().
            if meta["selected"]["two_pass"] is not False or meta["input"]["shape"][1:] != [30, spec.input_size]:
                raise HandoffError("%s: unexpected pose-model metadata" % self._folder.name)
            thresholds = meta["selected"]["class_thresholds"]
            self.decoder_config = DecoderConfig(class_thresholds=tuple((k, float(thresholds[k])) for k in sorted(thresholds)),
                                                name=self._folder.name)
            self.threshold = None
        elif spec.hand_rules:
            self.threshold = meta["selected"]["threshold"]
            if meta["selected"]["two_pass"] is not True:
                raise HandoffError("%s: expected the two-pass rule" % self._folder.name)
        elif spec.composes:
            self.threshold = meta["decision"]["threshold"]
        else:
            self.threshold = meta["rejection_threshold_on_max_known_probability"]
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        # Luồng chờ thì ngủ, không quay vòng chiếm CPU: Jetson 3 phiên nhanh hơn khoảng 1/4, kết quả không đổi.
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._options, self._voters, self._chooser, self._pool = options, {}, None, None
        self._session = ort.InferenceSession(model, sess_options=options, providers=["CPUExecutionProvider"])
        if self._session.get_outputs()[0].shape[-1] != len(self.labels):
            raise HandoffError("model output size does not match its labels")

    def logits(self, tensor):
        batch = np.asarray(tensor, np.float32).reshape(1, 30, self._spec.input_size)
        return self._session.run(["logits"], {"input": batch})[0][0]

    def add_voters(self, folder, files, chooser):
        """Thêm model cùng đầu vào/nhãn: `chooser` chọn từ, tất cả (kể cả A6) bỏ phiếu có phải ký hiệu không. files: {tên: SHA256}."""
        import onnxruntime as ort

        for name, digest in files.items():
            data = (Path(folder) / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise HandoffError("%s: SHA256 does not match the locked version" % name)
            session = ort.InferenceSession(data, sess_options=self._options, providers=["CPUExecutionProvider"])
            if session.get_outputs()[0].shape[-1] != len(self.labels):
                raise HandoffError("%s: output size does not match the labels" % name)
            self._voters[name] = session
        self._chooser = list(files).index(chooser)
        # Chạy cùng lúc với A6 (ONNX Runtime nhả GIL): Jetson chậm hẳn nếu ba model chạy lần lượt. Kết quả không đổi.
        self._pool = ThreadPoolExecutor(max_workers=len(self._voters), thread_name_prefix="voter")

    def _decide(self, features):
        """Xác suất của model chính; có model bỏ phiếu thì gộp bằng vote()."""
        if not self._voters:
            return softmax(self.logits(features))
        batch = np.asarray(features, np.float32)[None]
        jobs = [self._pool.submit(session.run, ["logits"], {"input": batch}) for session in self._voters.values()]
        own = softmax(self.logits(features))
        extra = [softmax(job.result()[0][0]) for job in jobs]
        return vote(extra[self._chooser], [own] + extra)

    def _oriented(self, tensor, window):
        """(tay đã đưa về chiều lúc train, Pose từng mẫu, đã lật gương hay chưa)."""
        x = np.asarray(tensor, np.float32)
        poses = [np.zeros((33, 5), np.float32) if sample[3] is None else sample[3] for sample in window]
        fixed = single_hand(x, np.stack(poses)[:, 15:17][:, :, [0, 1, 3]]) if self.single_hand else None
        if fixed is None:
            hands = canonical(x)
            fixed = hands, not np.array_equal(hands, x)
        return fixed[0], poses, fixed[1]

    def _decide_many(self, batch):
        """Như _decide cho nhiều cửa sổ, mỗi model chỉ chạy một lần."""
        jobs = [self._pool.submit(session.run, ["logits"], {"input": batch}) for session in self._voters.values()]
        own = [softmax(row) for row in self._session.run(["logits"], {"input": batch})[0]]
        if not jobs:
            return own
        extra = [[softmax(row) for row in job.result()[0]] for job in jobs]
        return [vote(rows[self._chooser + 1], list(rows)) for rows in zip(own, *extra)]

    @property
    def scores_many(self):
        """True: probabilities_many() dùng được (đặc trưng A6)."""
        return self._spec.features == "pose_a6"

    def probabilities_many(self, items):
        """[(tensor, cửa sổ)] của một bước quét -> [xác suất hoặc None], như gọi probabilities() từng cửa sổ nhưng nhanh hơn."""
        from .batch_windows import window_features

        prepared = []
        for tensor, window in items:
            hands, poses, flipped = self._oriented(tensor, window)
            prepared.append((hands, [sample[0] for sample in window], poses, flipped))
        features = window_features(prepared)
        used = [row for row in features if row is not None]
        found = iter(self._decide_many(np.stack(used)) if used else ())
        return [None if row is None else next(found) for row in features]

    def probabilities(self, tensor, window=None):
        if self.uses_pose:
            return self._pose_probabilities(tensor, window)
        if not self.hand_rules:
            return softmax(self.logits(tensor))
        x = canonical(np.asarray(tensor, np.float32))
        result = softmax(self.logits(x))
        if two_handed(x):
            # Ký hiệu hai tay: giữ chiều có xác suất cao nhất của một ký hiệu (không tính UNKNOWN) lớn hơn.
            other, signs = softmax(self.logits(mirror(x))), [label != UNKNOWN for label in self.labels]
            if other[signs].max() > result[signs].max():
                return other
        return result

    def _pose_probabilities(self, tensor, window):
        """Một cửa sổ của bộ quét: [(t, tay, thấy tay, Pose (33, 5))]. None khi không thấy vai (bỏ cửa sổ)."""
        if self._spec.features == "pose_a6":
            from .pose_a6 import window_features
        else:
            from .pose_a5 import window_features

        hands, poses, flipped = self._oriented(tensor, window)
        features = window_features(hands, [sample[0] for sample in window], poses, flipped)
        return None if features is None else self._decide(features)

    def predict(self, rows, tensor):
        """None khi quá ít mẫu có tay (khác với UNKNOWN do model trả về)."""
        tracked = {int(row) for row, values in zip(rows, tensor) if np.any(values != 0)}
        if len(tracked) < MIN_TRACKED_ROWS:
            return None
        probabilities = self.probabilities(tensor)
        return Prediction(decide(probabilities, self.labels, self.threshold), probabilities.tolist(),
                          self.labels[choose(probabilities)])

    def check_parity(self):
        """So xác suất với đầu ra tham chiếu (PyTorch với K12); trả về sai số lớn nhất."""
        path = self._folder / self._spec.parity
        if self.uses_pose:
            return self._check_pose_parity(path)
        if path.suffix == ".npz":
            with np.load(path) as data:
                cases = list(zip(data["x"], data["probabilities"]))
        else:
            records = json.loads(path.read_text(encoding="utf-8"))["records"]
            cases = [(r["input"], np.array(r["probabilities"])) for r in records]
        if not cases:
            raise HandoffError("parity fixture is empty")
        error = max(float(np.max(np.abs(self.probabilities(x) - expected))) for x, expected in cases)
        if not error <= self._spec.tolerance:
            raise HandoffError("%s: parity failed, max error %g" % (self._folder.name, error))
        return error


    def _check_pose_parity(self, path):
        """Cửa sổ thật (tay, thời điểm, Pose) -> xác suất của PyTorch + pose_features gốc lúc train."""
        with np.load(path) as data:
            hands, times, poses = data["hands"], data["times"], data["poses"]
            offsets, expected = data["offsets"], data["probabilities"]
        if not len(hands):
            raise HandoffError("parity fixture is empty")
        error = 0.0
        for i, x in enumerate(hands):
            window = [(t, None, None, pose) for t, pose in zip(times[offsets[i]:offsets[i + 1]], poses[offsets[i]:offsets[i + 1]])]
            got = self.probabilities(x, window)
            if got is None or not np.all(np.isfinite(expected[i])):
                if got is None and not np.all(np.isfinite(expected[i])):
                    continue  # cửa sổ không thấy vai: cả hai bên đều bỏ
                raise HandoffError("%s: parity failed, window %d skipped on one side only" % (self._folder.name, i))
            error = max(error, float(np.max(np.abs(got - expected[i]))))
        if not error <= self._spec.tolerance:
            raise HandoffError("%s: parity failed, max error %g" % (self._folder.name, error))
        return error


def load_classifier(models, name):
    if name not in MODELS:
        raise HandoffError("unknown model %r; choose one of: %s" % (name, ", ".join(sorted(MODELS))))
    return Classifier(Path(models) / name, MODELS[name])


def preflight(models, name):
    """Chạy mọi kiểm tra bắt buộc trước khi mở cổng nhận camera thật."""
    import mediapipe as mp

    from .landmarks import HandTracker

    if mp.__version__ not in ACCEPTED_MEDIAPIPE:
        raise HandoffError("MediaPipe %s, expected one of %s" % (mp.__version__, ", ".join(ACCEPTED_MEDIAPIPE)))
    if mp.__version__ != MEDIAPIPE_VERSION:
        log.warning("MediaPipe %s: %s", mp.__version__, ACCEPTED_MEDIAPIPE[mp.__version__])
    task = task_path(models)
    if sha256(task) != TASK_SHA256:
        raise HandoffError("hand_landmarker task SHA256 mismatch")
    classifier = load_classifier(models, name)
    error = classifier.check_parity()
    if classifier.uses_pose:
        from .landmarks import HandPoseTracker

        pose = pose_task_path(models)
        if sha256(pose) != POSE_TASK_SHA256:
            raise HandoffError("pose_landmarker task SHA256 mismatch")
        HandPoseTracker(task, pose).close()
    else:
        HandTracker(task).close()
    return classifier, error
