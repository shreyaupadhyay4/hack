# ScamShield

ScamShield is a small Streamlit app for reviewing suspicious messages and payment links. The goal is to give people a quick pause point before replying, opening a link, or paying.

## How it works

- The saved model bundle is loaded once with `st.cache_resource`; the bundle supplies `model` and `threshold`.
- A result band uses the model probability internally: red at `threshold + 0.15`, amber at `threshold - 0.10`, green below that. The app does not display a numeric score. Green says “No strong scam signs”; it does not certify a message as safe.
- Text rules add short reasons and a scam type when a red or amber result has one clear keyword match. They do not alter the model band.
- QR images are decoded locally with OpenCV. UPI QR data can show its payee label, UPI ID, and requested amount; the displayed payee name is explicitly unverified. Link QR data shows the host. The app does not open decoded links.
- Link text is parsed locally to show the hostname and identify known shorteners, literal IP hosts, and possible brand lookalikes.
- Screenshot OCR uses Tesseract with English, Hindi, and Punjabi language data. Text is editable before checking.
- History stays in Streamlit session state. After consent, only a feedback category and selected language are stored in Render Postgres when `DATABASE_URL` is configured; otherwise that anonymous feedback stays in the current session. Scan text, URLs, UPI IDs, QR payloads, OCR text, and images are not written to the database.
- A fixed 1930 action and first-10-minutes checklist remain available on the page.

## Setup and run

Use Python 3.14 to match the environment used for the fresh-install check. Install the Python dependencies and run the tests and app:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
streamlit run app.py
```

On Linux or macOS, activate with `source .venv/bin/activate`. Install Tesseract plus the `eng`, `hin`, and `pan` trained data before running OCR. Streamlit Community Cloud installs these through `packages.txt`.

## Optional persistent feedback storage

The app stores feedback only after the user checks the consent box. With `DATABASE_URL` set, it writes the selected feedback category and interface language to the `scamshield_feedback` table in PostgreSQL. It never stores the scan input, payment details, decoded QR, or uploaded image. Without a database URL, it keeps the same anonymous feedback in session state only.

For Render, create a Postgres database in the same region as the web service, then add its internal connection URL to the web service as `DATABASE_URL`. Keep that URL in Render's environment settings; do not commit it. The app creates its small feedback table when the first consented feedback is saved.

## Offline laptop demo

On this Windows laptop, run the app with one command from PowerShell:

```powershell
.\run_demo.cmd
```

The script uses the repository’s existing `.venv`, binds Streamlit to `127.0.0.1`, and does not contact a hosted app. The first-time Python environment setup requires internet unless all pinned packages are already cached. Keep `.venv` on the laptop for offline starts.

Offline behavior and remaining machine requirements:

- Text entry, link/phone/UPI format checks, QR decoding, PDF creation, language switching, and session history run locally.
- The trained model file is local. On this Windows machine, Application Control blocks scikit-learn’s `_vector_sentinel` DLL, so model-backed message predictions are unavailable until that device policy permits the installed DLL. The app reports the unavailable state instead of inventing a result.
- Screenshot OCR needs a locally installed Tesseract executable with `eng`, `hin`, and `pan` data. Tesseract is not installed on this laptop; OCR will report unavailable. `packages.txt` covers the Community Cloud Linux install.
- Opening `cybercrime.gov.in` needs internet. Calling 1930 needs the phone network. The app does not need either for local text or QR checks.

Open `http://localhost:8501/?demo=1` for the explicitly marked sample scam, sample bank alert, and synthetic UPI QR. The sample UPI recipient is not a real payment destination.

## Deploy to Render with Docker

The `Dockerfile` uses Python 3.12, installs Tesseract with English, Hindi, and Punjabi data, installs the pinned Python dependencies, and starts Streamlit on Render's `PORT` at `0.0.0.0`. It also installs Noto fonts for Hindi and Punjabi complaint PDFs. `.dockerignore` keeps `.env`, local data, model evaluation files, backups, and virtual environments out of the build context while retaining `app.py`, `model.joblib`, `common.py`, and `.streamlit/config.toml`.

Before pushing, check `git status` and confirm `.env` and local data are ignored. In Render, choose **New > Web Service**, connect the repository, select **Docker**, choose a plan, and deploy. The Dockerfile supplies the start command. No app runtime secrets are required; `ADAPTION_API_KEY` is only used by the separate training utility.

For a local image check, run `docker build -t scamshield .` and `docker run --rm -p 10000:10000 -e PORT=10000 scamshield`. Render's Free web services spin down after 15 minutes without inbound traffic, and their local filesystem is ephemeral; feedback and history in this app are session-only.

## Recorded model evaluation

`metrics.json` records a held-out evaluation of 185 English messages. It reports 95.7% accuracy, 95.6% precision, 95.6% recall, and 95.6% F1, with 4 missed scams and 4 false alarms. These are the recorded test-set results, not a guarantee for other languages or future messages. Hindi and Punjabi model quality has not been measured here.

## Tests run for this update

The test suite covers model threshold bands, UPI QR decode and field extraction, synthetic demo QR data, shortener/IP/lookalike flags, clear-only scam-type matching, generated Hindi/Punjabi PDFs, oversized and corrupt images, blank/emoji-only/long input guards, demo controls, screenshot fallback, language-aware result updates, and the emergency action and timing UI. It passed all 16 tests in the local Python 3.14.3 environment installed from the pinned requirements. Browser checks covered 360px and desktop layouts, all language switches, upload validation, repeat checks, feedback, history clearing, demo controls, and PDF download in all three languages.

Run it with:

```powershell
python -m unittest discover -s tests -v
```

## Model update workflow

`synthetic_training.csv` contains 220 explicitly marked synthetic examples (160 genuine, 60 scam) across English, Hindi, Punjabi, and Hinglish. `qa/holdout40.csv` is a separate 40-message evaluation set and is not read by `train.py`. The training script selects its threshold from repeated out-of-fold training predictions and writes only `model.candidate.joblib`. `evaluate_holdout.py` evaluates the old and candidate models on that holdout and replaces `model.joblib` only if false alarms fall and missed scams do not rise.

In this workspace the comparison is currently blocked: Windows Application Control rejects scikit-learn's `_vector_sentinel` DLL during both model loading and training. The existing model remains unchanged; `qa/holdout_results.json` records the messages as not evaluated, not as correct or incorrect predictions.

## Known limits

- Model output depends on a compatible scikit-learn runtime. On this Windows machine, Application Control blocked a scikit-learn compiled extension during model loading. The app handles that failure and shows a short unavailable message; local model predictions on this machine could not be verified.
- Render deployment itself has not been performed from this workspace. The Docker image still needs a deployment smoke check.
- Screenshot OCR requires the Tesseract executable and all three language packs. If they are absent or the image cannot be read, the app gives a short error and accepts typed text instead.
- Streamlit owns the uploader’s accessible button name and date-picker controls. The visible upload action is translated, while its screen-reader name can remain “Upload”; calendar chrome follows Streamlit/browser locale behavior.
- Domain lookalike checks are lexical hints only. They do not query reputation, ownership, or destination content.
- PDF output uses local or Cloud Noto/Nirmala fonts and HarfBuzz shaping. It has been generated locally for Hindi and Punjabi, but rendering can vary by PDF viewer.

## Demo day checklist

- [ ] Keep `.venv`, `model.joblib`, `app.py`, and `.streamlit/config.toml` in this folder.
- [ ] Run `python -m pip check` once before the event; it must report no broken requirements.
- [ ] Start with `.\run_demo.cmd` and confirm `http://127.0.0.1:8501` opens.
- [ ] If Streamlit shows its one-time “Help agents” prompt, dismiss it before presenting the app.
- [ ] Turn off Wi-Fi and check the local page still opens. Streamlit usage metrics are disabled in the project config and launcher.
- [ ] Try a format-only phone or UPI check, the sample QR in `?demo=1`, each language button, and one complaint PDF download.
- [ ] On this laptop, do not promise model-backed verdicts until Windows Application Control permits the scikit-learn DLL. Do not present the unavailable state as a detection result.
- [ ] Screenshot OCR needs a local Tesseract install; otherwise show the friendly unavailable message and use typed text.
- [ ] Keep the sample label visible whenever using `?demo=1`; sample messages and the sample QR are not real reports or payment destinations.

## 30-second fallback if the app stops

Say:

- **0–10 seconds:** “The local app stopped, so it has not returned a verdict. I won’t guess one.”
- **10–20 seconds:** “For a real message, verify through the sender’s official app or website before acting.”
- **20–30 seconds:** “If money was lost, contact the bank and call 1930. I’ll restart the local demo if time allows.”
