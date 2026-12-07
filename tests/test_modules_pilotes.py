"""Modules pilotes : Commerce et distribution, Agriculture et agro-industrie."""
from datetime import date, timedelta

from conftest import API, nouveau_client, produit


def _avec_module(client, h, code):
    assert client.put(f"{API}/modules/{code}", headers=h).status_code == 200


# ------------------------------------------------------------------ Commerce
def test_transfert_entre_entrepots_conserve_le_total(client, compte):
    h, _ = compte
    _avec_module(client, h, "commerce")
    p = produit(client, h, "Riz", 10, 100)
    nord = client.post(f"{API}/entrepots", headers=h, json={"nom": "Nord"}).json()
    principal = next(x for x in client.get(f"{API}/entrepots", headers=h).json()["items"] if x["principal"])
    r = client.post(f"{API}/commerce/transferts", headers=h, json={"produit_id": p["id"], "depuis_entrepot_id": principal["id"], "vers_entrepot_id": nord["id"], "quantite": 30})
    assert r.status_code == 201, r.text
    rep = {x["nom"]: x["quantite"] for x in client.get(f"{API}/entrepots/produit/{p['id']}", headers=h).json()}
    assert rep == {"Entrepôt principal": 70, "Nord": 30}
    assert client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 100
    # retour partiel puis refus si le stock de la source est insuffisant
    assert client.post(f"{API}/commerce/transferts", headers=h, json={"produit_id": p["id"], "depuis_entrepot_id": nord["id"], "vers_entrepot_id": principal["id"], "quantite": 10}).status_code == 201
    client.patch(f"{API}/entreprise", headers=h, json={"stock_negatif": False})
    r = client.post(f"{API}/commerce/transferts", headers=h, json={"produit_id": p["id"], "depuis_entrepot_id": nord["id"], "vers_entrepot_id": principal["id"], "quantite": 50})
    assert r.status_code == 422 and "insuffisant" in r.json()["detail"].lower()
    assert client.post(f"{API}/commerce/transferts", headers=h, json={"produit_id": p["id"], "depuis_entrepot_id": nord["id"], "vers_entrepot_id": nord["id"], "quantite": 1}).status_code == 422
    hist = client.get(f"{API}/commerce/transferts", headers=h).json()
    assert len(hist) == 2 and hist[0]["depuis"] == "Nord" and hist[0]["vers"] == "Entrepôt principal"
    # un entrepôt qui contient du stock ne se supprime pas
    assert client.delete(f"{API}/entrepots/{nord['id']}", headers=h).status_code == 422


def test_ventes_par_point_de_vente(client, compte):
    h, _ = compte
    _avec_module(client, h, "commerce")
    p = produit(client, h, "Eau", 2, 500)
    etab = client.post(f"{API}/etablissements", headers=h, json={"nom": "Marché central", "type_etablissement": "point_vente"}).json()
    pv = client.post(f"{API}/entrepots", headers=h, json={"nom": "Stand marché", "etablissement_id": etab["id"]}).json()
    client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 10}], "entrepot_id": pv["id"]})
    client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 5}]})            # sans entrepôt → principal
    r = client.get(f"{API}/commerce/ventes-par-site?jours=7", headers=h).json()
    sites = {s["nom"]: s for s in r["sites"]}
    assert sites["Stand marché"]["ca_ht"] == 20 and sites["Stand marché"]["etablissement"] == "Marché central"
    assert sites["Entrepôt principal"]["ca_ht"] == 10 and r["total_ht"] == 30
    assert round(sites["Stand marché"]["part_pct"], 1) == 66.7
    assert client.post(f"{API}/etablissements", headers=h, json={"nom": "X", "type_etablissement": "inconnu"}).status_code == 422


def test_prevision_de_reapprovisionnement(client, compte):
    h, _ = compte
    _avec_module(client, h, "commerce")
    vite = produit(client, h, "Lait", 4, 12, seuil_alerte=5)          # vendu vite, stock faible
    lent = produit(client, h, "Cire", 4, 80)
    vide = produit(client, h, "Sel", 1, 0, seuil_alerte=10)
    client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": vite["id"], "quantite": 8}]})
    client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": lent["id"], "quantite": 1}]})
    r = client.get(f"{API}/commerce/reappro?fenetre=30&couverture=30", headers=h).json()
    par_nom = {i["nom"]: i for i in r["items"]}
    assert "Cire" not in par_nom                                       # assez de stock
    assert par_nom["Sel"]["niveau"] == "rupture" and par_nom["Sel"]["quantite_suggeree"] == 10
    lait = par_nom["Lait"]                                             # 8 vendus / 30 j ≈ 0,267/j ; stock 4 → 15 j de couverture, sous le seuil d'alerte (5)
    assert lait["vendu"] == 8 and lait["vitesse_jour"] == 0.267 and lait["jours_restants"] == 15.0 and lait["niveau"] == "bas"
    assert lait["quantite_suggeree"] == 9                              # ceil(0,267×30 + 5 − 4)
    assert [i["nom"] for i in r["items"]][0] == "Sel"                  # ruptures en premier
    ap = client.get(f"{API}/commerce/apercu", headers=h).json()
    assert ap["a_reapprovisionner"] == 2 and ap["en_rupture"] == 1


def test_avoir_remet_le_stock_dans_le_meme_entrepot(client, compte):
    h, _ = compte
    p = produit(client, h, "Pâtes", 3, 50)
    e = client.post(f"{API}/entrepots", headers=h, json={"nom": "Succursale"}).json()
    v = client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 4}], "entrepot_id": e["id"]}).json()
    pid = v["id"] if "id" in v else v["piece"]["id"]
    av = client.post(f"{API}/pieces/{pid}/avoir", headers=h)
    assert av.status_code in (200, 201), av.text
    client.post(f"{API}/pieces/{av.json()['id']}/emettre", headers=h)
    rep = {x["nom"]: x["quantite"] for x in client.get(f"{API}/entrepots/produit/{p['id']}", headers=h).json()}
    assert rep["Succursale"] == 0 and client.get(f"{API}/produits/{p['id']}", headers=h).json()["stock"] == 50


# ------------------------------------------------------------------ Agriculture
def _ferme(client, h):
    e = client.post(f"{API}/agriculture/exploitations", headers=h, json={"nom": "Ferme Soleil", "localisation": "Bafoussam"}).json()
    p = client.post(f"{API}/agriculture/parcelles", headers=h, json={"exploitation_id": e["id"], "nom": "Parcelle A", "superficie_ha": 2}).json()
    s = client.post(f"{API}/agriculture/saisons", headers=h, json={"nom": "Grande saison 2026", "date_debut": "2026-03-01"}).json()
    return e, p, s


def test_cycle_de_culture_cout_rendement_et_stock(client, compte):
    h, _ = compte
    _avec_module(client, h, "agriculture")
    e, parcelle, saison = _ferme(client, h)
    mais = produit(client, h, "Maïs grain", 0.5, 0, unite="kg")                       # produit vendable alimenté par la récolte
    engrais = produit(client, h, "Engrais NPK", 20, 10, prix_achat=12, unite="sac")
    c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": parcelle["id"], "saison_id": saison["id"], "nom": "Maïs", "produit_id": mais["id"]}).json()
    assert c["statut"] == "planifiee" and c["superficie_ha"] == 2                       # superficie héritée de la parcelle
    c = client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h, json={"type_operation": "fertilisation", "produit_id": engrais["id"], "quantite": 3, "cout_autres": 25}).json()
    assert c["statut"] == "en_cours" and c["bilan"]["cout_intrants"] == 36 and c["bilan"]["cout_autres"] == 25 and c["bilan"]["cout_total"] == 61
    assert client.get(f"{API}/produits/{engrais['id']}", headers=h).json()["stock"] == 7             # intrants prélevés sur le stock
    r = client.post(f"{API}/agriculture/cultures/{c['id']}/recoltes", headers=h, json={"quantite": 4000, "perte": 200, "stocker": True, "cloturer": True, "qualite": "A"})
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["statut"] == "recoltee" and c["recoltes"][0]["lot"].startswith("LOT-") and c["recoltes"][0]["net"] == 3800
    b = c["bilan"]
    assert b["recolte_nette"] == 3800 and b["rendement_ha"] == 1900 and b["taux_perte_pct"] == 5.0 and b["cout_unitaire"] == round(61 / 3800, 4)
    assert client.get(f"{API}/produits/{mais['id']}", headers=h).json()["stock"] == 3800              # récolte nette entrée en stock
    # supprimer la récolte annule l'entrée en stock ; supprimer l'opération rend l'intrant
    client.delete(f"{API}/agriculture/recoltes/{c['recoltes'][0]['id']}", headers=h)
    assert client.get(f"{API}/produits/{mais['id']}", headers=h).json()["stock"] == 0
    client.delete(f"{API}/agriculture/operations/{c['operations'][0]['id']}", headers=h)
    assert client.get(f"{API}/produits/{engrais['id']}", headers=h).json()["stock"] == 10


def test_validations_agriculture(client, compte):
    h, _ = compte
    _avec_module(client, h, "agriculture")
    _, parcelle, _ = _ferme(client, h)
    c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": parcelle["id"], "nom": "Tomate"}).json()
    assert client.post(f"{API}/agriculture/cultures/{c['id']}/recoltes", headers=h, json={"quantite": 10, "perte": 20}).status_code == 422
    r = client.post(f"{API}/agriculture/cultures/{c['id']}/recoltes", headers=h, json={"quantite": 10, "stocker": True})
    assert r.status_code == 422 and "produit" in r.json()["detail"].lower()                           # pas de produit lié : on ne peut pas stocker
    assert client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h, json={"type_operation": "inconnu"}).status_code == 422
    assert client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h, json={"type_operation": "semis", "quantite": 2}).status_code == 422   # quantité sans intrant
    client.patch(f"{API}/entreprise", headers=h, json={"stock_negatif": False})
    sac = produit(client, h, "Semences", 5, 1, prix_achat=3)
    r = client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h, json={"type_operation": "semis", "produit_id": sac["id"], "quantite": 5})
    assert r.status_code == 422 and "insuffisant" in r.json()["detail"].lower()
    assert client.get(f"{API}/produits/{sac['id']}", headers=h).json()["stock"] == 1                  # rien n'a été prélevé
    assert client.post(f"{API}/agriculture/parcelles", headers=h, json={"exploitation_id": 99999, "nom": "X"}).status_code == 422


def test_classement_estimation_et_tracabilite(client, compte):
    h, _ = compte
    _avec_module(client, h, "agriculture")
    e, a, saison = _ferme(client, h)
    b = client.post(f"{API}/agriculture/parcelles", headers=h, json={"exploitation_id": e["id"], "nom": "Parcelle B", "superficie_ha": 1}).json()
    def recolte(parcelle, net, saison_id=None):
        c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": parcelle["id"], "saison_id": saison_id, "nom": "Maïs"}).json()
        client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h, json={"type_operation": "main_oeuvre", "cout_autres": 100})
        r = client.post(f"{API}/agriculture/cultures/{c['id']}/recoltes", headers=h, json={"quantite": net, "cloturer": True})
        return r.json()
    recolte(a, 3000, saison["id"])        # A : 3000 / 2 ha = 1500 /ha
    recolte(b, 2400, saison["id"])        # B : 2400 / 1 ha = 2400 /ha  → meilleure parcelle
    ap = client.get(f"{API}/agriculture/apercu?saison_id={saison['id']}", headers=h).json()
    assert [x["parcelle"] for x in ap["classement"]] == ["Parcelle B", "Parcelle A"] and ap["classement"][0]["rendement_ha"] == 2400
    assert ap["production_nette"] == 5400 and ap["cout_total"] == 200 and ap["parcelles"] == 2 and ap["exploitations"] == 1
    # estimation d'une nouvelle culture « Maïs » sur A : moyenne des rendements historiques (1500 et 2400) × 2 ha
    c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": a["id"], "nom": "maïs"}).json()
    assert c["estimation"]["source"] == "historique" and c["estimation"]["rendement_ha"] == 1950 and c["estimation"]["production_estimee"] == 3900
    sans_histoire = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": a["id"], "nom": "Igname", "rendement_prevu_ha": 800}).json()
    assert sans_histoire["estimation"]["source"] == "saisie" and sans_histoire["estimation"]["production_estimee"] == 1600
    # traçabilité d'un lot
    cid = client.get(f"{API}/agriculture/cultures?parcelle_id={b['id']}", headers=h).json()["items"][0]["id"]
    lot = client.get(f"{API}/agriculture/cultures/{cid}", headers=h).json()["recoltes"][0]["lot"]
    t = client.get(f"{API}/agriculture/lots/{lot}/tracabilite", headers=h).json()
    assert t["parcelle"]["nom"] == "Parcelle B" and t["exploitation"] == "Ferme Soleil" and t["saison"] == "Grande saison 2026" and t["net"] == 2400
    assert client.get(f"{API}/agriculture/lots/LOT-0000-0000/tracabilite", headers=h).status_code == 404


def test_isolation_agriculture_entre_entreprises(client, compte):
    h, _ = compte
    _avec_module(client, h, "agriculture")
    _, parcelle, _ = _ferme(client, h)
    c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": parcelle["id"], "nom": "Manioc"}).json()
    autre = client.post(f"{API}/auth/register", json={"entreprise_nom": "Voisin", "pays": "CM", "nom": "V", "email": "voisin-agri@example.com", "mot_de_passe": "Kiwi#Rapide42", "secteur": "agriculture"}).json()
    h2 = {"Authorization": f"Bearer {autre['access_token']}"}
    assert client.get(f"{API}/agriculture/cultures/{c['id']}", headers=h2).status_code == 404
    assert client.post(f"{API}/agriculture/cultures/{c['id']}/operations", headers=h2, json={"type_operation": "semis"}).status_code == 422
    assert client.post(f"{API}/agriculture/cultures", headers=h2, json={"parcelle_id": parcelle["id"], "nom": "Vol"}).status_code == 422
    assert client.get(f"{API}/agriculture/cultures", headers=h2).json()["total"] == 0


# ------------------------------------------------------------------ Assistant multisectoriel (requêtes locales, 0 jeton)
def test_assistant_repond_aux_questions_des_modules(client, compte):
    h, _ = compte
    def demander(q):
        r = client.post(f"{API}/assistant", headers=h, json={"question": q})
        assert r.status_code == 200, r.text
        return r.json()
    assert "agriculture" not in demander("Quelle parcelle a le meilleur rendement ?")["reponse"].lower()      # module inactif : réponse générique
    _avec_module(client, h, "agriculture")
    assert "aucune récolte" in demander("Quelle parcelle a le meilleur rendement cette saison ?")["reponse"].lower()
    e, a, _ = _ferme(client, h)
    b = client.post(f"{API}/agriculture/parcelles", headers=h, json={"exploitation_id": e["id"], "nom": "Parcelle B", "superficie_ha": 1}).json()
    for parcelle, net in ((a, 3000), (b, 2400)):
        c = client.post(f"{API}/agriculture/cultures", headers=h, json={"parcelle_id": parcelle["id"], "nom": "Maïs"}).json()
        client.post(f"{API}/agriculture/cultures/{c['id']}/recoltes", headers=h, json={"quantite": net, "cloturer": True})
    r = demander("Quelle parcelle a généré le meilleur rendement cette saison ?")
    assert r["source"] == "local" and r["tokens"] == 0 and "Parcelle B" in r["reponse"] and "2400" in r["reponse"]
    _avec_module(client, h, "commerce")
    p = produit(client, h, "Café", 5, 3, seuil_alerte=2)
    client.post(f"{API}/pieces/vente-rapide", headers=h, json={"lignes": [{"produit_id": p["id"], "quantite": 2}]})
    r = demander("Quels produits risquent d'être en rupture de stock ?")
    assert r["source"] == "local" and "Café" in r["reponse"] and "risquent" in r["reponse"]
    r = demander("Mes ventes du mois par point de vente")
    assert "Entrepôt principal" in r["reponse"]
