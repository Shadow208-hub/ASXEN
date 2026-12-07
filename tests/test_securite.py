from datetime import datetime, timedelta, timezone

from conftest import API, nouveau_client, produit


def _autre_compte(client, n):
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": f"Autre {n}", "pays": "FR", "nom": "B", "email": f"autre{n}@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()
    return {"Authorization": f"Bearer {r['access_token']}"}


def test_auth_obligatoire(client):
    for chemin in ("/dashboard", "/clients", "/produits", "/pieces", "/depenses", "/documents", "/billing", "/entreprise"):
        assert client.get(API + chemin).status_code == 401, chemin
    assert client.get(API + "/clients", headers={"Authorization": "Bearer faux.jeton.ici"}).status_code == 401


def test_isolation_entre_entreprises(client, compte):
    h1, _ = compte
    h2 = _autre_compte(client, 1)
    p = produit(client, h1)
    c = nouveau_client(client, h1)
    f = client.post(f"{API}/pieces", headers=h1, json={"client_id": c["id"], "lignes": [{"produit_id": p["id"], "quantite": 1}], "emettre": True}).json()
    for url in (f"/produits/{p['id']}", f"/clients/{c['id']}", f"/pieces/{f['id']}", f"/pieces/{f['id']}/pdf", f"/produits/{p['id']}/mouvements"):
        r = client.get(API + url, headers=h2)
        assert r.status_code in (404, 200) and (r.status_code == 404 or r.json() == []), (url, r.status_code)
    assert client.get(API + "/produits", headers=h2).json()["total"] == 0
    assert client.get(API + "/pieces", headers=h2).json()["total"] == 0
    # écriture croisée : impossible d'utiliser le produit / client de l'autre entreprise
    r = client.post(f"{API}/pieces", headers=h2, json={"client_id": c["id"], "lignes": [{"designation": "x", "prix_unitaire": 1}]})
    assert r.status_code == 422
    r = client.post(f"{API}/pieces", headers=h2, json={"lignes": [{"produit_id": p["id"], "quantite": 1}]})
    assert r.status_code == 422
    assert client.post(f"{API}/pieces/{f['id']}/encaissements", headers=h2, json={"montant": 1}).status_code == 404
    assert client.patch(f"{API}/produits/{p['id']}", headers=h2, json={"nom": "pirate"}).status_code == 404


def test_roles_employe_limite(client, compte):
    h, d = compte
    r = client.post(f"{API}/entreprise/equipe", headers=h, json={"nom": "Caissier", "email": "caissier1@example.com", "role": "employee", "mot_de_passe": "Kiwi#Rapide42"})
    assert r.status_code == 201
    login = client.post(f"{API}/auth/login", json={"email": "caissier1@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()
    he = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get(API + "/entreprise/equipe", headers=he).status_code == 403
    assert client.patch(API + "/entreprise", headers=he, json={"nom": "Hack"}).status_code == 403
    assert client.post(API + "/produits", headers=he, json={"nom": "x", "prix_vente": 1}).status_code == 403
    assert client.post(API + "/pieces/vente-rapide", headers=he, json={"lignes": [{"designation": "x", "prix_unitaire": 1}]}).status_code == 201
    assert client.post(API + "/billing/checkout", headers=he, json={"plan": "standard", "fournisseur": "sandbox"}).status_code == 403
    assert client.post(f"{API}/entreprise/equipe", headers=h, json={"nom": "X", "email": "x@example.com", "role": "owner", "mot_de_passe": "Kiwi#Rapide42"}).status_code == 422


def test_mot_de_passe_faible_et_doublon(client):
    base = {"entreprise_nom": "Faible", "nom": "A", "email": "faible@example.com"}
    assert client.post(f"{API}/auth/register", json={**base, "mot_de_passe": "12345678"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**base, "mot_de_passe": "abcdefgh"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**base, "mot_de_passe": "Solide#2026"}).status_code == 201
    assert client.post(f"{API}/auth/register", json={**base, "mot_de_passe": "Solide#2026"}).status_code == 409


def test_reinitialisation_mot_de_passe(client, compte):
    _, d = compte
    email = d["utilisateur"]["email"]
    r = client.post(f"{API}/auth/mot-de-passe-oublie", json={"email": email})
    assert r.status_code == 202
    jeton = r.json()["lien_dev"].split("reset=")[1]
    assert client.post(f"{API}/auth/reinitialiser", json={"jeton": jeton, "mot_de_passe": "Nouveau#2026"}).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": email, "mot_de_passe": "Nouveau#2026"}).status_code == 200
    assert client.post(f"{API}/auth/reinitialiser", json={"jeton": jeton, "mot_de_passe": "Encore#2026"}).status_code == 400     # lien à usage unique
    assert "lien_dev" not in client.post(f"{API}/auth/mot-de-passe-oublie", json={"email": "inconnu@example.com"}).json()


def test_limites_du_plan_gratuit(client, compte):
    from core.database import SessionLocal
    from models.entreprise import Entreprise
    h, d = compte
    with SessionLocal() as db:               # fin d'essai → plan gratuit
        e = db.get(Entreprise, d["entreprise"]["id"])
        e.essai_fin = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    assert client.get(API + "/auth/me", headers=h).json()["plan"] == "gratuit"
    r = client.post(f"{API}/entreprise/equipe", headers=h, json={"nom": "B", "email": "limite@example.com", "mot_de_passe": "Kiwi#Rapide42"})
    assert r.status_code == 402 and r.json()["code"] == "utilisateurs"
    r = client.post(API + "/assistant", headers=h, json={"question": "phrase libre inconnue ?"})
    assert r.status_code == 200 and r.json()["source"] == "local"       # sans IA configurée : message local, pas d'erreur


def test_page_publique_et_pdf(client, compte):
    h, _ = compte
    c = nouveau_client(client, h, "Café <script>alert(1)</script>")
    brouillon = client.post(f"{API}/pieces", headers=h, json={"client_id": c["id"], "lignes": [{"designation": "Thé", "prix_unitaire": 3}]}).json()
    assert client.get(f"/p/{brouillon['jeton_public']}").status_code == 404                 # un brouillon n'est jamais public
    f = client.post(f"{API}/pieces/{brouillon['id']}/emettre", headers=h).json()
    page = client.get(f"/p/{f['jeton_public']}")
    assert page.status_code == 200 and "<script>alert(1)</script>" not in page.text and "&lt;script&gt;" in page.text
    assert "noindex" in page.text
    pdf = client.get(f"/p/{f['jeton_public']}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert client.get("/p/inexistant").status_code == 404
    assert client.get(f"{API}/pieces/{f['id']}/pdf", headers=h).content.startswith(b"%PDF")
    msg = client.get(f"{API}/pieces/{f['id']}/message?genre=relance", headers=h).json()
    assert f["numero"] in msg["texte"] and "/p/" in msg["url"]
