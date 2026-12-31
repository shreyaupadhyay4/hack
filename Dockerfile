FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-hin tesseract-ocr-pan tesseract-ocr-ben \
    tesseract-ocr-mar tesseract-ocr-tam tesseract-ocr-tel fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

CMD streamlit run app.py --server.port ${PORT:-10000} --server.address 0.0.0.0 --server.headless true
