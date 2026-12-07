# IAPME — image de production (non testée dans cet environnement : à valider sur votre machine).
FROM python:3.12-slim

# Tesseract + langues (fr, en, es, pt) pour l'OCR local rapide ; RapidOCR (pip) sert de repli.
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr-spa tesseract-ocr-por libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt "psycopg[binary]>=3.1"

COPY . .
RUN useradd -m iapme && mkdir -p /app/data && chown -R iapme /app/data
USER iapme

ENV ENV=production DATA_DIR=/app/data
VOLUME ["/app/data"]
EXPOSE 8000

# Un seul worker : la limitation de débit et la tâche de maintenance vivent dans le processus.
# `alembic upgrade head` applique les migrations de schéma avant le démarrage (sans effet si la base est à jour).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers"]
