import io
import logging
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

import app


class FixedProbabilityModel:
    def __init__(self, probability):
        self.probability = probability

    def predict_proba(self, _messages):
        return [[1 - self.probability, self.probability]]


def test_feedback_copy_covers_all_languages_without_english_fallbacks():
    assert set(app.FEEDBACK_COPY) == set(app.TEXT)
    assert all(set(copy) == {"consent", "saved_database", "saved_session", "save_failed"} for copy in app.FEEDBACK_COPY.values())


def test_xray_copy_covers_every_language_type_and_trick():
    expected_tricks = {"urgency", "authority", "fear", "reward", "secret", "payment", "link"}
    expected_types = {"digital_arrest", "kyc", "courier", "lottery", "job"}
    assert set(app.XRAY_COPY) == set(app.TEXT)
    for copy in app.XRAY_COPY.values():
        assert set(copy["explanations"]) == expected_tricks
        assert set(copy["timeline"]) == expected_types


def run_app(*, demo=False):
    test = AppTest.from_file(str(Path(app.__file__)), default_timeout=30)
    if demo:
        test.query_params["demo"] = "1"
    return test.run()


def test_upload_button_hides_raw_material_icon_name():
    source = Path(app.__file__).read_text(encoding="utf-8")
    assert '[data-testid="stFileUploaderDropzone"] button [data-testid="stIconMaterial"]{display:none!important}' in source


def click(test, label):
    language_aliases = {
        "EN": "English", "हिं": "हिन्दी", "ਪੰ": "ਪੰਜਾਬੀ",
        "বাংলা": "বাংলা", "मराठी": "मराठी", "தமிழ்": "தமிழ்", "తెలుగు": "తెలుగు",
    }
    if label in language_aliases:
        test.selectbox[0].select(language_aliases[label]).run()
        assert not test.exception
        return test
    next(button for button in test.button if button.label == label).click().run()
    assert not test.exception
    return test


def select_language(test, language):
    test.selectbox[0].select(language).run()
    assert not test.exception
    return test


def png_bytes(color="white", size=(100, 100)):
    output = io.BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def qr_png(payload):
    import cv2

    image = cv2.QRCodeEncoder_create().encode(payload)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    return encoded.tobytes()


def test_model_probability_bands_and_threshold_are_unchanged():
    threshold = 0.5
    assert app.inspect("ordinary message", FixedProbabilityModel(0.65), threshold)["band"] == "red"
    assert app.inspect("ordinary message", FixedProbabilityModel(0.4), threshold)["band"] == "amber"
    assert app.inspect("ordinary message", FixedProbabilityModel(0.399), threshold)["band"] == "green"
    assert app.inspect("ordinary message", FixedProbabilityModel(0.65), threshold)["threshold"] == threshold


def test_model_load_failure_is_logged_and_uses_unavailable_fallback(monkeypatch, caplog):
    app.load_model.clear()

    def fail_load(_path):
        raise RuntimeError("blocked model extension")

    monkeypatch.setattr(app.joblib, "load", fail_load)
    with caplog.at_level(logging.ERROR):
        assert app.load_model() == (None, 0.423)
    assert "Unable to load model" in caplog.text
    app.load_model.clear()

    class BrokenModel:
        def predict_proba(self, _messages):
            raise RuntimeError("prediction failed")

    caplog.clear()
    with caplog.at_level(logging.ERROR):
        result = app.inspect("ordinary message", BrokenModel(), 0.5)
    assert result["verdict_key"] == "verdict_unavailable"
    assert "Model prediction failed" in caplog.text


@pytest.mark.parametrize("language,button", [(name, name) for name in app.TEXT])
def test_suspicious_call_mode_questions_and_advice_in_each_language(language, button):
    test = run_app()
    select_language(test, language)
    text = app.TEXT[language]
    assert any(item.label == text["call_mode"] for item in test.expander)
    call_radios = [item for item in test.radio if item.label in {text["call_otp"], text["call_money"], text["call_screen"], text["call_stay"]}]
    assert len(call_radios) == 4
    assert all(item.options == [text["call_yes"], text["call_no"]] for item in call_radios)

    click(test, text["call_check"])
    assert any(text["call_answer_all"] in str(item.value) for item in test.info)

    call_radios = [item for item in test.radio if item.label in {text["call_otp"], text["call_money"], text["call_screen"], text["call_stay"]}]
    for radio, value in zip(call_radios, (text["call_yes"], text["call_no"], text["call_no"], text["call_no"])):
        radio.set_value(value)
    test.run()
    click(test, text["call_check"])
    assert any(text["call_yes_advice"] in str(item.value) for item in test.warning)
    assert any(button.label == text["check"] for button in test.button)

    call_radios = [item for item in test.radio if item.label in {text["call_otp"], text["call_money"], text["call_screen"], text["call_stay"]}]
    for radio in call_radios:
        radio.set_value(text["call_no"])
    test.run()
    assert not any(text["call_yes_advice"] in str(item.value) for item in test.warning)
    click(test, text["call_check"])
    assert any(text["call_no_advice"] in str(item.value) for item in test.warning)


def test_message_validation_empty_emoji_long_and_unicode():
    assert app.input_error("") is None
    assert app.input_error("✨😀🛡️") == "no_text"
    assert app.input_error("x" * (app.MAX_MESSAGE_LENGTH + 1)) == "too_long"
    assert app.input_error("नमस्ते ਪੰਜਾਬੀ") is None


@pytest.mark.parametrize("language", list(app.TEXT))
def test_read_aloud_uses_localized_verdict_and_hides_without_matching_voice(language):
    text = app.TEXT[language]
    markup = app.speech_button_html(text["verdict_review"], text["next_review"], language, text["read_aloud"], text["stop_reading"])
    assert text["read_aloud"] in markup
    assert "speechSynthesis.getVoices()" in markup
    assert "host.hidden=!voice" in markup
    assert "startsWith(prefix)" in markup
    assert text["verdict_review"] in markup
    assert text["next_review"] in markup
    assert f'const prefix="{app.SPEECH_LOCALES[language]}"' in markup


@pytest.mark.parametrize("language,button", [(name, name) for name in app.TEXT])
def test_quiz_has_five_marked_samples_and_localized_answers(language, button):
    test = run_app()
    select_language(test, language)
    text = app.TEXT[language]
    quiz = next(item for item in test.expander if item.label == text["quiz_title"])
    rendered = " ".join(str(item.value) for item in quiz.markdown)
    assert any(text["quiz_intro"] in str(item.value) for item in quiz.caption)
    assert len(text["quiz_messages"]) == 5
    assert len(text["quiz_reasons"]) == 5
    assert all(message in rendered for message in text["quiz_messages"])
    assert all(radio.options == [text["quiz_suspicious"], text["quiz_unclear"]] for radio in test.radio if radio.key.startswith(f"quiz_choice_{language}_"))


def test_each_quiz_answer_shows_its_reason_and_does_not_call_the_model():
    test = run_app()
    text = app.TEXT["English"]
    for index in range(5):
        radio = next(item for item in test.radio if item.key == f"quiz_choice_English_{index}")
        expected = text["quiz_suspicious"] if index < 4 else text["quiz_unclear"]
        radio.set_value(expected)
        test.run()
        button = next(item for item in test.button if item.key == f"quiz_check_English_{index}")
        button.click().run()
        assert any(text["quiz_reasons"][index] in str(item.value) for item in test.success)
        assert "result" not in test.session_state

    final_radio = next(item for item in test.radio if item.key == "quiz_choice_English_4")
    final_radio.set_value(text["quiz_suspicious"])
    test.run()
    next(item for item in test.button if item.key == "quiz_check_English_4").click().run()
    assert any(text["quiz_wrong"].split("{answer}")[0] in str(item.value) for item in test.info)
    assert any(text["quiz_reasons"][4] in str(item.value) for item in test.info)


def test_empty_emoji_and_long_text_show_friendly_app_errors():
    test = run_app()
    click(test, "Check")
    assert any(app.TEXT["English"]["no_text"] in item.value for item in test.warning)

    test.text_area[0].set_value("✨😀🛡️")
    click(test, "Check")
    assert any(app.TEXT["English"]["no_text"] in item.value for item in test.warning)

    test.text_area[0].set_value("x" * 5001)
    click(test, "Check")
    assert any(app.TEXT["English"]["too_long"] in item.value for item in test.warning)


@pytest.mark.parametrize("language,button", [(name, name) for name in app.TEXT])
def test_each_language_dropdown_renders_translated_controls_and_result(language, button):
    test = run_app()
    select_language(test, language)
    assert test.session_state["lang"] == language
    assert test.file_uploader[0].label == app.MONEY_DIRECTION_COPY[language]["scan_upload"]
    assert any(item.label == app.TEXT[language]["check"] for item in test.button)
    assert any(item.label == app.TEXT[language]["checklist"] for item in test.expander)
    assert any(item.label == app.TEXT[language]["call_mode"] for item in test.expander)
    channel = next(item for item in test.selectbox if item.label == app.TEXT[language]["channel"])
    assert channel.options == [app.TEXT[language][key] for key in ("sms", "whatsapp", "phone", "email", "other")]
    assert any(item.label == app.TEXT[language]["notes"] for item in test.text_area)
    assert any(item.label == app.TEXT[language]["download"] for item in test.get("download_button"))

    test.text_area[0].set_value("A message for review")
    click(test, app.TEXT[language]["check"])
    result = test.session_state["result"]
    assert result["verdict_key"] in app.TEXT[language]
    assert any(app.TEXT[language][result["verdict_key"]] in str(item.value) for item in test.markdown)


def _leaf_values(value):
    if isinstance(value, dict):
        return [leaf for child in value.values() for leaf in _leaf_values(child)]
    if isinstance(value, list):
        return [leaf for child in value for leaf in _leaf_values(child)]
    return [value]


def test_new_language_catalogs_are_complete_and_do_not_fall_back_to_english():
    allowed_shared_terms = {"SMS", "WhatsApp", "UPI ID", "KYC", "QR"}
    english_leaves = _leaf_values(app.TEXT["English"])
    for language in ("বাংলা", "मराठी", "தமிழ்", "తెలుగు"):
        localized = app.TEXT[language]
        assert localized.keys() == app.TEXT["English"].keys()
        localized_leaves = _leaf_values(localized)
        assert len(localized_leaves) == len(english_leaves)
        assert all(a != b or a in allowed_shared_terms for a, b in zip(english_leaves, localized_leaves))
        expected_ocr = {"বাংলা": "eng+ben", "मराठी": "eng+mar", "தமிழ்": "eng+tam", "తెలుగు": "eng+tel"}
        assert app.OCR_LANG[language] == expected_ocr[language]


@pytest.mark.parametrize("language,font_name", [
    ("বাংলা", "NotoSansBengali-Regular.ttf"),
    ("मराठी", "NotoSansDevanagari-Regular.ttf"),
    ("தமிழ்", "NotoSansTamil-Regular.ttf"),
    ("తెలుగు", "NotoSansTelugu-Regular.ttf"),
])
def test_new_script_pdf_font_candidates_are_configured(language, font_name):
    candidates = app.pdf_font_candidates(language)
    assert candidates[0].name == font_name
    assert any(path.name == font_name for path in candidates)


@pytest.mark.parametrize("language", ["বাংলা", "मराठी", "தமிழ்", "తెలుగు"])
def test_new_script_pdf_renders_with_an_installed_candidate_font(language):
    font = next((path for path in app.pdf_font_candidates(language) if path.exists()), None)
    if font is None:
        pytest.skip("No matching Indic font is installed on this workstation; Docker installs Noto fonts.")
    sample = app.TEXT[language]["step_one"]
    assert app.pdf_bytes([sample, "₹ १२३ / ₹ 123"], font).startswith(b"%PDF")


@pytest.mark.parametrize("language", list(app.TEXT))
def test_screenshot_upload_uses_localized_ocr_unavailable_message(language, monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda _name: None)
    test = run_app()
    select_language(test, language)
    test.file_uploader[0].upload("blank.png", png_bytes(), "image/png").run()
    assert not test.exception
    assert any(app.TEXT[language]["ocr_missing"] in str(item.value) for item in test.caption)


def test_ocr_failure_is_logged_and_shows_localized_message(monkeypatch):
    import sys
    from types import SimpleNamespace

    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")
    logged = []
    monkeypatch.setattr(app.logging, "exception", lambda *args: logged.append(args[0]))

    def fail_ocr(*_args, **_kwargs):
        raise RuntimeError("simulated OCR failure")

    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=fail_ocr))
    test = run_app()
    test.file_uploader[0].upload("blank.png", png_bytes(), "image/png").run()
    assert not test.exception
    assert "OCR failed for uploaded image" in logged
    assert any(app.TEXT["English"]["image_bad"] in str(item.value) for item in test.caption)


def test_result_clears_when_input_changes_and_preserves_model_result():
    test = run_app()
    test.text_area[0].set_value("Please review this message")
    click(test, "Check")
    assert "result" in test.session_state
    original = test.session_state["result"]
    assert original["band"] in {"red", "amber", "green", None}
    assert original["threshold"] == app.load_model()[1]

    test.text_area[0].set_value("A different message")
    test.run()
    assert "result" not in test.session_state


def test_result_clears_when_screenshot_changes_but_ocr_cannot_read(monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda _name: None)
    test = run_app()
    test.text_area[0].set_value("Please review this message")
    click(test, "Check")
    assert "result" in test.session_state
    test.file_uploader[0].upload("blank.png", png_bytes(), "image/png").run()
    assert not test.exception
    assert "result" not in test.session_state


def test_existing_result_is_recomputed_for_new_language_after_language_switch():
    test = run_app()
    advisory = "Safety advisory: never share your OTP."
    test.text_area[0].set_value(advisory)
    click(test, "Check")
    assert "Requests secret codes" not in test.session_state["result"]["reasons"]
    language = list(app.TEXT)[4]
    select_language(test, language)
    assert "Requests secret codes" in test.session_state["result"]["reasons"]
    assert test.session_state["checked_language"] == language
    verdict_key = test.session_state["result"]["verdict_key"]
    assert any(app.TEXT[language][verdict_key] in str(item.value) for item in test.markdown)


def test_screenshot_ocr_cache_is_separated_by_language(monkeypatch):
    import sys

    calls = []
    image = png_bytes()
    image_key = app.hashlib.sha256(image).hexdigest()[:12]
    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")

    def read_text(_image, lang):
        calls.append(lang)
        return f"recognized with {lang}"

    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=read_text))
    test = run_app()
    test.file_uploader[0].upload("blank.png", image, "image/png").run()
    assert "eng" in calls
    language = list(app.TEXT)[4]
    select_language(test, language)
    assert "eng+mar" in calls
    assert test.session_state[f"ocr_text_{language}_{image_key}"] == "recognized with eng+mar"


def test_user_supplied_html_is_escaped_in_result():
    test = run_app()
    payload = '<script>alert("x")</script>'
    test.text_area[0].set_value(payload)
    click(test, "Check")
    result_markup = next(item.value for item in test.markdown if 'class="result"' in str(item.value))
    assert "&lt;script&gt;" in result_markup
    assert payload not in result_markup


def test_feedback_button_requires_consent_then_saves_anonymous_category_only():
    test = run_app()
    test.text_area[0].set_value("OTP is 12345, contact https://example.com")
    click(test, "Check")
    assert any(item.label == "Wrong result?" for item in test.button)
    click(test, "Wrong result?")
    assert test.radio and test.checkbox
    click(test, "Save feedback")
    assert not test.session_state.get("feedback")
    assert test.info

    next(item for item in test.checkbox if item.label == app.FEEDBACK_COPY["English"]["consent"]).check().run()
    click(test, "Save feedback")
    saved = test.session_state["feedback"][-1]
    assert saved == {"choice_code": "incorrect_warning", "language_code": 0}
    assert "message" not in saved


def test_database_feedback_receives_only_category_and_language(monkeypatch):
    captured = []

    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def execute(self, _statement, parameters=None):
            if parameters:
                captured.append(parameters)

    class Connection:
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def cursor(self): return Cursor()

    monkeypatch.setenv("DATABASE_URL", "postgresql://test.invalid/test")
    monkeypatch.setitem(sys.modules, "psycopg", SimpleNamespace(connect=lambda *_args, **_kwargs: Connection()))
    test = run_app()
    test.text_area[0].set_value("OTP is 12345, contact https://example.com")
    click(test, "Check")
    click(test, "Wrong result?")
    next(item for item in test.checkbox if item.label == app.FEEDBACK_COPY["English"]["consent"]).check().run()
    click(test, "Save feedback")
    assert captured == [("incorrect_warning", "English")]
    assert any(app.FEEDBACK_COPY["English"]["saved_database"] in str(item.value) for item in test.success)


def test_demo_buttons_fill_text_and_render_sample_qr_editor():
    test = run_app(demo=True)
    for label in (app.TEXT["English"]["sample_scam"], app.TEXT["English"]["sample_bank"]):
        test = click(test, label)
        assert test.session_state["message"]
        assert "Sample only:" in test.session_state["message"]

    test = click(test, "Sample UPI QR")
    assert not test.exception
    assert any(field.label == app.TEXT["English"]["qr_upi"] for field in test.text_input)
    assert "scamshield.demo@sample" in test.session_state["demo_qr_bytes"].decode("latin1", errors="ignore") or test.text_input[0].value == "scamshield.demo@sample"


def test_corrupt_image_is_rejected_and_no_qr_image_is_explained():
    test = run_app()
    test.file_uploader[0].upload("broken.png", b"not an image", "image/png").run()
    assert not test.exception
    assert any(app.TEXT["English"]["image_bad"] in item.value for item in test.warning)

    test = run_app()
    test.file_uploader[0].upload("blank.png", png_bytes(), "image/png").run()
    assert not test.exception
    assert not any(field.label == app.TEXT["English"]["qr_upi"] for field in test.text_input)
    assert not any(field.label == app.TEXT["English"]["qr_link"] for field in test.text_input)
    assert any(app.TEXT["English"]["qr_empty"] in str(item.value) for item in test.caption)
    assert any(app.TEXT["English"]["ocr_missing"] in str(item.value) or app.TEXT["English"]["image_bad"] in str(item.value) for item in test.caption)


def test_real_qr_with_no_payload_and_with_upi_payload():
    no_qr = run_app()
    no_qr.file_uploader[0].upload("blank.png", png_bytes(), "image/png").run()
    assert not no_qr.exception

    test = run_app()
    payload = "upi://pay?pa=demo.receiver%40sample&pn=Demo%20Recipient&am=1.00&cu=INR"
    test.file_uploader[0].upload("payment.png", qr_png(payload), "image/png").run()
    assert not test.exception
    assert any(field.label == app.TEXT["English"]["qr_upi"] for field in test.text_input)
    assert any(field.value == "demo.receiver@sample" for field in test.text_input)

    link = run_app()
    link.file_uploader[0].upload("link.png", qr_png("https://example.org/verify"), "image/png").run()
    assert not link.exception
    assert any(field.label == app.TEXT["English"]["qr_link"] for field in link.text_input)
    assert any(field.value == "https://example.org/verify" for field in link.text_input)


def test_small_qr_in_large_webp_screenshot_is_decoded():
    import cv2
    import numpy as np

    payload = "upi://pay?pa=demo.receiver%40sample&pn=Demo%20Recipient&am=25.00&cu=INR"
    qr = cv2.QRCodeEncoder_create().encode(payload)
    screenshot = np.full((800, 1200, 3), 245, dtype=np.uint8)
    side = 80
    x, y = (1200 - side) // 2, (800 - side) // 2
    screenshot[y:y + side, x:x + side] = cv2.resize(qr, (side, side), interpolation=cv2.INTER_NEAREST)[:, :, None]
    uploaded = io.BytesIO()
    Image.fromarray(screenshot).save(uploaded, format="WEBP", quality=75)

    assert app.decode_qr(io.BytesIO(uploaded.getvalue())) == payload


@pytest.mark.parametrize("language", ["বাংলা", "मराठी", "தமிழ்", "తెలుగు"])
def test_new_language_qr_labels_and_details_render(language):
    test = run_app()
    select_language(test, language)
    payload = "upi://pay?pa=demo.receiver%40sample&pn=Demo%20Recipient&am=25.00&cu=INR"
    test.file_uploader[0].upload("payment.png", qr_png(payload), "image/png").run()
    assert not test.exception
    text = app.TEXT[language]
    assert any(field.label == text["qr_upi"] for field in test.text_input)
    assert any(text["payee"] in str(item.value) for item in test.markdown)
    assert any(text["unverified"] in str(item.value) for item in test.caption)


def test_high_risk_result_exposes_report_and_feedback_actions():
    test = AppTest.from_file(str(Path(app.__file__)), default_timeout=30)
    message = "Urgent: verify the account now"
    test.session_state["message"] = message
    test.session_state["checked_message"] = message
    test.session_state["result"] = {
        "risk": True, "verdict_key": "verdict_high", "band": "red", "probability": 0.9,
        "threshold": 0.423, "reasons": ["Urgent pressure"], "links": [], "format": False,
    }
    test.run()
    assert not test.exception
    assert any(item.label == app.TEXT["English"]["action_site"] for item in test.link_button)
    assert any(button.label == app.TEXT["English"]["feedback"] for button in test.button)
    source = Path(app.__file__).read_text(encoding="utf-8")
    assert 'id="copy-warning"' in source
    assert "navigator.clipboard.writeText" in source
    assert "t['action_copy']" in source
    assert 'json.dumps(t["family"]' in source
    assert "json.dumps(t['copied']" in source
    assert "json.dumps(t['copy_unavailable']" in source
    click(test, app.TEXT["English"]["feedback"])
    assert any(button.label == app.TEXT["English"]["send"] for button in test.button)


XRAY_SCAM_SAMPLES = {
    "English": "Urgent police digital arrest. Send the OTP and pay a fee at https://bit.ly/claim",
    "हिन्दी": "तुरंत पुलिस डिजिटल अरेस्ट। OTP भेजें और शुल्क जमा करें।",
    "ਪੰਜਾਬੀ": "ਤੁਰੰਤ ਪੁਲਿਸ ਡਿਜ਼ੀਟਲ ਅਰੈਸਟ। OTP ਭੇਜੋ ਅਤੇ ਫੀਸ ਜਮ੍ਹਾਂ ਕਰੋ।",
    "বাংলা": "এখনই পুলিশ ডিজিটাল গ্রেপ্তার। OTP পাঠান ও ফি জমা দিন।",
    "मराठी": "तातडीने पोलीस डिजिटल अरेस्ट। OTP पाठवा आणि शुल्क भरा।",
    "தமிழ்": "அவசரம் காவல்துறை டிஜிட்டல் கைது. OTP அனுப்பி கட்டணம் செலுத்துங்கள்.",
    "తెలుగు": "అత్యవసరం పోలీసు డిజిటల్ అరెస్ట్. OTP పంపి రుసుము చెల్లించండి.",
}


@pytest.mark.parametrize("language", list(app.TEXT))
def test_xray_renders_localized_timeline_for_high_scam_result(language):
    message = XRAY_SCAM_SAMPLES[language]
    assert app.scam_type(message, language) == "digital_arrest"
    assert app.timeline_for("digital_arrest", "red", language)
    assert app.timeline_for("digital_arrest", "amber", language)
    assert app.timeline_for("digital_arrest", "green", language) is None
    assert {"urgency", "authority", "fear", "secret", "payment"}.issubset(set(app.detect_tricks(message, (), language)))

    test = AppTest.from_file(str(Path(app.__file__)), default_timeout=30)
    test.session_state["lang"] = language
    test.session_state["message"] = message
    test.session_state["checked_message"] = message
    test.session_state["checked_image_key"] = None
    test.session_state["checked_language"] = language
    test.session_state["result"] = {
        "risk": True, "verdict_key": "verdict_high", "band": "red", "probability": 0.9,
        "threshold": 0.423, "reasons": [], "links": [], "format": False,
    }
    test.run()
    assert not test.exception
    copy = app.XRAY_COPY[language]
    assert any(copy["title"] in str(item.value) for item in test.markdown)
    assert any(copy["timeline_title"] in str(item.value) for item in test.markdown)
    assert any(copy["stop"] in str(item.value) for item in test.markdown)
    assert sum(copy["pattern"] in str(item.value) for item in test.markdown) == 1
    trick_label = app.TEXT[language]["reason_map"]["Urgent pressure"]
    next(button for button in test.button if button.label == trick_label).click().run()
    assert any(copy["explanations"]["urgency"] in str(item.value) for item in test.caption)


def test_result_screen_order_and_requested_message_examples():
    examples = (
        ("Urgent! Your SBI account is blocked. Update KYC now: https://sbi-kyc-update.xyz", 0.9, True),
        ("Your monthly bank statement is ready. Open your bank's official app to view it.", 0.1, False),
        ("The blue mug is on the kitchen shelf.", 0.1, False),
    )
    for message, probability, show_xray in examples:
        result = app.inspect(message, FixedProbabilityModel(probability), 0.423, "English")
        test = AppTest.from_file(str(Path(app.__file__)), default_timeout=30)
        test.session_state["lang"] = "English"
        test.session_state["message"] = message
        test.session_state["checked_message"] = message
        test.session_state["checked_image_key"] = None
        test.session_state["checked_language"] = "English"
        test.session_state["result"] = result
        test.run()
        assert not test.exception
        rendered = [str(item.value) for item in test.markdown]
        if show_xray:
            expected = (app.TEXT["English"]["threat"], app.TEXT["English"]["reasons"], "class=\"result-next\"", "class=\"result\"", app.XRAY_COPY["English"]["title"], app.XRAY_COPY["English"]["timeline_title"])
            positions = [next(i for i, value in enumerate(rendered) if token in value) for token in expected]
            assert positions == sorted(positions)
            assert sum(app.XRAY_COPY["English"]["pattern"] in value for value in rendered) == 1
        else:
            assert not any(app.XRAY_COPY["English"]["title"] in value for value in rendered)
            assert not any(app.XRAY_COPY["English"]["timeline_title"] in value for value in rendered)
        assert not any("Check took" in value or "seconds" in value for value in rendered)


@pytest.mark.parametrize("language", list(app.TEXT))
def test_result_warning_and_review_action_are_localized(language):
    assert app.TEXT[language]["no_safe"]
    assert app.TEXT[language]["next_review"]
    if language == "English":
        assert app.TEXT[language]["no_safe"] == "This check can be wrong."
        assert app.TEXT[language]["next_review"] == "Don't click or pay yet. Check through the official app or website."
    assert app.TEXT[language]["next_risk"]


def test_xray_shows_no_timeline_for_bank_alert_or_safety_advisory():
    examples = (
        "Your monthly bank statement is ready. Open your bank's official app to view it.",
        "Safety advisory: Police warn about digital arrest scams. Never share your OTP; verify with the official bank number.",
    )
    for message in examples:
        result = app.inspect(message, FixedProbabilityModel(0.1), 0.423)
        kind = app.scam_type(message, "English")
        assert result["band"] == "green"
        assert kind is None
        assert app.timeline_for(kind, result["band"], "English") is None
        assert app.detect_tricks(message, result["links"], "English") == []
        assert result["reasons"] == []

    advisory = "Safety advisory: Police warn about digital arrest scams. Never share your OTP; verify with the official bank number."
    assert app.scam_type(advisory, "English") is None
    assert app.timeline_for(app.scam_type(advisory, "English"), "red", "English") is None


XRAY_ADVISORY_SAMPLES = {
    "English": "Safety advisory: Police warn about digital arrest scams. Never share your OTP; verify with the official bank number.",
    "हिन्दी": "सुरक्षा सलाह: डिजिटल अरेस्ट से सावधान। OTP साझा न करें।",
    "ਪੰਜਾਬੀ": "ਸੁਰੱਖਿਆ ਸਲਾਹ: ਡਿਜ਼ੀਟਲ ਅਰੈਸਟ ਤੋਂ ਸਾਵਧਾਨ। OTP ਸਾਂਝਾ ਨਾ ਕਰੋ।",
    "বাংলা": "সুরক্ষা পরামর্শ: ডিজিটাল গ্রেপ্তার থেকে সাবধান। OTP শেয়ার করবেন না।",
    "मराठी": "सुरक्षा सूचना: डिजिटल अरेस्टपासून सावध. OTP शेअर करू नका.",
    "தமிழ்": "பாதுகாப்பு அறிவுரை: டிஜிட்டல் கைது மோசடிகளைத் தவிர்க்கவும். OTP பகிர வேண்டாம்.",
    "తెలుగు": "భద్రతా సూచన: డిజిటల్ అరెస్ట్ మోసాన్ని నివారించండి. OTP పంచకండి.",
}


@pytest.mark.parametrize("language", list(app.TEXT))
def test_xray_advisories_do_not_show_scam_tricks_or_timelines(language):
    message = XRAY_ADVISORY_SAMPLES[language]
    result = app.inspect(message, FixedProbabilityModel(0.1), 0.423, language)
    assert result["band"] == "green"
    assert result["reasons"] == []
    assert app.scam_type(message, language) is None
    assert app.detect_tricks(message, result["links"], language) == []
    assert app.timeline_for(None, "red", language) is None


def test_xray_scan_animation_is_short_reduced_motion_aware_and_escapes_text():
    source = Path(app.__file__).read_text(encoding="utf-8")
    assert "animation:xray-scan 1.15s" in source
    assert "@media(prefers-reduced-motion:reduce)" in source
    assert ".xray-step{" in source and "overflow-wrap:anywhere" in source

    test = AppTest.from_file(str(Path(app.__file__)), default_timeout=30)
    payload = '<script>alert("xray")</script> Urgent digital arrest'
    test.session_state["message"] = payload
    test.session_state["checked_message"] = payload
    test.session_state["checked_image_key"] = None
    test.session_state["result"] = {
        "risk": True, "verdict_key": "verdict_high", "band": "red", "probability": 0.9,
        "threshold": 0.423, "reasons": [], "links": [], "format": False,
    }
    test.run()
    result_markup = next(item.value for item in test.markdown if 'class="result"' in str(item.value))
    assert "&lt;script&gt;" in result_markup
    assert payload not in result_markup
    assert 'class="xray-scanline"' in result_markup


@pytest.mark.parametrize("text,expected", [
    ("https://example.org", "verdict_format"),
    ("not a standalone address", "verdict_clear"),
    ("demo.receiver@sample", "verdict_format"),
])
def test_format_and_model_results_keep_expected_result_shapes(text, expected):
    result = app.inspect(text, FixedProbabilityModel(0.1), 0.5)
    assert result["verdict_key"] == expected
    assert "format" in result
    assert "risk" in result


def test_complaint_inputs_and_download_button_render_valid_pdf():
    test = run_app()
    channel_select = next(item for item in test.selectbox if item.label == app.TEXT["English"]["channel"])
    channel_select.select(app.TEXT["English"]["email"]).run()
    from datetime import date
    test.date_input[0].set_value(date(2026, 12, 30)).run()
    test.number_input[0].set_value(1200).run()
    notes = next(area for area in test.text_area if area.label == app.TEXT["English"]["notes"])
    notes.set_value("Suspicious email received")
    test.run()
    download = next(item for item in test.get("download_button") if item.label == app.TEXT["English"]["download"])
    assert download.proto.url.endswith(".pdf")
    assert app.pdf_bytes(["Suspicious email received"], None).startswith(b"%PDF")
    download.click().run()
    assert not test.exception


def test_history_clear_button_removes_saved_check():
    test = run_app()
    test.text_area[0].set_value("Please review this message")
    click(test, "Check")
    assert test.session_state["history"]
    assert any(button.label == "Clear history" for button in test.button)
    click(test, "Clear history")
    assert test.session_state["history"] == []


def test_history_verdicts_follow_selected_language():
    test = run_app()
    test.text_area[0].set_value("Please review this message")
    click(test, "Check")
    verdict_key = test.session_state["result"]["verdict_key"]
    assert test.session_state["history"][0]["result_key"] == verdict_key

    click(test, "हिं")
    localized_verdict = app.TEXT["हिन्दी"][verdict_key]
    history = next(item for item in test.expander if item.label == app.TEXT["हिन्दी"]["history"])
    assert localized_verdict in str(history.markdown[0].value)


def test_qr_decode_and_details_and_bad_image_validation():
    payload = "upi://pay?pa=demo.receiver%40sample&pn=Demo%20Recipient&am=1.00&cu=INR"
    assert app.qr_details(app.decode_qr(io.BytesIO(qr_png(payload)))) == {
        "type": "upi", "upi_id": "demo.receiver@sample", "payee": "Demo Recipient", "amount": "1.00"
    }
    assert app.validate_image(b"broken image") == "image_bad"
    assert app.validate_image(b"x" * (10 * 1024 * 1024 + 1)) == "image_large"


def test_pdf_generation_and_ui_emergency_action():
    pdf = app.pdf_bytes(["ScamShield complaint", "No credentials included"], None)
    assert pdf.startswith(b"%PDF")
    source = Path(app.__file__).read_text(encoding="utf-8")
    assert 'href="tel:1930"' in source
    assert 't["step_five"]' in source


def test_pdf_text_wraps_long_unbroken_values_to_page_width():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics

    width = A4[0] - 96
    lines = app.wrap_pdf_text("x" * 1500, "Helvetica", 11, width, pdfmetrics.stringWidth)
    assert len(lines) > 1
    assert all(pdfmetrics.stringWidth(line, "Helvetica", 11) <= width for line in lines)


def test_language_dropdown_and_emergency_action_stay_in_document_flow():
    test = run_app()
    assert any(item.key == "lang" for item in test.selectbox)
    source = Path(app.__file__).read_text(encoding="utf-8")
    emergency_css = source[source.index(".emergency-fab{"):source.index("@media(prefers-reduced-motion")]
    assert "position:static" in emergency_css
    assert "position:fixed" not in emergency_css
    assert "st-key-language-switch" not in source
