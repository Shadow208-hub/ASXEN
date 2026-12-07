from datetime import date, timedelta

from conftest import API, nouveau_client, produit


def test_totaux_remise_tva(client, compte):
    h, _ = compte
    p = produit(client, h, prix=10, stock=10, tva=20)
    r = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 3, "remise_pct": 10}]})
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["sous_total"], d["total_tva"], d["total"]) == (27.0, 5.4, 32.4)
    assert d["statut"] == "brouillon" and d["numero"] is None


def test_arrondi_par_ligne(client, compte):
    h, _ = compte
    r = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"designation": "x", "quantite": 3, "prix_unitaire": 0.333, "tva_taux": 20}]})
    d = r.json()
    assert d["lignes"][0]["total_ht"] == 1.0 and d["total_tva"] == 0.2 and d["total"] == 1.2


def test_vente_rapide_stock_et_idempotence(client, compte):
    h, _ = compte
    p = produit(client, h, prix=5, stock=10, tva=0)
    corps = {"lignes": [{"produit_id": p["id"], "quantite": 4}], "cle_idempotence": "abc-123"}
    r1 = client.post(f"{API}/pieces/vente-rapide", headers=h, json=corps)
    assert r1.status_code == 201, r1.text
    v = r1.json()
    assert v["statut"] == "paye" and v["total"] == 20.0 and v["numero"].startswith("FAC-") and v["canal"] == "caisse"
    r2 = client.post(f"{API}/pieces/vente-rapide", headers=h, json=corps)
    assert r2.json()["id"] == v["id"]
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 6.0       # décrémenté une seule fois
    v2 = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 1}]}).json()
    n1, n2 = int(v["numero"].split("-")[-1]), int(v2["numero"].split("-")[-1])
    assert n2 == n1 + 1 or v2.get("detail")


def test_credit_exige_client_et_encaissements_partiels(client, compte):
    h, _ = compte
    p = produit(client, h, prix=100, stock=5, tva=0)
    ligne = [{"produit_id": p["id"], "quantite": 2}]
    ko = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": ligne, "paiements": [{"montant": 50}]})
    assert ko.status_code == 422 and "client" in ko.json()["detail"].lower()
    c = nouveau_client(client, h)
    f = client.post(f"{API}/pieces", headers=h, json={"client_id": c["id"], "lignes": ligne, "emettre": True}).json()
    assert f["statut"] == "emis" and f["solde"] == 200.0
    r = client.post(f"{API}/pieces/{f['id']}/encaissements", headers=h, json={"montant": 80, "mode": "virement"}).json()
    assert r["statut"] == "partiel" and r["montant_paye"] == 80.0 and r["solde"] == 120.0
    assert client.post(f"{API}/pieces/{f['id']}/encaissements", headers=h, json={"montant": 500}).status_code == 422     # dépasse le solde
    r = client.post(f"{API}/pieces/{f['id']}/encaissements", headers=h, json={"montant": 120}).json()
    assert r["statut"] == "paye" and r["solde"] == 0
    r = client.delete(f"{API}/pieces/{f['id']}/encaissements/{r['encaissements'][-1]['id']}", headers=h).json()
    assert r["statut"] == "partiel" and r["solde"] == 120.0
    cli = client.get(f"{API}/clients/{c['id']}", headers=h).json()["client"]
    assert cli["solde"] == 120.0


def test_en_retard_et_filtre(client, compte):
    h, _ = compte
    c = nouveau_client(client, h)
    hier = (date.today() - timedelta(days=40)).isoformat()
    f = client.post(f"{API}/pieces", headers=h, json={"client_id": c["id"], "date_emission": hier, "date_echeance": (date.today() - timedelta(days=10)).isoformat(),
                                                      "lignes": [{"designation": "x", "prix_unitaire": 100, "tva_taux": 0}], "emettre": True}).json()
    assert f["en_retard"] is True
    r = client.get(f"{API}/pieces?statut=en_retard", headers=h).json()
    assert r["total"] == 1 and r["items"][0]["id"] == f["id"]
    d = client.get(f"{API}/dashboard", headers=h).json()
    assert d["creances"]["en_retard"] == 100.0 and d["creances"]["age"]["j1_30"] == 100.0


def test_devis_vers_facture(client, compte):
    h, _ = compte
    p = produit(client, h, prix=10, stock=10, tva=0)
    c = nouveau_client(client, h)
    dv = client.post(f"{API}/pieces", headers=h, json={"type_piece": "devis", "client_id": c["id"], "lignes": [{"produit_id": p["id"], "quantite": 2}], "emettre": True}).json()
    assert dv["numero"].startswith("DEV-")
    assert client.post(f"{API}/pieces/{dv['id']}/accepter", headers=h).json()["statut"] == "accepte"
    f = client.post(f"{API}/pieces/{dv['id']}/convertir?emettre=true", headers=h).json()
    assert f["type_piece"] == "facture" and f["source_piece_id"] == dv["id"] and f["total"] == 20.0
    assert client.post(f"{API}/pieces/{dv['id']}/convertir", headers=h).status_code == 422       # pas de double conversion
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 8.0


def test_avoir_reduit_solde_et_remet_en_stock(client, compte):
    h, _ = compte
    p = produit(client, h, prix=50, stock=10, tva=0)
    c = nouveau_client(client, h)
    f = client.post(f"{API}/pieces", headers=h, json={"client_id": c["id"], "lignes": [{"produit_id": p["id"], "quantite": 2}], "emettre": True}).json()
    av = client.post(f"{API}/pieces/{f['id']}/avoir", headers=h).json()
    assert av["type_piece"] == "avoir" and av["statut"] == "brouillon"
    av = client.post(f"{API}/pieces/{av['id']}/emettre", headers=h).json()
    assert av["numero"].startswith("AV-")
    f2 = client.get(f"{API}/pieces/{f['id']}", headers=h).json()
    assert f2["statut"] == "paye" and f2["solde"] == 0
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 10.0
    d = client.get(f"{API}/dashboard", headers=h).json()
    assert d["ca"]["mois"] == 0 and d["encaisse"]["mois"] == 0          # l'avoir annule le CA ; il n'est pas un encaissement réel


def test_annuler_facture_restaure_stock(client, compte):
    h, _ = compte
    p = produit(client, h, prix=5, stock=10, tva=0)
    c = nouveau_client(client, h)
    f = client.post(f"{API}/pieces", headers=h, json={"client_id": c["id"], "lignes": [{"produit_id": p["id"], "quantite": 3}], "emettre": True}).json()
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 7.0
    assert client.post(f"{API}/pieces/{f['id']}/annuler", headers=h).json()["statut"] == "annule"
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 10.0
    assert client.get(f"{API}/pieces/{f['id']}", headers=h).status_code == 200
    mv = client.get(f"{API}/produits/{p['id']}/mouvements", headers=h).json()
    assert [m["motif"] for m in mv] == ["annulation", "vente", "initial"]


def test_piece_emise_non_modifiable_et_brouillon_supprimable(client, compte):
    h, _ = compte
    f = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"designation": "x", "prix_unitaire": 10}], "emettre": True}).json()
    assert client.patch(f"{API}/pieces/{f['id']}", headers=h, json={"lignes": []}).status_code == 422
    assert client.delete(f"{API}/pieces/{f['id']}", headers=h).status_code == 422
    b = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"designation": "x", "prix_unitaire": 10}]}).json()
    assert client.delete(f"{API}/pieces/{b['id']}", headers=h).status_code == 204


def test_numerotation_sans_trou(client, compte):
    h, _ = compte
    nums = []
    for _ in range(3):
        f = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"designation": "x", "prix_unitaire": 1}], "emettre": True}).json()
        nums.append(int(f["numero"].split("-")[-1]))
    assert nums == [1, 2, 3]


def test_stock_negatif_interdit(client, compte):
    h, _ = compte
    assert client.patch(f"{API}/entreprise", headers=h, json={"stock_negatif": False}).status_code == 200
    p = produit(client, h, prix=5, stock=2, tva=0)
    r = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 5}]})
    assert r.status_code == 422 and "insuffisant" in r.json()["detail"] and client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 2.0


def test_multi_devises(client, compte):
    h, _ = compte
    f = client.post(f"{API}/pieces", headers=h, json={"devise": "USD", "lignes": [{"designation": "x", "prix_unitaire": 100, "tva_taux": 0}], "emettre": True}).json()
    assert f["devise"] == "USD" and 0.5 < f["taux_change"] < 1.0        # 1 USD = ~0,9 EUR (taux de repli)
    d = client.get(f"{API}/dashboard", headers=h).json()
    assert abs(d["ca"]["mois"] - 100 * f["taux_change"]) < 0.01


def test_devise_xaf_sans_decimales(client):
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": "Douala Shop", "pays": "CM", "nom": "A", "email": "cm@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()
    h = {"Authorization": f"Bearer {r['access_token']}"}
    assert r["entreprise"]["devise"] == "XAF" and r["entreprise"]["tva_defaut"] == 19.25 and r["entreprise"]["langue"] == "fr"
    f = client.post(f"{API}/pieces", headers=h, json={"lignes": [{"designation": "x", "quantite": 3, "prix_unitaire": 1234}], "emettre": True}).json()
    assert f["sous_total"] == 3702.0 and f["total_tva"] == 713.0 and f["total"] == 4415.0      # 3702 × 19,25 % = 712,635 → 713 (XAF : 0 décimale)
