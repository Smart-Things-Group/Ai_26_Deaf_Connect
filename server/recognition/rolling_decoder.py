"""Bộ quét cửa sổ liên tục của K12 V11. Model V11 chỉ được kiểm tra khi chạy cùng bộ này.

Port của DeafConnect: AI_edge/vsl/k12_demo_replay.py, k12_demo_tie_rule.py và K12RollingRecognizer.java.
Mọi hằng số phải khớp models/k12_v11/selection_lock.json (tests/test_rolling.py kiểm tra). Thời gian tính bằng giây.
Luật tay (canonical, chấm hai chiều) nằm trong Classifier.probabilities().
"""
from collections import deque
from dataclasses import dataclass, field, replace

import numpy as np

from . import batch_windows
from .classifier import UNKNOWN
from .hand_fill import fill
from .landmarks import HAND_SLICES, hand_present

STEP_S = .15
LENGTHS_S = (.4, .6, .8, 1.1, 1.5, 2.)
MIN_SAMPLES = 3
THRESHOLD = .7
STABLE, SETTLE, RELEASE = 1, 5, 3
# K12 là ký hiệu ghép: phần cuối giống K01/K10 nên không được hiện thêm thành từ riêng.
COMPOUND = {"K12": ("K01", "K10")}
COMPOUND_LENGTH_S, COMPOUND_P, COMPOUND_CLEAR = 1.1, .9, 2

STALE_S = .5
# Lần gần đạt (chỉ để ghi log, không đổi từ hiện ra): ký hiệu điểm cao nhất nhưng dưới ngưỡng, điểm từ mức này trở lên.
NEAR_FLOOR = .3
EARLY_S = .1 + 1e-9  # cửa sổ bắt đầu đúng 0,1 s trước mẫu đầu vẫn được giữ
NEXT_SAMPLE_GAP_S, LOST_HAND_GAP_S = .25, .15
TRAIN_ASPECT = 9 / 16
EPS = 1e-6
MODES = ("mean", "max", "second")
# --live-signing (chủ dự án duyệt 27-12-2026, experiments/backlight_spike mục 9). Video train luôn có đủ hai tay trong
# khung, nên khi chỉ thấy một tay model vẫn cho điểm rất cao vào từ hai tay (nhiều nhất là Chảy máu).
TWO_HAND_LABELS = ("K02", "K03", "K04", "K06", "K07", "K11", "K15", "K17")
TWO_HAND_FRACTION, LIVE_SETTLE = .3, 3
# Nghỉ tay chừng này thì đóng câu (mặc định 2,0 s). Log exe: hai từ của cùng một người cách nhau trung vị 2,9 s.
LIVE_PAUSE_S = 1.3
# "Tôi" chỉ ngực một lần dưới 0,3 s: chỉ cửa sổ ngắn khớp, trung bình cả cửa sổ dài thì dưới ngưỡng.
QUICK_LABELS, QUICK_THRESHOLD, QUICK_WINDOWS = ("K01",), .9, 2


@dataclass(frozen=True)
class DecoderConfig:
    """Cách gộp các cửa sổ thành nhãn. Mặc định = V11 đã khoá (selection_lock.json).

    min_hand_fraction: bỏ cửa sổ có tỉ lệ mẫu thấy tay nhỏ hơn mức này (V11: chỉ cần 1 mẫu thấy tay).
    max_length_s: bỏ cửa sổ dài hơn mức này (V11: dùng cả 6 cửa sổ tới 2 giây).
    """
    mode: str = "mean"
    threshold: float = THRESHOLD
    stable: int = STABLE
    settle: int = SETTLE
    release: int = RELEASE
    min_hand_fraction: float = 0.0
    max_length_s: float = LENGTHS_S[-1]
    # Ngưỡng riêng: (("K10", .5), ...). Lớp không có trong đây dùng threshold. V11: rỗng (0,7 cho mọi lớp).
    class_thresholds: tuple = ()
    # Nối tọa độ khi tay mất không quá mức này (V11: 0,15 s; --low-light: 0,40 s).
    lost_hand_gap_s: float = LOST_HAND_GAP_S
    # Từ hai tay: cửa sổ có dưới mức này số mẫu thấy đủ hai tay thì không tính điểm cho từ đó. V11: không có luật này.
    two_hand_labels: tuple = ()
    two_hand_fraction: float = 0.0
    # Từ ngắn: thêm cách tính bằng 2 cửa sổ liền kề cao nhất, ngưỡng QUICK_THRESHOLD. V11: không dùng.
    quick_labels: tuple = ()
    # Đoán tay bị che theo cổ tay Pose trước khi chấm (hand_fill.py). V11: không dùng.
    fill_hidden_hands: bool = False
    name: str = field(default="v11_locked", compare=False)

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError("unknown decoder mode %r" % self.mode)
        for label, value in self.class_thresholds:
            if not (isinstance(label, str) and label.startswith("K") and 0.0 < float(value) <= 1.0):
                raise ValueError("invalid class threshold %r=%r" % (label, value))

    def threshold_for(self, label):
        return dict(self.class_thresholds).get(label, self.threshold)


LOCKED = DecoderConfig()


def live_signing(config):
    return replace(config, settle=LIVE_SETTLE, two_hand_labels=TWO_HAND_LABELS, two_hand_fraction=TWO_HAND_FRACTION,
                   quick_labels=QUICK_LABELS, fill_hidden_hands=True)


# Ứng viên THỬ (04-12-2026), CHƯA kiểm chứng độc lập: V11 + bỏ cửa sổ có dưới 80% mẫu thấy tay.
# Rút ra sau khi xem kết quả chọn lại bộ quét (phương án A KHÔNG ĐẠT trần 5% khi đánh giá lồng nhau);
# trên chính dữ liệu đó: đúng 225|228/299 (15|30 ảnh/s), UNKNOWN thành từ 10|9/210.
# Chỉ bật để so trực tiếp khi ký thật. Xem docs/evidence/scanner_reselect_2026_12_04/result.md.
V11_HANDS80 = DecoderConfig(min_hand_fraction=.8, name="v11_hands80_experimental")
# Ứng viên THỬ (05-12-2026), KHÔNG ĐẠT tiêu chí: ngưỡng riêng từng lớp, chọn trên cả 5 người.
# Lồng nhau theo người: đúng 248|245/299 (V11 204|197) nhưng UNKNOWN thành từ 13|13/210 (> 10) và nhầm 14|17 (> 15).
# Chỉ bật để so trực tiếp khi ký thật. Xem docs/evidence/class_threshold_2026_12_05/result.md.
V11_CLASS = DecoderConfig(class_thresholds=(("K01", .4), ("K02", .4), ("K03", .6), ("K04", .6), ("K06", .6),
                                            ("K07", .5), ("K08", .5), ("K09", .4), ("K10", .4)),
                          name="v11_class_experimental")
SCANNERS = {"v11": LOCKED, "v11_hands80": V11_HANDS80, "v11_class": V11_CLASS}
# K12 A5 (07-12-2026): ngưỡng riêng chọn trên cả 5 người (docs/evidence/v12_round5_2026_12_07/result.json, "ALL").
# K12 (Khó thở) 0,7 -> 0,6 theo chủ dự án 07-12; chấm lại trên bản ghi A5: không đổi từ hiện ra ở cả 5 biến thể.
# Tối 07-12 chủ dự án đặt cả 12 ký hiệu 0,7. Chấm lại bản ghi A5 (khung cơ bản, 4 điều kiện): đúng 1125 -> 1059/1196,
# sai từ 31 -> 21, video cử động thường ra từ 23 -> 1/840.
# Model k12_a5 đọc ngưỡng từ metadata đã khoá hash và test so khớp với hằng số này.
A5_THRESHOLDS = tuple(("K%02d" % n, .7) for n in range(1, 13))
# k16_a6 (vòng 6): chủ dự án 11-12-2026 đặt Nguy hiểm (K04) 0,8 và 15 từ còn lại 0,7, thay ngưỡng riêng chọn trên
# 11 người. Chấm lại bản ghi vòng 6: vẫn đạt cả 7 tiêu chí (docs/evidence/round6_2026_12_10/replay_owner_thresholds.json).
# Model đọc ngưỡng từ metadata đã khoá hash; test so khớp với hằng số này.
A6_THRESHOLDS = tuple(("K%02d" % n, .8 if n == 4 else .7) for n in range(1, 18) if n != 8)


def to_training_view(values, width, height):
    """Đổi tọa độ của khung camera sang khung 9:16 ở giữa, như video train. Tay không thấy vẫn là 0."""
    out, k = values.copy(), (width / height) / TRAIN_ASPECT
    for hand in HAND_SLICES:
        if hand_present(values[hand]):
            points = out[hand].reshape(21, 3)
            points[:, 0] = (points[:, 0] - .5) * k + .5
            points[:, 2] *= k
            out[hand] = points.ravel()
    return out


def to_training_pose(pose, width, height):
    """Pose (33, 5) đổi x sang khung 9:16 như to_training_view (mọi điểm, như lúc chấm A5)."""
    out = np.array(pose, np.float32)
    out[:, 0] = (out[:, 0] - .5) * ((width / height) / TRAIN_ASPECT) + .5
    return out


def resample(samples, lost_hand_gap_s=LOST_HAND_GAP_S):
    """30 mốc đều nhau từ [(t, values, (thấy Left, thấy Right))]; khác k12_sampler: luôn nội suy, không bám ảnh."""
    x = np.zeros((30, 126), np.float32)
    target = np.linspace(samples[0][0], samples[-1][0], 30)
    for side, hand in enumerate(HAND_SLICES):
        ok = [i for i, sample in enumerate(samples) if sample[2][side]]
        times = np.array([samples[i][0] for i in ok])
        for row, (q, k) in enumerate(zip(target, np.searchsorted(times, target - 1e-9))):
            if k < len(ok) and abs(times[k] - q) < EPS:
                x[row, hand] = samples[ok[k]][1][hand]
            elif 0 < k < len(ok):
                gap = times[k] - times[k - 1]
                limit = NEXT_SAMPLE_GAP_S if ok[k] == ok[k - 1] + 1 else lost_hand_gap_s
                if gap <= limit + EPS:
                    w = (q - times[k - 1]) / gap
                    x[row, hand] = (1 - w) * samples[ok[k - 1]][1][hand] + w * samples[ok[k]][1][hand]
    return x


@dataclass(frozen=True)
class NearMiss:
    """Một chuỗi bước liên tiếp có cùng ký hiệu điểm cao nhất nhưng chưa đủ ngưỡng, và không thành từ."""
    label: str
    peak: float        # điểm gộp cao nhất trong chuỗi
    threshold: float   # ngưỡng của ký hiệu đó
    steps: int
    first_s: float
    last_s: float
    candidates: tuple  # ((nhãn, điểm), ...) trung bình trong chuỗi, cao nhất trước


@dataclass(eq=False)
class Sign:
    label: str
    first_s: float  # bước đầu tiên có nhãn này
    last_s: float   # bước gần nhất còn nhãn này; tăng tiếp nếu tay vẫn giữ ký hiệu
    shown_s: float = 0.0


class RollingDecoder:
    """score(tensor) trả về xác suất. on_step(now, label hoặc None, xác suất) chỉ để chẩn đoán.

    windowed=True (model dùng Pose): score(tensor, cửa sổ) với cửa sổ là các mẫu (t, tay, thấy tay, Pose);
    score trả None khi cửa sổ không dùng được (không thấy vai) thì cửa sổ đó bị bỏ.
    """

    def __init__(self, score, labels, on_step=lambda now, label, probability: None, config=LOCKED, windowed=False,
                 score_many=None):
        # score_many([(tensor, cửa sổ)]): chấm mọi cửa sổ của một bước trong một lần gọi; None thì gọi score từng cửa sổ.
        self._score_many = score_many
        self._score, self._on_step, self.config, self._windowed = score, on_step, config, windowed
        self._near_misses = []  # giữ qua reset(): server lấy bằng take_near_misses()
        self._near = None
        self._signs = [label for label in labels if label != UNKNOWN]
        self._two_hand = [i for i, label in enumerate(self._signs) if label in config.two_hand_labels]
        self._quick = [i for i, label in enumerate(self._signs) if label in config.quick_labels]
        if tuple(labels) != tuple(self._signs) + (UNKNOWN,):
            raise ValueError("unexpected label order for the rolling decoder")
        # Luật ký hiệu ghép chỉ dùng khi model có từ ghép đó (model Demo 5 từ không có K12).
        self._compound = {label: parts for label, parts in COMPOUND.items() if label in self._signs}
        self.reset()

    def reset(self):
        self._close_near(None)
        self._samples = deque()
        self._first, self._tick = None, 0
        self._run, self._last = 0, None
        self._shown, self._away = None, 0
        self._pending, self._wait = None, 0
        self._blocked, self._clear = (), 0
        self.clock = None  # thời điểm của bước gần nhất
        self.last_best, self.last_windows = None, 0  # chỉ để chẩn đoán: ký hiệu điểm cao nhất (kể cả dưới ngưỡng)
        self._last_scores = None
        self._history = deque(maxlen=60)  # (thời điểm bước, điểm gộp của 12 ký hiệu): để lấy ứng viên cho AI

    @property
    def pending(self):
        return self._pending is not None

    def take_near_misses(self):
        items, self._near_misses = self._near_misses, []
        return items

    def _track_near(self, now, label, probability):
        """Ghi lại ký hiệu được điểm cao nhất nhưng dưới ngưỡng, để người đánh giá thấy vì sao không ra từ."""
        best = self.last_best
        busy = {sign.label for sign in (self._shown, self._pending) if sign}
        if label is None and best is not None and probability >= NEAR_FLOOR and best not in busy:
            if self._near and self._near["label"] == best:
                self._near["peak"] = max(self._near["peak"], probability)
                self._near["steps"] += 1
                self._near["last"] = now
                return
            self._close_near(None)
            self._near = {"label": best, "peak": probability, "steps": 1, "first": now, "last": now}
            return
        self._close_near(label)

    def _close_near(self, accepted):
        near, self._near = getattr(self, "_near", None), None
        if near is None or near["label"] == accepted:
            return  # ký hiệu đó cuối cùng đã đủ ngưỡng: không phải lần bị loại
        self._near_misses.append(NearMiss(
            near["label"], round(float(near["peak"]), 3), float(self.config.threshold_for(near["label"])),
            near["steps"], near["first"], near["last"], tuple(self.candidates(near["first"], near["last"]))))

    def _next_step(self):
        return self._first + LENGTHS_S[0] + self._tick * STEP_S

    def add(self, t, values, pose=None):
        """Thêm một mẫu. Mỗi bước chỉ chạy khi có mẫu muộn hơn, tức là đã nhận đủ dữ liệu của bước đó."""
        if self._samples:
            if t <= self._samples[-1][0]:
                return []
            if t - self._samples[-1][0] > STALE_S:
                self.reset()
        if self._first is None:
            self._first = t
        shown = []
        while self._next_step() + EPS < t:
            shown += self._step()
        self._samples.append((t, values, tuple(hand_present(values[hand]) for hand in HAND_SLICES), pose))
        while len(self._samples) > 1 and self._samples[0][0] < self._next_step() - LENGTHS_S[-1] - 1:
            self._samples.popleft()
        return shown

    def finish(self):
        """Chỉ dùng khi phát lại video. Server không gọi: hết ảnh không phải là kết thúc ký hợp lệ."""
        shown = []
        if self._samples:
            end = self._samples[-1][0]
            while self._next_step() < end + EPS:
                shown += self._step()
            if self._pending:
                shown.append(self._show(end))
        self.reset()
        return shown

    def _step(self):
        now = self._next_step()
        self._tick += 1
        label, probability = self._label(self._window_scores(now))
        if self._last_scores is not None:
            self._history.append((now, self._last_scores))
        self._track_near(now, label, probability)
        self._on_step(now, label, probability)
        self.clock = now
        sign = self.decode(label, now)
        return [sign] if sign else []

    def _window_scores(self, now):
        """[(độ dài, xác suất, tỉ lệ mẫu thấy tay)] của các cửa sổ được dùng ở bước này."""
        config, scores, waiting = self.config, [], []
        for length in LENGTHS_S:
            if now - length < self._first - EARLY_S or length > config.max_length_s + EPS:
                continue
            window = [s for s in self._samples if now - length - EPS < s[0] <= now + EPS]
            if len(window) < MIN_SAMPLES:
                continue
            hands = sum(1 for s in window if any(s[2])) / len(window)
            if hands > 0 and hands + EPS >= config.min_hand_fraction:
                if not self._windowed:
                    scores.append((length, self._checked(self._score(resample(window, config.lost_hand_gap_s)), window), hands))
                    continue
                # Tỉ lệ thấy tay và luật hai tay vẫn tính trên mẫu thấy thật.
                used = fill(window) if config.fill_hidden_hands else window
                if self._score_many:
                    waiting.append((length, window, hands, used))
                    continue
                p = self._score(resample(used, config.lost_hand_gap_s), used)
                if p is not None:
                    scores.append((length, self._checked(p, window), hands))
        if waiting:
            found = self._score_many([(batch_windows.resample(used, config.lost_hand_gap_s), used) for *_, used in waiting])
            scores = [(length, self._checked(p, window), hands)
                      for (length, window, hands, _), p in zip(waiting, found) if p is not None]
        return scores

    def _checked(self, p, window):
        """Bỏ điểm của từ hai tay khi cửa sổ hầu như chỉ thấy một tay."""
        if self._two_hand and sum(1 for s in window if all(s[2])) / len(window) < self.config.two_hand_fraction:
            p = np.array(p)
            p[self._two_hand] = 0
        return p

    def _label(self, scores):
        """Nhãn của một bước; None nếu không có ký hiệu nào đủ ngưỡng."""
        self.last_best, self.last_windows, self._last_scores = None, len(scores), None
        if not scores:
            return None, 0.0
        table = np.array([p[:len(self._signs)] for _, p, _ in scores], dtype=np.float64)
        if self.config.mode == "mean":
            mean = table.mean(axis=0)
        elif self.config.mode == "max":
            mean = table.max(axis=0)
        else:  # "second": giá trị lớn thứ hai, cần ít nhất 2 cửa sổ cùng đồng ý
            mean = np.sort(table, axis=0)[-min(2, len(table))]
        for index in self._quick:
            column, n = table[:, index], min(QUICK_WINDOWS, len(table))
            quick = max(float(column[i:i + n].mean()) for i in range(len(column) - n + 1))
            if quick >= QUICK_THRESHOLD:
                mean[index] = max(mean[index], quick)
        for label in self._compound:
            index = self._signs.index(label)
            best = max((float(p[index]) for length, p, _ in scores if length >= COMPOUND_LENGTH_S), default=0.0)
            if best >= COMPOUND_P:
                self.last_best = label
                if np.all(np.isfinite(mean)):
                    self._last_scores = mean  # giữ điểm cả bước này để từ K12 vẫn có ứng viên trong log
                return label, best
        if not np.all(np.isfinite(mean)):
            raise ValueError("invalid model probability")
        self._last_scores = mean
        best = int(mean.argmax())
        self.last_best = self._signs[best]
        # Chỉ ký hiệu điểm cao nhất được xét, theo ngưỡng của chính nó; không lùi xuống ký hiệu thứ hai có ngưỡng thấp hơn.
        label = self._signs[best]
        return (label if mean[best] >= self.config.threshold_for(label) else None), float(mean[best])

    def candidates(self, first_s, last_s, count=3):
        """Ứng viên cho một từ đã hiện: điểm gộp trung bình của các bước từ first_s tới last_s, cao nhất trước.

        Cho AI phiên dịch biết model còn phân vân giữa những ký hiệu nào. [(nhãn, điểm)].
        """
        rows = [scores for at, scores in self._history if first_s - EPS <= at <= last_s + EPS]
        if not rows:
            return []
        average = np.mean(rows, axis=0)
        order = np.argsort(average)[::-1][:count]
        return [(self._signs[i], round(float(average[i]), 3)) for i in order]

    def decode(self, label, now):
        """Nhận nhãn của một bước; trả về Sign khi một ký hiệu được hiện."""
        if self._blocked:
            self._clear = self._clear + 1 if label is None else 0
            if self._clear >= COMPOUND_CLEAR:
                self._blocked = ()
            elif label in self._blocked:
                label = None
        self._run = 0 if label is None else self._run + 1 if label == self._last else 1
        self._last = label
        shown = self._shown.label if self._shown else None
        if self._shown:
            if label == shown:
                self._away, self._shown.last_s = 0, now
            else:
                self._away += 1
                if self._away >= self.config.release:
                    self._shown = shown = None
        pending = self._pending.label if self._pending else None
        if pending and label == pending:
            self._pending.last_s = now
        if self._run >= self.config.stable and label != shown and label != pending:
            # Ký hiệu mới hơn thay ký hiệu chưa hiện, để ký hiệu dài không bị hiện thành phần đầu của nó.
            self._pending, self._wait = Sign(label, now, now), self.config.settle
        elif self._pending:
            self._wait -= 1
        return self._show(now) if self._pending and self._wait <= 0 else None

    def _show(self, now):
        sign, self._pending = self._pending, None
        sign.shown_s = now
        self._shown, self._away = sign, 0
        if sign.label in self._compound:
            self._blocked, self._clear = self._compound[sign.label], 0
        return sign
