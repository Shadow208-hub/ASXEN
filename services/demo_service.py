"""Jeu de données de démonstration (produits, clients, ventes, impayés, dépenses), à l'échelle de la devise de l'entreprise."""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from core.dependencies import Ctx
from core.money import arrondi_prix_local, decimales
from core.temps import aujourdhui
from models.clients import Client
from models.depense import Depense
from models.produit import Produit
from models.stock import MotifStock
from schemas.piece import EncaissementIn, LigneIn, PieceIn, VenteRapideIn
from models.piece import ModePaiement, TypePiece
from services.depense_service import DepenseService
from services.fx_service import FxService
from services.piece_service import PieceService
from services.stock_service import StockService

# (nom FR, nom EN, catégorie FR, catégorie EN, prix de vente EUR, coût EUR, stock, seuil, unité)
CATALOGUE = [
    ("Riz parfumé 5 kg", "Fragrant rice 5 kg", "Épicerie", "Grocery", "6.50", "4.80", 120, 30, "sac"),
    ("Huile végétale 1 L", "Vegetable oil 1 L", "Épicerie", "Grocery", "2.20", "1.60", 80, 25, "bouteille"),
    ("Sucre 1 kg", "Sugar 1 kg", "Épicerie", "Grocery", "1.30", "0.90", 14, 20, "kg"),
    ("Lait en poudre 400 g", "Milk powder 400 g", "Épicerie", "Grocery", "3.90", "2.90", 45, 15, "boîte"),
    ("Savon de ménage", "Household soap", "Entretien", "Household", "0.80", "0.45", 200, 50, "pièce"),
    ("Eau minérale 1,5 L", "Mineral water 1.5 L", "Boissons", "Drinks", "0.70", "0.40", 8, 24, "bouteille"),
    ("Jus d'orange 1 L", "Orange juice 1 L", "Boissons", "Drinks", "1.90", "1.25", 60, 20, "bouteille"),
    ("Cahier 96 pages", "Notebook 96 pages", "Papeterie", "Stationery", "1.10", "0.60", 150, 40, "pièce"),
    ("Stylo bleu", "Blue pen", "Papeterie", "Stationery", "0.35", "0.15", 300, 100, "pièce"),
    ("Livraison", "Delivery", "Services", "Services", "3.00", "0", 0, 0, "course"),
]


def creer_donnees_demo(ctx: Ctx) -> dict:
    db, ent = ctx.db, ctx.entreprise
    if db.execute(select(Produit.id).where(Produit.entreprise_id == ent.id).limit(1)).first():
        return {"cree": False, "message": "Des données existent déjà : la démonstration n'est chargée que sur un compte vide."}
    fr = ent.langue == "fr"
    fx = FxService(db)
    echelle = lambda eur: arrondi_prix_local(fx.convertir(Decimal(eur), "EUR", ent.devise), ent.devise)
    stock = StockService(db, ent)
    produits = []
    for nom_fr, nom_en, cat_fr, cat_en, pv, pa, st, seuil, unite in CATALOGUE:
        p = Produit(entreprise_id=ent.id, nom=nom_fr if fr else nom_en, categorie=cat_fr if fr else cat_en, prix_vente=echelle(pv), prix_achat=echelle(pa), unite=unite,
                    suivi_stock=nom_fr != "Livraison", type_produit="service" if nom_fr == "Livraison" else "produit", seuil_alerte=seuil, tva=None)
        db.add(p)
        db.flush()
        if st:
            stock.mouvement(p, Decimal(st), MotifStock.INITIAL, note="Démo", utilisateur_id=ctx.user.id)
        produits.append(p)
    noms = ["Boutique Étoile", "Mme Nkoulou", "Restaurant Le Baobab", "Ets Mballa & Fils"] if fr else ["Star Boutique", "Ms. Okafor", "Baobab Restaurant", "Mballa & Sons"]
    clients = [Client(entreprise_id=ent.id, nom=n, telephone=f"+2376770000{i}", email=f"client{i}@example.com") for i, n in enumerate(noms, start=1)]
    db.add_all(clients)
    db.flush()
    db.commit()

    svc = PieceService(ctx)
    auj = aujourdhui(ent.fuseau)
    panier = [(0, 2), (1, 3), (3, 1), (6, 4), (7, 5), (4, 6), (2, 3), (5, 4)]
    nb = 0
    for jour in range(24, -1, -1):
        for k in range(1 + jour % 3):
            i, q = panier[(jour + k) % len(panier)]
            j, q2 = panier[(jour * 2 + k + 3) % len(panier)]
            svc.vente_rapide(VenteRapideIn(lignes=[LigneIn(produit_id=produits[i].id, quantite=Decimal(q)), LigneIn(produit_id=produits[j].id, quantite=Decimal(q2))],
                                           date_emission=auj - timedelta(days=jour), mode=[ModePaiement.ESPECES, ModePaiement.MOBILE_MONEY, ModePaiement.CARTE][(jour + k) % 3],
                                           cle_idempotence=f"demo-{ent.id}-{jour}-{k}"))
            nb += 1
    # Factures à crédit : une en retard, une partielle, une à échoir
    for (c, jours, lignes, paye) in [(clients[2], 45, [(0, 10), (1, 12)], 0), (clients[3], 20, [(3, 6), (6, 12)], 40), (clients[0], 5, [(7, 20), (8, 40)], 0)]:
        piece = svc.creer_piece(PieceIn(type_piece=TypePiece.FACTURE, client_id=c.id, date_emission=auj - timedelta(days=jours), date_echeance=auj - timedelta(days=jours) + timedelta(days=30),
                                        lignes=[LigneIn(produit_id=produits[i].id, quantite=Decimal(q)) for i, q in lignes], emettre=True))
        if paye:
            svc.encaisser(piece.id, EncaissementIn(montant=(piece.total * Decimal(paye) / 100).quantize(Decimal(1).scaleb(-decimales(piece.devise))), mode=ModePaiement.VIREMENT))
    svc.creer_piece(PieceIn(type_piece=TypePiece.DEVIS, client_id=clients[1].id, lignes=[LigneIn(produit_id=produits[0].id, quantite=Decimal(8)), LigneIn(produit_id=produits[9].id, quantite=Decimal(1))], emettre=True))
    for p, (*_, cible, _seuil, _u) in zip(produits, CATALOGUE):       # « inventaire » : le stock affiché après les ventes de démo reste réaliste (jamais négatif)
        db.refresh(p)
        if p.suivi_stock and Decimal(p.stock) != Decimal(cible):
            stock.mouvement(p, Decimal(cible) - Decimal(p.stock), MotifStock.INVENTAIRE, note="Démo", utilisateur_id=ctx.user.id)
    dep = DepenseService(db, ent.id)
    for k, (cat, nom, eur, jours) in enumerate([("loyer", "Bailleur" if fr else "Landlord", "180", 20), ("energie", "Électricité" if fr else "Electricity", "42", 12),
                                                 ("telecom", "Opérateur mobile" if fr else "Mobile operator", "15", 6), ("achats", "Grossiste Central" if fr else "Central Wholesaler", "260", 9)]):
        dep.creer_depense(ctx, {"fournisseur_nom": nom, "categorie": cat, "montant_ttc": echelle(eur), "date_depense": auj - timedelta(days=jours), "devise": ent.devise, "source": "manuelle"})
    ctx.journaliser("demo.chargee", detail=f"{nb} ventes")
    db.commit()
    return {"cree": True, "produits": len(produits), "clients": len(clients), "ventes": nb}
