import os
import sys
import tempfile
from pathlib import Path

# Environnement isolé AVANT d'importer l'application.
_tmp = tempfile.mkdtemp(prefix="iapme-tests-")
os.environ.update({"DATA_DIR": _tmp, "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "ENV": "development", "SECRET_KEY": "x" * 48, "SANDBOX_PAYMENTS_ENABLED": "true",
                   "STRIPE_ENABLED": "true", "STRIPE_SECRET_KEY": "sk_test_x", "STRIPE_WEBHOOK_SECRET": "whsec_test_secret", "FLW_SECRET_KEY": "FLWSECK_TEST", "FLW_SECRET_HASH": "hash-secret",
                   "IA_API_KEY": "", "RATE_LIMIT_AUTH_PER_MINUTE": "1000", "RATE_LIMIT_API_PER_MINUTE": "100000", "FX_URL": "http://127.0.0.1:9/none"})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


_n = [0]


@pytest.fixture()
def compte(client):
    """Nouvelle entreprise + propriétaire, renvoie (en-têtes, données d'inscription)."""
    _n[0] += 1
    email = f"owner{_n[0]}@example.com"
    r = client.post("/api/v1/auth/register", json={"entreprise_nom": f"Boutique {_n[0]}", "pays": "FR", "nom": "Test", "prenom": "Owner", "email": email, "mot_de_passe": "Kiwi#Rapide42"})
    assert r.status_code == 201, r.text
    d = r.json()
    return {"Authorization": f"Bearer {d['access_token']}"}, d


API = "/api/v1"


def produit(client, h, nom="Riz", prix=10, stock=50, **kw):
    r = client.post(f"{API}/produits", headers=h, json={"nom": nom, "prix_vente": prix, "stock_initial": stock, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def nouveau_client(client, h, nom="Client A", **kw):
    r = client.post(f"{API}/clients", headers=h, json={"nom": nom, **kw})
    assert r.status_code == 201, r.text
    return r.json()
