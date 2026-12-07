"""Assistant de gestion « local d'abord » : les questions courantes sont résolues par des requêtes SQL (0 token).
Le modèle n'est appelé que pour les questions libres, avec un contexte compact (quelques centaines de tokens), un cache et un quota.
"""
import json
import re
from datetime import timedelta

from sqlalchemy import select

from core.dependencies import Ctx
from core.money import formater, q
from core.temps import aujourdhui
from models.clients import Client
from models.piece import Piece, StatutPiece, TypePiece
from models.produit import Produit
from services.client_service import ClientService
from services.dashboard_service import DashboardService, _debut_mois
from services.ia import fournisseur as llm
from services.ia.budget import BudgetIA, empreinte
from services.ocr.analyse import norm
from services.usage_service import UsageService

LANGUES = ("fr", "en", "es", "pt")
MOTS = {
    "top_produits": ["meilleur produit", "top produit", "plus vendu", "best sell", "top product", "best product", "mas vendido", "mais vendido", "produits les plus"],
    "top_clients": ["meilleur client", "top client", "best customer", "top customer", "mejor cliente", "melhor cliente", "clients les plus"],
    "stock_bas": ["stock bas", "rupture", "reappro", "reapprovision", "low stock", "restock", "out of stock", "agotad", "bajo stock", "estoque baixo", "esgotad", "a commander", "manque"],
    "resultat": ["benefice", "resultat", "profit", "marge", "ganancia", "lucro", "margin", "gagne"],
    "depenses": ["depense", "expense", "gasto", "despesa", "charges", "spent"],
    "creances": ["impay", "creance", "doit", "doivent", "retard", "unpaid", "overdue", "owe", "receivable", "debe", "deben", "pendiente", "atras", "devem", "deve", "solde"],
    "ca": ["chiffre", "vente", "vendu", "sales", "revenue", "turnover", "ventas", "vendas", "faturamento", "recette", "encaiss", "cash in"],
}
MOTS_AGRI = ["rendement", "parcelle", "yield", "plot", "parcela", "rendimiento", "recolte", "harvest", "cosecha", "colheita"]
MOTS_SITE = ["point de vente", "par site", "par magasin", "par entrepot", "per store", "by location", "by site", "por tienda", "por sitio", "por loja", "por local"]
PERIODES = {"jour": ["aujourd", "today", "hoy", "hoje", "ce jour"], "semaine": ["semaine", "week", "semana"], "annee": ["annee", "year", "ano", "cette annee"], "mois": ["mois", "month", "mes"]}
NOM_PERIODE = {"jour": {"fr": "aujourd'hui", "en": "today", "es": "hoy", "pt": "hoje"}, "semaine": {"fr": "7 derniers jours", "en": "last 7 days", "es": "últimos 7 días", "pt": "últimos 7 dias"},
               "mois": {"fr": "ce mois-ci", "en": "this month", "es": "este mes", "pt": "este mês"}, "annee": {"fr": "cette année", "en": "this year", "es": "este año", "pt": "este ano"}}
TPL = {
    "ca": {"fr": "Chiffre d'affaires {p} : {ca} HT · encaissé {enc} · dépenses {dep}.", "en": "Revenue {p}: {ca} excl. tax · collected {enc} · expenses {dep}.",
           "es": "Ventas {p}: {ca} sin impuestos · cobrado {enc} · gastos {dep}.", "pt": "Faturamento {p}: {ca} sem imposto · recebido {enc} · despesas {dep}."},
    "resultat": {"fr": "Résultat indicatif {p} : {res} (CA {ca} − dépenses {dep}). Ce n'est pas un résultat comptable.", "en": "Indicative result {p}: {res} (revenue {ca} − expenses {dep}). Not an accounting result.",
                 "es": "Resultado indicativo {p}: {res} (ventas {ca} − gastos {dep}). No es un resultado contable.", "pt": "Resultado indicativo {p}: {res} (faturamento {ca} − despesas {dep}). Não é resultado contabilístico."},
    "depenses": {"fr": "Dépenses {p} : {dep} HT.", "en": "Expenses {p}: {dep} excl. tax.", "es": "Gastos {p}: {dep} sin impuestos.", "pt": "Despesas {p}: {dep} sem imposto."},
    "creances": {"fr": "Créances ouvertes : {total}, dont {retard} en retard ({n} facture(s)).", "en": "Open receivables: {total}, of which {retard} overdue ({n} invoice(s)).",
                 "es": "Cuentas por cobrar: {total}, de las cuales {retard} vencidas ({n} factura(s)).", "pt": "Contas a receber: {total}, das quais {retard} em atraso ({n} fatura(s))."},
    "stock_bas": {"fr": "{n} produit(s) à réapprovisionner : {liste}.", "en": "{n} product(s) to restock: {liste}.", "es": "{n} producto(s) por reponer: {liste}.", "pt": "{n} produto(s) a repor: {liste}."},
    "agri_rendement": {"fr": "Meilleur rendement : {nom} ({exploitation}) avec {rdt} par ha, soit {prod} produits au total. {suite}",
                       "en": "Best yield: {nom} ({exploitation}) with {rdt} per ha, {prod} produced in total. {suite}",
                       "es": "Mejor rendimiento: {nom} ({exploitation}) con {rdt} por ha, {prod} producidos en total. {suite}",
                       "pt": "Melhor rendimento: {nom} ({exploitation}) com {rdt} por ha, {prod} produzidos no total. {suite}"},
    "agri_suite": {"fr": "Ensuite : {liste}.", "en": "Next: {liste}.", "es": "Siguen: {liste}.", "pt": "Depois: {liste}."},
    "agri_aucun": {"fr": "Aucune récolte enregistrée : le rendement par parcelle apparaîtra après la première récolte.", "en": "No harvest recorded yet: yield per plot will appear after the first harvest.",
                   "es": "Aún no hay cosechas registradas: el rendimiento por parcela aparecerá tras la primera cosecha.", "pt": "Ainda não há colheitas registadas: o rendimento por parcela aparecerá após a primeira colheita."},
    "risque_rupture": {"fr": "{n} produit(s) risquent la rupture : {liste}.", "en": "{n} product(s) at risk of running out: {liste}.",
                       "es": "{n} producto(s) en riesgo de agotarse: {liste}.", "pt": "{n} produto(s) em risco de esgotar: {liste}."},
    "ventes_site": {"fr": "Ventes {p} par site : {liste}.", "en": "Sales {p} by site: {liste}.", "es": "Ventas {p} por sitio: {liste}.", "pt": "Vendas {p} por local: {liste}."},
    "stock_ok": {"fr": "Aucun produit sous son seuil d'alerte.", "en": "No product is below its alert threshold.", "es": "Ningún producto está bajo su umbral de alerta.", "pt": "Nenhum produto abaixo do limite de alerta."},
    "top_produits": {"fr": "Meilleurs produits (30 j) : {liste}.", "en": "Best products (30 d): {liste}.", "es": "Mejores productos (30 d): {liste}.", "pt": "Melhores produtos (30 d): {liste}."},
    "top_clients": {"fr": "Meilleurs clients (30 j) : {liste}.", "en": "Top customers (30 d): {liste}.", "es": "Mejores clientes (30 d): {liste}.", "pt": "Melhores clientes (30 d): {liste}."},
    "produit": {"fr": "{nom} : stock {stock}, prix {prix} HT.", "en": "{nom}: stock {stock}, price {prix} excl. tax.", "es": "{nom}: stock {stock}, precio {prix} sin impuestos.", "pt": "{nom}: stock {stock}, preço {prix} sem imposto."},
    "client": {"fr": "{nom} vous doit {solde} (dont {retard} en retard).", "en": "{nom} owes you {solde} ({retard} overdue).", "es": "{nom} le debe {solde} ({retard} vencido).", "pt": "{nom} deve {solde} ({retard} em atraso)."},
    "aide": {"fr": "Je réponds sans IA à : chiffre d'affaires, créances/impayés, stock bas, meilleurs produits/clients, dépenses, résultat, « stock de <produit> », « combien me doit <client> ». Pour le reste, l'IA est utilisée si elle est activée.",
             "en": "I answer without AI: revenue, receivables/overdue, low stock, best products/customers, expenses, result, “stock of <product>”, “how much does <customer> owe me”. Anything else uses AI when enabled.",
             "es": "Respondo sin IA: ventas, cuentas por cobrar, stock bajo, mejores productos/clientes, gastos, resultado, «stock de <producto>». Lo demás usa IA si está activada.",
             "pt": "Respondo sem IA: faturamento, contas a receber, stock baixo, melhores produtos/clientes, despesas, resultado, «stock de <produto>». O resto usa IA se estiver ativada."},
    "ia_off": {"fr": "Cette question demande l'assistant IA, non activé sur ce serveur. Essayez : « créances en retard », « stock bas », « chiffre d'affaires du mois ».",
               "en": "This question needs the AI assistant, which is not enabled on this server. Try: “overdue receivables”, “low stock”, “revenue this month”.",
               "es": "Esta pregunta requiere el asistente de IA, no activado en este servidor. Pruebe: «cuentas vencidas», «stock bajo», «ventas del mes».",
               "pt": "Esta pergunta requer o assistente de IA, não ativado neste servidor. Tente: «contas em atraso», «stock baixo», «faturamento do mês»."},
}


def _lg(ctx: Ctx) -> str:
    return ctx.entreprise.langue if ctx.entreprise.langue in LANGUES else "en"


def _periode(n: str, ctx: Ctx) -> tuple[str, object, object]:
    auj = aujourdhui(ctx.entreprise.fuseau)
    cle = next((k for k, mots in PERIODES.items() if any(m in n for m in mots)), "mois")
    debut = {"jour": auj, "semaine": auj - timedelta(days=6), "mois": _debut_mois(auj), "annee": auj.replace(month=1, day=1)}[cle]
    return cle, debut, auj


def _singulier(s: str) -> str:
    """« meilleurs produits » ≈ « meilleur produit » : on retire le s final de chaque mot (question et mots-clés pareillement)."""
    return re.sub(r"(?<=[a-z])s\b", "", s)


MOTS_SING = {nom: [_singulier(m) for m in mots] for nom, mots in MOTS.items()}


def _intention(n: str) -> str | None:
    ns = _singulier(n)
    for nom, mots in MOTS_SING.items():
        if any(m in ns for m in mots):
            return nom
    return None


def _delai(item: dict) -> str:
    if item["niveau"] == "rupture":
        return "0"
    return f"{item['jours_restants']:g} j" if item["jours_restants"] is not None else f"{item['stock']:g}"


MOTS_BANALS = {"restaurant", "boutique", "ets", "mme", "monsieur", "madame", "societe", "sarl", "star", "chez", "fils", "sons", "pour", "avec", "dans", "stock", "prix", "produit", "client"}


def _jetons(texte: str, minimum: int) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", texte) if len(w) >= minimum and w not in MOTS_BANALS}


class Assistant:
    def __init__(self, ctx: Ctx):
        self.ctx, self.db, self.ent = ctx, ctx.db, ctx.entreprise
        self.l = _lg(ctx)
        self.dev = ctx.entreprise.devise
        self.dash = DashboardService(ctx)

    def _m(self, v) -> str:
        return formater(v, self.dev, self.l)

    def _cite(self, modele, n: str, minimum: int):
        """Entité (produit ou client) citée dans la question normalisée `n` : nom complet d'abord, sinon mot distinctif unique."""
        cond = [modele.entreprise_id == self.ent.id, modele.is_active.is_(True)]
        lignes = sorted(self.db.execute(select(modele).where(*cond)).scalars(), key=lambda e: -len(e.nom))
        exact = next((e for e in lignes if len(e.nom) >= 3 and norm(e.nom) in n), None)
        if exact is not None:
            return exact
        mots = _jetons(n, minimum)
        candidats = [e for e in lignes if _jetons(norm(e.nom), minimum) & mots]
        return candidats[0] if len(candidats) == 1 else None

    def _modules(self, n: str, intention: str | None, t) -> dict | None:
        """Questions propres aux modules sectoriels actifs : toujours des requêtes locales, jamais de jetons."""
        from services.module_service import codes_actifs
        actifs = codes_actifs(self.db, self.ent.id)
        if "agriculture" in actifs and any(m in n for m in MOTS_AGRI):
            from services.agriculture_service import AgricultureService
            classement = [c for c in AgricultureService(self.ctx).classement_parcelles() if c["rendement_ha"]]
            if not classement:
                return {"reponse": t("agri_aucun"), "donnees": {"vue": "agriculture"}}
            m = classement[0]
            suite = t("agri_suite", liste=", ".join(f"{c['parcelle']} ({c['rendement_ha']:g}/ha)" for c in classement[1:4])) if len(classement) > 1 else ""
            return {"reponse": t("agri_rendement", nom=m["parcelle"], exploitation=m["exploitation"] or "—", rdt=f"{m['rendement_ha']:g}", prod=f"{m['production_nette']:g}", suite=suite).strip(),
                    "donnees": {"vue": "agriculture"}}
        if "commerce" in actifs:
            from services.commerce_service import CommerceService
            if intention == "stock_bas":
                risques = CommerceService(self.ctx).reappro()["items"]
                if risques:
                    liste = ", ".join(f"{i['nom']} ({_delai(i)})" for i in risques[:6])
                    return {"reponse": t("risque_rupture", n=len(risques), liste=liste), "donnees": {"vue": "reappro"}}
            if any(m in n for m in MOTS_SITE):
                cle, _, _ = _periode(n, self.ctx)
                jours = {"jour": 1, "semaine": 7, "mois": 30, "annee": 365}[cle]
                sites = CommerceService(self.ctx).ventes_par_site(jours)["sites"]
                if sites:
                    return {"reponse": t("ventes_site", p=NOM_PERIODE[cle][self.l], liste=", ".join(f"{x['nom']} {self._m(x['ca_ht'])}" for x in sites[:6])), "donnees": {"vue": "sites"}}
        return None

    def _local(self, question: str) -> dict | None:
        n = norm(question)
        t = lambda cle, **kw: TPL[cle][self.l].format(**kw)
        intention = _intention(n)
        module = self._modules(n, intention, t)
        if module is not None:
            return module

        # Recherche d'un produit / client cité nommément : nom complet, sinon un mot distinctif du nom si un seul candidat le contient.
        produit = self._cite(Produit, n, minimum=3)
        client = self._cite(Client, n, minimum=4)
        if client is not None and intention in (None, "creances", "ca"):
            s = ClientService(self.db, self.ent.id).soldes([client.id]).get(client.id, {"solde": 0, "en_retard": 0})
            return {"reponse": t("client", nom=client.nom, solde=self._m(s["solde"]), retard=self._m(s["en_retard"])), "donnees": {"client_id": client.id}}
        if produit is not None and intention in (None, "ca", "stock_bas"):
            return {"reponse": t("produit", nom=produit.nom, stock=f"{float(produit.stock):g}", prix=self._m(produit.prix_vente)), "donnees": {"produit_id": produit.id}}

        if intention in ("ca", "resultat", "depenses"):
            cle, du, au = _periode(n, self.ctx)
            c = self.dash.chiffres(du, au)
            p = NOM_PERIODE[cle][self.l]
            if intention == "ca":
                return {"reponse": t("ca", p=p, ca=self._m(c["ca"]), enc=self._m(c["encaisse"]), dep=self._m(c["depenses"])), "donnees": {"periode": cle}}
            if intention == "depenses":
                return {"reponse": t("depenses", p=p, dep=self._m(c["depenses"])), "donnees": {"periode": cle}}
            return {"reponse": t("resultat", p=p, res=self._m(c["ca"] - c["depenses"]), ca=self._m(c["ca"]), dep=self._m(c["depenses"])), "donnees": {"periode": cle}}
        if intention in ("creances", "stock_bas", "top_produits", "top_clients"):
            r = self.dash.resume()
            if intention == "creances":
                cr = r["creances"]
                return {"reponse": t("creances", total=self._m(cr["total"]), retard=self._m(cr["en_retard"]), n=cr["nb_en_retard"]), "donnees": {"vue": "en_retard"}}
            if intention == "stock_bas":
                al = r["stock"]["alertes"]
                return {"reponse": t("stock_bas", n=len(al), liste=", ".join(f"{a['nom']} ({a['stock']:g})" for a in al)) if al else t("stock_ok"), "donnees": {"vue": "stock_bas"}}
            cle = "top_produits" if intention == "top_produits" else "top_clients"
            top = r[cle]
            return {"reponse": t(cle, liste=", ".join(f"{x['nom']} ({self._m(x['montant'])})" for x in top)) if top else "—", "donnees": {}}
        if re.fullmatch(r"\W*(aide|help|ayuda|ajuda|\?)\W*", n):
            return {"reponse": t("aide"), "donnees": {}}
        return None

    def _contexte_compact(self) -> str:
        r = self.dash.resume()
        c = {"devise": r["devise"], "ca_mois": r["ca"]["mois"], "ca_mois_prec": r["ca"]["precedent"], "encaisse_mois": r["encaisse"]["mois"], "depenses_mois": r["depenses"]["mois"],
             "creances": r["creances"]["total"], "en_retard": r["creances"]["en_retard"], "nb_factures_retard": r["creances"]["nb_en_retard"],
             "marge_pct": r["marge"]["pct"], "valeur_stock": r["stock"]["valeur"], "stock_bas": [a["nom"] for a in r["stock"]["alertes"][:5]],
             "top_produits": r["top_produits"][:3], "top_clients": r["top_clients"][:3]}
        return json.dumps(c, ensure_ascii=False, separators=(",", ":"))

    def repondre(self, question: str, historique: list[dict] | None = None) -> dict:
        question = question.strip()[:500]
        usage = UsageService(self.db, self.ent.id)
        local = self._local(question)
        if local is not None:
            usage.ajouter(assistant_local=1)
            self.db.commit()
            return {**local, "source": "local", "tokens": 0}
        if not llm.disponible():
            return {"reponse": TPL["ia_off"][self.l], "source": "local", "tokens": 0, "donnees": {}}
        budget = BudgetIA(self.ctx)
        contexte = self._contexte_compact()
        cle = empreinte("assistant", norm(question), contexte, self.l)
        brut = budget.depuis_cache(cle)
        if brut is not None:
            self.db.commit()
            return {"reponse": brut, "source": "cache", "tokens": 0, "donnees": {}}
        budget.autoriser()
        langue = {"fr": "français", "en": "English", "es": "español", "pt": "português"}[self.l]
        systeme = (f"Tu es l'assistant de gestion de « {self.ent.nom} ». Réponds en {langue}, en 3 phrases maximum, uniquement à partir de ces données "
                   f"(montants en {self.dev}) : {contexte}. Si la donnée manque, dis-le sans inventer.")
        hist = [{"role": m["role"], "content": str(m["content"])[:300]} for m in (historique or [])[-4:] if m.get("role") in ("user", "assistant")]
        rep = llm.completer(systeme, question, historique=hist)
        budget.enregistrer(rep)
        budget.memoriser(cle, rep.texte)
        self.db.commit()
        return {"reponse": rep.texte.strip(), "source": "ia", "tokens": rep.tokens_entree + rep.tokens_sortie, "donnees": {}}
