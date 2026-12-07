"""Abonnements IAPME : checkout multi-passerelles, activation idempotente après confirmation du prestataire."""
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.Config import settings
from core.dependencies import Ctx
from core.money import arrondi_prix_local, q
from models.abonnement import PaiementAbonnement, StatutPaiement, WebhookEvenement
from models.entreprise import Entreprise
from services.billing import plans
from services.billing.passerelles import REGISTRE, ErreurPasserelle, EvenementPaiement, disponibles, indisponibles
from services.billing.passerelles.outils import url_notification
from services.fx_service import FxService
from services.usage_service import UsageService


class FacturationError(ValueError):
    pass


class FacturationService:
    def __init__(self, ctx: Ctx | None = None, db=None):
        """Avec `ctx` : actions d'un utilisateur connecté. Sans (webhooks, retours de paiement) : `db` seul."""
        self.ctx, self.db = ctx, (ctx.db if ctx else db)
        self.ent = ctx.entreprise if ctx else None
        self.fx = FxService(self.db)

    def offres(self) -> dict:
        usage = UsageService(self.db, self.ent.id)
        return {
            "plan": self.ctx.plan, "statut": self.ctx.statut_plan, "plan_fin": self.ent.plan_fin, "essai_fin": self.ent.essai_fin,
            "devise_locale": self.ent.devise, "pays": self.ent.pays, "devise_base": settings.BASE_CURRENCY,
            "plans": plans.catalogue(self.ent.pays, self.ent.devise, self.fx.convertisseur_eur()),
            "fournisseurs": [{"code": p.code, "nom": p.nom, "methodes": list(p.methodes), "devise": p.devise_debit(self.ent.devise), "champs": list(p.champs)} for p in disponibles(self.ent.pays)],
            "indisponibles": indisponibles(self.ent.pays),          # affichés avec la mention « pas encore disponible »
            "usage": usage.resume(self.ctx.limites),
        }

    def historique(self, limite: int = 20) -> list[PaiementAbonnement]:
        return list(self.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.entreprise_id == self.ent.id).order_by(PaiementAbonnement.id.desc()).limit(limite)).scalars())

    def creer_checkout(self, plan: str, cycle: str, code_fournisseur: str, telephone: str | None = None, app: bool = False) -> PaiementAbonnement:
        if plan not in plans.PLANS or plan == "gratuit":
            raise FacturationError("Plan invalide.")
        if cycle not in ("mensuel", "annuel"):
            raise FacturationError("Cycle invalide.")
        passerelle = REGISTRE.get(code_fournisseur)
        if passerelle is None or not passerelle.configuree() or not passerelle.disponible_pour(self.ent.pays):
            raise FacturationError("Ce moyen de paiement n'est pas disponible pour votre pays.")
        if "telephone" in passerelle.champs and not (telephone or "").strip():
            raise FacturationError("Saisissez le numéro de téléphone à débiter.")
        eur, coef, _ = plans.prix_eur(plan, cycle, self.ent.pays)
        devise = passerelle.devise_debit(self.ent.devise)
        montant = eur if devise == "EUR" else arrondi_prix_local(self.fx.convertir(eur, "EUR", devise), devise)
        reference = f"IAPME{secrets.token_hex(10)}"            # alphanumérique : certaines passerelles (Orange Money) refusent les caractères spéciaux
        p = PaiementAbonnement(entreprise_id=self.ent.id, plan=plan, cycle=cycle, fournisseur=passerelle.code, montant_eur=eur, devise=devise,
                               montant=q(montant, devise), palier_ppp=coef, reference=reference)
        self.db.add(p)
        self.db.flush()
        base = settings.PUBLIC_URL.rstrip("/")
        # Application mobile : le prestataire renvoie vers une page qui rouvre l'application (lien profond iapme://) ; le chemin, pas un paramètre, porte l'indication
        # (certains prestataires ajoutent eux-mêmes des paramètres à l'URL de retour).
        succes = f"{base}/api/v1/billing/{'retour-app' if app else 'retour'}/{passerelle.code}/{reference}"
        annul = f"{base}/static/retour-app.html?etat=annule" if app else f"{base}/?paiement=annule"
        try:
            notif = url_notification(passerelle.code, reference) if passerelle.verification_par_notification else None
            s = passerelle.creer_session(p, self.ent, self.ctx.user.email, succes, annul, f"IAPME {plans.PLANS[plan]['nom']} ({cycle})", telephone=telephone, url_notification=notif)
        except ErreurPasserelle as exc:
            self.db.rollback()
            raise FacturationError(str(exc)) from exc
        p.url_paiement, p.transaction_externe_id = s.url, s.id_externe
        self.ctx.journaliser("abonnement.checkout", "paiement", p.id, f"{plan}/{cycle}/{passerelle.code}")
        self.db.commit()
        return p

    # ------------------------------------------------------------------ confirmation
    def _activer(self, p: PaiementAbonnement) -> None:
        ent = self.db.get(Entreprise, p.entreprise_id)
        maintenant = datetime.now(timezone.utc)
        fin_actuelle = ent.plan_fin if ent.plan_fin is None or ent.plan_fin.tzinfo else ent.plan_fin.replace(tzinfo=timezone.utc)
        debut = fin_actuelle if (ent.plan == p.plan and fin_actuelle and fin_actuelle > maintenant) else maintenant
        ent.plan, ent.plan_fin = p.plan, plans.periode_apres(debut, p.cycle)
        p.periode_fin, p.date_paiement = ent.plan_fin, maintenant

    def traiter_evenement(self, code_fournisseur: str, ev: EvenementPaiement) -> PaiementAbonnement | None:
        """Idempotent : un même événement n'active jamais deux fois le plan."""
        if ev.reussi is None or not ev.reference:
            return None
        try:
            self.db.add(WebhookEvenement(fournisseur=code_fournisseur, evenement_id=ev.id_evenement, type=ev.type))
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            return None
        p = self.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == ev.reference, PaiementAbonnement.fournisseur == code_fournisseur)).scalar_one_or_none()
        if p is None or p.statut == StatutPaiement.REUSSI:
            self.db.commit()
            return p
        if not ev.reussi:
            if p.statut == StatutPaiement.EN_ATTENTE:
                p.statut = StatutPaiement.ECHOUE
            self.db.commit()
            return p
        # Contrôle de cohérence : le prestataire doit confirmer au moins le montant attendu dans la bonne devise.
        if ev.montant is not None and ev.devise and (ev.devise.upper() != p.devise or Decimal(ev.montant) < q(p.montant, p.devise) - Decimal("0.01")):
            p.statut, p.alerte = StatutPaiement.ECHOUE, True
            self.db.commit()
            return p
        p.statut = StatutPaiement.REUSSI
        p.pays_paiement = ev.pays
        # Garde-fou tarification régionale : pays de paiement plus riche que le palier accordé → revue manuelle (le plan reste activé).
        if ev.pays and plans.palier_pays(ev.pays)[1] > Decimal(p.palier_ppp):
            p.alerte = True
        self._activer(p)
        self.db.add(self._journal(p))
        self.db.commit()
        return p

    def _journal(self, p: PaiementAbonnement):
        from models.systeme import Journal
        return Journal(entreprise_id=p.entreprise_id, action="abonnement.active", entite="paiement", entite_id=p.id, detail=f"{p.plan}/{p.cycle}/{p.fournisseur}")

    def finaliser_retour(self, code: str, reference: str, params: dict[str, str]) -> PaiementAbonnement | None:
        p = self.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == reference, PaiementAbonnement.fournisseur == code)).scalar_one_or_none()
        passerelle = REGISTRE.get(code)
        if p is None or passerelle is None:
            return None
        if p.statut == StatutPaiement.EN_ATTENTE:
            ev = passerelle.finaliser_retour(p, params)
            if ev is not None:
                return self.traiter_evenement(code, ev)
        return p

    # ------------------------------------------------------------------ relecture auprès du prestataire (passerelles sans webhook signé)
    def reverifier(self, p: PaiementAbonnement) -> PaiementAbonnement:
        """Demande au prestataire l'état réel d'un paiement en attente et applique le résultat (idempotent). Lève ErreurPasserelle si le prestataire est injoignable."""
        passerelle = REGISTRE.get(p.fournisseur)
        if p.statut != StatutPaiement.EN_ATTENTE or passerelle is None or not passerelle.configuree():
            return p
        identifiant = p.id
        ev = passerelle.verifier_statut(p)
        if ev is None:
            return p
        self.traiter_evenement(p.fournisseur, ev)
        return self.db.get(PaiementAbonnement, identifiant) or p

    def reverifier_reference(self, code: str, reference: str) -> PaiementAbonnement | None:
        p = self.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == reference, PaiementAbonnement.fournisseur == code)).scalar_one_or_none()
        return self.reverifier(p) if p is not None else None

    @classmethod
    def reconcilier(cls, db, age_min_secondes: int = 120, delai_expiration_heures: int = 24) -> int:
        """Tâche périodique : relit les paiements restés « en attente » (notification perdue) et clôt ceux qui n'ont jamais abouti."""
        maintenant = datetime.now(timezone.utc)
        traites = 0
        for p in list(db.execute(select(PaiementAbonnement).where(PaiementAbonnement.statut == StatutPaiement.EN_ATTENTE, PaiementAbonnement.fournisseur != "sandbox")).scalars()):
            cree = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=timezone.utc)
            if (maintenant - cree).total_seconds() < age_min_secondes:
                continue
            try:
                p = cls(db=db).reverifier(p)
            except ErreurPasserelle:
                continue
            if p.statut == StatutPaiement.EN_ATTENTE and (maintenant - cree) > timedelta(hours=delai_expiration_heures):
                p.statut = StatutPaiement.ECHOUE                # session de paiement expirée sans résultat
                db.commit()
            traites += 1
        return traites

    def confirmer_sandbox(self, reference: str, reussi: bool) -> PaiementAbonnement | None:
        p = self.db.execute(select(PaiementAbonnement).where(PaiementAbonnement.reference == reference, PaiementAbonnement.fournisseur == "sandbox")).scalar_one_or_none()
        if p is None or not REGISTRE["sandbox"].configuree():
            return None
        return self.traiter_evenement("sandbox", EvenementPaiement(id_evenement=f"sbx-{reference}-{'ok' if reussi else 'ko'}", type="sandbox", reference=reference,
                                                                     reussi=reussi, montant=p.montant, devise=p.devise,
                                                                     pays=self.db.get(Entreprise, p.entreprise_id).pays))
