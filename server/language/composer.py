"""Gom các từ đã chốt thành cụm, rồi thành câu. Chạy trong luồng nhận diện và không bao giờ chờ mạng."""
from collections import deque
from dataclasses import dataclass, field

from ..trace import now_ms, trace
from . import templates

MAX_EARLY_GAPS = 8
# Chờ Gemini tối đa chừng này rồi dùng câu mẫu (chủ dự án 30-12). 80 lần gọi gần nhất trên laptop và Jetson: lần thành công
# hoặc xong trước 1,8 s, hoặc kéo dài 3-9 s; ở giữa không có lần nào, nên chờ lâu hơn 2 s hầu như không được thêm gì.
GEMINI_WAIT_S = 2.0


@dataclass(frozen=True)
class Word:
    label: str
    text: str
    start_ms: int
    boundary_ms: int
    ready_ms: int
    segment: int = 0
    candidates: tuple = ()  # [(nhãn, điểm)] của bộ nhận diện; AI phiên dịch chỉ được sửa trong các nhãn này


@dataclass
class Sentence:
    phrase: int
    words: list
    text: str
    source: str  # template | word | gemini | ai | words | interrupted
    gaps: list = field(default_factory=list)  # [{"segment", "reason"}]: các chỗ có thể thiếu ký hiệu
    interrupted: bool = False
    corrections: list = field(default_factory=list)  # chế độ assist: [{position, from, to, reason}] AI đã sửa
    confidence: str = ""  # chế độ assist: high | medium | low

    @property
    def incomplete(self):
        return self.interrupted or bool(self.gaps)


@dataclass
class _Phrase:
    number: int
    words: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    interrupted: bool = False
    template: str | None = None  # câu theo mẫu, nếu cụm chỉ có một cách hiểu
    fallback: str | None = None  # câu theo quy tắc, khi Gemini hết lượt, lỗi, trễ hoặc bị loại
    job: object = None
    deadline: float = 0.0

    @property
    def incomplete(self):
        return self.interrupted or bool(self.gaps)


def plain_text(words):
    """Nguyên các từ đã nhận, không thêm ngữ pháp."""
    return " ".join(word.text + "." for word in words)


def spoken_text(sentence):
    """Người chỉ nghe loa cũng phải biết câu có thể thiếu ký hiệu."""
    return sentence.text + (" " + MISSING_NOTICE if sentence.incomplete else "")


MISSING_NOTICE = "Chưa nhận đủ."


class PhraseComposer:
    def __init__(self, writer, pause_s=2.0, timeout_s=GEMINI_WAIT_S, max_words=8, session=None, rules=None):
        self._writer = writer
        self._pause_s, self._timeout_s, self._max_words = pause_s, timeout_s, max_words
        self.session = session  # chỉ để ghi trace
        self._rules = rules  # mẫu câu (xem k12_composer); None: không dùng mẫu
        self._draft = _Phrase(1)
        self._early = deque(maxlen=MAX_EARLY_GAPS)  # chỗ thiếu trước từ đầu tiên: (mốc kết thúc, gap)
        self._last_word = 0.0
        self._waiting = deque()  # mỗi cụm có hạn chờ, nên hàng đợi không tăng mãi
        # assist: AI được gọi cho MỌI cụm (kể cả khớp mẫu hay một từ) vì AI có thể sửa từ; mẫu là phương án dự phòng.
        self._assist = getattr(writer, "mode", "strict") == "assist"
        self._context = deque(maxlen=3)  # vài câu trước, để AI hiểu ngữ cảnh

    def add(self, word, now):
        """Thêm từ vào cụm hiện tại và trả về số thứ tự của cụm."""
        number = self._draft.number
        if not self._draft.words:
            # Ký hiệu bị bỏ lỡ chỉ thuộc cụm này nếu từ đầu tiên bắt đầu ngay sau đó (cùng đồng hồ robot).
            self._draft.gaps += [gap for end_ms, gap in self._early
                                 if word.start_ms - end_ms <= self._pause_s * 1000]
            self._early.clear()
        self._draft.words.append(word)
        self._last_word = now
        if len(self._draft.words) >= self._max_words:
            self._close(now, "max_words")
        return number

    def missed(self, segment, reason, end_ms):
        """Một đoạn có bằng chứng đang ký nhưng không ra từ nào. Các từ đã nhận được giữ nguyên."""
        gap = {"segment": segment, "reason": reason}
        if self._draft.words:
            self._draft.gaps.append(gap)
        else:
            self._early.append((end_ms, gap))
        trace("phrase_gap", session=self.session, segment=segment, reason=reason,
              phrase=self._draft.number if self._draft.words else None)

    def interrupt(self, rejected=()):
        """Mất ảnh hoặc lỗi giữa cụm: có thể thiếu từ, nên không để Gemini đoán cả câu.

        rejected: các đoạn bị hủy vì lần gián đoạn này; chúng thuộc cụm đang đóng.
        """
        for item in rejected:
            if item.signing:
                self.missed(item.segment_id, item.reason, item.end_ms)
        if self._draft.words:
            self._draft.interrupted = True
            self._close(0.0, "interrupted")

    def tick(self, now, signing):
        """Trả về các câu đã xong theo đúng thứ tự ký. signing: đang có vùng ký chưa kết thúc."""
        if self._draft.words and not signing and now - self._last_word >= self._pause_s:
            self._close(now, "pause")
        finished = []
        while self._waiting:
            phrase = self._waiting[0]
            if phrase.job and not phrase.job.done and now < phrase.deadline:
                break
            self._waiting.popleft()
            finished.append(self._sentence(phrase))
        return finished

    def snapshot(self):
        """Các cụm chưa thành câu, để robot biết cụm nào đang nhận và cụm nào đang chờ."""
        phrases = [(phrase, "pending") for phrase in self._waiting]
        if self._draft.words:
            phrases.append((self._draft, "receiving"))
        return [{"phrase": phrase.number, "state": state, "incomplete": phrase.incomplete}
                for phrase, state in phrases]

    def _close(self, now, why):
        phrase, self._draft = self._draft, _Phrase(self._draft.number + 1)
        if not phrase.incomplete:  # cụm có thể thiếu ký hiệu: không dùng mẫu hay Gemini
            spoken = phrase.words
            if self._rules:
                phrase.template = self._rules.render(phrase.words)
                phrase.fallback = phrase.template or self._rules.fallback(phrase.words)
                spoken = self._rules.collapse(phrase.words)
            if self._writer and (self._assist or (phrase.template is None and len(spoken) > 1)):
                phrase.job = (self._writer.submit(spoken, list(self._context)) if self._assist
                              else self._writer.submit(spoken))
                phrase.deadline = now + self._timeout_s
        self._waiting.append(phrase)
        trace("phrase_closed", session=self.session, phrase=phrase.number, why=why,
              segments=[word.segment for word in phrase.words], labels=[word.label for word in phrase.words],
              incomplete=phrase.incomplete, gaps=phrase.gaps, template=phrase.template is not None, job=getattr(phrase.job, "id", None),
              deadline_ms=now_ms(phrase.deadline) if phrase.job else None)

    def _sentence(self, phrase):
        text, source = plain_text(phrase.words), "words"
        if phrase.fallback is not None:
            text, source = phrase.fallback, "template"
        elif len(phrase.words) == 1:
            source = "word"
        elif phrase.interrupted:
            source = "interrupted"
        corrections, confidence = [], ""
        if phrase.job:
            outcome = self._outcome(phrase)
            if outcome == "used":
                result = phrase.job.result
                if hasattr(result, "corrections"):  # chế độ assist
                    text, source = result.text, "ai"
                    corrections, confidence = list(result.corrections), result.confidence
                else:
                    text, source = result, "gemini"
            trace("gemini_outcome", session=self.session, phrase=phrase.number, outcome=outcome,
                  job=getattr(phrase.job, "id", None), corrections=len(corrections), confidence=confidence or None)
        if not phrase.incomplete:
            self._context.append(text)
        return Sentence(phrase.number, phrase.words, text, source, phrase.gaps, phrase.interrupted,
                        corrections, confidence)

    @staticmethod
    def _outcome(phrase):
        """Quyết định theo lúc Gemini hoàn thành, không theo lúc tick() tình cờ chạy."""
        job = phrase.job
        if not job.done:
            return "timeout"
        if job.finished_at is None or job.finished_at > phrase.deadline:
            return "late"
        return "used" if job.result else "failed"


def k12_composer(writer, **options):
    """Bộ ghép câu cho model K12, dùng các mẫu câu đã duyệt."""
    return PhraseComposer(writer, rules=templates, **options)
