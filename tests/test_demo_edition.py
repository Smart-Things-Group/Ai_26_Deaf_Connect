"""Bản Demo (--edition demo, quyết định chủ dự án 23-12 và 24-12-2026): đủ chức năng, dữ liệu cắt bớt."""
import argparse
import json
import unittest

from server import __main__ as entry
from server.language import signs
from tests.test_extras import ExtrasTest


class RestrictTest(unittest.TestCase):
    def setUp(self):
        saved = signs.PHRASES, signs.CLINIC, signs.CLINIC_PATTERNS, signs.QUESTION

        def restore():
            signs.PHRASES, signs.CLINIC, signs.CLINIC_PATTERNS, signs.QUESTION = saved
        self.addCleanup(restore)
        signs.restrict(entry.DEMO_SIGNS, entry.demo_clinic)

    def test_avatar_signs_only_the_five_demo_words(self):
        for text, codes in (("Tôi bị đau bụng", ["K01", "K10"]), ("Cấp cứu, tôi cần bác sĩ", ["K03", "K01", "K07"]),
                            ("Tôi đau bụng và tiêu chảy", ["K01", "K10", "K15"])):
            result = signs.parse(text)
            self.assertEqual((result["status"], [s["code"] for s in result["signs"]]), ("ok", codes), text)

    def test_other_words_are_rejected_and_named(self):
        for text, word in (("Tôi bị ho", "ho"), ("Khó thở, nguy hiểm", "khó"), ("Tôi bị sốt", "sốt")):
            result = signs.parse(text)
            self.assertEqual((result["status"], result["word"]), ("reject", word), text)

    def test_demo_web_samples_are_all_signed(self):
        from pathlib import Path
        import re
        source = (Path(entry.__file__).resolve().parents[1] / "web" / "avatar.js").read_text(encoding="utf-8")
        samples = json.loads(re.search(r"var DEMO_SAMPLES = (\[.*?\]);", source, re.S).group(1))
        self.assertTrue(samples)
        for text in samples:
            self.assertEqual(signs.parse(text)["status"], "ok", text)


class DemoModelTest(unittest.TestCase):
    def test_k5_demo_has_five_words_and_hides_k12(self):
        from server.config import MODELS_PATH
        from server.recognition.classifier import load_classifier
        model = load_classifier(MODELS_PATH, entry.DEMO_MODEL)
        self.assertEqual(model.labels, entry.DEMO_SIGNS + ("K12", "UNKNOWN"))
        self.assertEqual((model.hidden, tuple(model.texts)), (("K12",), entry.DEMO_SIGNS))
        self.assertEqual(dict(model.decoder_config.class_thresholds),
                         {"K01": .5, "K03": .6, "K07": .7, "K10": .4, "K15": .5, "K12": .7})
        self.assertLess(model.check_parity(), 1e-5)


class EditionArgsTest(unittest.TestCase):
    def test_demo_uses_its_model_offline_and_keeps_the_session_settings(self):
        args = argparse.Namespace(model="k16_a6", host="0.0.0.0", no_gemini=False, no_tts=False, extras=False,
                                  multi_session=True, draft_phrases=True)
        saved = signs.PHRASES, signs.CLINIC, signs.CLINIC_PATTERNS, signs.QUESTION
        try:
            entry.use_demo_edition(args)
            clinic = signs.CLINIC
        finally:
            signs.PHRASES, signs.CLINIC, signs.CLINIC_PATTERNS, signs.QUESTION = saved
        self.assertEqual((args.model, args.no_gemini, args.no_tts, args.extras, args.draft_phrases),
                         ("k5_demo", True, True, True, False))
        self.assertEqual((args.host, args.multi_session), ("0.0.0.0", True))  # cách chạy do launcher chọn
        self.assertEqual(len(clinic), 23)
        self.assertTrue(all(entry.demo_clinic(item) for item in clinic))


class DemoHttpTest(ExtrasTest.__bases__[0]):
    start, call, page = ExtrasTest.start, ExtrasTest.call, ExtrasTest.page

    def test_features_say_demo(self):
        self.start(extras=True, edition="demo")
        self.assertEqual(json.loads(self.call("GET", "/web/features.json")[2])["edition"], "demo")


if __name__ == "__main__":
    unittest.main()
