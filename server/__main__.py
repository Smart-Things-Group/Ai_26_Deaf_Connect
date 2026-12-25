"""Khởi động server trên laptop: python -m server"""
import argparse
import logging
import logging.handlers
import socket
import ssl
import sys
import threading
import time

from .api.http_api import make_server
from .config import DATA_ROOT, ENV_PATH, MODELS_PATH, ROOT, load_or_create
from . import trace
from .language.composer import MISSING_NOTICE, k12_composer
from .language import signs
from .language.templates import common_sentences
from .recognition.classifier import MODELS, pose_task_path, preflight, task_path
from .recognition.hub import Hub
from .recognition.session_pool import LockedClassifier, SessionPool
from .recognition.record import RecognitionLog
from .recognition.rolling_decoder import SCANNERS
from .recognition.landmarks import HandPoseTracker, HandTracker
from .speech.tts import AudioStore, edge_synthesize_retry
from .speech.offline import MODEL_NAME as OFFLINE_MODEL, OfflineVoice
from .speech.stt import MODEL_NAME as STT_MODEL, OfflineRecognizer
from .speech.worker import SpeechWorker
# Bản Demo (--edition demo): model riêng 5 từ, không Gemini, không giọng qua Internet; đủ chức năng nhưng dữ liệu cắt
# (avatar 5 từ, câu khám 23/60). Quyết định chủ dự án 23-12 và 24-12-2026 (docs/project/decisions.md).
DEMO_MODEL = "k5_demo"
DEMO_SIGNS = ("K01", "K03", "K07", "K10", "K15")
# Quyết định 24-12-2026: bản Demo có phiên khám, dữ liệu cắt: câu khám Nội chỉ nhóm Tiêu hóa + câu tiếp nhận/sau khám.


def demo_clinic(item):
    return item["group"] == "TH" or (item["group"] == "Chung" and item["stage"] in ("tiếp nhận", "sau khi khám"))


def use_demo_edition(args):
    args.model = DEMO_MODEL
    args.no_gemini = args.no_tts = args.extras = True
    args.draft_phrases = False
    signs.restrict(DEMO_SIGNS, demo_clinic)


def setup_logging():
    folder = DATA_ROOT / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    # File log có giới hạn dung lượng; không ghi ảnh, landmark hay token.
    handlers = [logging.StreamHandler(sys.stdout),
                logging.handlers.RotatingFileHandler(folder / "server.log", maxBytes=1000000, backupCount=3,
                                                     encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    trace.enable(folder / "trace.jsonl")


def local_addresses():
    try:
        return sorted(set(socket.gethostbyname_ex(socket.gethostname())[2]))
    except OSError:
        return []


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    config = load_or_create()
    parser = argparse.ArgumentParser(prog="python -m server")
    parser.add_argument("--host", default=config.get("host", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=config.get("port", 8000))
    parser.add_argument("--no-tts", action="store_true", help="do not contact the online TTS service")
    parser.add_argument("--no-stt", action="store_true", help="with --extras: do not load offline speech recognition")
    parser.add_argument("--draft-phrases", action="store_true",
                        help="laptop trial only: the avatar also accepts wordings not yet approved in sign_phrases.json")
    parser.add_argument("--no-gemini", action="store_true", help="read the recognised words without Gemini")
    parser.add_argument("--model", default=config["model"], choices=sorted(MODELS))
    parser.add_argument("--trust-web-network", action="append", default=config.get("web_trusted_networks", []),
                        metavar="CIDR", help="devices in this network get the web token, e.g. 192.168.50.0/24")
    parser.add_argument("--scanner", default=config.get("scanner", "v11"), choices=sorted(SCANNERS),
                        help="rolling-window settings for K12 V11 models (v11 = locked demo settings); "
                             "k12_a5 always uses its own locked thresholds")
    parser.add_argument("--llm", default=config.get("llm_mode", "strict"), choices=("strict", "assist"),
                        help="strict: Gemini only rephrases; assist: Gemini may correct a sign to one of the "
                             "recognizer's own candidates, declared and checked (owner decision 04-12-2026)")
    parser.add_argument("--public-view", action="store_true", default=config.get("web_public_view", False),
                        help="anyone on the network can view the web UI, preview and audio without a token")
    parser.add_argument("--multi-session", action="store_true",
                        help="enable independent USB and phone camera sessions (opt-in pilot)")
    parser.add_argument("--max-sessions", type=int, default=2,
                        help="maximum concurrent camera sessions when --multi-session is enabled")
    parser.add_argument("--extras", action="store_true", default=config.get("extras", False),
                        help="show the signing avatar (text to sign) and the symptom cards on the web home page")
    parser.add_argument("--edition", default=config.get("edition", "full"), choices=("full", "demo"),
                        help="demo: limited edition (5-word model, this computer only, no Gemini/online voice/consult)")
    parser.add_argument("--local-port", type=int,
                        help="also serve plain HTTP on 127.0.0.1:PORT (same sessions), e.g. the doctor page on this computer "
                             "while tablets use HTTPS")
    parser.add_argument("--tls-cert", help="trusted TLS certificate PEM with the server IP in SAN")
    parser.add_argument("--tls-key", help="private key PEM for --tls-cert")
    args = parser.parse_args()
    if bool(args.tls_cert) != bool(args.tls_key):
        parser.error("--tls-cert and --tls-key must be supplied together")
    if args.edition == "demo":
        use_demo_edition(args)
    setup_logging()
    log = logging.getLogger("server")

    classifier, error = preflight(MODELS_PATH, args.model)
    if classifier.rolling and not classifier.uses_pose:
        classifier.decoder_config = SCANNERS[args.scanner]
        log.info("Scanner %s: %s", args.scanner, classifier.decoder_config)
    log.info("preflight PASS: model=%s, SHA256, metadata, MediaPipe; max error %.3g", args.model, error)

    task = task_path(MODELS_PATH)
    if classifier.uses_pose:
        pose_task = pose_task_path(MODELS_PATH)
        log.info("Model %s: hands + Pose Lite, thresholds %s", args.model, classifier.decoder_config)

        def make_tracker():
            return HandPoseTracker(task, pose_task)
    else:
        def make_tracker():
            return HandTracker(task)
    writer, composer_factory, fixed = None, None, list(classifier.texts.values())
    settings = None
    if classifier.composes:
        if not args.no_gemini:
            from .language.gemini import GeminiWriter, load_settings
            settings = load_settings(ENV_PATH)
        if settings:
            writer = GeminiWriter(*settings, mode=args.llm, labels=list(classifier.texts))
        # Cụm một từ được đọc dạng "Từ.", nên chuẩn bị sẵn đúng dạng đó.
        fixed = [text + "." for text in fixed]
        # Câu theo mẫu thường gặp được tạo tiếng trước; sau đó là cụm một từ bị thiếu ký hiệu.
        fixed = common_sentences(classifier.texts) + fixed + [text + " " + MISSING_NOTICE for text in fixed]

        def composer_factory():
            return k12_composer(writer, pause_s=config["phrase_pause_s"])

    nova_voice = None
    if args.edition != "demo":
        from .speech.nova import load_settings as load_nova_settings, synthesize as nova_synthesize, MODEL as NOVA_MODEL
        nova_key = load_nova_settings(ENV_PATH)
        nova_voice = (lambda text: nova_synthesize(text, nova_key)) if nova_key else None
    audio = (AudioStore(fixed, DATA_ROOT / "audio" / "cache", synthesize=nova_voice,
                        voice="openai:nova:" + NOVA_MODEL) if nova_voice
             else AudioStore(fixed, DATA_ROOT / "audio" / "cache"))
    record = RecognitionLog(DATA_ROOT / "logs" / "recognized.csv").write
    if args.multi_session:
        shared = LockedClassifier(classifier)
        hub = SessionPool(
            lambda source: Hub(shared, make_tracker, config["sample_interval_ms"],
                               composer_factory=composer_factory,
                               speak=(lambda text: None) if args.no_tts or source == "phone" else audio.request,
                               record=record),
            max_sessions=args.max_sessions)
    else:
        hub = Hub(classifier, make_tracker, config["sample_interval_ms"],
                  composer_factory=composer_factory,
                  speak=(lambda text: None) if args.no_tts else audio.request,
                  record=record)
    offline_voice = recognizer = consult = None
    if args.draft_phrases:
        signs.use_drafts()
        log.warning("Avatar uses UNAPPROVED wordings (--draft-phrases): trial only")
    if args.extras:
        speech = SpeechWorker()  # đọc và nghe dùng chung một luồng ưu tiên thấp
        offline_voice = OfflineVoice(MODELS_PATH / "piper" / OFFLINE_MODEL, worker=speech)
        if not args.no_stt:
            recognizer = OfflineRecognizer(MODELS_PATH / STT_MODEL, worker=speech)
    if args.extras:
        from .consult.room import ConsultRooms
        consult = ConsultRooms()  # phiên khám bác sĩ (/doctor/) <-> iPad bệnh nhân (/patient/), chỉ trong RAM

        def sweep_consult():
            while True:
                time.sleep(60)
                consult.sweep()
        threading.Thread(target=sweep_consult, name="consult-sweep", daemon=True).start()
    server = make_server(args.host, args.port, hub, audio.lookup, config["token"], web_root=ROOT / "web",
                         trusted_networks=args.trust_web_network, public_view=args.public_view,
                         nova_synth=nova_voice or (None if args.no_tts else edge_synthesize_retry),
                         voice_name="nova" if nova_voice else "edge",
                         extras=args.extras, offline_voice=offline_voice, speech_recognizer=recognizer,
                         consult=consult, edition=args.edition)
    log.info("Voice endpoint /v1/voice/say: %s", "NOVA" if nova_voice else "off (--no-tts)" if args.no_tts
             else "Edge (vi-VN-HoaiMyNeural); NOVA key/approval missing")
    if args.tls_cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(args.tls_cert, args.tls_key)
        server.socket = context.wrap_socket(server.socket, server_side=True)
    local = None
    if args.local_port:
        local = make_server("127.0.0.1", args.local_port, hub, audio.lookup, config["token"], web_root=ROOT / "web",
                            trusted_networks=[], public_view=args.public_view,
                            nova_synth=nova_voice or (None if args.no_tts else edge_synthesize_retry),
                            voice_name="nova" if nova_voice else "edge",
                            extras=args.extras, offline_voice=offline_voice, speech_recognizer=recognizer,
                            consult=consult, edition=args.edition)
        threading.Thread(target=local.serve_forever, name="local-http", daemon=True).start()
        log.info("Also serving http://127.0.0.1:%d (this computer only)", args.local_port)
    if not args.multi_session:
        hub.start()
    if writer:
        writer.start()
    if not args.no_tts:
        audio.start()
    if offline_voice:
        offline_voice.start()
        if recognizer:
            recognizer.start()
        log.info("Extras ON: signing avatar, symptom cards")
    log.info("READY on %s:%d, sample_interval_ms=%d. Addresses of this laptop: %s",
             args.host, args.port, config["sample_interval_ms"], ", ".join(local_addresses()) or "unknown")
    log.info("Model %s: %d words/sentences. Gemini: %s. Experimental, not for emergency or medical use. "
             "Press Ctrl+C to stop.", args.model, len(classifier.texts),
             "ON (%s, %s)" % (settings[1], args.llm) if writer else "OFF")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        audio.stop()
        if writer:
            writer.stop()
        hub.stop()
        log.info("stopped: processed=%d replaced_by_newer=%d", hub.processed, hub.replaced)


if __name__ == "__main__":
    main()
