from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFilter
from streamlit.testing.v1 import AppTest

import app
from golden_hour import conflicts, elapsed_since_payment, evidence_pdf, extract_fields
from golden_hour_copy import GOLDEN_HOUR_COPY


def image_bytes(color="white", size=(120, 80)):
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def run_app():
    return AppTest.from_file(str(Path(app.__file__)), default_timeout=30).run()


def test_golden_hour_copy_has_all_fields_in_every_app_language():
    assert set(GOLDEN_HOUR_COPY) == set(app.TEXT)
    for copy in GOLDEN_HOUR_COPY.values():
        assert set(copy["fields"]) == {"amount", "date", "time", "transaction_id", "upi_id", "phone"}
        assert len(copy["checklist_items"]) == 5
        assert copy["nav"] and copy["back"] and copy["call_first"] and copy["delete"]
    assert all(app.NAV_TEXT[language]["golden"] == copy["nav"] for language, copy in GOLDEN_HOUR_COPY.items())


def test_extract_fields_from_made_up_receipt_and_chat_sample():
    sample = "Paid Rs. 1,250.50\nDate: 2026-12-30 Time: 14:05\nUTR: ABCD1234567890\nPayee: payee@okbank\nPhone: +91 9876543210"
    result = extract_fields(sample)
    assert result["amount"] == ["Rs. 1,250.50"]
    assert result["date"] == ["2026-12-30"]
    assert result["time"] == ["14:05"]
    assert result["transaction_id"] == ["ABCD1234567890"]
    assert result["upi_id"] == ["payee@okbank"]
    assert result["phone"] == ["+91 9876543210"]


def test_blurry_and_unrelated_ocr_samples_do_not_invent_values():
    blurry_ocr = "P@id R$ 1,2?0\nD@te 2026-1?-30\nUTR: abcd"
    unrelated_ocr = "Your weekly weather summary is ready. Have a nice day!"
    for sample in (blurry_ocr, unrelated_ocr):
        result = extract_fields(sample)
        assert all(values == [] for values in result.values())


def test_blurry_and_unrelated_made_up_images_leave_every_field_unconfirmed(monkeypatch):
    def sample_image(text, blur=0):
        image = Image.new("RGB", (640, 220), "white")
        ImageDraw.Draw(image).text((20, 80), text, fill="black")
        if blur:
            image = image.filter(ImageFilter.GaussianBlur(blur))
        output = BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()

    blurry = sample_image("Paid Rs. 1,2?0 UTR ABCD", 5)
    unrelated = sample_image("Weekly weather report ready")
    outputs = iter(("P@id R$ 1,2?0 UTR: abcd", "Your weekly weather summary is ready."))
    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")
    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=lambda *_args, **_kwargs: next(outputs)))

    test = run_app()
    next(button for button in test.button if button.label == GOLDEN_HOUR_COPY["English"]["already_paid"]).click().run()
    test.file_uploader[0].upload("blurry-receipt.png", blurry, "image/png").upload("unrelated.png", unrelated, "image/png").run()
    for widget in test.checkbox:
        if widget.key and widget.key.endswith("_confirmed"):
            assert widget.value is False
    assert sum(1 for caption in test.caption if GOLDEN_HOUR_COPY["English"]["none_found"] in str(caption.value)) >= 2


def test_conflicts_and_elapsed_time_use_confirmed_values_only():
    rows = [
        {"confirmed": {"amount": ["₹1,200"], "date": ["2026-12-30"], "time": ["14:05"]}},
        {"confirmed": {"amount": ["₹1,250"], "date": ["2026-12-30"], "time": ["14:20"]}},
    ]
    assert conflicts(rows) == {"amount", "time"}
    now = datetime(2026, 12, 30, 15, 0, tzinfo=ZoneInfo("Asia/Kolkata"))
    assert elapsed_since_payment(rows, now) == {
        "hours": 0, "minutes": 55, "paid_at": datetime(2026, 12, 30, 14, 5, tzinfo=ZoneInfo("Asia/Kolkata"))
    }
    assert elapsed_since_payment([{"confirmed": {"date": ["2026-12-30"]}}], now) is None


def test_evidence_pdf_is_created_in_memory_with_original_image():
    data = image_bytes()
    pdf = evidence_pdf([{"name": "made-up receipt.png", "bytes": data, "confirmed": {"amount": ["Rs. 1,250.50"]}}], "Golden Hour")
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > len(data) / 2


def test_evidence_pdf_paginates_long_confirmed_values_without_overflow():
    values = [f"{index:04d}-" + "X" * 90 for index in range(80)]
    pdf = evidence_pdf([{"name": "synthetic long receipt.png", "bytes": image_bytes(), "confirmed": {"transaction_id": values}}], "Golden Hour")
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) >= 2


def test_golden_hour_opens_with_call_actions_before_upload_controls():
    test = run_app()
    label = GOLDEN_HOUR_COPY["English"]["already_paid"]
    next(button for button in test.button if button.label == label).click().run()
    assert not test.exception
    assert any(link.label == GOLDEN_HOUR_COPY["English"]["call_1930"] for link in test.link_button)
    assert any(GOLDEN_HOUR_COPY["English"]["call_first"] in str(item.value) for item in test.error)
    assert test.file_uploader[0].label == GOLDEN_HOUR_COPY["English"]["upload"]
    assert not test.text_input


def test_golden_hour_confirms_extracted_values_and_delete_clears_session(monkeypatch):
    image = image_bytes()
    ocr_text = "Paid Rs. 1,250.50\nDate: 2026-12-30 Time: 14:05\nUTR: ABCD1234567890\nPayee: payee@okbank\nPhone: +91 9876543210"
    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")
    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=lambda *_args, **_kwargs: ocr_text))

    test = run_app()
    next(button for button in test.button if button.label == GOLDEN_HOUR_COPY["English"]["already_paid"]).click().run()
    test.file_uploader[0].upload("receipt.png", image, "image/png").run()
    image_key = app.hashlib.sha256(image).hexdigest()[:20]
    assert test.session_state[f"golden_ocr_{image_key}_English"]["fields"]["transaction_id"] == ["ABCD1234567890"]
    assert test.session_state[f"golden_{image_key}_amount_0_confirmed"] is False

    for field in ("amount", "date", "time", "transaction_id", "upi_id", "phone"):
        checkbox_key = f"golden_{image_key}_{field}_0_confirmed"
        next(widget for widget in test.checkbox if widget.key == checkbox_key).check().run()
    assert any(button.label == GOLDEN_HOUR_COPY["English"]["evidence_pdf"] for button in test.download_button)
    assert any("Time since confirmed payment" in str(item.value) for item in test.info)

    next(button for button in test.button if button.label == GOLDEN_HOUR_COPY["English"]["delete"]).click().run()
    assert f"golden_ocr_{image_key}_English" not in test.session_state
    assert any(GOLDEN_HOUR_COPY["English"]["deleted"] in str(item.value) for item in test.success)


def test_golden_hour_does_not_log_ocr_errors_or_write_feedback(monkeypatch):
    image = image_bytes()
    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")
    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(image_to_string=lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("synthetic failure"))))
    calls = []
    monkeypatch.setattr(app.logging, "exception", lambda *args, **kwargs: calls.append((args, kwargs)))

    test = run_app()
    next(button for button in test.button if button.label == GOLDEN_HOUR_COPY["English"]["already_paid"]).click().run()
    test.file_uploader[0].upload("private-made-up.png", image, "image/png").run()
    assert calls == []
    assert any(GOLDEN_HOUR_COPY["English"]["ocr_error"] in str(item.value) for item in test.caption)
    assert "history" not in test.session_state
    assert "feedback" not in test.session_state


def test_golden_hour_accepts_multiple_sources_and_flags_confirmed_conflicts(monkeypatch):
    red_image = image_bytes("red")
    blue_image = image_bytes("blue")
    samples = {
        (255, 0, 0): "Amount: Rs. 1,200\nDate: 2026-12-30 Time: 14:05",
        (0, 0, 255): "Amount: Rs. 1,250\nDate: 2026-12-30 Time: 14:20",
    }
    monkeypatch.setattr(app.shutil, "which", lambda _name: "tesseract")
    monkeypatch.setitem(sys.modules, "pytesseract", SimpleNamespace(
        image_to_string=lambda image, **_kwargs: samples[image.convert("RGB").getpixel((0, 0))]
    ))
    test = run_app()
    next(button for button in test.button if button.label == GOLDEN_HOUR_COPY["English"]["already_paid"]).click().run()
    uploader = test.file_uploader[0]
    uploader.upload("receipt-one.png", red_image, "image/png").upload("bank-message.png", blue_image, "image/png").run()
    keys = [app.hashlib.sha256(image).hexdigest()[:20] for image in (red_image, blue_image)]
    assert all(f"golden_ocr_{key}_English" in test.session_state for key in keys)

    for key in keys:
        for field in ("amount", "time"):
            widget_key = f"golden_{key}_{field}_0_confirmed"
            next(widget for widget in test.checkbox if widget.key == widget_key).check().run()
    assert any(GOLDEN_HOUR_COPY["English"]["conflict_amount"] in str(item.value) for item in test.warning)
    assert any(GOLDEN_HOUR_COPY["English"]["conflict_time"] in str(item.value) for item in test.warning)
