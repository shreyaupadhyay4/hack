from pathlib import Path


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

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in dockerfile
    assert "tesseract-ocr-hin" in dockerfile
    assert "tesseract-ocr-pan" in dockerfile
    assert "fonts-noto-core" in dockerfile
    assert "${PORT:-10000}" in dockerfile

    ignored = {line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}
    assert ".env" in ignored
    assert "data" in ignored
    assert "model.joblib" not in ignored
    assert "common.py" not in ignored
    assert ".streamlit" not in ignored
