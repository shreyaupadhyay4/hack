# ScamShield

ScamShield is a Streamlit app that helps people pause and check suspicious messages, links, and UPI payment requests. It also provides steps for people who may already have paid a scammer.

ScamShield is a warning tool, not a bank or a guarantee. A low-risk result does not prove that a message or payment request is safe. Verify important requests through an official channel.

## Main user flow

### Check a message, link, number, or UPI ID

1. Choose a language from the menu at the top.
2. Paste the message or link into the text box. You can also upload a screenshot.
3. Select **Check**.
4. Read the risk level, reasons, and suggested next action.
5. If Scam X-ray finds a visible trick or suspicious link, open its trick labels for short explanations. A timeline appears only for a recognized scam pattern with a high or review result.
6. Verify through the organisation's official app, website, or phone number before acting.

### Check a UPI QR before paying

1. Upload a QR image in **Scan before you pay**.
2. If it contains a UPI payment request, choose **I will receive money**, **I will pay**, or **Not sure**.
3. If you expected to receive money or are unsure, ScamShield shows a stop warning. Approving a UPI collect request sends money from you.
4. If you expected to pay, check the UPI ID and amount, then confirm the recipient using another trusted channel. A displayed name is not verified.
5. ScamShield does not open a payment app or the decoded link.

### If you already paid

1. Select **I already paid**. Call your bank and 1930 first; the form is not required before calling.
2. Add screenshots such as a receipt, bank SMS, or chat.
3. Review every extracted amount, date, time, transaction ID, UPI ID, or phone number. Edit or confirm each value; missing values are left blank.
4. Review the timeline and any conflicts, then make an evidence PDF or copy a call script.
5. Use the delete control to clear the session evidence. ScamShield does not promise a refund.

## Languages and files

The interface supports English, Hindi, Punjabi, Bengali, Marathi, Tamil, and Telugu. Screenshot OCR uses Tesseract and the matching language data. Uploaded images are processed by the running app and kept in the Streamlit session for these flows.

The app is intended not to store scan text, decoded QR data, OCR text, or uploaded images in its feedback database. If a user explicitly consents to feedback and `DATABASE_URL` is configured, the database stores only the feedback category, interface language, and submission time. Without that setting, feedback stays in the current session. Avoid entering passwords or full payment credentials.

The separate `adapt.py` training utility can upload its local CSV files to Adaption and use paid credits. It is not part of the app's runtime. Do not run it unless you intentionally want to send that training data to the service. Never put real user submissions in training files.

## Run locally

Use Python 3.12, which matches the Docker image and pinned model dependencies.

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
streamlit run app.py
```

Linux or macOS:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
streamlit run app.py
```

For OCR outside Docker, install Tesseract with `eng`, `hin`, `pan`, `ben`, `mar`, `tam`, and `tel` language data. Without Tesseract, users can still paste or type the message text.

## Deploy on Render

The repository includes a Dockerfile that installs Python dependencies, Tesseract language packs, and Indic PDF fonts.

1. Push the repository to GitHub when you are ready.
2. In Render, create a **New Web Service** and connect the repository.
3. Select **Docker**, keep the repository root as the root directory, and deploy the selected branch.
4. Add `DATABASE_URL` only if you want consented anonymous feedback stored in a PostgreSQL database. It is not required to run the app.

Keep database URLs and API keys in the hosting provider's environment settings. Do not commit `.env` or `.streamlit/secrets.toml`. `ADAPTION_API_KEY` is not needed by the deployed app; it is only used by the separate training utility.

## Project map

- `app.py` - Streamlit pages and user flows.
- `model.joblib` - existing classifier bundle. Do not load model files from untrusted sources.
- `common.py`, `translations.py`, and `*_copy.py` - shared helpers and language-specific interface text.
- `golden_hour.py` - recovery evidence processing.
- `feedback_store.py` - consented, minimal feedback database writes.
- `Dockerfile` and `requirements.txt` - Render runtime.
- `tests/` - automated checks for UI behavior, QR handling, translations, recovery flows, and storage.
- `synthetic_training.csv` and `qa/` - training and test material. The 105-row Adaption review file is marked as a draft and has not been human-checked.

## Safety and limits

- ScamShield does not verify a sender's identity, a payee's legal name, or a website's reputation.
- Scam patterns and language translations can be incomplete. Ask someone you trust or contact the institution through a known official channel.
- Scans and uploads stay in the app session, which is temporary. Do not treat Streamlit session storage as permanent evidence storage.
- The sample/demo content is synthetic. Do not use it as a real payment destination or report.
- The model's recorded evaluation is not a guarantee for other languages, new scams, or future messages.

## Tests

Run the full test suite with:

```sh
python -m pytest -q
```
