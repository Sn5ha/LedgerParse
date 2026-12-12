# Deployment image. Tesseract is a system program, so a plain Python host is not
# enough - this Dockerfile installs it. (Not built or tested in the dev sandbox.)
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# run as a normal user, not root
RUN useradd --create-home appuser
USER appuser

ENV PORT=8000 FLASK_DEBUG=0
EXPOSE 8000
CMD ["sh", "-c", "gunicorn app:app --bind 0.0.0.0:${PORT} --workers 2 --timeout 120"]
