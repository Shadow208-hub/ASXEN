from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from core.dependencies import Ctx
from core.money import d, q
from models.depense import CATEGORIES_DEPENSES, Depense
from services.crud import CrudEntreprise
from services.fx_service import FxService


class DepenseService(CrudEntreprise[Depense]):
    modele = Depense
    champs_recherche = ("fournisseur_nom", "description", "categorie")
    suppression_logique = False

    def _ordre(self):
        return Depense.date_depense.desc()

    def creer_depense(self, ctx: Ctx, donnees: dict) -> Depense:
        devise = (donnees.get("devise") or ctx.entreprise.devise).upper()
        ttc, ht, tva = d(donnees.get("montant_ttc")), d(donnees.get("montant_ht")), d(donnees.get("montant_tva"))
        if ttc == 0 and ht > 0:
            ttc = ht + tva
        if ht == 0 and ttc > 0:
            ht = ttc - tva
        if tva == 0 and ttc > 0 and ht > 0:
            tva = ttc - ht
        if ttc <= 0:
            raise ValueError("Le montant doit être supérieur à zéro.")
        categorie = donnees.get("categorie") if donnees.get("categorie") in CATEGORIES_DEPENSES else "autres"
        donnees = {**donnees, "devise": devise, "montant_ttc": q(ttc, devise), "montant_ht": q(ht, devise), "montant_tva": q(tva, devise), "categorie": categorie,
                   "taux_change": FxService(self.db).taux(devise, ctx.entreprise.devise), "date_depense": donnees.get("date_depense") or date.today(), "cree_par": ctx.user.id}
        return self.creer(donnees)

    def total_periode(self, du: date, au: date) -> Decimal:
        """Dépenses HT sur la période, en devise de l'entreprise."""
        lignes = self.db.execute(select(Depense.montant_ht, Depense.taux_change).where(Depense.entreprise_id == self.eid, Depense.date_depense >= du, Depense.date_depense <= au)).all()
        return sum((Decimal(m) * Decimal(t) for m, t in lignes), Decimal(0))
