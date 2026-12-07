def test_routes_chargees(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert len(paths) > 40, len(paths)
    assert client.get("/health").json()["status"] == "ok"


def test_inscription_connexion(client, compte):
    h, d = compte
    assert d["entreprise"]["devise"] == "EUR" and d["entreprise"]["tva_defaut"] == 20
    r = client.get("/api/v1/auth/me", headers=h)
    assert r.status_code == 200 and r.json()["statut_plan"] == "essai" and r.json()["plan"] == "premium"
    ok = client.post("/api/v1/auth/login", json={"email": d["utilisateur"]["email"], "mot_de_passe": "Kiwi#Rapide42"})
    assert ok.status_code == 200
    ko = client.post("/api/v1/auth/login", json={"email": d["utilisateur"]["email"], "mot_de_passe": "mauvais"})
    assert ko.status_code == 401
