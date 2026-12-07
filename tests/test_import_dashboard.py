import io

import pytest
from openpyxl import Workbook

from conftest import API, nouveau_client, produit

CSV_FR = ("Désignation;Référence;Prix de vente;Prix d'achat;Quantité;TVA\n"
          "Riz 25kg;RIZ25;18 500;15 000;40;19,25\n"
          "Huile 5L;HUI5;7,90;6,20;12;\n"
          "Sucre;RIZ25;1;1;1;\n"          # doublon de référence → ignoré
          ";X1;5;;;\n").encode("utf-8")  # sans nom → ignoré


def envoyer(client, h, entite, nom, contenu, simulation, **extra):
    return client.post(f"{API}/imports/{entite}", headers=h, files={"fichier": (nom, contenu)}, data={"simulation": str(simulation).lower(), **extra})


def test_apercu_detecte_les_colonnes_francaises(client, compte):
    h, _ = compte
    r = envoyer(client, h, "produits", "p.csv", CSV_FR, True)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["mapping"]["nom"] == "Désignation" and j["mapping"]["prix_vente"] == "Prix de vente" and j["mapping"]["stock"] == "Quantité" and j["champs_obligatoires_manquants"] == []
    assert j["total"] == 4 and len(j["apercu"]) == 4
    assert client.get(f"{API}/produits", headers=h).json()["total"] == 0          # simulation : rien n'est écrit


def test_import_csv_produits_avec_stock_et_doublons(client, compte):
    h, _ = compte
    r = envoyer(client, h, "produits", "p.csv", CSV_FR, False)
    assert r.status_code == 200, r.text
    assert r.json()["crees"] == 2 and r.json()["ignores"] == 2 and r.json()["erreurs"] == []
    liste = {p["nom"]: p for p in client.get(f"{API}/produits", headers=h).json()["items"]}
    assert liste["Riz 25kg"]["prix_vente"] == 18500 and float(liste["Riz 25kg"]["stock"]) == 40 and liste["Huile 5L"]["prix_vente"] == 7.9
    assert envoyer(client, h, "produits", "p.csv", CSV_FR, False).json()["crees"] == 0           # réimport : aucun doublon


def test_import_xlsx_clients_en_anglais(client, compte):
    h, _ = compte
    wb = Workbook()
    ws = wb.active
    ws.append(["Customer name", "E-mail", "Phone", "City", "Country"])
    ws.append(["Acme Ltd", "acme@example.com", "+44 20 7946 0000", "London", "gb"])
    ws.append(["Bad Email SA", "pas-un-email", "", "Lyon", "FR"])
    ws.append(["acme ltd", "", "", "", ""])                      # doublon (casse différente)
    buf = io.BytesIO()
    wb.save(buf)
    r = envoyer(client, h, "clients", "c.xlsx", buf.getvalue(), False)
    assert r.status_code == 200, r.text
    assert r.json()["crees"] == 2 and r.json()["ignores"] == 1
    noms = {c["nom"]: c for c in client.get(f"{API}/clients", headers=h).json()["items"]}
    assert noms["Acme Ltd"]["email"] == "acme@example.com" and noms["Acme Ltd"]["pays"] == "GB" and noms["Bad Email SA"]["email"] is None


def test_import_refus(client, compte):
    h, _ = compte
    assert envoyer(client, h, "produits", "x.exe", b"MZ", True).status_code == 415
    assert envoyer(client, h, "employes", "x.csv", b"a;b\n1;2", True).status_code == 404
    r = envoyer(client, h, "produits", "x.csv", b"foo;bar\n1;2\n", False)
    assert r.status_code == 422 and "nom" in r.json()["detail"].lower()
    assert envoyer(client, h, "produits", "x.csv", b"nom\nA\n", True, mapping="{pas du json").status_code == 422
    assert client.post(f"{API}/imports/produits", files={"fichier": ("p.csv", CSV_FR)}).status_code in (401, 403)


def test_import_respecte_les_limites_du_plan_gratuit(client):
    """Plan gratuit : 100 produits max. L'import s'arrête proprement et le signale."""
    from conftest import _n
    _n[0] += 1
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": "Petit", "pays": "FR", "nom": "T", "email": f"lim{_n[0]}@example.com", "mot_de_passe": "Kiwi#Rapide42"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    from core.database import SessionLocal
    from models.entreprise import Entreprise
    with SessionLocal() as db:                                    # fin d'essai : retombe sur le plan gratuit
        e = db.query(Entreprise).order_by(Entreprise.id.desc()).first()
        e.essai_fin = None
        db.commit()
    contenu = "nom;prix\n" + "\n".join(f"Article {i};{i + 1}" for i in range(130))
    res = envoyer(client, h, "produits", "gros.csv", contenu.encode(), False).json()
    assert res["crees"] == 100 and res["limite_plan_atteinte"] is True


# --------------------------------------------------------------------------- démo + tableau de bord
def test_dashboard_vide_puis_demo(client, compte):
    h, _ = compte
    vide = client.get(f"{API}/dashboard", headers=h).json()
    assert vide["ca"]["mois"] == 0 and vide["creances"]["total"] == 0 and vide["top_produits"] == [] and vide["devise"] == "EUR"
    assert client.post(f"{API}/entreprise/demo", headers=h).status_code == 201
    d = client.get(f"{API}/dashboard", headers=h).json()
    assert d["ca"]["mois"] > 0 and d["creances"]["total"] > 0 and len(d["serie_30j"]) >= 30 and len(d["serie_mensuelle"]) == 6
    assert d["top_produits"] and d["top_clients"] and d["a_faire"]["factures_en_retard"] >= 0
    assert sum(d["creances"]["age"].values()) == pytest.approx(d["creances"]["total"], abs=0.02)
    assert d["resultat"]["mois"] == pytest.approx(d["ca"]["mois"] - d["depenses"]["mois"], abs=0.02)


def test_dashboard_chiffres_exacts(client, compte):
    """Une facture de 2 × 10 € HT à 20 % encaissée à moitié : CA = 20 HT, créance = 12 TTC."""
    h, _ = compte
    c = nouveau_client(client, h)
    p = produit(client, h, prix=10, stock=10, tva=20)
    pc = client.post(f"{API}/pieces", headers=h, json={"type": "facture", "client_id": c["id"], "lignes": [{"produit_id": p["id"], "quantite": 2, "prix_unitaire": 10, "tva": 20}]}).json()
    assert client.post(f"{API}/pieces/{pc['id']}/emettre", headers=h).status_code == 200
    assert client.post(f"{API}/pieces/{pc['id']}/encaissements", headers=h, json={"montant": 12, "mode": "especes"}).status_code in (200, 201)
    d = client.get(f"{API}/dashboard", headers=h).json()
    assert d["ca"]["mois"] == 20 and d["encaisse"]["mois"] == 12 and d["creances"]["total"] == 12
    assert client.get(f"{API}/dashboard").status_code in (401, 403)


def test_demo_reservee_aux_admins_et_isolee(client, compte):
    h, _ = compte
    autre = client.post(f"{API}/auth/register", json={"entreprise_nom": "Autre", "pays": "FR", "nom": "T", "email": "autre-demo@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()
    ha = {"Authorization": f"Bearer {autre['access_token']}"}
    client.post(f"{API}/entreprise/demo", headers=h)
    assert client.get(f"{API}/dashboard", headers=ha).json()["ca"]["mois"] == 0
    assert client.get(f"{API}/produits", headers=ha).json()["total"] == 0


def test_clients_debiteurs_filtre_serveur(client, compte):
    h, _ = compte
    a, b = nouveau_client(client, h, "Doit Beaucoup"), nouveau_client(client, h, "A Jour")
    p = produit(client, h, prix=10, stock=10)
    pc = client.post(f"{API}/pieces", headers=h, json={"type_piece": "facture", "client_id": a["id"], "emettre": True, "lignes": [{"produit_id": p["id"], "quantite": 1}]}).json()
    pb = client.post(f"{API}/pieces", headers=h, json={"type_piece": "facture", "client_id": b["id"], "emettre": True, "lignes": [{"produit_id": p["id"], "quantite": 1}]}).json()
    client.post(f"{API}/pieces/{pb['id']}/encaissements", headers=h, json={"montant": pb["total"], "mode": "especes"})
    tous = client.get(f"{API}/clients", headers=h).json()
    deb = client.get(f"{API}/clients", headers=h, params={"debiteurs": "true"}).json()
    assert tous["total"] == 2 and deb["total"] == 1 and deb["items"][0]["nom"] == "Doit Beaucoup" and deb["items"][0]["solde"] == pc["total"]


def test_vente_rapide_a_credit_et_hors_ligne_datee(client, compte):
    from datetime import date, timedelta
    h, _ = compte
    c = nouveau_client(client, h, "Client Credit")
    p = produit(client, h, prix=10, stock=50)
    credit = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 2}], "client_id": c["id"], "a_credit": True}).json()
    assert credit["statut"] != "paye" and credit["montant_paye"] == 0 and credit["solde"] == credit["total"]
    avant = (date.today() - timedelta(days=3)).isoformat()                       # vente saisie hors ligne il y a 3 jours, synchronisée aujourd'hui
    v = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 1}], "date_emission": avant, "mode": "especes", "cle_idempotence": "hl-1"}).json()
    detail = client.get(f"{API}/pieces/{v['id']}", headers=h).json()
    assert v["statut"] == "paye" and detail["encaissements"][0]["date_paiement"] == avant
