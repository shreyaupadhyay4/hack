Copy and paste this into the GitHub repository’s `README.md`:

````markdown
# ScamShield

**Try the app:** [Open ScamShield](https://scamshield-1k4b.onrender.com)  
**Source code:** [GitHub repository](https://github.com/shreyaupadhyay4/hack)

ScamShield helps people pause and check suspicious messages, links, and UPI payment requests. It also offers steps for people who may already have paid a scammer.

ScamShield is a warning tool, not a bank or a guarantee. A low-risk result does not prove that a message or payment request is safe. Verify important requests through an official channel.

## What it does

- Checks pasted messages, links, phone numbers, and UPI IDs.
- Reads screenshots and QR images using OCR and QR decoding.
- Shows Scam X-ray explanations when it finds trick cues or a suspicious link.
- Helps users check the direction of a UPI payment request before paying.
- Provides Golden Hour recovery steps and an evidence PDF for people who already paid.
- Supports English, Hindi, Punjabi, Bengali, Marathi, Tamil, and Telugu.

## User flow

### Check a message or link

1. Choose a language.
2. Paste a message or link, or upload a screenshot.
3. Select **Check**.
4. Read the risk level, reasons, and suggested next action.
5. If Scam X-ray finds a trick cue or suspicious link, select a label to see its explanation.
6. Verify important requests through the organisation's official app, website, or phone number.

### Check a UPI QR before paying

1. Upload the QR image in **Scan before you pay**.
2. Choose **I will receive money**, **I will pay**, or **Not sure**.
3. If you expected to receive money or are unsure, read the stop warning. Approving a UPI collect request sends money from you.
4. If you expected to pay, check the UPI ID and amount. Confirm the recipient through another trusted channel.
5. ScamShield does not open payment apps or decoded links. A displayed payee name is not verified.

### If you already paid

1. Select **I already paid**. Call your bank and 1930 first; you do not need to complete a form before calling.
2. Add screenshots such as a payment receipt, bank SMS, or chat.
3. Review and confirm or edit extracted details. Missing values are left blank.
4. Review the timeline and any conflicts, then create an evidence PDF or copy a call script.
5. Use the delete control to clear the session evidence. ScamShield does not promise a refund.

## Run locally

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

Screenshot OCR outside Docker requires Tesseract with `eng`, `hin`, `pan`, `ben`, `mar`, `tam`, and `tel` language data. Users can type or paste text if OCR is unavailable.

## Deploy on Render

The repository includes a Dockerfile with Python dependencies, Tesseract language packs, and Indic PDF fonts.

1. Connect the GitHub repository to a new Render Web Service.
2. Select **Docker** and use the repository root.
3. Deploy the selected branch.
4. Set `DATABASE_URL` only if you want consented anonymous feedback stored in PostgreSQL. It is not required to run the app.

Keep database URLs and API keys in the hosting provider's environment settings. Do not commit `.env` or `.streamlit/secrets.toml`. `ADAPTION_API_KEY` is only for the separate training utility and is not needed by the deployed app.

## Privacy and limitations

- Scan text, decoded QR data, OCR text, and uploaded images are not written to the feedback database.
- With consent and `DATABASE_URL` configured, the database stores only the feedback category, interface language, and submission time.
- Session data is temporary. Do not use it as permanent evidence storage.
- ScamShield does not verify sender identity, payee ownership, or website reputation.
- Scam patterns and translations can be incomplete. Confirm important requests through a known official channel.
- Demo examples are synthetic and are not real reports or payment destinations.
- Model results are not a guarantee for other languages, new scams, or future messages.

The separate `adapt.py` training utility can upload its local CSV files to Adaption and use paid credits. It is not part of the app's runtime. Do not put real user messages in training files.

## Project files

- `app.py` - Streamlit app and user flows.
- `model.joblib` - classifier bundle.
- `common.py`, `translations.py`, and `*_copy.py` - shared helpers and interface text.
- `golden_hour.py` - recovery evidence processing.
- `feedback_store.py` - consented feedback database writes.
- `Dockerfile` and `requirements.txt` - runtime and deployment setup.
- `tests/` - automated tests.
- `synthetic_training.csv` and `qa/` - training and test material. The Adaption review CSV is a draft and has not been human-checked.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
````
