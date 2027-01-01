"""Session-local evidence extraction helpers for Golden Hour."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
import io
import re
import unicodedata
from zoneinfo import ZoneInfo

from PIL import Image


FIELD_PATTERNS = {
    "amount": (
        re.compile(r"(?:₹|\bRs\.?\s*|\bINR\s*)(\d[\d,]*(?:\.\d{1,2})?)", re.I),
        re.compile(r"\b(?:amount|amt|debited|credited|paid|transfer(?:red)?)\s*(?:of|[:=-])\s*(?:₹|Rs\.?\s*|INR\s*)?(\d[\d,]*(?:\.\d{1,2})?)", re.I),
    ),
    "date": (re.compile(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"),),
    "time": (re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?:\s*[AP]M)?\b", re.I),),
    "transaction_id": (re.compile(r"\b(?:UTR|RRN|transaction\s*(?:ID|number|no\.?|#)|txn\s*(?:ID|number|no\.?|#)|reference\s*(?:ID|number|no\.?|#))\s*[:#=-]?\s*([A-Z0-9][A-Z0-9-]{5,29})\b", re.I),),
    "upi_id": (re.compile(r"(?<![\w.+-])[A-Z0-9][A-Z0-9._-]{1,63}@[A-Z][A-Z0-9.-]{1,62}\b", re.I),),
    "phone": (re.compile(r"(?<![\w@])(?:\+?91[\s-]?)?[6-9]\d(?:[\s-]?\d){8}(?!\d)"),),
}


def extract_fields(text):
    """Return only literal pattern matches. Missing fields stay empty."""
    source = str(text or "")
    extracted = {}
    for field, patterns in FIELD_PATTERNS.items():
        values = []
        seen = set()
        for pattern in patterns:
            for match in pattern.finditer(source):
                value = (match.group(0) if field == "amount" and pattern is patterns[0] else match.group(1) if match.lastindex else match.group(0)).strip()
                key = _amount_key(value) if field == "amount" else re.sub(r"\s+", " ", value).casefold()
                if key is None:
                    key = re.sub(r"\s+", " ", value).casefold()
                if key and key not in seen:
                    seen.add(key)
                    values.append(value)
        extracted[field] = values
    return extracted


def _amount_key(value):
    cleaned = re.sub(r"[^\d.]", "", str(value))
    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


def _time_key(value):
    value = re.sub(r"\s+", " ", str(value).strip().upper())
    for pattern in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M:%S %p"):
        try:
            return datetime.strptime(value, pattern).time().replace(second=0, microsecond=0)
        except ValueError:
            pass
    return None


def conflicts(records):
    """Return human-readable conflict field codes for confirmed evidence only."""
    amounts = {_amount_key(value) for row in records for value in row.get("confirmed", {}).get("amount", [])}
    amounts.discard(None)
    times = {_time_key(value) for row in records for value in row.get("confirmed", {}).get("time", [])}
    times.discard(None)
    return {"amount" for _ in [0] if len(amounts) > 1} | {"time" for _ in [0] if len(times) > 1}


def elapsed_since_payment(records, now=None):
    """Return elapsed duration only when one source has confirmed, parseable date and time."""
    now = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    date_formats = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y")
    for row in records:
        dates = row.get("confirmed", {}).get("date", [])
        times = row.get("confirmed", {}).get("time", [])
        for date_value in dates:
            parsed_date = None
            for pattern in date_formats:
                try:
                    parsed_date = datetime.strptime(date_value.strip(), pattern).date()
                    break
                except ValueError:
                    pass
            if parsed_date is None:
                continue
            for time_value in times:
                parsed_time = _time_key(time_value)
                if parsed_time is None:
                    continue
                paid_at = datetime.combine(parsed_date, parsed_time, tzinfo=now.tzinfo)
                seconds = int((now - paid_at).total_seconds())
                if seconds < 0:
                    return None
                hours, remainder = divmod(seconds, 3600)
                minutes = remainder // 60
                return {"hours": hours, "minutes": minutes, "paid_at": paid_at}
    return None


def confirmed_timestamp(row):
    """Parse one source's confirmed date and time for timeline ordering."""
    date_formats = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y")
    for date_value in row.get("confirmed", {}).get("date", []):
        parsed_date = None
        for pattern in date_formats:
            try:
                parsed_date = datetime.strptime(date_value.strip(), pattern).date()
                break
            except ValueError:
                pass
        if parsed_date is None:
            continue
        for time_value in row.get("confirmed", {}).get("time", []):
            parsed_time = _time_key(time_value)
            if parsed_time is not None:
                return datetime.combine(parsed_date, parsed_time)
    return None


def evidence_pdf(records, title, font_path=None):
    """Build a PDF in memory; do not write evidence files to disk."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    output = io.BytesIO()
    doc = canvas.Canvas(output, pagesize=A4)
    font = "Helvetica"
    shaped = False
    if font_path:
        font = "GoldenHourEvidence"
        if font not in pdfmetrics.getRegisteredFontNames():
            options = {"subfontIndex": 0} if str(font_path).lower().endswith(".ttc") else {}
            pdfmetrics.registerFont(TTFont(font, str(font_path), **options))
        shaped = True

    def draw_wrapped(text, x, y, max_width, size=10):
        doc.setFont(font, size)
        for paragraph in str(text).splitlines() or [""]:
            current = ""
            tokens = []
            for token in paragraph.split():
                clusters = []
                for char in token:
                    if clusters and (unicodedata.category(char).startswith("M") or char == "\u200d" or clusters[-1].endswith("\u200d")):
                        clusters[-1] += char
                    else:
                        clusters.append(char)
                fragment = ""
                for cluster in clusters:
                    candidate = fragment + cluster
                    if fragment and pdfmetrics.stringWidth(candidate, font, size) > max_width:
                        tokens.append(fragment)
                        fragment = cluster
                    else:
                        fragment = candidate
                if fragment:
                    tokens.append(fragment)
            for token in tokens:
                candidate = f"{current} {token}" if current else token
                if current and pdfmetrics.stringWidth(candidate, font, size) > max_width:
                    if y < 55:
                        doc.showPage()
                        y = 800
                        doc.setFont(font, size)
                    doc.drawString(x, y, current, direction="LTR", shaping=shaped)
                    y -= size + 4
                    current = token
                else:
                    current = candidate
            if y < 55:
                doc.showPage()
                y = 800
                doc.setFont(font, size)
            doc.drawString(x, y, current, direction="LTR", shaping=shaped)
            y -= size + 5
        return y

    doc.setTitle(title)
    for index, row in enumerate(records):
        if index:
            doc.showPage()
        y = 800
        y = draw_wrapped(title, 42, y, A4[0] - 84, 15) - 5
        y = draw_wrapped(row.get("name", "Evidence image"), 42, y, A4[0] - 84, 10) - 3
        for field, values in row.get("confirmed", {}).items():
            for value in values:
                y = draw_wrapped(f"{field.replace('_', ' ').title()}: {value}", 42, y, A4[0] - 84, 10)
        if row.get("bytes"):
            if y < 240:
                doc.showPage()
                y = 800
                y = draw_wrapped(title, 42, y, A4[0] - 84, 15) - 5
                y = draw_wrapped(row.get("name", "Evidence image"), 42, y, A4[0] - 84, 10) - 3
            image = Image.open(io.BytesIO(row["bytes"]))
            image.thumbnail((1500, 1700))
            reader = ImageReader(image.copy())
            image_width, image_height = reader.getSize()
            available_height = max(150, y - 55)
            scale = min((A4[0] - 84) / image_width, available_height / image_height)
            width, height = image_width * scale, image_height * scale
            doc.drawImage(reader, (A4[0] - width) / 2, max(42, y - height), width=width, height=height, preserveAspectRatio=True, mask="auto")
    doc.save()
    return output.getvalue()
