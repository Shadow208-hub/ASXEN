import io
from decimal import Decimal

import pytest

from conftest import API
from receipts import ES, SANS_DATE, USD, XAF, ticket
from services.ocr.analyse import analyser_texte, montants_ligne, parse_montant


@pytest.mark.parametrize("texte,attendu", [("16,43", "16.43"), ("1 234,56", "1234.56"), ("1.234,56", "1234.56"), ("1,234.56", "1234.56"), ("7 275", "7275"), ("1,234", "1234"),
                                           ("0,125", "0.125"), ("1.234.567", "1234567"), ("12.5", "12.5"), ("-3,00", "-3.00"), ("15 000", "15000")])
def test_parse_montant(texte, attendu):
    assert parse_montant(texte) == Decimal(attendu)


def test_montants_ligne_ignore_dates_tel_pourcentages():
    assert montants_ligne("Tel: +237 677 12 34 56  Date 07/11/2026  TVA 19,25%  Total 16,43") == [Decimal("16.43")]
    assert montants_ligne("Riz 2 x 4,50 9,00") == [Decimal("2"), Decimal("4.50"), Decimal("9.00")]


def test_analyse_texte_regles():
    d = analyser_texte("\n".join(XAF), devise="XAF", pays="CM", confiance_ocr=0.9)
    assert d["total_ttc"] == 7275 and d["total_ht"] == 6100 and d["tva_montant"] == 1175 and d["devise"] == "XAF"
    assert d["date"] == "2026-11-03" and d["fournisseur"] == "PHARMACIE DU CARREFOUR" and d["numero"] == "004512" and d["mode_paiement"] == "mobile_money"
    assert d["categorie"] in ("achats", "autres") and d["confiance"] >= 0.8 and d["champs_manquants"] == []
    u = analyser_texte("\n".join(USD), devise="EUR", pays="US", confiance_ocr=0.9)
    assert u["total_ttc"] == 10.24 and u["devise"] == "USD" and u["date"] == "2026-10-28" and u["numero"] == "A-88213" and u["mode_paiement"] == "carte"
    e = analyser_texte("\n".join(ES), devise="EUR", pays="ES", confiance_ocr=0.9)
    assert e["total_ttc"] == 87.73 and e["date"] == "2026-10-15" and e["tva_taux"] == 21 and e["total_ht"] == 72.5
    assert len(e["lignes"]) == 2 and e["lignes"][1]["total"] == 59.9


def test_sans_mot_cle_confiance_basse():
    d = analyser_texte("MARCHE CENTRAL\nAchat divers\n15 000", devise="XAF", confiance_ocr=0.9)
    assert d["total_ttc"] == 15000 and d["niveau_total"] == "repli" and d["confiance"] < 0.62 and "date" in d["champs_manquants"]


@pytest.mark.parametrize("lignes,total", [(XAF, 7275), (USD, 10.24), (ES, 87.73)])
@pytest.mark.parametrize("bruit", [False, True])
def test_ocr_bout_en_bout(tmp_path, lignes, total, bruit):
    from services.ocr.pipeline import analyser_fichier
    f = tmp_path / "t.png"
    f.write_bytes(ticket(lignes, bruit=bruit))
    r = analyser_fichier(f, langue="fr", devise="EUR", pays="FR")
    assert r.donnees["total_ttc"] == total, (r.moteur, r.texte)


def test_pdf_numerique_sans_ocr(tmp_path):
    import pymupdf
    from services.ocr.pipeline import analyser_fichier
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), "\n".join(["LIBRAIRIE DU PORT", "Facture N° L-2026-77", "Date: 05/10/2026", "Livres scolaires lot de dix volumes", "Total HT 100,00", "TVA 20% 20,00", "Total TTC 120,00 EUR"]), fontsize=12)
    chemin = tmp_path / "f.pdf"
    doc.save(chemin)
    r = analyser_fichier(chemin, langue="fr", devise="EUR", pays="FR")
    assert r.pages_ocr == 0 and r.pages_natives == 1 and r.moteur == "texte-natif" and r.donnees["total_ttc"] == 120 and r.donnees["numero"] == "L-2026-77"


def test_api_upload_cache_et_depense(client, compte):
    h, _ = compte
    png = ticket(XAF)
    r = client.post(f"{API}/documents", headers=h, files={"fichier": ("ticket.png", png, "image/png")})
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["statut_traitement"] == "traite" and doc["donnees_extraites"]["total_ttc"] == 7275 and doc["ia_utilisee"] is False and doc["tokens_ia"] == 0
    u1 = client.get(f"{API}/entreprise/usage", headers=h).json()["ia"]
    assert u1["documents_ocr"] == 1 and u1["documents_sans_ia"] == 1 and u1["tokens_evites_estimes"] > 0
    r2 = client.post(f"{API}/documents", headers=h, files={"fichier": ("copie.png", png, "image/png")})
    assert r2.json()["id"] == doc["id"] and r2.json()["deja_traite"] is True
    assert client.get(f"{API}/entreprise/usage", headers=h).json()["ia"]["documents_ocr"] == 1       # aucun retraitement
    d = doc["donnees_extraites"]
    dep = client.post(f"{API}/documents/{doc['id']}/depense", headers=h, json={"fournisseur_nom": d["fournisseur"], "date_depense": d["date"], "categorie": d["categorie"],
                                                                                 "montant_ttc": d["total_ttc"], "montant_ht": d["total_ht"], "montant_tva": d["tva_montant"], "devise": "EUR"})
    assert dep.status_code == 201 and dep.json()["source"] == "ocr" and dep.json()["montant_ttc"] == 7275.0 and dep.json()["document_id"] == doc["id"]
    assert client.get(f"{API}/depenses", headers=h).json()["total"] == 1


def test_api_upload_refuse_faux_fichiers(client, compte):
    h, _ = compte
    assert client.post(f"{API}/documents", headers=h, files={"fichier": ("a.png", b"ceci n'est pas une image", "image/png")}).status_code == 415
    assert client.post(f"{API}/documents", headers=h, files={"fichier": ("a.exe", b"MZ\x90\x00", "application/octet-stream")}).status_code == 415
    assert client.post(f"{API}/documents", headers=h, files={"fichier": ("vide.png", b"", "image/png")}).status_code == 400


def test_ia_seulement_si_necessaire_avec_cache(client, compte, monkeypatch):
    """Ticket complet → 0 appel IA. Ticket incomplet → 1 appel sur texte compact. Même texte sous un autre fichier → cache."""
    from core.Config import settings
    from services.ia import fournisseur as llm
    appels = []

    def faux(systeme, utilisateur, **kw):
        appels.append(utilisateur)
        return llm.Reponse('{"date": "2026-11-02", "fournisseur": "Marché Central", "total_ttc": 15000}', 90, 25)
    monkeypatch.setattr(settings, "IA_API_KEY", "cle-test")
    monkeypatch.setattr(llm, "completer", faux)
    h, _ = compte
    client.post(f"{API}/documents", headers=h, files={"fichier": ("ok.png", ticket(USD), "image/png")})
    assert appels == []
    incomplet = ticket(SANS_DATE)
    r = client.post(f"{API}/documents", headers=h, files={"fichier": ("a.png", incomplet, "image/png")}).json()
    assert len(appels) == 1 and len(appels[0]) < 400
    assert r["ia_utilisee"] and r["donnees_extraites"]["date"] == "2026-11-02" and r["donnees_extraites"]["sources"]["date"] == "ia"
    assert r["donnees_extraites"]["total_ttc"] == 15000          # trouvé par les règles : jamais écrasé
    jpg = ticket(SANS_DATE, fmt="JPEG")                            # autre fichier, même texte
    client.post(f"{API}/documents", headers=h, files={"fichier": ("b.jpg", jpg, "image/jpeg")})
    assert len(appels) == 1
    u = client.get(f"{API}/entreprise/usage", headers=h).json()["ia"]
    assert u["appels"] == 1 and u["cache_hits"] >= 1 and u["tokens_entree"] == 90


def test_assistant_local_puis_ia(client, compte, monkeypatch):
    from core.Config import settings
    from services.ia import fournisseur as llm
    h, _ = compte
    assert client.post(f"{API}/entreprise/demo", headers=h).status_code == 201
    appels = []
    monkeypatch.setattr(settings, "IA_API_KEY", "cle-test")
    monkeypatch.setattr(llm, "completer", lambda s, u, **kw: (appels.append((s, u)) or llm.Reponse("Réponse IA.", 200, 20)))
    for q in ("Quel est mon chiffre d'affaires ce mois ?", "Qui me doit de l'argent ? impayés", "stock bas", "meilleurs produits", "mes dépenses du mois", "Quel est mon bénéfice ?", "combien me doit Restaurant Le Baobab"):
        r = client.post(f"{API}/assistant", headers=h, json={"question": q}).json()
        assert r["source"] == "local" and r["tokens"] == 0, (q, r)
    assert appels == []
    assert "Baobab" in client.post(f"{API}/assistant", headers=h, json={"question": "combien me doit Restaurant Le Baobab"}).json()["reponse"]
    partiel = client.post(f"{API}/assistant", headers=h, json={"question": "combien me doit Baobab ?"}).json()       # un seul mot distinctif suffit
    assert "Restaurant Le Baobab vous doit" in partiel["reponse"] and partiel["source"] == "local"
    assert "Savon" in client.post(f"{API}/assistant", headers=h, json={"question": "stock de savon"}).json()["reponse"]
    libre = {"question": "Que me conseilles-tu pour améliorer ma trésorerie ?"}
    r = client.post(f"{API}/assistant", headers=h, json=libre).json()
    assert r["source"] == "ia" and len(appels) == 1 and len(appels[0][0]) < 1500        # contexte compact
    assert client.post(f"{API}/assistant", headers=h, json=libre).json()["source"] == "cache" and len(appels) == 1
