"""Noyau v3 : modules activables, permissions, entrepôts, commandes clients/fournisseurs, migration légère."""
from decimal import Decimal

from conftest import API, nouveau_client, produit


def _fournisseur(client, h, nom="Grossiste"):
    r = client.post(f"{API}/fournisseurs", headers=h, json={"nom": nom})
    assert r.status_code == 201, r.text
    return r.json()


def _equipier(client, h, role):
    import itertools
    n = next(_equipier.c)
    r = client.post(f"{API}/entreprise/equipe", headers=h, json={"nom": "Eq", "email": f"eq{n}-{role}@example.com", "role": role, "mot_de_passe": "Kiwi#Rapide42"})
    assert r.status_code == 201, r.text
    t = client.post(f"{API}/auth/login", json={"email": f"eq{n}-{role}@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


import itertools
_equipier.c = itertools.count(1)


# ------------------------------------------------------------------ modules
def test_inscription_avec_secteur_active_le_module(client):
    r = client.post(f"{API}/auth/register", json={"entreprise_nom": "Ferme Soleil", "pays": "CM", "nom": "A", "email": "ferme@example.com", "mot_de_passe": "Kiwi#Rapide42", "secteur": "agriculture"})
    assert r.status_code == 201
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get(f"{API}/auth/me", headers=h).json()
    assert me["modules"] == ["agriculture"] and "agriculture.ecrire" in me["permissions"]
    cat = client.get(f"{API}/modules", headers=h).json()
    assert cat["secteur"] == "agriculture"
    agri = next(m for m in cat["modules"] if m["code"] == "agriculture")
    assert agri["actif"] and agri["recommande"] and not next(m for m in cat["modules"] if m["code"] == "btp")["disponible"]


def test_activation_desactivation_et_module_indisponible(client, compte):
    h, _ = compte
    assert client.get(f"{API}/auth/me", headers=h).json()["modules"] == []
    r = client.put(f"{API}/modules/commerce", headers=h)
    assert r.status_code == 200 and r.json()["actifs"] == ["commerce"]
    assert client.put(f"{API}/modules/btp", headers=h).status_code == 422          # pas encore disponible
    assert client.put(f"{API}/modules/inexistant", headers=h).status_code == 422
    assert client.delete(f"{API}/modules/commerce", headers=h).json()["actifs"] == []
    assert client.put(f"{API}/modules/secteur", headers=h, json={"secteur": "agriculture"}).json()["active"] == "agriculture"


def test_quota_modules_du_plan_gratuit(client, compte):
    from core.database import SessionLocal
    from models.entreprise import Entreprise
    h, d = compte
    with SessionLocal() as db:                      # sort de l'essai Premium → plan gratuit (1 module)
        e = db.get(Entreprise, d["entreprise"]["id"])
        e.essai_fin = None
        db.commit()
    assert client.put(f"{API}/modules/commerce", headers=h).status_code == 200
    r = client.put(f"{API}/modules/agriculture", headers=h)
    assert r.status_code == 402 and r.json()["code"] == "modules"


def test_routes_de_module_refusees_si_inactif(client, compte):
    h, _ = compte
    r = client.get(f"{API}/agriculture/apercu", headers=h)
    assert r.status_code == 403 and r.json()["code"] == "module_inactif" and r.json()["module"] == "agriculture"
    assert client.get(f"{API}/commerce/apercu", headers=h).status_code == 403


def test_permissions_par_role(client, compte):
    h, _ = compte
    emp = _equipier(client, h, "employee")
    assert client.put(f"{API}/modules/commerce", headers=emp).status_code == 403
    assert client.post(f"{API}/entrepots", headers=emp, json={"nom": "X"}).status_code == 403
    assert client.get(f"{API}/entrepots", headers=emp).status_code == 200
    assert client.post(f"{API}/commandes", headers=emp, json={"sens": "client", "lignes": [{"designation": "x", "prix_unitaire": 1}]}).status_code == 403
    mgr = _equipier(client, h, "manager")
    assert client.post(f"{API}/commandes", headers=mgr, json={"sens": "client", "lignes": [{"designation": "x", "prix_unitaire": 1}]}).status_code == 201
    assert client.post(f"{API}/entrepots", headers=mgr, json={"nom": "X"}).status_code == 403      # sites.ecrire : admin


# ------------------------------------------------------------------ entrepôts
def test_entrepots_et_vente_depuis_un_entrepot(client, compte):
    h, _ = compte
    p = produit(client, h, "Riz", 10, 100)
    e = client.post(f"{API}/entrepots", headers=h, json={"nom": "Boutique Nord"}).json()
    lst = client.get(f"{API}/entrepots", headers=h).json()["items"]
    assert [x["principal"] for x in lst] == [True, False]                      # le principal est créé à la volée
    # stock de départ du secondaire = 0 → vente refusée si le stock négatif est interdit
    client.patch(f"{API}/entreprise", headers=h, json={"stock_negatif": False})
    v = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 3}], "entrepot_id": e["id"]})
    assert v.status_code == 422 and "entrepôt" in v.json()["detail"].lower()
    client.patch(f"{API}/entreprise", headers=h, json={"stock_negatif": True})
    v = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 3}], "entrepot_id": e["id"]})
    assert v.status_code in (200, 201), v.text
    rep = {x["nom"]: x["quantite"] for x in client.get(f"{API}/entrepots/produit/{p['id']}", headers=h).json()}
    assert rep == {"Entrepôt principal": 100.0, "Boutique Nord": -3.0} or rep == {"Entrepôt principal": 100, "Boutique Nord": -3}
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 97          # le total reste cohérent


def test_entrepot_etranger_refuse_et_suppression(client, compte):
    h, _ = compte
    autre = client.post(f"{API}/auth/register", json={"entreprise_nom": "Autre", "pays": "FR", "nom": "B", "email": "autre-e@example.com", "mot_de_passe": "Kiwi#Rapide42"}).json()
    h2 = {"Authorization": f"Bearer {autre['access_token']}"}
    e2 = client.post(f"{API}/entrepots", headers=h2, json={"nom": "Chez l'autre"}).json()
    p = produit(client, h, "Sucre", 5, 10)
    v = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 1}], "entrepot_id": e2["id"]})
    assert v.status_code == 422                                              # isolation entre entreprises
    mien = client.post(f"{API}/entrepots", headers=h, json={"nom": "Dépôt"}).json()
    principal = next(x for x in client.get(f"{API}/entrepots", headers=h).json()["items"] if x["principal"])
    assert client.delete(f"{API}/entrepots/{principal['id']}", headers=h).status_code == 422
    assert client.delete(f"{API}/entrepots/{mien['id']}", headers=h).status_code == 204


# ------------------------------------------------------------------ commandes
def test_commande_fournisseur_reception_partielle_puis_totale(client, compte):
    h, _ = compte
    p = produit(client, h, "Huile", 8, 10, prix_achat=5)
    f = _fournisseur(client, h)
    e = client.post(f"{API}/entrepots", headers=h, json={"nom": "Dépôt"}).json()
    r = client.post(f"{API}/commandes", headers=h, json={"sens": "fournisseur", "fournisseur_id": f["id"], "entrepot_id": e["id"], "confirmer": True,
                                                          "lignes": [{"produit_id": p["id"], "quantite": 20}]})
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["numero"].startswith("ACH-") and c["statut"] == "confirmee" and c["lignes"][0]["prix_unitaire"] == 5      # prix d'achat par défaut
    ligne = c["lignes"][0]["id"]
    r = client.post(f"{API}/commandes/{c['id']}/recevoir", headers=h, json={"lignes": [{"ligne_id": ligne, "quantite": 12}], "maj_prix_achat": False})
    assert r.json()["statut"] == "partielle"
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 22
    assert client.post(f"{API}/commandes/{c['id']}/recevoir", headers=h, json={"lignes": [{"ligne_id": ligne, "quantite": 9}]}).status_code == 422      # > reste (8)
    r = client.post(f"{API}/commandes/{c['id']}/recevoir", headers=h, json={})
    assert r.json()["statut"] == "terminee"
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 30
    rep = {x["nom"]: x["quantite"] for x in client.get(f"{API}/entrepots/produit/{p['id']}", headers=h).json()}
    assert rep["Dépôt"] == 20 and rep["Entrepôt principal"] == 10                      # la réception va dans l'entrepôt de la commande
    assert client.post(f"{API}/commandes/{c['id']}/annuler", headers=h).status_code == 422


def test_reception_met_a_jour_le_prix_achat_et_numerotation(client, compte):
    h, _ = compte
    p = produit(client, h, "Farine", 3, 0, prix_achat=1)
    c1 = client.post(f"{API}/commandes", headers=h, json={"sens": "fournisseur", "confirmer": True, "tiers_nom": "Marché", "lignes": [{"produit_id": p["id"], "quantite": 5, "prix_unitaire": 1.5}]}).json()
    c2 = client.post(f"{API}/commandes", headers=h, json={"sens": "fournisseur", "lignes": [{"produit_id": p["id"], "quantite": 1}]}).json()
    assert int(c2["numero"].split("-")[-1]) == int(c1["numero"].split("-")[-1]) + 1
    client.post(f"{API}/commandes/{c1['id']}/recevoir", headers=h, json={})
    assert Decimal(str(client.get(f"{API}/produits/{p['id']}", headers=h).json()["prix_achat"])) == Decimal("1.5")
    assert client.post(f"{API}/commandes/{c2['id']}/recevoir", headers=h, json={}).status_code == 422       # brouillon : à confirmer d'abord


def test_commande_client_vers_facture_et_stock(client, compte):
    h, _ = compte
    p = produit(client, h, "Cahier", 2, 30)
    cl = nouveau_client(client, h)
    c = client.post(f"{API}/commandes", headers=h, json={"sens": "client", "client_id": cl["id"], "lignes": [{"produit_id": p["id"], "quantite": 4}]}).json()
    assert c["numero"].startswith("CMD-") and c["statut"] == "brouillon" and c["sous_total"] == 8 and c["total"] == 9.6        # TVA 20 % (FR)
    assert client.post(f"{API}/commandes/{c['id']}/facturer", headers=h, json={}).status_code == 422          # brouillon
    client.post(f"{API}/commandes/{c['id']}/confirmer", headers=h)
    r = client.post(f"{API}/commandes/{c['id']}/facturer", headers=h, json={})
    assert r.status_code == 200 and r.json()["statut"] == "terminee" and r.json()["piece_id"]
    facture = client.get(f"{API}/pieces/{r.json()['piece_id']}", headers=h).json()
    assert facture["numero"].startswith("FAC-") and facture["sous_total"] == 8 and facture["total"] == 9.6 and facture["client_id"] == cl["id"]
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 26
    assert client.post(f"{API}/commandes/{c['id']}/facturer", headers=h, json={}).status_code == 422          # déjà facturée


def test_commande_modifiable_en_brouillon_seulement(client, compte):
    h, _ = compte
    p = produit(client, h, "Stylo", 1, 10)
    c = client.post(f"{API}/commandes", headers=h, json={"sens": "client", "tiers_nom": "Passage", "lignes": [{"produit_id": p["id"], "quantite": 1}]}).json()
    r = client.patch(f"{API}/commandes/{c['id']}", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 5}]})
    assert r.status_code == 200 and r.json()["sous_total"] == 5
    client.post(f"{API}/commandes/{c['id']}/confirmer", headers=h)
    assert client.patch(f"{API}/commandes/{c['id']}", headers=h, json={"notes": "x"}).status_code == 422
    assert client.delete(f"{API}/commandes/{c['id']}", headers=h).status_code == 422
    assert client.get(f"{API}/commandes?sens=client&statut=ouvertes", headers=h).json()["total"] == 1


def test_journal_trace_les_operations_du_noyau(client, compte):
    h, _ = compte
    client.put(f"{API}/modules/commerce", headers=h)
    client.post(f"{API}/entrepots", headers=h, json={"nom": "Tracé"})
    actions = {j["action"] for j in client.get(f"{API}/entreprise/journal", headers=h).json()}
    assert {"module.active", "entrepot.cree"} <= actions


# ------------------------------------------------------------------ migration légère
def test_migration_ajoute_les_colonnes_manquantes(tmp_path):
    from sqlalchemy import create_engine, inspect, text
    from core.database import Base
    from core.migrations import ajouter_colonnes_manquantes
    import models  # noqa: F401
    moteur = create_engine(f"sqlite:///{tmp_path}/ancienne.db")
    with moteur.begin() as cx:        # base « v2 » : table pieces sans entrepot_id
        cx.execute(text("CREATE TABLE pieces (id INTEGER PRIMARY KEY, entreprise_id INTEGER NOT NULL)"))
    ajoutees = ajouter_colonnes_manquantes(moteur, Base)
    assert "pieces.entrepot_id" in ajoutees
    assert "entrepot_id" in {c["name"] for c in inspect(moteur).get_columns("pieces")}
    assert ajouter_colonnes_manquantes(moteur, Base) == []        # idempotent
