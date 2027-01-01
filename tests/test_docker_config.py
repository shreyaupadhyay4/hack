from pathlib import Path
import json
from fnmatch import fnmatchcase

from evaluate_holdout import safe_error_summary


ROOT = Path(__file__).resolve().parents[1]


def test_docker_runtime_contains_app_dependencies_and_excludes_local_secrets():
    requirements = set((ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines())
    assert "streamlit==1.69.0" in requirements
    assert "pandas==3.1.2" in requirements
    assert "joblib==1.6.0" in requirements
    assert "scikit-learn==1.10.0" in requirements
    assert "Pillow==13.0.0" in requirements
    assert "pytesseract==0.3.13" in requirements
    assert "opencv-python-headless==5.1.0.95" in requirements
    assert "reportlab==5.2.0" in requirements
    assert "uharfbuzz==0.57.0" in requirements
    assert "psycopg[binary]==3.3.11" in requirements

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "tesseract-ocr-hin" in dockerfile
    assert "tesseract-ocr-pan" in dockerfile
    assert "tesseract-ocr-ben" in dockerfile
    assert "tesseract-ocr-mar" in dockerfile
    assert "tesseract-ocr-tam" in dockerfile
    assert "tesseract-ocr-tel" in dockerfile
    assert "fonts-noto-core" in dockerfile
    assert "${PORT:-10000}" in dockerfile

    community_packages = set((ROOT / "packages.txt").read_text(encoding="utf-8").splitlines())
    assert {"tesseract-ocr", "tesseract-ocr-hin", "tesseract-ocr-pan", "tesseract-ocr-ben", "tesseract-ocr-mar", "tesseract-ocr-tam", "tesseract-ocr-tel"} <= community_packages

    ignored = {line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}
    assert ".env" in ignored
    assert ".streamlit/secrets.toml" in ignored
    assert "history.json" in ignored
    assert "queue.csv" in ignored
    assert "data" in ignored
    assert "qa" in ignored
    assert "model.joblib" not in ignored
    assert "common.py" not in ignored
    assert ".streamlit" not in ignored
    assert "translations.py" not in ignored
    assert "*feedback*" not in ignored
    assert "*feedback*.csv" in ignored
    assert "*feedback*.json" in ignored
    assert not any(fnmatchcase("feedback_store.py", pattern) for pattern in ignored)
    assert not any(fnmatchcase("feedback_copy.py", pattern) for pattern in ignored)


def test_evaluation_report_error_summary_does_not_include_local_paths():
    local_path = ROOT / "model.candidate.joblib"
    error = FileNotFoundError(f"missing file: {local_path}")
    assert safe_error_summary(error) == "FileNotFoundError"

    report_path = ROOT / "qa" / "holdout_results.json"
    report_text = report_path.read_text(encoding="utf-8")
    report = json.loads(report_text)
    assert "shrey" not in report_text.lower()
    assert report["load_errors"] == {"before": "ImportError", "after": "FileNotFoundError"}
