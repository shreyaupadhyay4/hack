from io import BytesIO
from pathlib import Path
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

import app
from money_direction_copy import MONEY_DIRECTION_COPY


UPI_LINK = "upi://pay?pa=merchant%40okaxis&pn=Shop+Name&am=250.00&cu=INR"


def run_app():
    return AppTest.from_file(str(Path(app.__file__)), default_timeout=30).run()


def enter_upi_link(test, link=UPI_LINK):
    test.text_area[0].set_value(link).run()
    return test


def payment_question(test, language="English"):
    label = MONEY_DIRECTION_COPY[language]["question"]
    assert any(label == item.value for item in test.subheader)
    return label


def choose_direction(test, choice, language="English"):
    copy = MONEY_DIRECTION_COPY[language]
    key = next(widget.key for widget in test.button if widget.label == copy[choice])
    return next(widget for widget in test.button if widget.key == key).click().run()


def png_bytes():
    output = BytesIO()
    Image.new("RGB", (120, 80), "white").save(output, format="PNG")
    return output.getvalue()


def qr_png(payload):
    import cv2

    image = cv2.QRCodeEncoder_create().encode(payload)
    ok, encoded = cv2.imencode(".png", image)
    assert ok
    return encoded.tobytes()


def test_money_direction_copy_covers_every_app_language_without_missing_labels():
    required = {"question", "receive", "pay", "unsure", "stop", "payee", "amount", "amount_missing", "name_unverified", "verify_payee", "confirm_amount", "confirm_payee", "amount_unconfirmed", "already_paid", "app_note", "scan_title", "scan_subtitle", "scan_upload", "flow_you", "flow_summary", "stop_heading", "trust_button", "trust_message"}
    assert set(MONEY_DIRECTION_COPY) == set(app.TEXT)
    assert all(set(copy) == required for copy in MONEY_DIRECTION_COPY.values())
    assert all(MONEY_DIRECTION_COPY[language]["stop"] for language in app.TEXT)


def test_only_explicit_upi_payment_payloads_trigger_direction_check():
    assert app.upi_payment_details(UPI_LINK)["upi_id"] == "merchant@okaxis"
    web_upi = "https://payments.example/collect?pa=merchant%40okaxis&am=250"
    assert app.upi_payment_details(web_upi)["amount"] == "250"
    assert app.upi_payment_details("https://example.org/account") is None
    assert app.upi_payment_details("upi://pay?pa=not-valid&am=250") is None


@pytest.mark.parametrize("choice_key", ["receive", "pay", "unsure"])
def test_each_money_direction_choice_shows_the_correct_guidance(choice_key):
    test = enter_upi_link(run_app())
    copy = MONEY_DIRECTION_COPY["English"]
    payment_question(test)
    choose_direction(test, choice_key)
    assert not test.exception
    if choice_key in ("receive", "unsure"):
        assert any(copy["stop"] in str(item.value) and copy["stop_heading"] in str(item.value) for item in test.markdown)
        trust_link = next(link for link in test.link_button if link.label == copy["trust_button"])
        assert trust_link.url.startswith("https://wa.me/?text=")
        prepared_text = parse_qs(urlparse(trust_link.url).query)["text"][0]
        assert "merchant@okaxis" in prepared_text and "250.00" in prepared_text
        assert copy[choice_key] in prepared_text
        assert "money-flow-frozen" in "\n".join(str(item.value) for item in test.markdown)
    else:
        assert any("merchant@okaxis" in str(item.value) for item in test.code)
        assert any(copy["name_unverified"] in str(item.value) for item in test.warning)
        assert any(copy["verify_payee"] in str(item.value) for item in test.info)
        assert any(item.label == copy["confirm_payee"] for item in test.checkbox)
        assert any(item.label == copy["confirm_amount"] for item in test.checkbox)
        assert any('class="money-flow"' in str(item.value) for item in test.markdown)
        assert any("money-flow-coin" in str(item.value) for item in test.markdown)


def test_money_direction_is_translated_for_all_seven_languages():
    test = run_app()
    for language in app.TEXT:
        if test.session_state.get("lang") != language:
            next(widget for widget in test.selectbox if widget.key == "lang").select(language).run()
        test.text_area[0].set_value(UPI_LINK).run()
        copy = MONEY_DIRECTION_COPY[language]
        payment_question(test, language)
        assert all(any(widget.label == copy[key] for widget in test.button) for key in ("receive", "pay", "unsure"))
        choose_direction(test, "receive", language)
        assert any(copy["stop"] in str(item.value) for item in test.markdown)


def test_scan_card_is_prominent_and_reduced_motion_is_supported():
    test = run_app()
    copy = MONEY_DIRECTION_COPY["English"]
    assert test.file_uploader[0].label == copy["scan_upload"]
    assert any(copy["scan_title"] in str(item.value) for item in test.markdown)
    source = Path(app.__file__).read_text(encoding="utf-8")
    assert ".st-key-money_direction_choices .stButton button{min-height:3.5rem" in source
    assert "@media(prefers-reduced-motion:reduce)" in source
    assert ".money-flow-coin{animation:none!important;left:0!important}" in source


def test_qr_text_is_escaped_in_the_direction_animation():
    markup = app.money_direction_animation(
        {"upi_id": '<img src=x onerror=alert(1)>', "amount": '<script>send()</script>'},
        "English",
    )
    assert "<img src=x" not in markup
    assert "<script>send()" not in markup
    assert "&lt;img src=x onerror=alert(1)&gt;" in markup
    assert "&lt;script&gt;send()&lt;/script&gt;" in markup


def test_standard_web_link_does_not_show_money_direction():
    test = run_app()
    test.text_area[0].set_value("https://example.org/payment-info").run()
    assert not any(MONEY_DIRECTION_COPY["English"]["question"] in str(item.value) for item in test.markdown)


@pytest.mark.parametrize("payload", ["https://example.org/payment-info", "upi://pay?pa=not-valid&am=250"])
def test_normal_or_invalid_qr_payload_does_not_show_money_direction(payload):
    test = run_app()
    test.file_uploader[0].upload("made-up.png", qr_png(payload), "image/png").run()
    assert not test.exception
    assert not any(MONEY_DIRECTION_COPY["English"]["question"] in str(item.value) for item in test.markdown)


def test_qr_small_image_retry_respects_pixel_budget(monkeypatch):
    class TallImage:
        shape = (1, 20_000_000, 3)

    resized = []

    class Detector:
        def detectAndDecode(self, _image):
            return "", None, None

        def detect(self, _image):
            return False, None

    fake_cv2 = SimpleNamespace(
        IMREAD_COLOR=1,
        INTER_NEAREST=0,
        BORDER_CONSTANT=0,
        imdecode=lambda *_args: TallImage(),
        QRCodeDetector=Detector,
        resize=lambda *args, **kwargs: resized.append((args, kwargs)),
        copyMakeBorder=lambda image, *_args, **_kwargs: image,
    )
    fake_numpy = SimpleNamespace(uint8=1, frombuffer=lambda *_args, **_kwargs: b"")
    monkeypatch.setitem(sys.modules, "cv2", fake_cv2)
    monkeypatch.setitem(sys.modules, "numpy", fake_numpy)

    assert app.decode_qr(BytesIO(b"synthetic compressed image")) == ""
    assert resized == []


def test_upi_qr_shows_direction_question_and_handoff_keeps_source_image():
    image = qr_png(UPI_LINK)
    test = run_app()
    test.file_uploader[0].upload("upi-qr.png", image, "image/png").run()
    assert test.file_uploader[0].label == MONEY_DIRECTION_COPY["English"]["scan_upload"]
    payment_question(test)
    choose_direction(test, "unsure")
    assert any(MONEY_DIRECTION_COPY["English"]["stop"] in str(item.value) for item in test.markdown)
    next(button for button in test.button if button.key and button.key.startswith("money_direction_paid_")).click().run()
    carried = test.session_state["golden_prefill"]
    assert carried["upi_id"] == "merchant@okaxis"
    assert carried["amount"] == "250.00"
    assert carried["amount_confirmed"] is False
    assert carried["bytes"] == image
    next(button for button in test.button if button.label == app.GOLDEN_HOUR_COPY["English"]["delete"]).click().run()
    assert "golden_prefill" not in test.session_state
    assert "uploaded_screenshot" not in test.session_state
    assert "message" not in test.session_state


def test_image_without_qr_does_not_show_money_direction(monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda _name: None)
    test = run_app()
    test.file_uploader[0].upload("no-qr.png", png_bytes(), "image/png").run()
    assert not test.exception
    assert not any(MONEY_DIRECTION_COPY["English"]["question"] in str(item.value) for item in test.markdown)


def test_already_paid_handoff_carries_upi_and_unconfirmed_amount_to_golden_hour():
    test = enter_upi_link(run_app())
    copy = MONEY_DIRECTION_COPY["English"]
    payment_question(test)
    choose_direction(test, "pay")
    next(button for button in test.button if button.key and button.key.startswith("money_direction_paid_")).click().run()

    assert not test.exception
    carried = test.session_state["golden_prefill"]
    assert carried["upi_id"] == "merchant@okaxis"
    assert carried["amount"] == "250.00"
    assert carried["amount_confirmed"] is False
    confirmation_key = app.confirmation_widget_key("golden_prefill_amount_confirmed", "250.00")
    assert test.session_state[confirmation_key] is False
    assert any(copy["amount_unconfirmed"] in str(item.value) for item in test.caption)
    assert not any("250.00" in str(item.value) for item in test.code)

    next(widget for widget in test.checkbox if widget.key == confirmation_key).check().run()
    assert any("Amount: 250.00" in str(item.value) for item in test.code)


def test_editing_a_confirmed_amount_invalidates_confirmation_in_money_check_and_golden_hour():
    test = enter_upi_link(run_app())
    copy = MONEY_DIRECTION_COPY["English"]
    payment_question(test)
    choose_direction(test, "pay")
    initial_confirmation = next(widget for widget in test.checkbox if widget.label == copy["confirm_amount"])
    initial_confirmation.check().run()
    amount_key = next(widget.key for widget in test.text_input if widget.label == copy["amount"])
    next(widget for widget in test.text_input if widget.key == amount_key).set_value("275.00").run()
    updated_confirmation_key = app.confirmation_widget_key(
        initial_confirmation.key.rsplit("_", 1)[0], "275.00",
    )
    assert test.session_state[updated_confirmation_key] is False
    next(button for button in test.button if button.key and button.key.startswith("money_direction_paid_")).click().run()
    assert test.session_state["golden_prefill"]["amount_confirmed"] is False
    assert not any("Amount: 275.00" in str(item.value) for item in test.code)
    golden_confirmation = app.confirmation_widget_key("golden_prefill_amount_confirmed", "275.00")
    next(widget for widget in test.checkbox if widget.key == golden_confirmation).check().run()
    assert any("Amount: 275.00" in str(item.value) for item in test.code)

    next(widget for widget in test.text_input if widget.key == "golden_prefill_amount").set_value("900.00").run()
    current_confirmation_key = app.confirmation_widget_key("golden_prefill_amount_confirmed", "900.00")
    assert test.session_state[current_confirmation_key] is False
    assert not any("Amount: 900.00" in str(item.value) for item in test.code)
    assert any(copy["amount_unconfirmed"] in str(item.value) for item in test.caption)


def test_editing_confirmed_payee_in_golden_hour_requires_new_confirmation():
    test = enter_upi_link(run_app())
    copy = MONEY_DIRECTION_COPY["English"]
    payment_question(test)
    choose_direction(test, "pay")
    next(widget for widget in test.checkbox if widget.label == copy["confirm_payee"]).check().run()
    next(button for button in test.button if button.key and button.key.startswith("money_direction_paid_")).click().run()
    assert "merchant@okaxis" in "\n".join(str(item.value) for item in test.code)

    next(widget for widget in test.text_input if widget.key == "golden_prefill_upi_id").set_value("different@okaxis").run()
    changed_confirmation_key = app.confirmation_widget_key("golden_prefill_upi_confirmed", "different@okaxis")
    assert test.session_state[changed_confirmation_key] is False
    assert "different@okaxis" not in "\n".join(str(item.value) for item in test.code)
