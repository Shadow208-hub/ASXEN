#!/usr/bin/env bash
# Lance IAPME en local : crée l'environnement Python au premier démarrage, puis sert sur http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env
exec uvicorn main:app --host 0.0.0.0 --port "${PORT:-8000}" --reload
