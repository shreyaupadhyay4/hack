# ScamShield

**Try ScamShield:** [Open the live app](https://scamshield-1k4b.onrender.com)  
**Source code:** [View the GitHub repository](https://github.com/shreyaupadhyay4/hack)

ScamShield helps you pause and check suspicious messages, links, and UPI payment requests. If you may already have paid, it also helps you gather details and prepare for contacting your bank.

ScamShield can make mistakes. A low-risk result does not prove something is safe. Check important requests through an official channel.

## How to use ScamShield

### Check a message or link

1. Choose a language from the menu.
2. Paste the message, link, number, or UPI ID. You can also upload a screenshot.
3. Select **Check**.
4. Read the risk level, reasons, and suggested next step.
5. If Scam X-ray finds a trick or suspicious link, select a label to see why it may be concerning.
6. Check with the organisation through its official app, website, or phone number before acting.

### Check a UPI QR before paying

1. Upload the QR image under **Scan before you pay**.
2. Choose **I will receive money**, **I will pay**, or **Not sure**.
3. If you expected to receive money or you’re unsure, ScamShield shows a stop warning. Approving a UPI payment request sends money from you.
4. If you expected to pay, check the UPI ID and amount. Confirm the recipient another way before paying.
5. ScamShield won’t open a payment app or the link in the QR. A displayed payee name is not verified.

### If you already paid

1. Select **I already paid**. Call your bank and 1930 first; you don’t need to fill out the form before calling.
2. Add screenshots such as a payment receipt, bank SMS, or chat.
3. Review the details ScamShield reads. Confirm or edit them; missing details are left blank.
4. Review the timeline and any conflicts. You can then create an evidence PDF or copy a call script.
5. Use the delete control to clear the session evidence. ScamShield cannot promise a refund.

## Languages and privacy

ScamShield supports English, Hindi, Punjabi, Bengali, Marathi, Tamil, and Telugu. Screenshot reading uses Tesseract OCR.

Uploaded images and scan details are handled in the app session. With consent and `DATABASE_URL` configured, the feedback database stores only a feedback category, interface language, and submission time. It does not store scan text, QR data, OCR text, or uploaded images. Without `DATABASE_URL`, feedback stays in the current session.

The separate `adapt.py` training utility can send its local CSV files to Adaption and use paid credits. It isn’t part of the running app. Don’t put real user messages in training files.

## Run it locally

Use Python 3.12.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
streamlit run app.py
```

### Linux or macOS

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
streamlit run app.py
```

For OCR outside Docker, install Tesseract with the `eng`, `hin`, `pan`, `ben`, `mar`, `tam`, and `tel` language data. You can still type or paste a message if OCR isn’t available.

## Deploy on Render

The repository includes a Dockerfile with Python dependencies, Tesseract language packs, and fonts for Indic-language PDFs.

1. Connect this GitHub repository to a new Render Web Service.
2. Select **Docker** and use the repository root.
3. Deploy the branch you want to use.
4. Set `DATABASE_URL` only if you want consented feedback saved to PostgreSQL. It’s optional.

Keep database URLs and API keys in your hosting provider’s environment settings. Don’t commit `.env` or `.streamlit/secrets.toml`. `ADAPTION_API_KEY` is only for the separate training utility; the deployed app doesn’t need it.

## Project files

- `app.py` - the Streamlit app and its user flows.
- `model.joblib` - the classifier bundle.
- `common.py`, `translations.py`, and `*_copy.py` - shared helpers and translated text.
- `golden_hour.py` - recovery evidence processing.
- `feedback_store.py` - consented feedback database writes.
- `Dockerfile` and `requirements.txt` - app runtime and deployment setup.
- `tests/` - automated tests.
- `synthetic_training.csv` and `qa/` - training and test material. The Adaption review CSV is a draft and has not been human-checked.

## A few things to keep in mind

- ScamShield can’t verify who sent a message, who owns a UPI ID, or whether a website is reputable.
- Scam patterns and translations may be incomplete. Check important requests through a known official channel.
- Session data is temporary; don’t rely on it as permanent evidence storage.
- Demo examples are synthetic, not real reports or payment destinations.
- Model results aren’t guarantees for other languages, new scams, or future messages.

## License

ScamShield is available under the MIT License. See [LICENSE](LICENSE).
