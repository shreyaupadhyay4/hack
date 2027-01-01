import io
import json
import hashlib
import ipaddress
import logging
import math
import os
import time
import unicodedata
from difflib import SequenceMatcher
import re
import shutil
import html
from datetime import date, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import joblib
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image
from translations import CATALOGS
from feedback_copy import FEEDBACK_COPY
from feedback_store import save_feedback
from xray_content import XRAY_COPY, detect_scam_type, detect_tricks, is_safety_advisory, timeline_for
from adaption_page_content import ADAPTION_PAGE_COPY, EXAMPLES as ADAPTION_EXAMPLES
from golden_hour import confirmed_timestamp, conflicts as evidence_conflicts, elapsed_since_payment, evidence_pdf, extract_fields
from golden_hour_copy import GOLDEN_HOUR_COPY
from money_direction_copy import MONEY_DIRECTION_COPY

ROOT = Path(__file__).resolve().parent
MAX_MESSAGE_LENGTH = 5000

OCR_LANG = {"English": "eng", "हिन्दी": "eng+hin", "ਪੰਜਾਬੀ": "eng+pan", "বাংলা": "eng+ben", "मराठी": "eng+mar", "தமிழ்": "eng+tam", "తెలుగు": "eng+tel"}
SPEECH_LOCALES = {"English": "en", "हिन्दी": "hi", "ਪੰਜਾਬੀ": "pa", "বাংলা": "bn", "मराठी": "mr", "தமிழ்": "ta", "తెలుగు": "te"}

def pdf_font_candidates(language):
    fonts = {
        "English": [],
        "हिन्दी": ["NotoSansDevanagari-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
        "ਪੰਜਾਬੀ": ["NotoSansGurmukhi-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
        "বাংলা": ["NotoSansBengali-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
        "मराठी": ["NotoSansDevanagari-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
        "தமிழ்": ["NotoSansTamil-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
        "తెలుగు": ["NotoSansTelugu-Regular.ttf", "Nirmala.ttf", "Nirmala.ttc"],
    }
    return [path for name in fonts.get(language, []) for path in (Path("/usr/share/fonts/truetype/noto") / name, Path("C:/Windows/Fonts") / name)]

st.set_page_config(page_title="ScamShield", page_icon="🛡️", layout="centered", initial_sidebar_state="collapsed")

TEXT = {
    "English": {
        "placeholder": "Paste a message, link, phone number or UPI ID", "upload": "Add screenshot",
        "check": "Check", "language": "Language", "privacy": "Your checks stay in this session.",
        "verdict_high": "High risk", "verdict_review": "Check carefully", "verdict_clear": "No strong warning signs found",
        "verdict_format": "Format check only", "verdict_badformat": "Format looks invalid", "reasons": "Reasons",
        "verdict_unavailable": "Could not check this message", 
        "action_call": "Call 1930", "action_site": "Open cybercrime.gov.in", "action_copy": "Copy family warning",
        "complaint": "Make a complaint PDF", "feedback": "Wrong result?", "consent": "Save masked feedback in this session",
        "send": "Save feedback", "clear": "Clear history", "demo": "Demo", "edit": "Text from screenshot",
        "amount": "Amount lost (optional)", "notes": "What happened?", "date": "Date", "channel": "How were you contacted?",
        "download": "Download complaint PDF", "read_error": "Could not read this screenshot. You can type or paste its text below.",
        "ocr_missing": "Screenshot text reading is unavailable here. Type or paste the message below.",
        "privacy_note": "Avoid entering passwords or full payment details.", "only_format": "Only the format was checked. No reputation or ownership was verified.",
        "no_safe": "A check cannot confirm that something is safe.", "phone": "Phone", "sms": "SMS", "whatsapp": "WhatsApp", "email": "Email", "other": "Other",
        "feedback_saved": "Masked feedback saved for this session.", "family": "This message may be a scam. Please don’t click links, share codes, or send money. Verify with the official service first.",
        "history": "History", "feedback_options": ["Incorrect warning", "Missed a risk", "Other"], "copied": "Copied", "copy_unavailable": "Copy unavailable",
        "reason_map": {"Urgent pressure": "Urgent pressure", "Requests secret codes": "Requests secret codes", "Payment request": "Payment request", "Authority threat": "Authority threat", "Account verification": "Account verification", "Prize or job offer": "Prize or job offer", "Device access request": "Device access request", "Unusual or shortened link": "Unusual or shortened link", "Potential scam pattern": "Potential scam pattern", "Format only": "Format only"},
        "pdf_font_note": "Hindi and Punjabi PDF text needs an installed font.", "pdf_font_missing": "Could not create this PDF on this device.", "pdf_missing": "Could not create this PDF on this device.",
    },
    "हिन्दी": {
        "placeholder": "संदेश, लिंक, फ़ोन नंबर या UPI ID लिखें", "upload": "स्क्रीनशॉट जोड़ें", "check": "जाँचें", "language": "भाषा",
        "privacy": "आपकी जाँच इसी सत्र में रहती है।", "verdict_high": "ज़्यादा जोखिम", "verdict_review": "ध्यान से जाँचें",
        "verdict_clear": "कोई स्पष्ट चेतावनी नहीं मिली", "verdict_format": "केवल फ़ॉर्मैट की जाँच", "verdict_badformat": "फ़ॉर्मैट सही नहीं लगता",
        "verdict_unavailable": "इस संदेश की जाँच नहीं हो सकी",
        "reasons": "कारण", "action_call": "1930 पर कॉल करें", "action_site": "cybercrime.gov.in खोलें", "action_copy": "परिवार के लिए चेतावनी कॉपी करें",
        "complaint": "शिकायत PDF बनाएँ", "feedback": "नतीजा गलत है?", "consent": "छिपाए गए निजी विवरण वाली प्रतिक्रिया इस सत्र में रखें",
        "send": "प्रतिक्रिया सेव करें", "clear": "इतिहास मिटाएँ", "demo": "डेमो", "edit": "स्क्रीनशॉट से मिला टेक्स्ट",
        "amount": "नुकसान की राशि (वैकल्पिक)", "notes": "क्या हुआ?", "date": "तारीख", "channel": "संपर्क का तरीका",
        "download": "शिकायत PDF डाउनलोड करें", "read_error": "स्क्रीनशॉट पढ़ा नहीं जा सका। नीचे टेक्स्ट लिखें या पेस्ट करें।",
        "ocr_missing": "यहाँ स्क्रीनशॉट पढ़ना उपलब्ध नहीं है। नीचे टेक्स्ट लिखें या पेस्ट करें।", "privacy_note": "पासवर्ड या भुगतान की पूरी जानकारी न लिखें।",
        "only_format": "केवल फ़ॉर्मैट जाँचा गया। प्रतिष्ठा या मालिकाना सत्यापित नहीं हुआ।", "no_safe": "जाँच किसी चीज़ को सुरक्षित साबित नहीं कर सकती।",
        "phone": "फ़ोन", "sms": "SMS", "whatsapp": "WhatsApp", "email": "ईमेल", "other": "अन्य",
        "feedback_saved": "छिपाए गए विवरण वाली प्रतिक्रिया इस सत्र में सेव हुई।", "family": "यह संदेश धोखाधड़ी हो सकता है। लिंक न खोलें, कोड साझा न करें और पैसे न भेजें। पहले आधिकारिक सेवा से जाँचें।",
        "history": "इतिहास", "feedback_options": ["गलत चेतावनी", "जोखिम छूट गया", "अन्य"], "copied": "कॉपी हुआ", "copy_unavailable": "कॉपी उपलब्ध नहीं",
        "reason_map": {"Urgent pressure": "जल्दबाज़ी का दबाव", "Requests secret codes": "गुप्त कोड माँगता है", "Payment request": "भुगतान माँगता है", "Authority threat": "अधिकारी की धमकी", "Account verification": "खाते की पुष्टि", "Prize or job offer": "इनाम या नौकरी का प्रस्ताव", "Device access request": "डिवाइस का ऐक्सेस माँगता है", "Unusual or shortened link": "असामान्य या छोटा लिंक", "Potential scam pattern": "धोखाधड़ी का संकेत", "Format only": "केवल फ़ॉर्मैट"},
        "pdf_font_note": "हिंदी और पंजाबी PDF के लिए इस डिवाइस पर फ़ॉन्ट होना चाहिए।", "pdf_font_missing": "इस डिवाइस पर PDF नहीं बन सकी।", "pdf_missing": "इस डिवाइस पर PDF नहीं बन सकी।",
    },
    "ਪੰਜਾਬੀ": {
        "placeholder": "ਸੁਨੇਹਾ, ਲਿੰਕ, ਫ਼ੋਨ ਨੰਬਰ ਜਾਂ UPI ID ਲਿਖੋ", "upload": "ਸਕ੍ਰੀਨਸ਼ਾਟ ਜੋੜੋ", "check": "ਜਾਂਚੋ", "language": "ਭਾਸ਼ਾ",
        "privacy": "ਤੁਹਾਡੀਆਂ ਜਾਂਚਾਂ ਇਸ ਸੈਸ਼ਨ ਵਿੱਚ ਰਹਿੰਦੀਆਂ ਹਨ।", "verdict_high": "ਵੱਧ ਜੋਖਮ", "verdict_review": "ਧਿਆਨ ਨਾਲ ਜਾਂਚੋ",
        "verdict_clear": "ਕੋਈ ਸਪੱਸ਼ਟ ਚੇਤਾਵਨੀ ਨਹੀਂ ਮਿਲੀ", "verdict_format": "ਸਿਰਫ਼ ਫ਼ਾਰਮੈਟ ਦੀ ਜਾਂਚ", "verdict_badformat": "ਫ਼ਾਰਮੈਟ ਠੀਕ ਨਹੀਂ ਲੱਗਦਾ",
        "verdict_unavailable": "ਇਸ ਸੁਨੇਹੇ ਦੀ ਜਾਂਚ ਨਹੀਂ ਹੋ ਸਕੀ",
        "reasons": "ਕਾਰਨ", "action_call": "1930 'ਤੇ ਕਾਲ ਕਰੋ", "action_site": "cybercrime.gov.in ਖੋਲ੍ਹੋ", "action_copy": "ਪਰਿਵਾਰ ਲਈ ਚੇਤਾਵਨੀ ਕਾਪੀ ਕਰੋ",
        "complaint": "ਸ਼ਿਕਾਇਤ PDF ਬਣਾਓ", "feedback": "ਨਤੀਜਾ ਗਲਤ ਹੈ?", "consent": "ਢੱਕੀ ਹੋਈ ਜਾਣਕਾਰੀ ਵਾਲੀ ਫੀਡਬੈਕ ਇਸ ਸੈਸ਼ਨ ਵਿੱਚ ਰੱਖੋ",
        "send": "ਫੀਡਬੈਕ ਸੰਭਾਲੋ", "clear": "ਇਤਿਹਾਸ ਮਿਟਾਓ", "demo": "ਡੈਮੋ", "edit": "ਸਕ੍ਰੀਨਸ਼ਾਟ ਤੋਂ ਮਿਲਿਆ ਲਿਖਤ",
        "amount": "ਨੁਕਸਾਨ ਦੀ ਰਕਮ (ਚੋਣਵੀਂ)", "notes": "ਕੀ ਹੋਇਆ?", "date": "ਤਾਰੀਖ", "channel": "ਸੰਪਰਕ ਦਾ ਤਰੀਕਾ",
        "download": "ਸ਼ਿਕਾਇਤ PDF ਡਾਊਨਲੋਡ ਕਰੋ", "read_error": "ਸਕ੍ਰੀਨਸ਼ਾਟ ਪੜ੍ਹਿਆ ਨਹੀਂ ਜਾ ਸਕਿਆ। ਹੇਠਾਂ ਲਿਖਤ ਟਾਈਪ ਜਾਂ ਪੇਸਟ ਕਰੋ।",
        "ocr_missing": "ਇੱਥੇ ਸਕ੍ਰੀਨਸ਼ਾਟ ਪੜ੍ਹਨਾ ਉਪਲਬਧ ਨਹੀਂ ਹੈ। ਹੇਠਾਂ ਲਿਖਤ ਟਾਈਪ ਜਾਂ ਪੇਸਟ ਕਰੋ।", "privacy_note": "ਪਾਸਵਰਡ ਜਾਂ ਭੁਗਤਾਨ ਦੀ ਪੂਰੀ ਜਾਣਕਾਰੀ ਨਾ ਲਿਖੋ।",
        "only_format": "ਸਿਰਫ਼ ਫ਼ਾਰਮੈਟ ਜਾਂਚਿਆ। ਭਰੋਸੇਯੋਗਤਾ ਜਾਂ ਮਾਲਕੀ ਦੀ ਪੁਸ਼ਟੀ ਨਹੀਂ ਹੋਈ।", "no_safe": "ਜਾਂਚ ਕਿਸੇ ਚੀਜ਼ ਨੂੰ ਸੁਰੱਖਿਅਤ ਸਾਬਤ ਨਹੀਂ ਕਰ ਸਕਦੀ।",
        "phone": "ਫ਼ੋਨ", "sms": "SMS", "whatsapp": "WhatsApp", "email": "ਈਮੇਲ", "other": "ਹੋਰ",
        "feedback_saved": "ਢੱਕੀ ਹੋਈ ਜਾਣਕਾਰੀ ਵਾਲੀ ਫੀਡਬੈਕ ਇਸ ਸੈਸ਼ਨ ਵਿੱਚ ਸੰਭਾਲੀ ਗਈ।", "family": "ਇਹ ਸੁਨੇਹਾ ਧੋਖਾਧੜੀ ਹੋ ਸਕਦਾ ਹੈ। ਲਿੰਕ ਨਾ ਖੋਲ੍ਹੋ, ਕੋਡ ਸਾਂਝੇ ਨਾ ਕਰੋ ਅਤੇ ਪੈਸੇ ਨਾ ਭੇਜੋ। ਪਹਿਲਾਂ ਅਧਿਕਾਰਤ ਸੇਵਾ ਨਾਲ ਜਾਂਚੋ।",
        "history": "ਇਤਿਹਾਸ", "feedback_options": ["ਗਲਤ ਚੇਤਾਵਨੀ", "ਜੋਖਮ ਰਹਿ ਗਿਆ", "ਹੋਰ"], "copied": "ਕਾਪੀ ਹੋਇਆ", "copy_unavailable": "ਕਾਪੀ ਉਪਲਬਧ ਨਹੀਂ",
        "reason_map": {"Urgent pressure": "ਜਲਦੀ ਕਰਨ ਦਾ ਦਬਾਅ", "Requests secret codes": "ਗੁਪਤ ਕੋਡ ਮੰਗਦਾ ਹੈ", "Payment request": "ਭੁਗਤਾਨ ਦੀ ਮੰਗ", "Authority threat": "ਅਧਿਕਾਰੀ ਦੀ ਧਮਕੀ", "Account verification": "ਖਾਤੇ ਦੀ ਪੁਸ਼ਟੀ", "Prize or job offer": "ਇਨਾਮ ਜਾਂ ਨੌਕਰੀ ਦੀ ਪੇਸ਼ਕਸ਼", "Device access request": "ਡਿਵਾਈਸ ਦੀ ਪਹੁੰਚ ਮੰਗਦਾ ਹੈ", "Unusual or shortened link": "ਅਸਧਾਰਨ ਜਾਂ ਛੋਟਾ ਲਿੰਕ", "Potential scam pattern": "ਧੋਖਾਧੜੀ ਦਾ ਸੰਕੇਤ", "Format only": "ਸਿਰਫ਼ ਫ਼ਾਰਮੈਟ"},
        "pdf_font_note": "ਹਿੰਦੀ ਅਤੇ ਪੰਜਾਬੀ PDF ਲਈ ਇਸ ਡਿਵਾਈਸ 'ਤੇ ਫ਼ੌਂਟ ਹੋਣਾ ਚਾਹੀਦਾ ਹੈ।", "pdf_font_missing": "ਇਸ ਡਿਵਾਈਸ 'ਤੇ PDF ਨਹੀਂ ਬਣ ਸਕੀ।", "pdf_missing": "ਇਸ ਡਿਵਾਈਸ 'ਤੇ PDF ਨਹੀਂ ਬਣ ਸਕੀ।",
    },
}

EXTRA = [
    {"upload": "Add screenshot or QR", "qr_missing": "QR reading is unavailable here.", "qr_empty": "No QR code found in this image.", "qr_reveal": "QR destination", "qr_upi": "UPI ID", "qr_link": "Link", "payee": "Payee name", "amount": "Amount", "unverified": "Payee name is not verified.", "threat": "Threat level", "level_high": "High", "level_review": "Review", "level_clear": "No strong scam signs", "type_label": "Likely type", "type_map": {"digital_arrest": "Digital arrest", "kyc": "KYC", "courier": "Courier", "lottery": "Lottery", "job": "Job"}, "emergency": "Emergency", "checklist": "First 10 minutes", "step_one": "Stop replying. Do not share codes or send more money.", "step_two": "Call your bank or payment provider using its official app or card number.", "step_three": "Change exposed passwords from a trusted device.", "step_four": "Save screenshots and transaction details.", "step_five": "In India, call 1930 and report at cybercrime.gov.in.", "model_missing": "The message check is unavailable right now.", "image_large": "This image is too large. Use an image under 10 MB and 20 megapixels.", "image_bad": "Could not read this image. Try another image or enter the text.", "too_long": "This is too long to check. Keep it under 5,000 characters.", "no_text": "Add a message, link, number or UPI ID to check.", "elapsed": "Check took {seconds} seconds.", "sample_scam": "Sample scam", "sample_bank": "Sample genuine-style bank alert", "sample_qr": "Sample UPI QR", "sample_tag": "DEMO SAMPLE · NOT A REAL MESSAGE OR PAYMENT", "flag_map": {"Shortened link": "Shortened link", "IP address": "IP address", "Possible lookalike domain": "Possible lookalike domain"}},
    {"upload": "स्क्रीनशॉट या QR जोड़ें", "qr_missing": "यहाँ QR पढ़ना उपलब्ध नहीं है।", "qr_empty": "इस तस्वीर में QR कोड नहीं मिला।", "qr_reveal": "QR का पता", "qr_upi": "UPI ID", "qr_link": "लिंक", "payee": "भुगतान पाने वाले का नाम", "amount": "राशि", "unverified": "नाम की पुष्टि नहीं हुई है।", "threat": "जोखिम स्तर", "level_high": "ज़्यादा", "level_review": "जाँचें", "level_clear": "धोखाधड़ी के स्पष्ट संकेत नहीं", "type_label": "संभावित प्रकार", "type_map": {"digital_arrest": "डिजिटल अरेस्ट", "kyc": "KYC", "courier": "कूरियर", "lottery": "लॉटरी", "job": "नौकरी"}, "emergency": "तुरंत मदद", "checklist": "पहले 10 मिनट", "step_one": "जवाब देना बंद करें। कोड साझा न करें और पैसे न भेजें।", "step_two": "बैंक या भुगतान सेवा को उसके आधिकारिक ऐप या कार्ड वाले नंबर से कॉल करें।", "step_three": "किसी भरोसेमंद डिवाइस से खुले हुए पासवर्ड बदलें।", "step_four": "स्क्रीनशॉट और लेन-देन की जानकारी सेव करें।", "step_five": "भारत में 1930 पर कॉल करें और cybercrime.gov.in पर रिपोर्ट करें।", "model_missing": "अभी संदेश की जाँच नहीं हो सकती।", "image_large": "यह तस्वीर बहुत बड़ी है। 10 MB और 20 मेगापिक्सेल से छोटी तस्वीर लें।", "image_bad": "तस्वीर पढ़ी नहीं जा सकी। दूसरी तस्वीर लें या टेक्स्ट लिखें।", "too_long": "टेक्स्ट बहुत लंबा है। 5,000 अक्षरों से कम रखें।", "no_text": "जाँच के लिए संदेश, लिंक, नंबर या UPI ID लिखें।", "elapsed": "जाँच में {seconds} सेकंड लगे।", "sample_scam": "नमूना धोखाधड़ी", "sample_bank": "नमूना बैंक अलर्ट", "sample_qr": "नमूना UPI QR", "sample_tag": "डेमो नमूना · असली संदेश या भुगतान नहीं", "flag_map": {"Shortened link": "छोटा लिंक", "IP address": "IP पता", "Possible lookalike domain": "मिलते-जुलते डोमेन का शक"}},
    {"upload": "ਸਕ੍ਰੀਨਸ਼ਾਟ ਜਾਂ QR ਜੋੜੋ", "qr_missing": "ਇੱਥੇ QR ਪੜ੍ਹਨਾ ਉਪਲਬਧ ਨਹੀਂ ਹੈ।", "qr_empty": "ਇਸ ਤਸਵੀਰ ਵਿੱਚ QR ਕੋਡ ਨਹੀਂ ਮਿਲਿਆ।", "qr_reveal": "QR ਦਾ ਪਤਾ", "qr_upi": "UPI ID", "qr_link": "ਲਿੰਕ", "payee": "ਭੁਗਤਾਨ ਲੈਣ ਵਾਲੇ ਦਾ ਨਾਮ", "amount": "ਰਕਮ", "unverified": "ਨਾਮ ਦੀ ਪੁਸ਼ਟੀ ਨਹੀਂ ਹੋਈ।", "threat": "ਜੋਖਮ ਪੱਧਰ", "level_high": "ਵੱਧ", "level_review": "ਜਾਂਚੋ", "level_clear": "ਧੋਖਾਧੜੀ ਦੇ ਪੱਕੇ ਸੰਕੇਤ ਨਹੀਂ", "type_label": "ਸੰਭਾਵੀ ਕਿਸਮ", "type_map": {"digital_arrest": "ਡਿਜ਼ਿਟਲ ਅਰੈਸਟ", "kyc": "KYC", "courier": "ਕੂਰੀਅਰ", "lottery": "ਲਾਟਰੀ", "job": "ਨੌਕਰੀ"}, "emergency": "ਤੁਰੰਤ ਮਦਦ", "checklist": "ਪਹਿਲੇ 10 ਮਿੰਟ", "step_one": "ਜਵਾਬ ਦੇਣਾ ਬੰਦ ਕਰੋ। ਕੋਡ ਸਾਂਝੇ ਨਾ ਕਰੋ ਅਤੇ ਹੋਰ ਪੈਸੇ ਨਾ ਭੇਜੋ।", "step_two": "ਬੈਂਕ ਜਾਂ ਭੁਗਤਾਨ ਸੇਵਾ ਨੂੰ ਉਸਦੀ ਅਧਿਕਾਰਤ ਐਪ ਜਾਂ ਕਾਰਡ ਵਾਲੇ ਨੰਬਰ ਤੋਂ ਕਾਲ ਕਰੋ।", "step_three": "ਭਰੋਸੇਯੋਗ ਡਿਵਾਈਸ ਤੋਂ ਖੁੱਲ੍ਹੇ ਹੋਏ ਪਾਸਵਰਡ ਬਦਲੋ।", "step_four": "ਸਕ੍ਰੀਨਸ਼ਾਟ ਅਤੇ ਲੈਣ-ਦੇਣ ਦੀ ਜਾਣਕਾਰੀ ਸੰਭਾਲੋ।", "step_five": "ਭਾਰਤ ਵਿੱਚ 1930 'ਤੇ ਕਾਲ ਕਰੋ ਅਤੇ cybercrime.gov.in 'ਤੇ ਰਿਪੋਰਟ ਕਰੋ।", "model_missing": "ਇਸ ਵੇਲੇ ਸੁਨੇਹੇ ਦੀ ਜਾਂਚ ਨਹੀਂ ਹੋ ਸਕਦੀ।", "image_large": "ਇਹ ਤਸਵੀਰ ਬਹੁਤ ਵੱਡੀ ਹੈ। 10 MB ਅਤੇ 20 ਮੈਗਾਪਿਕਸਲ ਤੋਂ ਛੋਟੀ ਤਸਵੀਰ ਵਰਤੋ।", "image_bad": "ਤਸਵੀਰ ਪੜ੍ਹੀ ਨਹੀਂ ਜਾ ਸਕੀ। ਹੋਰ ਤਸਵੀਰ ਅਜ਼ਮਾਓ ਜਾਂ ਲਿਖਤ ਪਾਓ।", "too_long": "ਲਿਖਤ ਬਹੁਤ ਲੰਮੀ ਹੈ। 5,000 ਅੱਖਰਾਂ ਤੋਂ ਘੱਟ ਰੱਖੋ।", "no_text": "ਜਾਂਚ ਲਈ ਸੁਨੇਹਾ, ਲਿੰਕ, ਨੰਬਰ ਜਾਂ UPI ID ਲਿਖੋ।", "elapsed": "ਜਾਂਚ ਵਿੱਚ {seconds} ਸਕਿੰਟ ਲੱਗੇ।", "sample_scam": "ਨਮੂਨਾ ਧੋਖਾਧੜੀ", "sample_bank": "ਨਮੂਨਾ ਬੈਂਕ ਅਲਰਟ", "sample_qr": "ਨਮੂਨਾ UPI QR", "sample_tag": "ਡੈਮੋ ਨਮੂਨਾ · ਅਸਲੀ ਸੁਨੇਹਾ ਜਾਂ ਭੁਗਤਾਨ ਨਹੀਂ", "flag_map": {"Shortened link": "ਛੋਟਾ ਲਿੰਕ", "IP address": "IP ਪਤਾ", "Possible lookalike domain": "ਮਿਲਦੇ-ਜੁਲਦੇ ਡੋਮੇਨ ਦਾ ਸ਼ੱਕ"}},
]
for _language, _extra in zip(TEXT, EXTRA):
    TEXT[_language].update(_extra)

HOME_RESULT_TEXT = [
    {"checking": "Checking…", "next_risk": "Stop contact. Call your bank; use 1930 if money was lost.", "next_format": "Verify through the service’s official app or website.", "next_unavailable": "Try again or check directly with the official service.", "next_review": "Pause and verify through an official channel before responding.", "reason_none": "No warning signs identified", "reason_unclear": "No clear signals identified", "upload_action": "Upload"},
    {"checking": "जाँच हो रही है…", "next_risk": "बातचीत रोकें। बैंक को कॉल करें; पैसे गए हों तो 1930 पर कॉल करें।", "next_format": "सेवा के आधिकारिक ऐप या वेबसाइट से पुष्टि करें।", "next_unavailable": "फिर कोशिश करें या आधिकारिक सेवा से सीधे जाँचें।", "next_review": "जवाब देने से पहले आधिकारिक माध्यम से पुष्टि करें।", "reason_none": "धोखाधड़ी के संकेत नहीं मिले", "reason_unclear": "कोई स्पष्ट संकेत नहीं मिला", "upload_action": "अपलोड"},
    {"checking": "ਜਾਂਚ ਹੋ ਰਹੀ ਹੈ…", "next_risk": "ਸੰਪਰਕ ਰੋਕੋ। ਬੈਂਕ ਨੂੰ ਕਾਲ ਕਰੋ; ਪੈਸੇ ਗਏ ਹੋਣ ਤਾਂ 1930 ਤੇ ਕਾਲ ਕਰੋ।", "next_format": "ਸੇਵਾ ਦੀ ਅਧਿਕਾਰਤ ਐਪ ਜਾਂ ਵੈੱਬਸਾਈਟ ਤੋਂ ਪੁਸ਼ਟੀ ਕਰੋ।", "next_unavailable": "ਮੁੜ ਕੋਸ਼ਿਸ਼ ਕਰੋ ਜਾਂ ਅਧਿਕਾਰਤ ਸੇਵਾ ਨਾਲ ਸਿੱਧੀ ਜਾਂਚ ਕਰੋ।", "next_review": "ਜਵਾਬ ਦੇਣ ਤੋਂ ਪਹਿਲਾਂ ਅਧਿਕਾਰਤ ਮਾਧਿਅਮ ਰਾਹੀਂ ਪੁਸ਼ਟੀ ਕਰੋ।", "reason_none": "ਧੋਖਾਧੜੀ ਦੇ ਸੰਕੇਤ ਨਹੀਂ ਮਿਲੇ", "reason_unclear": "ਕੋਈ ਸਪੱਸ਼ਟ ਸੰਕੇਤ ਨਹੀਂ ਮਿਲਿਆ", "upload_action": "ਅਪਲੋਡ"},
]
for _language, _words in zip(TEXT, HOME_RESULT_TEXT):
    TEXT[_language].update(_words)
for _language, _label in zip(TEXT, ("Lookalike characters possible", "मिलते-जुलते अक्षर हो सकते हैं", "ਮਿਲਦੇ-ਜੁਲਦੇ ਅੱਖਰ ਹੋ ਸਕਦੇ ਹਨ")):
    TEXT[_language]["flag_lookalike_chars"] = _label

CALL_MODE_TEXT = [
    {
        "call_mode": "On a suspicious call?", "call_intro": "Did the caller…",
        "call_otp": "Ask you for an OTP, password, or verification code?",
        "call_money": "Ask you to send or move money?",
        "call_screen": "Ask you to share your screen or install an app?",
        "call_stay": "Pressure you to stay on the line or stop you from checking independently?",
        "call_yes": "Yes", "call_no": "No", "call_check": "Show call advice", "call_answer_all": "Answer each question to see the advice.",
        "call_yes_advice": "Hang up now. Do not share codes, move money, install apps, or keep screen sharing. Verify using the number on your card or the service’s official app. If money has moved, contact your bank now; in India, call 1930.",
        "call_no_advice": "Hang up and verify independently anyway. These answers cannot establish that a call is safe. Never share codes or move money at a caller’s request. If money has moved, contact your bank now; in India, call 1930.",
    },
    {
        "call_mode": "क्या कोई संदिग्ध कॉल है?", "call_intro": "क्या कॉल करने वाले ने…",
        "call_otp": "OTP, पासवर्ड या पुष्टि कोड माँगा?", "call_money": "पैसे भेजने या कहीं और डालने को कहा?",
        "call_screen": "स्क्रीन साझा करने या कोई ऐप इंस्टॉल करने को कहा?",
        "call_stay": "लाइन पर बने रहने का दबाव डाला या खुद जाँचने से रोका?",
        "call_yes": "हाँ", "call_no": "नहीं", "call_check": "कॉल के लिए सलाह देखें", "call_answer_all": "सलाह देखने के लिए हर सवाल का जवाब दें।",
        "call_yes_advice": "अभी कॉल काटें। कोड साझा न करें, पैसे न भेजें, ऐप इंस्टॉल न करें और स्क्रीन साझा करना बंद करें। कार्ड पर दिए नंबर या सेवा के आधिकारिक ऐप से पुष्टि करें। पैसे गए हों तो तुरंत बैंक से संपर्क करें; भारत में 1930 पर कॉल करें।",
        "call_no_advice": "फिर भी कॉल काटकर स्वतंत्र रूप से पुष्टि करें। इन जवाबों से कॉल सुरक्षित साबित नहीं होती। कॉल करने वाले के कहने पर कोड साझा या पैसे न भेजें। पैसे गए हों तो तुरंत बैंक से संपर्क करें; भारत में 1930 पर कॉल करें।",
    },
    {
        "call_mode": "ਕੀ ਕੋਈ ਸ਼ੱਕੀ ਕਾਲ ਹੈ?", "call_intro": "ਕੀ ਕਾਲ ਕਰਨ ਵਾਲੇ ਨੇ…",
        "call_otp": "OTP, ਪਾਸਵਰਡ ਜਾਂ ਤਸਦੀਕੀ ਕੋਡ ਮੰਗਿਆ?", "call_money": "ਪੈਸੇ ਭੇਜਣ ਜਾਂ ਕਿਤੇ ਹੋਰ ਪਾਉਣ ਲਈ ਕਿਹਾ?",
        "call_screen": "ਸਕ੍ਰੀਨ ਸਾਂਝੀ ਕਰਨ ਜਾਂ ਕੋਈ ਐਪ ਲਗਾਉਣ ਲਈ ਕਿਹਾ?",
        "call_stay": "ਲਾਈਨ ’ਤੇ ਰਹਿਣ ਦਾ ਦਬਾਅ ਪਾਇਆ ਜਾਂ ਆਪਣੇ ਆਪ ਜਾਂਚਣ ਤੋਂ ਰੋਕਿਆ?",
        "call_yes": "ਹਾਂ", "call_no": "ਨਹੀਂ", "call_check": "ਕਾਲ ਲਈ ਸਲਾਹ ਵੇਖੋ", "call_answer_all": "ਸਲਾਹ ਵੇਖਣ ਲਈ ਹਰ ਸਵਾਲ ਦਾ ਜਵਾਬ ਦਿਓ।",
        "call_yes_advice": "ਹੁਣੇ ਕਾਲ ਕੱਟੋ। ਕੋਡ ਸਾਂਝੇ ਨਾ ਕਰੋ, ਪੈਸੇ ਨਾ ਭੇਜੋ, ਐਪ ਨਾ ਲਗਾਓ ਅਤੇ ਸਕ੍ਰੀਨ ਸਾਂਝੀ ਕਰਨੀ ਬੰਦ ਕਰੋ। ਕਾਰਡ ਉੱਤੇ ਦਿੱਤੇ ਨੰਬਰ ਜਾਂ ਸੇਵਾ ਦੀ ਅਧਿਕਾਰਤ ਐਪ ਰਾਹੀਂ ਪੁਸ਼ਟੀ ਕਰੋ। ਪੈਸੇ ਚਲੇ ਗਏ ਹੋਣ ਤਾਂ ਤੁਰੰਤ ਬੈਂਕ ਨਾਲ ਸੰਪਰਕ ਕਰੋ; ਭਾਰਤ ਵਿੱਚ 1930 ’ਤੇ ਕਾਲ ਕਰੋ।",
        "call_no_advice": "ਫਿਰ ਵੀ ਕਾਲ ਕੱਟ ਕੇ ਆਪਣੇ ਤੌਰ ’ਤੇ ਪੁਸ਼ਟੀ ਕਰੋ। ਇਹ ਜਵਾਬ ਕਾਲ ਨੂੰ ਸੁਰੱਖਿਅਤ ਸਾਬਤ ਨਹੀਂ ਕਰਦੇ। ਕਾਲ ਕਰਨ ਵਾਲੇ ਦੇ ਕਹਿਣ ’ਤੇ ਕੋਡ ਸਾਂਝੇ ਜਾਂ ਪੈਸੇ ਨਾ ਭੇਜੋ। ਪੈਸੇ ਚਲੇ ਗਏ ਹੋਣ ਤਾਂ ਤੁਰੰਤ ਬੈਂਕ ਨਾਲ ਸੰਪਰਕ ਕਰੋ; ਭਾਰਤ ਵਿੱਚ 1930 ’ਤੇ ਕਾਲ ਕਰੋ।",
    },
]
for _language, _words in zip(TEXT, CALL_MODE_TEXT):
    TEXT[_language].update(_words)

SPEECH_TEXT = [
    {"read_aloud": "Read result aloud", "stop_reading": "Stop reading"},
    {"read_aloud": "नतीजा सुनें", "stop_reading": "पढ़ना रोकें"},
    {"read_aloud": "ਨਤੀਜਾ ਸੁਣੋ", "stop_reading": "ਪੜ੍ਹਨਾ ਰੋਕੋ"},
]
for _language, _words in zip(TEXT, SPEECH_TEXT):
    TEXT[_language].update(_words)

QUIZ_TEXT = [
    {
        "quiz_title": "Spot the scam · sample exercise", "quiz_intro": "These are made-up practice messages, not reports about real people or events. Choose the best answer for each one.",
        "quiz_prompt": "What do you notice?", "quiz_sample": "Sample message", "quiz_suspicious": "Suspicious signs", "quiz_unclear": "Not enough information", "quiz_check": "Check answer",
        "quiz_correct": "Correct. {reason}", "quiz_wrong": "The better answer is “{answer}”. {reason}",
        "quiz_messages": [
            "SAMPLE 1: Your bank account will be blocked today. Send the OTP you receive to keep it open.",
            "SAMPLE 2: A caller says a refund is ready, asks you to install a support app, and share your screen.",
            "SAMPLE 3: A courier message asks for a small fee through an unfamiliar shortened link to release a parcel.",
            "SAMPLE 4: A recruiter promises high income and asks for a registration fee before an interview.",
            "SAMPLE 5: Your monthly statement is ready. Open your bank’s official app if you want to review it.",
        ],
        "quiz_reasons": [
            "Urgent pressure plus an OTP request are strong warning signs. Never share a one-time code.",
            "Screen sharing and installing an app at a caller’s request can expose your device and accounts.",
            "An unexpected fee and shortened link are reasons to pause and check with the courier using its official contact details.",
            "Upfront fees and guaranteed high income are warning signs; verify the recruiter independently.",
            "There is not enough information here to judge. This does not confirm safety; use a known official channel.",
        ],
    },
    {
        "quiz_title": "धोखाधड़ी पहचानें · नमूना अभ्यास", "quiz_intro": "ये अभ्यास के लिए बनाए गए संदेश हैं, असली लोगों या घटनाओं की रिपोर्ट नहीं। हर संदेश के लिए बेहतर जवाब चुनें।",
        "quiz_prompt": "आपको क्या संकेत दिखता है?", "quiz_sample": "नमूना संदेश", "quiz_suspicious": "संदिग्ध संकेत", "quiz_unclear": "पर्याप्त जानकारी नहीं", "quiz_check": "जवाब जाँचें",
        "quiz_correct": "सही। {reason}", "quiz_wrong": "बेहतर जवाब है “{answer}”. {reason}",
        "quiz_messages": [
            "नमूना 1: आपका बैंक खाता आज बंद होगा। उसे चालू रखने के लिए मिला OTP भेजें।",
            "नमूना 2: कोई कॉल करके रिफंड का दावा करता है, सहायता ऐप इंस्टॉल करने और स्क्रीन साझा करने को कहता है।",
            "नमूना 3: पार्सल देने के लिए कुरियर संदेश अनजान छोटे लिंक से थोड़ी फीस माँगता है।",
            "नमूना 4: भर्ती करने वाला इंटरव्यू से पहले रजिस्ट्रेशन फीस माँगता है और अधिक कमाई का वादा करता है।",
            "नमूना 5: आपका मासिक स्टेटमेंट तैयार है। चाहें तो बैंक के आधिकारिक ऐप में देखें।",
        ],
        "quiz_reasons": [
            "जल्दबाज़ी का दबाव और OTP माँगना चेतावनी के संकेत हैं। एक बार इस्तेमाल होने वाला कोड साझा न करें।",
            "कॉल करने वाले के कहने पर स्क्रीन साझा करना या ऐप इंस्टॉल करना डिवाइस और खातों को जोखिम में डाल सकता है।",
            "अचानक फीस और छोटा लिंक मिलने पर रुकें; कुरियर के आधिकारिक संपर्क से पुष्टि करें।",
            "पहले फीस माँगना और पक्की ऊँची कमाई का वादा चेतावनी के संकेत हैं; भर्ती करने वाले की स्वतंत्र पुष्टि करें।",
            "यह तय करने के लिए पर्याप्त जानकारी नहीं है। इससे सुरक्षा की पुष्टि नहीं होती; जाने-पहचाने आधिकारिक माध्यम का उपयोग करें।",
        ],
    },
    {
        "quiz_title": "ਧੋਖਾਧੜੀ ਪਛਾਣੋ · ਨਮੂਨਾ ਅਭਿਆਸ", "quiz_intro": "ਇਹ ਅਭਿਆਸ ਲਈ ਬਣਾਏ ਸੁਨੇਹੇ ਹਨ, ਅਸਲ ਲੋਕਾਂ ਜਾਂ ਘਟਨਾਵਾਂ ਦੀਆਂ ਰਿਪੋਰਟਾਂ ਨਹੀਂ। ਹਰ ਸੁਨੇਹੇ ਲਈ ਢੁੱਕਵਾਂ ਜਵਾਬ ਚੁਣੋ।",
        "quiz_prompt": "ਤੁਹਾਨੂੰ ਕਿਹੜਾ ਸੰਕੇਤ ਦਿਸਦਾ ਹੈ?", "quiz_sample": "ਨਮੂਨਾ ਸੁਨੇਹਾ", "quiz_suspicious": "ਸ਼ੱਕੀ ਸੰਕੇਤ", "quiz_unclear": "ਕਾਫ਼ੀ ਜਾਣਕਾਰੀ ਨਹੀਂ", "quiz_check": "ਜਵਾਬ ਜਾਂਚੋ",
        "quiz_correct": "ਠੀਕ। {reason}", "quiz_wrong": "ਵਧੀਆ ਜਵਾਬ ਹੈ “{answer}”. {reason}",
        "quiz_messages": [
            "ਨਮੂਨਾ 1: ਤੁਹਾਡਾ ਬੈਂਕ ਖਾਤਾ ਅੱਜ ਬੰਦ ਹੋਵੇਗਾ। ਚਾਲੂ ਰੱਖਣ ਲਈ ਮਿਲਿਆ OTP ਭੇਜੋ।",
            "ਨਮੂਨਾ 2: ਕੋਈ ਕਾਲ ਕਰਕੇ ਰਿਫੰਡ ਦਾ ਦਾਅਵਾ ਕਰਦਾ ਹੈ, ਸਹਾਇਤਾ ਐਪ ਲਗਾਉਣ ਅਤੇ ਸਕ੍ਰੀਨ ਸਾਂਝੀ ਕਰਨ ਲਈ ਕਹਿੰਦਾ ਹੈ।",
            "ਨਮੂਨਾ 3: ਪਾਰਸਲ ਦੇਣ ਲਈ ਕੂਰੀਅਰ ਸੁਨੇਹਾ ਅਣਜਾਣ ਛੋਟੇ ਲਿੰਕ ਰਾਹੀਂ ਥੋੜ੍ਹੀ ਫੀਸ ਮੰਗਦਾ ਹੈ।",
            "ਨਮੂਨਾ 4: ਭਰਤੀ ਕਰਨ ਵਾਲਾ ਇੰਟਰਵਿਊ ਤੋਂ ਪਹਿਲਾਂ ਰਜਿਸਟ੍ਰੇਸ਼ਨ ਫੀਸ ਮੰਗਦਾ ਹੈ ਅਤੇ ਵੱਧ ਕਮਾਈ ਦਾ ਵਾਅਦਾ ਕਰਦਾ ਹੈ।",
            "ਨਮੂਨਾ 5: ਤੁਹਾਡਾ ਮਹੀਨਾਵਾਰ ਸਟੇਟਮੈਂਟ ਤਿਆਰ ਹੈ। ਚਾਹੋ ਤਾਂ ਬੈਂਕ ਦੀ ਅਧਿਕਾਰਤ ਐਪ ਵਿੱਚ ਵੇਖੋ।",
        ],
        "quiz_reasons": [
            "ਜਲਦੀ ਦਾ ਦਬਾਅ ਅਤੇ OTP ਮੰਗਣਾ ਚੇਤਾਵਨੀ ਦੇ ਸੰਕੇਤ ਹਨ। ਇੱਕ ਵਾਰ ਵਰਤਿਆ ਜਾਣ ਵਾਲਾ ਕੋਡ ਸਾਂਝਾ ਨਾ ਕਰੋ।",
            "ਕਾਲ ਕਰਨ ਵਾਲੇ ਦੇ ਕਹਿਣ ’ਤੇ ਸਕ੍ਰੀਨ ਸਾਂਝੀ ਕਰਨਾ ਜਾਂ ਐਪ ਲਗਾਉਣਾ ਡਿਵਾਈਸ ਅਤੇ ਖਾਤਿਆਂ ਨੂੰ ਖਤਰੇ ਵਿੱਚ ਪਾ ਸਕਦਾ ਹੈ।",
            "ਅਚਾਨਕ ਫੀਸ ਅਤੇ ਛੋਟਾ ਲਿੰਕ ਮਿਲੇ ਤਾਂ ਰੁਕੋ; ਕੂਰੀਅਰ ਦੇ ਅਧਿਕਾਰਤ ਸੰਪਰਕ ਰਾਹੀਂ ਪੁਸ਼ਟੀ ਕਰੋ।",
            "ਪਹਿਲਾਂ ਫੀਸ ਮੰਗਣਾ ਅਤੇ ਪੱਕੀ ਵੱਧ ਕਮਾਈ ਦਾ ਵਾਅਦਾ ਚੇਤਾਵਨੀ ਦੇ ਸੰਕੇਤ ਹਨ; ਭਰਤੀ ਕਰਨ ਵਾਲੇ ਦੀ ਆਪਣੇ ਤੌਰ ’ਤੇ ਪੁਸ਼ਟੀ ਕਰੋ।",
            "ਇਹ ਫ਼ੈਸਲਾ ਕਰਨ ਲਈ ਕਾਫ਼ੀ ਜਾਣਕਾਰੀ ਨਹੀਂ। ਇਸ ਨਾਲ ਸੁਰੱਖਿਆ ਦੀ ਪੁਸ਼ਟੀ ਨਹੀਂ ਹੁੰਦੀ; ਜਾਣੇ-ਪਛਾਣੇ ਅਧਿਕਾਰਤ ਮਾਧਿਅਮ ਦੀ ਵਰਤੋਂ ਕਰੋ।",
        ],
    },
]
for _language, _words in zip(TEXT, QUIZ_TEXT):
    TEXT[_language].update(_words)

for _language, _label in zip(TEXT, ("Message", "संदेश", "ਸੁਨੇਹਾ")):
    TEXT[_language]["message_label"] = _label
TEXT["English"]["sample_scam_text"] = "Sample only: Your bank KYC expires today. Verify at https://bank-login.example or the account will be blocked."
TEXT["English"]["sample_bank_text"] = "Sample only: Your monthly bank statement is ready. Open your bank's official app to review recent activity."
TEXT[list(TEXT)[1]]["sample_scam_text"] = "नमूना: आपका बैंक KYC आज समाप्त हो रहा है। खाते को बंद होने से बचाने के लिए आधिकारिक ऐप में जाँचें।"
TEXT[list(TEXT)[1]]["sample_bank_text"] = "नमूना: आपका मासिक बैंक विवरण तैयार है। हाल की गतिविधि देखने के लिए बैंक का आधिकारिक ऐप खोलें।"
TEXT[list(TEXT)[2]]["sample_scam_text"] = "ਨਮੂਨਾ: ਤੁਹਾਡਾ ਬੈਂਕ KYC ਅੱਜ ਖਤਮ ਹੋ ਰਿਹਾ ਹੈ। ਖਾਤਾ ਬੰਦ ਹੋਣ ਤੋਂ ਬਚਾਉਣ ਲਈ ਅਧਿਕਾਰਤ ਐਪ ਵਿੱਚ ਜਾਂਚੋ।"
TEXT[list(TEXT)[2]]["sample_bank_text"] = "ਨਮੂਨਾ: ਤੁਹਾਡਾ ਮਹੀਨਾਵਾਰ ਬੈਂਕ ਸਟੇਟਮੈਂਟ ਤਿਆਰ ਹੈ। ਹਾਲੀਆ ਲੈਣ-ਦੇਣ ਦੇਖਣ ਲਈ ਬੈਂਕ ਦੀ ਅਧਿਕਾਰਤ ਐਪ ਖੋਲ੍ਹੋ।"


def _validate_translation_shape(source, target, language):
    if isinstance(source, dict):
        if not isinstance(target, dict) or source.keys() != target.keys():
            raise ValueError(f"Incomplete translation catalog for {language}")
        for key in source:
            _validate_translation_shape(source[key], target[key], language)
    elif isinstance(source, list):
        if not isinstance(target, list) or len(source) != len(target):
            raise ValueError(f"Incomplete translation list for {language}")
        for source_item, target_item in zip(source, target):
            _validate_translation_shape(source_item, target_item, language)

for _language, _catalog in CATALOGS.items():
    _validate_translation_shape(TEXT["English"], _catalog, _language)
    TEXT[_language] = _catalog

RESULT_COPY_OVERRIDES = {
    "English": {"no_safe": "This check can be wrong.", "next_review": "Don't click or pay yet. Check through the official app or website."},
    "हिन्दी": {"no_safe": "यह जाँच गलत हो सकती है।", "next_review": "अभी क्लिक या भुगतान न करें। आधिकारिक ऐप या वेबसाइट से जाँचें।"},
    "ਪੰਜਾਬੀ": {"no_safe": "ਇਹ ਜਾਂਚ ਗਲਤ ਹੋ ਸਕਦੀ ਹੈ।", "next_review": "ਹਾਲੇ ਕਲਿੱਕ ਜਾਂ ਭੁਗਤਾਨ ਨਾ ਕਰੋ। ਅਧਿਕਾਰਤ ਐਪ ਜਾਂ ਵੈੱਬਸਾਈਟ ਰਾਹੀਂ ਜਾਂਚੋ।"},
    "বাংলা": {"no_safe": "এই যাচাই ভুল হতে পারে।", "next_review": "এখনই ক্লিক বা টাকা দেবেন না। সরকারি অ্যাপ বা ওয়েবসাইটে যাচাই করুন।"},
    "मराठी": {"no_safe": "ही तपासणी चुकीची असू शकते।", "next_review": "आत्ता क्लिक किंवा पैसे देऊ नका. अधिकृत अॅप किंवा वेबसाइटवर तपासा."},
    "தமிழ்": {"no_safe": "இந்தச் சரிபார்ப்பு தவறாக இருக்கலாம்.", "next_review": "இப்போது கிளிக் செய்யவோ பணம் செலுத்தவோ வேண்டாம். அதிகாரப்பூர்வ செயலி அல்லது இணையதளத்தில் சரிபார்க்கவும்."},
    "తెలుగు": {"no_safe": "ఈ తనిఖీ తప్పు కావచ్చు.", "next_review": "ఇప్పుడే క్లిక్ చేయవద్దు లేదా చెల్లించవద్దు. అధికారిక యాప్ లేదా వెబ్‌సైట్‌లో తనిఖీ చేయండి."},
}
for _language, _copy in RESULT_COPY_OVERRIDES.items():
    TEXT[_language].update(_copy)

NAV_TEXT = {
    language: {"home": ("Home", "मुख्य पृष्ठ", "ਮੁੱਖ ਪੰਨਾ", "মূল পাতা", "मुख्य पृष्ठ", "முகப்பு", "హోమ్")[index],
               "response": ("Scam response center", "धोखाधड़ी के बाद मदद", "ਧੋਖਾਧੜੀ ਤੋਂ ਬਾਅਦ ਮਦਦ", "প্রতারণার পর করণীয়", "फसवणुकीनंतर काय करावे", "மோசடிக்குப் பிறகு என்ன செய்வது", "మోసం జరిగిన తర్వాత చేయాల్సినవి")[index],
               "golden": GOLDEN_HOUR_COPY[language]["nav"],
               "adaption": ("Built with Adaption", "Adaption से बना", "Adaption ਨਾਲ ਬਣਿਆ", "Adaption দিয়ে তৈরি", "Adaption सह तयार", "Adaption மூலம் உருவாக்கப்பட்டது", "Adaptionతో రూపొందింది")[index]}
    for index, language in enumerate(TEXT)
}


@st.cache_resource
def load_model():
    try:
        bundle = joblib.load(ROOT / "model.joblib")
        model = bundle["model"]
        threshold = float(bundle["threshold"])
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("Model threshold is outside the probability range.")
        return model, threshold
    except Exception:
        logging.exception("Unable to load model from %s", ROOT / "model.joblib")
        return None, 0.423


def validate_image(image_data):
    if len(image_data) > 10 * 1024 * 1024:
        return "image_large"
    try:
        with Image.open(io.BytesIO(image_data)) as image:
            width, height = image.size
            if width * height > 20_000_000:
                return "image_large"
            image.verify()
    except Exception:
        return "image_bad"
    return None


def input_error(text):
    if len(text) > MAX_MESSAGE_LENGTH:
        return "too_long"
    if text and not any(char.isalnum() for char in text):
        return "no_text"
    return None


def set_demo_text(value, label):
    st.session_state["message"] = value
    st.session_state["demo_qr_bytes"] = None
    st.session_state["demo_sample_label"] = label


def make_demo_qr():
    import cv2
    payload = "upi://pay?" + urlencode({"pa": "scamshield.demo@sample", "pn": "ScamShield Demo Sample", "am": "1.00", "cu": "INR"})
    image = cv2.QRCodeEncoder_create().encode(payload)
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Could not create demo QR.")
    return encoded.tobytes()


def set_demo_qr():
    try:
        st.session_state["demo_qr_bytes"] = make_demo_qr()
        st.session_state["message"] = "scamshield.demo@sample"
        st.session_state["demo_sample_label"] = "upi"
        st.session_state.pop("demo_qr_error", None)
    except Exception:
        st.session_state["demo_qr_bytes"] = None
        st.session_state["demo_qr_error"] = True


def mask(text):
    text = re.sub(r"https?://\S+|www\.\S+", "[link hidden]", text, flags=re.I)
    text = re.sub(r"\b[A-Z]{5}\d{4}[A-Z]\b", "[ID hidden]", text, flags=re.I)
    text = re.sub(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}\b", "[number hidden]", text)
    text = re.sub(r"(?<!\w)(?:\+?\d[\d ()-]{7,}\d)(?!\w)", "[number hidden]", text)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email hidden]", text)
    text = re.sub(r"\b[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9.-]{1,}\b", "[payment ID hidden]", text)
    text = re.sub(r"(?i)\b(otp|pin|cvv|password|code)\s*(?:is|:|-)?\s*\w{3,10}", r"\1 [hidden]", text)
    return text


SIGNALS = [
    ("Urgency", r"\b(urgent|immediately|today only|final warning|will be blocked|last chance)\b", "Urgent pressure"),
    ("Secret codes", r"\b(otp|one.time password|pin|cvv|password|verification code)\b", "Requests secret codes"),
    ("Money", r"\b(send|transfer|pay|payment|deposit|refund|cashback|upi|gift card|crypto)\b", "Payment request"),
    ("Threats", r"\b(police|court|cbi|customs|income tax|rbi|digital arrest|arrest warrant)\b", "Authority threat"),
    ("Account access", r"\b(kyc|verify.{0,15}(account|identity)|reactivat|account.{0,15}(expire|verify))\b", "Account verification"),
    ("Prize or job", r"\b(winner|won|prize|lottery|reward|work from home|easy income|job offer)\b", "Prize or job offer"),
    ("Device access", r"\b(anydesk|teamviewer|remote access|screen share)\b", "Device access request"),
]


def standalone(value):
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9._-]{2,256}@[A-Za-z][A-Za-z0-9.-]{1,63}", value):
        return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9.-]{1,63}", value.split("@", 1)[1])), "upi"
    if re.fullmatch(r"\+?[\d ()-]{8,20}", value):
        digits = re.sub(r"\D", "", value)
        return 8 <= len(digits) <= 15, "phone"
    try:
        parsed = urlparse(value if "://" in value else "https://" + value)
        valid = parsed.scheme in ("http", "https") and bool(parsed.hostname) and "." in parsed.hostname
        return valid, "link"
    except ValueError:
        return False, "link"


def inspect(text, model, threshold=0.423, language="English"):
    if re.fullmatch(r"\s*(?:https?://\S+|www\.\S+|[\w.-]+\.[A-Za-z]{2,}(?:/\S*)?|\+?[\d ()-]{8,20}|[A-Za-z0-9._-]{2,}@[A-Za-z][A-Za-z0-9.-]{1,})\s*", text):
        valid, kind = standalone(text)
        links = link_breakdown(text) if kind == "link" else []
        reasons = [flag for item in links for flag in item["flags"]]
        return {"verdict_key": "verdict_format" if valid else "verdict_badformat", "reason": "link" if kind == "link" else kind, "reasons": reasons, "risk": False, "band": None, "links": links, "format": True}
    reasons = [] if is_safety_advisory(text, language) else [short for _, pattern, short in SIGNALS if re.search(pattern, text, re.I)]
    link_rows = link_breakdown(text)
    reasons.extend(flag for item in link_rows for flag in item["flags"])
    try:
        probability = float(model.predict_proba([text])[0][1]) if model else None
        if probability is not None and not math.isfinite(probability):
            probability = None
    except Exception:
        logging.exception("Model prediction failed")
        probability = None
    high = probability is not None and probability >= threshold + 0.15
    review = probability is not None and probability >= threshold - 0.1
    if probability is None and not reasons:
        verdict = "verdict_unavailable"
        band = None
    elif probability is None:
        verdict = "verdict_review"
        band = None
    else:
        verdict = "verdict_high" if high else "verdict_review" if review else "verdict_clear"
        band = "red" if high else "amber" if review else "green"
    if high and not reasons: reasons.append("Potential scam pattern")
    return {"verdict_key": verdict, "reasons": reasons[:4], "risk": high or review or (probability is None and bool(reasons)), "band": band, "probability": probability, "threshold": threshold, "links": link_rows, "format": False}


def decode_qr(upload):
    """Return QR payload when OpenCV is installed; never opens decoded links."""
    import cv2
    import numpy as np

    upload.seek(0)
    pixels = np.frombuffer(upload.read(), dtype=np.uint8)
    image = cv2.imdecode(pixels, cv2.IMREAD_COLOR)
    if image is None:
        return ""
    detector = cv2.QRCodeDetector()
    payload, _, _ = detector.detectAndDecode(image)
    if not payload:
        detected, points = detector.detect(image)
        if detected and points is not None:
            corners = points.reshape(-1, 2)
            left, top = corners.min(axis=0)
            right, bottom = corners.max(axis=0)
            padding = max(12, int(max(right - left, bottom - top) * 0.25))
            left = max(0, int(left) - padding)
            top = max(0, int(top) - padding)
            right = min(image.shape[1], int(right) + padding)
            bottom = min(image.shape[0], int(bottom) + padding)
            crop = image[top:bottom, left:right]
            if crop.size:
                for scale in (2, 3, 4):
                    if crop.shape[0] * crop.shape[1] * scale * scale > 8_000_000:
                        break
                    enlarged = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                    enlarged = cv2.copyMakeBorder(enlarged, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=(255, 255, 255))
                    payload, _, _ = detector.detectAndDecode(enlarged)
                    if payload:
                        break
    if not payload and min(image.shape[:2]) < 180:
        scale = max(2, min(8, 180 // max(1, min(image.shape[:2]))))
        if image.shape[0] * image.shape[1] * scale * scale <= 8_000_000:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
            image = cv2.copyMakeBorder(image, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            payload, _, _ = detector.detectAndDecode(image)
    return payload.strip()


def qr_details(payload):
    parsed = urlparse(payload)
    if parsed.scheme.lower() == "upi" or (parsed.scheme.lower() in ("http", "https") and parsed.query):
        params = parse_qs(parsed.query)
        receiver = next((params.get(key, [""])[0].strip() for key in ("pa", "upi_id", "vpa") if params.get(key)), "")
        if receiver:
            valid, kind = standalone(receiver)
            if kind == "upi" and valid:
                return {"type": "upi", "upi_id": receiver, "payee": params.get("pn", [""])[0].strip(), "amount": params.get("am", [""])[0].strip()}
    if parsed.scheme.lower() == "upi":
        return {"type": "link", "url": payload}
    valid, kind = standalone(payload)
    if valid and kind == "upi":
        return {"type": "upi", "upi_id": payload, "payee": "", "amount": ""}
    return {"type": "link", "url": payload}


def upi_payment_details(text):
    """Find only explicit UPI payment payloads; leave ordinary web links alone."""
    for candidate in re.findall(r"upi://pay\?[^\s<>\"']+|https?://[^\s<>\"']+", str(text), re.I):
        candidate = candidate.rstrip(".,;:!?)]")
        details = qr_details(candidate)
        if details["type"] == "upi":
            return details
    return None


SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "cutt.ly", "tiny.cc", "rb.gy", "rebrand.ly", "is.gd"}
BRAND_DOMAINS = ("google", "paypal", "amazon", "facebook", "microsoft", "sbi", "hdfc", "icici", "axis", "phonepe", "paytm")


def link_breakdown(text):
    found = []
    for raw in re.findall(r"(?:https?://|www\.)[^\s<>\"']+|(?<![@\w])(?:[\w-]+\.)+[A-Za-z]{2,}(?:/[^\s<>\"']*)?", text, re.I):
        try:
            parsed = urlparse(raw if "://" in raw else "https://" + raw)
            host = parsed.hostname or ""
            if not host or any(item["host"] == host for item in found):
                continue
            flags = []
            normalized_host = host.lower().removeprefix("www.")
            if normalized_host in SHORTENERS:
                flags.append("Shortened link")
            try:
                ipaddress.ip_address(host)
                flags.append("IP address")
            except ValueError:
                pass
            if host.startswith("xn--") or ".xn--" in host or any(ord(char) > 127 for char in host):
                flags.append("Lookalike characters possible")
            first_label = host.split(".")[0].lower()
            if first_label == "www" and "." in host:
                first_label = host.split(".")[1].lower()
            for brand in BRAND_DOMAINS:
                similarity = SequenceMatcher(None, first_label.replace("0", "o").replace("1", "l"), brand).ratio()
                if first_label != brand and similarity >= 0.78:
                    flags.append("Possible lookalike domain")
                    break
            found.append({"host": host, "flags": flags})
        except ValueError:
            pass
    return found


def link_hosts(text):
    return [item["host"] for item in link_breakdown(text)]


def scam_type(text, language="English"):
    return detect_scam_type(text, language)


def pdf_bytes(fields, font_path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    output = io.BytesIO()
    doc = canvas.Canvas(output, pagesize=A4)
    if font_path:
        options = {"subfontIndex": 0} if str(font_path).lower().endswith(".ttc") else {}
        pdfmetrics.registerFont(TTFont("Complaint", str(font_path), **options))
        font = "Complaint"
    else:
        font = "Helvetica"
    doc.setFont(font, 11)
    y = 790
    for line in fields:
        for wrapped in wrap_pdf_text(line, font, 11, A4[0] - 96, pdfmetrics.stringWidth):
            if y < 55:
                doc.showPage(); doc.setFont(font, 11); y = 790
            doc.drawString(48, y, wrapped.strip(), direction="LTR", shaping=bool(font_path))
            y -= 18
    doc.save()
    return output.getvalue()


def wrap_pdf_text(value, font, font_size, max_width, measure):
    """Wrap PDF text by rendered width, including long unbroken input."""
    wrapped = []
    for paragraph in str(value).splitlines() or [""]:
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}" if current else word
            if measure(candidate, font, font_size) <= max_width:
                current = candidate
                continue
            if current:
                wrapped.append(current)
                current = ""
            # Keep a single URL or other unbroken token inside the page width.
            clusters = []
            for char in word:
                if clusters and (unicodedata.category(char).startswith("M") or char == "\u200d" or clusters[-1].endswith("\u200d")):
                    clusters[-1] += char
                else:
                    clusters.append(char)
            for cluster in clusters:
                candidate = current + cluster
                if current and measure(candidate, font, font_size) > max_width:
                    wrapped.append(current)
                    current = cluster
                else:
                    current = candidate
        wrapped.append(current)
    return wrapped or [""]


def speech_button_html(verdict, next_step, lang, read_label, stop_label):
    locale = SPEECH_LOCALES[lang]
    spoken_text = json.dumps(f"{verdict}. {next_step}", ensure_ascii=False)
    read_label_json = json.dumps(read_label, ensure_ascii=False)
    stop_label_json = json.dumps(stop_label, ensure_ascii=False)
    locale_json = json.dumps(locale)
    return f"""<div id="speech-control" hidden><button id="speak-result" type="button" aria-label={read_label_json}>{read_label}</button></div>
    <script>(()=>{{
      const host=document.getElementById('speech-control');
      const button=document.getElementById('speak-result');
      const text={spoken_text};
      const prefix={locale_json};
      let voice=null;
      function refreshVoices(){{
        if(!('speechSynthesis' in window)) return;
        const voices=window.speechSynthesis.getVoices();
        voice=voices.find(item=>item.lang.toLowerCase().startsWith(prefix));
        host.hidden=!voice;
      }}
      if('speechSynthesis' in window){{
        window.speechSynthesis.addEventListener('voiceschanged',refreshVoices);
        refreshVoices();
        button.addEventListener('click',()=>{{
          if(!voice) return;
          if(window.speechSynthesis.speaking){{window.speechSynthesis.cancel();button.textContent={read_label_json};return;}}
          const utterance=new SpeechSynthesisUtterance(text);
          utterance.voice=voice;
          utterance.lang=voice.lang;
          utterance.onend=()=>button.textContent={read_label_json};
          utterance.onerror=()=>button.textContent={read_label_json};
          button.textContent={stop_label_json};
          window.speechSynthesis.speak(utterance);
        }});
      }}
    }})();</script>"""


def render_response_center(lang):
    t = TEXT[lang]
    st.title(NAV_TEXT[lang]["response"])
    st.caption(t["privacy_note"])

    scenario_keys = ("call_otp", "call_money", "call_screen", "call_stay")
    selected = st.multiselect(
        t["notes"],
        [t[key] for key in scenario_keys],
        key=f"response_scenarios_{lang}",
    )
    selected_indexes = [i for i, key in enumerate(scenario_keys) if t[key] in selected]
    steps_by_scenario = {
        0: ("step_one", "step_two", "step_three", "step_four", "step_five"),
        1: ("step_one", "step_two", "step_four", "step_five"),
        2: ("step_one", "step_two", "step_three", "step_four", "step_five"),
        3: ("step_one", "step_two", "step_five"),
    }
    step_keys = (
        tuple(dict.fromkeys(key for index in selected_indexes for key in steps_by_scenario[index]))
        if selected_indexes
        else ("step_one", "step_two", "step_three", "step_four", "step_five")
    )
    st.subheader(t["checklist"])
    scenario_id = "_".join(map(str, selected_indexes)) or "all"
    completed = 0
    for step_key in step_keys:
        if st.checkbox(t[step_key], key=f"response_done_{lang}_{scenario_id}_{step_key}"):
            completed += 1
    st.progress(completed / len(step_keys))

    call_col, report_col = st.columns(2)
    call_col.link_button(t["action_call"], "tel:1930", use_container_width=True)
    report_col.link_button(t["action_site"], "https://cybercrime.gov.in", use_container_width=True)


def clear_golden_session():
    for key in list(st.session_state):
        if key in {"golden_uploads", "uploaded_screenshot", "message", "demo_qr_bytes"} or key.startswith(("golden_", "money_direction_", "qr_payload_edit_", "ocr_text_")):
            st.session_state.pop(key, None)
    st.session_state["golden_deleted_notice"] = True
    st.session_state["golden_mode"] = True


def confirmation_widget_key(prefix, value):
    """Bind a confirmation checkbox to the exact value the user reviewed."""
    fingerprint = hashlib.sha256(str(value).strip().encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{fingerprint}"


def set_money_direction_choice(scope, choice):
    st.session_state[f"money_direction_selected_{scope}"] = choice


def money_direction_animation(details, lang, frozen=False, amount=None):
    copy = MONEY_DIRECTION_COPY[lang]
    upi_id = str(details.get("upi_id", ""))
    amount = str(details.get("amount", "") if amount is None else amount).strip()
    amount_text = f'{copy["amount"]}: {amount}' if amount else copy["amount_missing"]
    summary = copy["flow_summary"].format(upi_id=upi_id, amount=amount or copy["amount_missing"])
    frozen_class = " money-flow-frozen" if frozen else ""
    return (
        f'<section class="money-flow{frozen_class}" role="img" aria-label="{html.escape(summary, quote=True)}">'
        f'<div class="money-flow-nodes"><strong>{html.escape(copy["flow_you"])}</strong>'
        f'<strong class="money-flow-target">{html.escape(upi_id)}</strong></div>'
        '<div class="money-flow-track"><span class="money-flow-coin" aria-hidden="true">₹</span></div>'
        f'<div class="money-flow-amount">{html.escape(amount_text)}</div></section>'
    )


def render_money_direction(details, lang, source_image=None):
    copy = MONEY_DIRECTION_COPY[lang]
    scope = hashlib.sha256(f'{details["upi_id"]}\0{details.get("amount", "")}\0{details.get("payee", "")}'.encode("utf-8")).hexdigest()[:16]
    previous_scope = st.session_state.get("money_direction_scope")
    if previous_scope and previous_scope != scope:
        for key in list(st.session_state):
            if key.startswith("money_direction_"):
                st.session_state.pop(key, None)
    st.session_state["money_direction_scope"] = scope
    selected = st.session_state.get(f"money_direction_selected_{scope}")
    st.subheader(copy["question"])
    with st.container(key="money_direction_choices"):
        for choice_key in ("receive", "pay", "unsure"):
            st.button(
                copy[choice_key], key=f"money_direction_button_{scope}_{choice_key}",
                on_click=set_money_direction_choice, args=(scope, choice_key),
                type="primary" if selected == choice_key else "secondary",
                use_container_width=True,
            )
    st.caption(copy["app_note"])
    amount = details.get("amount", "")
    amount_confirmed = False
    payee_confirmed = False
    if selected in ("receive", "pay", "unsure"):
        flow_amount = st.session_state.get(f"money_direction_amount_{scope}", amount) if selected == "pay" else amount
        st.markdown(
            money_direction_animation(details, lang, frozen=selected in ("receive", "unsure"), amount=flow_amount),
            unsafe_allow_html=True,
        )
    if selected in ("receive", "unsure"):
        st.markdown(
            f'<section class="money-stop-card"><h2>{html.escape(copy["stop_heading"])}</h2>'
            f'<p>{html.escape(copy["stop"])}</p></section>',
            unsafe_allow_html=True,
        )
        trust_message = copy["trust_message"].format(
            direction=copy[selected], upi_id=details["upi_id"], amount=amount.strip() or copy["amount_missing"],
        )
        trust_url = "https://wa.me/?" + urlencode({"text": trust_message})
        st.link_button(copy["trust_button"], trust_url, use_container_width=True)
    elif selected == "pay":
        st.markdown(f'**{copy["payee"]}**')
        st.code(details["upi_id"], language=None)
        st.warning(copy["name_unverified"])
        if details.get("payee"):
            st.write(details["payee"])
        st.info(copy["verify_payee"])
        payee_confirmed = st.checkbox(
            copy["confirm_payee"],
            key=confirmation_widget_key(f"money_direction_payee_confirmed_{scope}", details["upi_id"]),
        )
        st.markdown(f'**{copy["amount"]}**')
        amount = st.text_input(
            copy["amount"], value=amount, max_chars=100,
            key=f"money_direction_amount_{scope}", placeholder=copy["amount_missing"],
        )
        amount_confirmed = st.checkbox(
            copy["confirm_amount"],
            key=confirmation_widget_key(f"money_direction_amount_confirmed_{scope}", amount),
        )
    if st.button(copy["already_paid"], key=f"money_direction_paid_{scope}", use_container_width=True):
        if selected == "pay":
            amount = st.session_state.get(f"money_direction_amount_{scope}", amount)
            amount_confirmed = bool(amount_confirmed and amount.strip())
        st.session_state["golden_prefill"] = {
            "upi_id": details["upi_id"], "amount": amount.strip(),
            "amount_confirmed": amount_confirmed, "upi_confirmed": bool(payee_confirmed and selected == "pay"),
            "source_label": GOLDEN_HOUR_COPY[lang]["source_qr" if source_image else "source_link"],
            "bytes": source_image,
        }
        st.session_state["golden_mode"] = True
        st.rerun()


def render_golden_hour(lang):
    copy = GOLDEN_HOUR_COPY[lang]
    st.title(copy["title"])
    st.caption(copy["intro"])

    # The emergency actions stay above every upload and evidence field.
    st.error(copy["call_first"])
    st.link_button(copy["call_1930"], "tel:1930", use_container_width=True)
    st.warning(f'{copy["bank_now"]}. {copy["bank_help"]}')
    if st.button(copy["back"], key="golden_back", use_container_width=True):
        st.session_state["golden_mode"] = False
        st.rerun()

    st.subheader(copy["checklist"])
    for index, item in enumerate(copy["checklist_items"]):
        st.checkbox(item, key=f"golden_check_{lang}_{index}")

    st.info(copy["no_refund"])
    st.caption(copy["privacy"])
    carried = st.session_state.get("golden_prefill")
    carried_record = None
    if carried:
        st.subheader(copy["review"])
        source_col, values_col = st.columns([1, 2], gap="medium")
        if carried.get("bytes"):
            try:
                source_col.image(carried["bytes"], caption=carried["source_label"], width="stretch")
            except Exception:
                source_col.caption(copy["image_bad"])
        else:
            source_col.caption(carried["source_label"])
        with values_col:
            st.caption(MONEY_DIRECTION_COPY[lang]["verify_payee"])
            payee_id = st.text_input(
                MONEY_DIRECTION_COPY[lang]["payee"], value=carried.get("upi_id", ""), max_chars=100,
                key="golden_prefill_upi_id",
            )
            payee_confirmation_key = confirmation_widget_key("golden_prefill_upi_confirmed", payee_id)
            payee_confirmed = st.checkbox(
                MONEY_DIRECTION_COPY[lang]["confirm_payee"],
                value=bool(carried.get("upi_confirmed")) and payee_id.strip() == carried.get("upi_id", "").strip(),
                key=payee_confirmation_key,
            )
            carried_amount = st.text_input(
                MONEY_DIRECTION_COPY[lang]["amount"], value=carried.get("amount", ""), max_chars=100,
                placeholder=MONEY_DIRECTION_COPY[lang]["amount_missing"], key="golden_prefill_amount",
            )
            amount_confirmation_key = confirmation_widget_key("golden_prefill_amount_confirmed", carried_amount)
            amount_confirmed = st.checkbox(
                MONEY_DIRECTION_COPY[lang]["confirm_amount"],
                value=bool(carried.get("amount_confirmed")) and carried_amount.strip() == carried.get("amount", "").strip(),
                key=amount_confirmation_key,
            )
            if carried_amount.strip() and not amount_confirmed:
                st.caption(MONEY_DIRECTION_COPY[lang]["amount_unconfirmed"])
        carried_confirmed = {}
        if payee_confirmed and payee_id.strip():
            carried_confirmed["upi_id"] = [payee_id.strip()]
        if amount_confirmed and carried_amount.strip():
            carried_confirmed["amount"] = [carried_amount.strip()]
        carried_record = {
            "name": carried["source_label"], "bytes": carried.get("bytes"), "confirmed": carried_confirmed,
        }
    uploads = st.file_uploader(
        copy["upload"], type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True,
        key="golden_uploads",
    )
    st.caption(copy["limit"])
    if st.session_state.pop("golden_deleted_notice", False):
        st.success(copy["deleted"])
    st.button(copy["delete"], key="golden_delete", on_click=clear_golden_session, use_container_width=True)

    total_bytes = sum(len(item.getvalue()) for item in uploads or [])
    if len(uploads or []) > 5:
        st.warning(copy["too_many"])
        return
    if total_bytes > 30 * 1024 * 1024:
        st.warning(copy["image_large"])
        return

    records = [carried_record] if carried_record else []
    total_pixels = 0
    for upload in uploads or []:
        image_data = upload.getvalue()
        image_hash = hashlib.sha256(image_data).hexdigest()[:20]
        image_problem = validate_image(image_data)
        if image_problem:
            st.warning(copy[image_problem])
            continue
        try:
            with Image.open(io.BytesIO(image_data)) as image:
                width, height = image.size
                preview = image.copy()
        except Exception:
            st.warning(copy["image_bad"])
            continue
        if total_pixels + width * height > 40_000_000:
            st.warning(copy["image_large"])
            continue
        total_pixels += width * height
        cache_key = f"golden_ocr_{image_hash}_{lang}"
        cache = st.session_state.get(cache_key)
        if cache is None:
            if not shutil.which("tesseract"):
                cache = {"error": "ocr_unavailable", "fields": {}}
            else:
                try:
                    import pytesseract
                    text = pytesseract.image_to_string(Image.open(io.BytesIO(image_data)), lang=OCR_LANG[lang])
                    cache = {"error": None, "fields": extract_fields(text)}
                except ImportError:
                    cache = {"error": "ocr_unavailable", "fields": {}}
                except Exception:
                    cache = {"error": "ocr_error", "fields": {}}
            st.session_state[cache_key] = cache
        confirmed = {}
        empty_scan = not any(cache["fields"].values())
        image_col, details_col = st.columns([1, 2], gap="medium")
        image_col.image(preview, caption=f'{copy["source"]}: {upload.name}', width="stretch")
        with details_col:
            if cache["error"]:
                st.caption(copy[cache["error"]])
            st.markdown(copy["review"])
            for field, field_label in copy["fields"].items():
                candidates = cache["fields"].get(field, []) or [""]
                for candidate_index, candidate in enumerate(candidates):
                    token = f"golden_{image_hash}_{field}_{candidate_index}"
                    value = st.text_input(
                        field_label, value=candidate, max_chars=500, key=f"{token}_value",
                        help=copy["field_help"],
                    )
                    checked = st.checkbox(copy["confirm"], key=f"{token}_confirmed")
                    if checked and value.strip():
                        confirmed.setdefault(field, []).append(value.strip())
            if empty_scan:
                st.caption(copy["none_found"])
        records.append({"name": upload.name, "bytes": image_data, "confirmed": confirmed})

    if not records:
        return

    found_conflicts = evidence_conflicts(records)
    if "amount" in found_conflicts:
        st.warning(copy["conflict_amount"])
    if "time" in found_conflicts:
        st.warning(copy["conflict_time"])

    st.subheader(copy["timeline"])
    timeline_rows = []
    ordered_records = sorted(
        enumerate(records),
        key=lambda indexed: (confirmed_timestamp(indexed[1]) is None, confirmed_timestamp(indexed[1]) or datetime.max, indexed[0]),
    )
    for _, row in ordered_records:
        values = [f'{copy["fields"][field]}: {value}' for field, entries in row["confirmed"].items() for value in entries]
        if values:
            timeline_rows.append(f'{row["name"]} — ' + " · ".join(values))
    if timeline_rows:
        for row in timeline_rows:
            st.write(row)
    else:
        st.caption(copy["none_found"])

    elapsed = elapsed_since_payment(records)
    if elapsed is None:
        st.caption(copy["elapsed_missing"])
    else:
        st.info(copy["elapsed"].format(**elapsed))

    st.subheader(copy["scripts"])
    confirmed_summary = []
    seen = set()
    for row in records:
        for field, values in row["confirmed"].items():
            for value in values:
                pair = (field, value.casefold())
                if pair not in seen:
                    seen.add(pair)
                    confirmed_summary.append(f'{copy["fields"][field]}: {value}')
    details = "\n".join(confirmed_summary)
    st.markdown(f'**{copy["bank_now"]}**')
    st.code(copy["bank_script"] + ("\n" + details if details else ""), language=None)
    st.markdown(f'**{copy["call_1930"]}**')
    st.code(copy["police_script"] + ("\n" + details if details else ""), language=None)

    try:
        font = next((path for path in pdf_font_candidates(lang) if path.exists()), None)
        if lang != "English" and font is None:
            st.caption(copy["pdf_unavailable"])
        else:
            pdf = evidence_pdf(records, copy["title"], font)
            st.download_button(
                copy["evidence_pdf"], data=pdf, file_name="golden-hour-evidence.pdf",
                mime="application/pdf", key="golden_evidence_download", use_container_width=True,
            )
    except Exception:
        st.caption(copy["pdf_unavailable"])


def render_adaption_page(lang):
    copy = ADAPTION_PAGE_COPY[lang]
    st.title(copy["title"])
    st.caption(copy["summary"])

    st.subheader(copy["pipeline"])
    for index, stage in enumerate(copy["stages"], 1):
        st.markdown(f"**{index}.** {stage}")

    st.subheader(copy["data"])
    scam_col, safe_col, review_col = st.columns(3)
    scam_col.metric(copy["scam_rows"], "477 / 475")
    safe_col.metric(copy["safe_rows"], "483 / 478")
    review_col.metric(copy["review_rows"], "105")
    st.caption(copy["coverage_detail"])
    st.warning(copy["category_gap"])

    st.subheader(copy["review_status"])
    st.caption(copy["review_detail"])

    st.subheader(copy["examples"])
    for label, example in zip(copy["example_labels"], ADAPTION_EXAMPLES):
        with st.expander(label):
            st.markdown(f"**{copy['before']}**")
            st.write(example["before"])
            st.markdown(f"**{copy['after']}**")
            st.write(example["after"])
    st.caption(copy["example_note"])

    st.subheader(copy["results"])
    st.info(copy["unmeasured"])


def main():
    st.markdown("""<style>
    .stApp{min-height:100vh!important;color:#edf4ff!important;background-color:#080b19!important;background-image:radial-gradient(ellipse at 12% 5%,rgba(70,42,145,.34),transparent 34%),radial-gradient(ellipse at 91% 26%,rgba(0,190,220,.15),transparent 32%),radial-gradient(ellipse at 58% 96%,rgba(92,37,139,.18),transparent 35%),linear-gradient(rgba(100,166,255,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(100,166,255,.045) 1px,transparent 1px)!important;background-size:auto,auto,auto,38px 38px,38px 38px!important;animation:ambient-drift 28s ease-in-out infinite alternate}
    @keyframes ambient-drift{from{background-position:0 0,0 0,0 0,0 0,0 0}to{background-position:18px -12px,-16px 14px,12px 16px,0 0,0 0}}
    [data-testid="stHeader"]{background:transparent!important}
    [data-testid="stToolbar"],#MainMenu,footer{visibility:hidden!important;height:0!important}
    .block-container{box-sizing:border-box;width:100%;max-width:760px;padding:.8rem 1rem 6rem;overflow-x:clip}
    html,body,[data-testid="stAppViewContainer"]{max-width:100%;overflow-x:clip}
    .brand{font:800 clamp(2rem,7vw,3.35rem)/1.05 system-ui,sans-serif;letter-spacing:.1em;text-align:center;color:#dffbff;text-shadow:0 0 12px rgba(82,226,255,.62),0 0 34px rgba(115,89,255,.48);margin:.25rem 0 .9rem}
    .brand-shield{color:#68f2ff;filter:drop-shadow(0 0 9px rgba(67,225,255,.8));margin-right:.18em}
    textarea,input,[data-baseweb="select"]>div,[data-testid="stFileUploaderDropzone"]{background:rgba(14,19,39,.78)!important;color:#edf4ff!important;border:1px solid rgba(97,220,255,.45)!important;border-radius:15px!important;box-shadow:inset 0 1px rgba(255,255,255,.035),0 12px 35px rgba(4,4,21,.22)!important;backdrop-filter:blur(14px)}
    textarea:focus,input:focus,[data-baseweb="select"]>div:focus-within{border-color:#72edff!important;box-shadow:0 0 0 1px rgba(88,229,255,.42),0 0 24px rgba(61,158,255,.17)!important}
    .stTextArea textarea{min-height:142px!important;line-height:1.55}
    [data-testid="stFileUploaderDropzone"]{min-height:48px!important;padding:.2rem .55rem!important}
    [data-testid="stFileUploaderDropzone"] [data-testid="stFileUploaderDropzoneInstructions"],[data-testid="stFileUploaderDropzone"] small{display:none!important}
    [data-testid="stFileUploaderDropzone"] button{min-height:34px!important;padding:.25rem .8rem!important;border-radius:9px!important}
    [data-testid="stFileUploaderDropzone"] button [data-testid="stIconMaterial"]{display:none!important}
    .stButton button,[data-testid="stLinkButton"] a{box-sizing:border-box;max-width:100%;background:rgba(22,31,61,.86)!important;color:#daf9ff!important;border:1px solid rgba(97,220,255,.44)!important;min-height:2.55rem;height:auto;white-space:normal;overflow-wrap:anywhere;border-radius:12px!important;font-weight:650;letter-spacing:.025em;box-shadow:0 8px 20px rgba(5,8,28,.25)!important;transition:transform .18s ease,border-color .18s ease,box-shadow .18s ease}
    :focus-visible{outline:2px solid #8ff4ff!important;outline-offset:2px}
    .stButton button:hover,[data-testid="stLinkButton"] a:hover{border-color:#7af0ff!important;box-shadow:0 0 20px rgba(66,202,255,.2)!important;transform:translateY(-1px)}
    .stButton button[kind="primary"]{background:linear-gradient(105deg,#66f0ee,#9a8cff 105%)!important;color:#081326!important;border:0!important;min-height:3.45rem;font-size:1.08rem;font-weight:850;letter-spacing:.12em;box-shadow:0 0 22px rgba(83,222,255,.25),0 10px 30px rgba(58,49,143,.32)!important}
    .st-key-language-dropdown{display:flex;justify-content:flex-end}
    .st-key-language-dropdown [data-testid="stSelectbox"]{max-width:190px;margin-left:auto}
    .result{position:relative;overflow:hidden;box-sizing:border-box;max-width:100%;padding:1rem 1.1rem;border:1px solid rgba(105,216,255,.31);border-left-width:5px;border-radius:15px;background:rgba(16,21,44,.82);margin:.75rem 0;box-shadow:0 16px 40px rgba(2,4,18,.24);backdrop-filter:blur(14px);animation:result-enter .24s ease-out both}
    .xray-scanline{position:absolute;z-index:2;top:0;left:0;width:100%;height:2px;pointer-events:none;background:linear-gradient(90deg,transparent,#79f5ff 18%,#fff 50%,#79f5ff 82%,transparent);box-shadow:0 0 13px rgba(88,229,255,.9);animation:xray-scan 1.15s ease-out 1 both}
    @keyframes xray-scan{0%{top:0;opacity:0}8%{opacity:1}92%{opacity:.8}100%{top:100%;opacity:0}}
    @keyframes result-enter{from{opacity:.6;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
    .result h2{margin:.1rem 0 .55rem;color:#f2f6ff;font-size:1.35rem}.result p{margin:0;overflow-wrap:anywhere;color:#cad7f2}
    .result-next{margin:.8rem 0 0;padding:.65rem .8rem;border-radius:10px;background:rgba(75,106,173,.12);color:#d7e8ff;font-weight:600}
    .xray-heading{margin:.8rem 0 .15rem;color:#8ff4ff;font-size:1.05rem;font-weight:800;letter-spacing:.025em}
    .xray-note{margin:0 0 .65rem;color:#b7c6df;font-size:.86rem}
    .xray-timeline{margin:.65rem 0;padding:.85rem;border:1px solid rgba(105,216,255,.24);border-radius:14px;background:rgba(16,21,44,.62)}
    .xray-step{margin:.45rem 0;padding:.65rem .75rem;border-left:2px solid rgba(105,216,255,.54);border-radius:0 8px 8px 0;background:rgba(75,106,173,.1);overflow-wrap:anywhere}
    .xray-stop{border-left-color:#ffbe69;background:rgba(125,83,29,.24);color:#ffe0a2;font-weight:700}
    .threat{font:700 .85rem monospace;letter-spacing:.06em;padding:.65rem .8rem;border-radius:10px;margin:.6rem 0}
    .threat-high{background:rgba(131,31,64,.36);color:#ffafc3}.threat-review{background:rgba(125,83,29,.3);color:#ffe0a2}.threat-clear{background:rgba(23,108,105,.25);color:#a3f5e5}
    .domain{font-family:monospace;color:#8ff4ff;font-weight:700;overflow-wrap:anywhere}
    .scan-card{box-sizing:border-box;width:100%;margin:1rem 0 .55rem;padding:1.1rem 1.15rem;border:1px solid rgba(93,235,255,.55);border-radius:18px;background:linear-gradient(125deg,rgba(42,202,220,.17),rgba(131,92,240,.16)),rgba(13,18,40,.9);box-shadow:0 14px 38px rgba(13,31,80,.28)}
    .scan-card h2{margin:0 0 .3rem;color:#f1fbff;font-size:clamp(1.3rem,5vw,1.8rem);letter-spacing:.01em}.scan-card p{margin:0;color:#cbdcf5;overflow-wrap:anywhere}
    .st-key-money_direction_choices .stButton button{min-height:3.5rem;padding:.65rem 1rem;font-size:1.04rem;font-weight:750;white-space:normal;line-height:1.25}
    .money-flow{box-sizing:border-box;width:100%;margin:.65rem 0;padding:.9rem 1rem;border:1px solid rgba(104,225,255,.4);border-radius:16px;background:rgba(15,22,46,.78);overflow:hidden}
    .money-flow-nodes{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:.75rem;align-items:start;color:#eff8ff}
    .money-flow-nodes strong{min-width:0;overflow-wrap:anywhere}.money-flow-target{text-align:right;font-family:ui-monospace,monospace}
    .money-flow-track{position:relative;height:3.15rem;margin:.15rem .1rem 0;border-bottom:2px dashed rgba(120,211,255,.5)}
    .money-flow-coin{position:absolute;left:0;bottom:.3rem;display:grid;place-items:center;width:2.2rem;height:2.2rem;border-radius:50%;color:#27200a;background:linear-gradient(145deg,#fff0a0,#ffc436 68%,#e68c12);font-size:1.2rem;font-weight:900;box-shadow:0 0 18px rgba(255,190,55,.52);animation:money-coin-travel 1.45s cubic-bezier(.2,.7,.3,1) 1 both}
    @keyframes money-coin-travel{from{left:0}to{left:calc(100% - 2.2rem)}}
    .money-flow-frozen .money-flow-coin{left:0;animation:none}
    .money-flow-amount{margin-top:.35rem;color:#cbdcf5;font-weight:650;overflow-wrap:anywhere}
    .money-stop-card{box-sizing:border-box;width:100%;margin:.8rem 0;padding:1rem 1.1rem;border:2px solid #ff6678;border-radius:16px;background:linear-gradient(110deg,rgba(114,20,39,.96),rgba(71,15,38,.96));box-shadow:0 0 26px rgba(255,64,91,.22);color:#fff}
    .money-stop-card h2{margin:0 0 .35rem;color:#fff;font-size:1.45rem;font-weight:900;letter-spacing:.08em}.money-stop-card p{margin:0;font-size:1.05rem;font-weight:700;line-height:1.45;overflow-wrap:anywhere}
    [data-testid="stSpinner"]{width:100%;padding:.3rem 0 .55rem}
    [data-testid="stSpinner"] svg{display:none!important}
    [data-testid="stSpinner"]::after{content:"";display:block;height:3px;width:100%;border-radius:4px;background:linear-gradient(90deg,transparent,#72f1ff,transparent);box-shadow:0 0 13px rgba(88,229,255,.8);animation:scan 1.35s ease-in-out infinite}
    @keyframes scan{0%{transform:scaleX(.12);transform-origin:left;opacity:.45}50%{transform:scaleX(1);transform-origin:left;opacity:1}100%{transform:scaleX(.12);transform-origin:right;opacity:.45}}
    [data-testid="stExpander"],[data-testid="stAlert"],[data-testid="stRadio"],[data-testid="stCheckbox"]{background:rgba(14,19,39,.68)!important;border:1px solid rgba(97,220,255,.25)!important;border-radius:14px!important;color:#edf4ff!important}
    .emergency-fab{display:block;position:static;z-index:auto;width:100%;max-width:700px;box-sizing:border-box;margin:1rem auto;padding:15px;text-align:center;border-radius:14px;background:linear-gradient(105deg,#71f1ed,#a590ff);color:#091326!important;font-weight:850;letter-spacing:.08em;text-decoration:none;box-shadow:0 0 28px rgba(79,196,255,.32);overflow-wrap:anywhere}
    @media(max-width:760px){.block-container{padding:.55rem .72rem 1rem}.stTextArea textarea{min-height:120px!important}.brand{letter-spacing:.07em;margin:.35rem 0 .75rem}.money-flow{padding:.8rem}.money-flow-nodes{font-size:.88rem;gap:.45rem}.money-stop-card p{font-size:1rem}}
    @media(prefers-reduced-motion:reduce){*,*::before,*::after{animation-duration:.01ms!important;animation-iteration-count:1!important;scroll-behavior:auto!important;transition-duration:.01ms!important}.money-flow-coin{animation:none!important;left:0!important}}
    </style>""", unsafe_allow_html=True)
    demo = st.query_params.get("demo") == "1"
    lang = st.session_state.get("lang", "English")
    if lang not in TEXT:
        lang = "English"
    with st.container(key="language-dropdown"):
        _, language_col = st.columns([4, 1.5], gap="small")
        lang = language_col.selectbox(TEXT[lang]["language"], list(TEXT), index=list(TEXT).index(lang), format_func=lambda code: code, label_visibility="collapsed", key="lang")
    t = TEXT[lang]
    upload_action = json.dumps(t["upload_action"], ensure_ascii=False)
    st.markdown(f'<style>[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{{font-size:0!important}}[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{{content:{upload_action};font-size:.875rem}}</style>', unsafe_allow_html=True)
    st.markdown('<div class="brand">&#x1F6E1;&#xFE0F; SCAMSHIELD</div>', unsafe_allow_html=True)
    page = st.sidebar.radio(
        "ScamShield",
        (NAV_TEXT[lang]["home"], NAV_TEXT[lang]["response"], NAV_TEXT[lang]["golden"], NAV_TEXT[lang]["adaption"]),
        key=f"app_page_{lang}",
        label_visibility="collapsed",
    )
    if st.session_state.get("golden_mode") and page == NAV_TEXT[lang]["home"]:
        page = NAV_TEXT[lang]["golden"]
    elif page != NAV_TEXT[lang]["golden"]:
        st.session_state["golden_mode"] = False
    if page == NAV_TEXT[lang]["response"]:
        render_response_center(lang)
        return
    if page == NAV_TEXT[lang]["golden"]:
        render_golden_hour(lang)
        return
    if page == NAV_TEXT[lang]["adaption"]:
        render_adaption_page(lang)
        return
    if st.button(GOLDEN_HOUR_COPY[lang]["already_paid"], key="open_golden_hour", use_container_width=True):
        st.session_state["golden_mode"] = True
        st.rerun()
    money_copy = MONEY_DIRECTION_COPY[lang]
    st.markdown(
        f'<section class="scan-card"><h2>{html.escape(money_copy["scan_title"])}</h2>'
        f'<p>{html.escape(money_copy["scan_subtitle"])}</p></section>',
        unsafe_allow_html=True,
    )
    uploaded = st.file_uploader(
        money_copy["scan_upload"], type=["png", "jpg", "jpeg", "webp"],
        label_visibility="visible", key="uploaded_screenshot",
    )
    model, threshold = load_model()
    if demo:
        st.caption(t["sample_tag"])
        sample_scam = t["sample_scam_text"]
        sample_bank = t["sample_bank_text"]
        sample_cols = st.columns(3)
        sample_cols[0].button(t["sample_scam"], use_container_width=True, on_click=set_demo_text, args=(sample_scam, "scam"))
        sample_cols[1].button(t["sample_bank"], use_container_width=True, on_click=set_demo_text, args=(sample_bank, "bank"))
        sample_cols[2].button(t["sample_qr"], use_container_width=True, on_click=set_demo_qr)
        if st.session_state.get("demo_qr_error"):
            st.caption(t["qr_missing"])
    with st.expander(t["call_mode"]):
        st.caption(t["call_intro"])
        call_answers = [
            st.radio(t[key], (t["call_yes"], t["call_no"]), index=None, horizontal=True, key=f"call_{key}_{lang}")
            for key in ("call_otp", "call_money", "call_screen", "call_stay")
        ]
        if st.button(t["call_check"], key=f"call_advice_button_{lang}"):
            if any(answer is None for answer in call_answers):
                st.info(t["call_answer_all"])
            else:
                advice_key = "call_yes_advice" if t["call_yes"] in call_answers else "call_no_advice"
                st.session_state[f"call_advice_{lang}"] = {"answers": tuple(call_answers), "key": advice_key}
        saved_call_result = st.session_state.get(f"call_advice_{lang}")
        if saved_call_result and saved_call_result["answers"] == tuple(call_answers):
            st.warning(t[saved_call_result["key"]])
    with st.expander(t["quiz_title"]):
        st.caption(t["quiz_intro"])
        for index, message in enumerate(t["quiz_messages"]):
            st.markdown(f'**{t["quiz_sample"]} {index + 1}:** {message}')
            selected = st.radio(t["quiz_prompt"], (t["quiz_suspicious"], t["quiz_unclear"]), index=None, key=f"quiz_choice_{lang}_{index}")
            feedback_key = f"quiz_feedback_{lang}_{index}"
            if st.button(t["quiz_check"], key=f"quiz_check_{lang}_{index}"):
                if selected is None:
                    st.info(t["quiz_prompt"])
                else:
                    st.session_state[feedback_key] = selected
            if selected is not None and st.session_state.get(feedback_key) == selected:
                expected = t["quiz_suspicious"] if index < 4 else t["quiz_unclear"]
                reason = t["quiz_reasons"][index]
                if selected == expected:
                    st.success(t["quiz_correct"].format(reason=reason))
                else:
                    st.info(t["quiz_wrong"].format(answer=expected, reason=reason))
    message = st.text_area(t["message_label"], height=155, max_chars=MAX_MESSAGE_LENGTH + 1, placeholder=t["placeholder"], label_visibility="collapsed", key="message")
    message_to_check = message
    screenshot_seconds = 0.0
    image_data = uploaded.getvalue() if uploaded else st.session_state.get("demo_qr_bytes") if demo else None
    is_sample_qr = not uploaded and demo and bool(image_data)
    image_key = hashlib.sha256(image_data).hexdigest()[:12] if image_data else None
    upi_details_from_qr = None
    if image_data:
        image_started = time.perf_counter()
        qr_payload = ""
        image_error_key = validate_image(image_data)
        image_problem = t[image_error_key] if image_error_key else None
        if image_problem:
            st.warning(image_problem)
        else:
            if is_sample_qr:
                st.image(image_data, caption=t["sample_tag"], width=200)
            try:
                qr_payload = decode_qr(io.BytesIO(image_data))
            except ImportError:
                st.caption(t["qr_missing"])
            except Exception:
                logging.exception("QR decode failed for uploaded image")
                st.warning(t["image_bad"])
            if qr_payload:
                details = qr_details(qr_payload)
                st.markdown(f'**{t["qr_reveal"]}**')
                if details["type"] == "upi":
                    upi_details_from_qr = details
                    if len(details["upi_id"]) > MAX_MESSAGE_LENGTH:
                        st.warning(t["too_long"])
                        message_to_check = details["upi_id"]
                    else:
                        message_to_check = st.text_input(t["qr_upi"], value=details["upi_id"], max_chars=MAX_MESSAGE_LENGTH + 1, key=f"qr_payload_edit_{image_key}")
                    if details.get("payee"):
                        st.markdown(f'**{t["payee"]}:** {html.escape(details["payee"])}', unsafe_allow_html=True)
                    if details.get("amount"):
                        st.markdown(f'**{t["amount"]}:** {html.escape(details["amount"])} {html.escape(parse_qs(urlparse(qr_payload).query).get("cu", [""])[0])}', unsafe_allow_html=True)
                    st.caption(t["unverified"])
                else:
                    target = details["url"]
                    target_hosts = link_breakdown(target)
                    host = target_hosts[0]["host"] if target_hosts else target
                    st.markdown(f'{t["qr_link"]}: <span class="domain">{html.escape(host)}</span>', unsafe_allow_html=True)
                    if len(target) > MAX_MESSAGE_LENGTH:
                        st.warning(t["too_long"])
                        message_to_check = target
                    else:
                        message_to_check = st.text_input(t["qr_link"], value=target, max_chars=MAX_MESSAGE_LENGTH + 1, key=f"qr_payload_edit_{image_key}")
            elif uploaded and not image_problem:
                st.caption(t["qr_empty"])
                try:
                    import pytesseract
                    if not shutil.which("tesseract"):
                        st.caption(t["ocr_missing"])
                    else:
                        extracted = pytesseract.image_to_string(Image.open(io.BytesIO(image_data)), lang=OCR_LANG[lang])
                        if len(extracted) > MAX_MESSAGE_LENGTH:
                            st.warning(t["too_long"])
                            message_to_check = extracted
                        else:
                            text_key = f"ocr_text_{lang}_{image_key}"
                            st.text_area(t["edit"], value=extracted, height=155, max_chars=MAX_MESSAGE_LENGTH + 1, key=text_key)
                            message_to_check = st.session_state.get(text_key, extracted)
                except ImportError:
                    st.caption(t["ocr_missing"])
                except Exception:
                    logging.exception("OCR failed for uploaded image")
                    st.caption(t["image_bad"])
        screenshot_seconds = time.perf_counter() - image_started
    money_details = upi_details_from_qr or upi_payment_details(message_to_check)
    if upi_details_from_qr and standalone(message_to_check.strip())[1] == "upi":
        money_details = dict(upi_details_from_qr, upi_id=message_to_check.strip())
    if money_details:
        render_money_direction(money_details, lang, image_data if uploaded else None)
    else:
        for key in list(st.session_state):
            if key.startswith("money_direction_"):
                st.session_state.pop(key, None)
    prior_message = st.session_state.get("checked_message")
    prior_image_key = st.session_state.get("checked_image_key")
    if prior_message is not None and (message_to_check.strip() != prior_message or image_key != prior_image_key):
        st.session_state.pop("result", None)
        st.session_state.pop("checked_message", None)
        st.session_state.pop("checked_image_key", None)
        st.session_state.pop("checked_language", None)
        st.session_state.pop("feedback_open", None)
        st.session_state.pop("xray_selected", None)
    elif prior_message is not None and st.session_state.get("checked_language") != lang:
        refreshed = inspect(prior_message, model, threshold, lang)
        refreshed["elapsed_seconds"] = st.session_state.get("result", {}).get("elapsed_seconds")
        st.session_state["result"] = refreshed
        st.session_state["checked_language"] = lang
        st.session_state.pop("xray_selected", None)
        history = st.session_state.get("history", [])
        if history and history[0].get("message") == mask(prior_message)[:100]:
            history[0]["result_key"] = refreshed["verdict_key"]
    if st.button(t["check"], type="primary", use_container_width=True):
        candidate = message_to_check.strip()
        error_key = input_error(candidate)
        if error_key:
            st.warning(t[error_key])
        elif candidate:
            check_started = time.perf_counter()
            with st.spinner(t["checking"]):
                result = inspect(candidate, model, threshold, lang)
            result["elapsed_seconds"] = time.perf_counter() - check_started + screenshot_seconds
            st.session_state["result"] = result
            st.session_state["checked_message"] = candidate
            st.session_state["checked_image_key"] = image_key
            st.session_state["checked_language"] = lang
            st.session_state.pop("xray_selected", None)
            history = st.session_state.setdefault("history", [])
            history.insert(0, {"at": datetime.now().strftime("%H:%M"), "result_key": result["verdict_key"], "message": mask(candidate)[:100]})
            del history[10:]
        else:
            st.warning(t["no_text"])
    st.caption(t["privacy"])
    result = st.session_state.get("result")
    if result:
        band_color = {"red": "#EF5368", "amber": "#F0B647", "green": "#00C98A"}.get(result.get("band"), "#F0B647")
        checked_message = st.session_state.get("checked_message", "")
        if result.get("probability") is None and not result.get("format"):
            st.caption(t["model_missing"])
        if result.get("band"):
            meter_key = {"red": "level_high", "amber": "level_review", "green": "level_clear"}[result["band"]]
            meter_class = {"red": "threat-high", "amber": "threat-review", "green": "threat-clear"}[result["band"]]
            st.markdown(f'<div class="threat {meter_class}">{t["threat"]} · {t[meter_key]}</div>', unsafe_allow_html=True)
        reasons = result.get("reasons") or (["Format only"] if result.get("format") else [t["reason_none"]] if result.get("band") == "green" else [t["reason_unclear"]])
        if reasons:
            short_reasons = " · ".join(t["flag_map"].get(reason, t["reason_map"].get(reason, t["flag_lookalike_chars"] if reason == "Lookalike characters possible" else t["reason_unclear"])) for reason in reasons)
            st.markdown("**" + t["reasons"] + "** · " + short_reasons)
        links = result.get("links", link_breakdown(checked_message))
        tricks = detect_tricks(checked_message, links, lang)
        for item in links:
            st.markdown(f'<div>{t["qr_link"]}: <span class="domain">{html.escape(item["host"])}</span></div>', unsafe_allow_html=True)
            for flag in item["flags"]:
                st.caption(t["flag_map"].get(flag, t["flag_lookalike_chars"] if flag == "Lookalike characters possible" else t["reason_unclear"]))
        next_key = "next_risk" if result.get("band") == "red" else "next_format" if result.get("format") else "next_unavailable" if result.get("probability") is None else "next_review" if result.get("band") == "amber" else "next_format"
        st.markdown(f'<div class="result-next">{html.escape(t[next_key])}</div>', unsafe_allow_html=True)
        st.caption(t["no_safe"])
        st.markdown(f'<div class="result" style="border-left-color:{band_color}"><span class="xray-scanline" aria-hidden="true"></span><h2>{html.escape(t[result["verdict_key"]])}</h2><p>{html.escape(checked_message)}</p></div>', unsafe_allow_html=True)
        xray = XRAY_COPY[lang]
        kind = scam_type(checked_message, lang)
        if tricks:
            st.markdown(f'<div class="xray-heading">{html.escape(xray["title"])}</div><div class="xray-note">{html.escape(xray["pattern"])}</div>', unsafe_allow_html=True)
            if kind and result.get("band") in ("red", "amber"):
                st.markdown(f'**{t["type_label"]}:** {t["type_map"][kind]}')
            st.markdown(f'**{html.escape(xray["tricks_title"])}**')
            trick_labels = {
                "urgency": t["reason_map"]["Urgent pressure"],
                "authority": t["reason_map"]["Authority threat"],
                "fear": xray["fear_label"],
                "reward": t["reason_map"]["Prize or job offer"],
                "secret": t["reason_map"]["Requests secret codes"],
                "payment": t["reason_map"]["Payment request"],
                "link": t["reason_map"]["Unusual or shortened link"],
            }
            scope = hashlib.sha256(f"{lang}\0{checked_message}".encode("utf-8")).hexdigest()[:12]
            for row_start in range(0, len(tricks), 2):
                trick_columns = st.columns(2, gap="small")
                for offset, trick in enumerate(tricks[row_start:row_start + 2]):
                    if trick_columns[offset].button(trick_labels[trick], key=f"xray_{scope}_{trick}", use_container_width=True):
                        st.session_state["xray_selected"] = trick
            selected_trick = st.session_state.get("xray_selected")
            if selected_trick in tricks:
                st.caption(xray["explanations"][selected_trick])
            timeline = timeline_for(kind, result.get("band"), lang)
            if timeline:
                first_step, second_step, stop_action = timeline
                timeline_markup = "".join(f'<div class="xray-step">{html.escape(step)}</div>' for step in (first_step, second_step))
                timeline_markup += f'<div class="xray-step xray-stop"><strong>{html.escape(xray["stop"])}</strong> · {html.escape(stop_action)}</div>'
                st.markdown(f'<section class="xray-timeline"><h3>{html.escape(xray["timeline_title"])}</h3>{timeline_markup}</section>', unsafe_allow_html=True)
        if result.get("format"):
            st.caption(t["only_format"])
        components.html(speech_button_html(t[result["verdict_key"]], t[next_key], lang, t["read_aloud"], t["stop_reading"]), height=58)
        if result.get("risk"):
            st.link_button(t["action_site"], "https://cybercrime.gov.in", use_container_width=True)
            copy_text = json.dumps(t["family"], ensure_ascii=False)
            components.html(f"""<button id="copy-warning" style="width:100%;min-height:54px;border-radius:14px;border:1px solid #3b5574;background:#14263d;color:#edf6ff;font-size:16px;font-weight:700;cursor:pointer">{html.escape(t['action_copy'])}</button>
            <script>const b=document.getElementById('copy-warning'); b.onclick=async()=>{{try{{await navigator.clipboard.writeText({copy_text});b.textContent={json.dumps(t['copied'], ensure_ascii=False)};}}catch(e){{b.textContent={json.dumps(t['copy_unavailable'], ensure_ascii=False)};}}}};</script>""", height=65)
        if st.button(t["feedback"], use_container_width=True): st.session_state["feedback_open"] = True
        if st.session_state.get("feedback_open"):
            choice = st.radio(t["feedback"], t["feedback_options"], horizontal=True)
            feedback_copy = FEEDBACK_COPY[lang]
            consent = st.checkbox(feedback_copy["consent"])
            if st.button(t["send"]):
                if consent:
                    choice_code = ("incorrect_warning", "missed_risk", "other")[t["feedback_options"].index(choice)]
                    language_code = tuple(TEXT).index(lang)
                    try:
                        if os.environ.get("DATABASE_URL"):
                            save_feedback(choice_code, lang)
                            st.success(feedback_copy["saved_database"])
                        else:
                            st.session_state.setdefault("feedback", []).append({"choice_code": choice_code, "language_code": language_code})
                            st.success(feedback_copy["saved_session"])
                    except Exception as error:
                        logging.error("Feedback database insert failed (%s)", type(error).__name__)
                        st.error(feedback_copy["save_failed"])
                else: st.info(feedback_copy["consent"])
    st.divider()
    st.markdown(f'<a class="emergency-fab" href="tel:1930">{html.escape(t["action_call"])}</a>', unsafe_allow_html=True)
    with st.expander(t["checklist"]):
        st.write(t["step_one"])
        st.write(t["step_two"])
        st.write(t["step_three"])
        st.write(t["step_four"])
        st.write(t["step_five"])
    if st.session_state.get("history"):
        with st.expander(t["history"]):
            for row in st.session_state["history"]: st.write(f'{row["at"]} · {TEXT[lang].get(row.get("result_key"), t["reason_unclear"])} · {row["message"]}')
            if st.button(t["clear"]): st.session_state["history"] = []; st.rerun()
    with st.expander(t["complaint"]):
        st.caption(t["privacy_note"])
        channel = st.selectbox(t["channel"], [t[x] for x in ("sms", "whatsapp", "phone", "email", "other")])
        happened = st.date_input(t["date"], value=date.today())
        amount = st.number_input(t["amount"], min_value=0, step=100)
        notes = st.text_area(t["notes"], max_chars=1500)
        try:
            font_candidates = pdf_font_candidates(lang)
            font = next((path for path in font_candidates if path.exists()), None)
            if lang != "English" and font is None:
                raise ValueError(t["pdf_font_missing"])
            data = pdf_bytes([t["complaint"], f'{t["date"]}: {happened}', f'{t["channel"]}: {channel}', f'{t["amount"]}: {amount}', f'{t["notes"]}: {mask(notes)}'], font)
            st.download_button(t["download"], data, "complaint.pdf", "application/pdf", use_container_width=True)
        except ImportError: st.error(t["pdf_missing"])
        except ValueError as error: st.error(str(error))
        except Exception:
            logging.exception("Unable to generate complaint PDF")
            st.error(t["pdf_missing"])


if __name__ == "__main__": main()
