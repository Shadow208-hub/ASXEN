"""WhatsApp Business Cloud API (Meta) : envoi des factures et relances, suivi des statuts (envoyé, remis, lu).

Règles de la plateforme WhatsApp à connaître :
- une entreprise qui écrit la première (ou après 24 h sans réponse du client) doit utiliser un MODÈLE de message approuvé par Meta
  (WHATSAPP_TEMPLATE_FACTURE / WHATSAPP_TEMPLATE_RELANCE) et avoir l'accord (opt-in) du client ;
- un message texte libre n'est accepté que dans les 24 h qui suivent un message du client (erreur 131047 sinon).
Sans configuration (WHATSAPP_TOKEN + WHATSAPP_PHONE_NUMBER_ID), l'application propose le lien wa.me : le client envoie le message depuis son propre WhatsApp.
"""
import hashlib
import hmac
import logging
import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.Config import settings
from core.money import formater
from core.telephone import e164
from models.systeme import Journal
from models.whatsapp import RANG, MessageWhatsApp
from services import messages

log = logging.getLogger("iapme.whatsapp")


class ErreurWhatsApp(Exception):
    def __init__(self, message: str, code: str = "whatsapp_erreur", http: int = 502):
        super().__init__(message)
        self.message, self.code, self.http = message, code, http


# Codes d'erreur de l'API Cloud (documentation Meta « Error codes ») → (code interne, statut HTTP, message pour l'utilisateur)
ERREURS = {
    131047: ("whatsapp_hors_fenetre", 422, "Ce client ne vous a pas écrit depuis plus de 24 h : WhatsApp exige un modèle de message approuvé."),
    131026: ("whatsapp_non_livrable", 422, "Ce numéro n'est pas joignable sur WhatsApp."),
    131048: ("whatsapp_restreint", 503, "L'envoi WhatsApp est temporairement restreint sur ce serveur."),
    131049: ("whatsapp_non_remis", 422, "WhatsApp n'a pas remis ce message pour protéger le destinataire. Réessayez plus tard ou utilisez le lien."),
    131050: ("whatsapp_desinscrit", 422, "Ce client a refusé de recevoir des messages de cette entreprise sur WhatsApp."),
    130429: ("whatsapp_debit", 429, "Trop de messages envoyés en peu de temps. Réessayez dans une minute."),
    131056: ("whatsapp_debit", 429, "Trop de messages à ce même client en peu de temps. Réessayez plus tard."),
    132000: ("whatsapp_modele", 503, "Le modèle de message WhatsApp est mal configuré sur ce serveur (nombre de variables)."),
    132001: ("whatsapp_modele", 503, "Le modèle de message WhatsApp n'existe pas ou n'est pas approuvé dans cette langue."),
    132012: ("whatsapp_modele", 503, "Le modèle de message WhatsApp est mal configuré sur ce serveur (format des variables)."),
    132015: ("whatsapp_modele", 503, "Le modèle de message WhatsApp est suspendu par Meta."),
    132016: ("whatsapp_modele", 503, "Le modèle de message WhatsApp est désactivé par Meta."),
    190: ("whatsapp_config", 503, "WhatsApp n'est pas correctement configuré sur ce serveur (jeton expiré)."),
}
CODES_REPLI = frozenset({"whatsapp_hors_fenetre", "whatsapp_non_configure", "whatsapp_modele", "whatsapp_config", "whatsapp_indisponible", "whatsapp_restreint"})   # l'interface propose alors le lien wa.me


def actif() -> bool:
    return settings.whatsapp_active


def modele_pour(genre: str) -> str | None:
    return (settings.WHATSAPP_TEMPLATE_RELANCE if genre == "relance" else settings.WHATSAPP_TEMPLATE_FACTURE) or None


def _url() -> str:
    return f"{settings.WHATSAPP_API_BASE.rstrip('/')}/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"


def _erreur_api(r) -> ErreurWhatsApp:
    try:
        e = r.json().get("error", {}) or {}
    except (ValueError, AttributeError):
        e = {}
    code = e.get("code")
    log.warning("WhatsApp a refusé l'envoi : HTTP %s, code %s, %s (trace %s)", r.status_code, code, str(e.get("message", ""))[:200], e.get("fbtrace_id"))
    if code in ERREURS:
        interne, http, texte = ERREURS[code]
        return ErreurWhatsApp(texte, interne, http)
    if r.status_code in (401, 403):
        return ErreurWhatsApp("WhatsApp n'est pas correctement configuré sur ce serveur.", "whatsapp_config", 503)
    if r.status_code == 429:
        return ErreurWhatsApp(ERREURS[130429][2], "whatsapp_debit", 429)
    if r.status_code >= 500:
        return ErreurWhatsApp("WhatsApp est momentanément indisponible, réessayez.", "whatsapp_indisponible", 503)
    return ErreurWhatsApp("WhatsApp a refusé ce message.", "whatsapp_refuse", 422)


def _envoyer(corps: dict) -> str:
    """Poste un message ; renvoie son identifiant WhatsApp (wamid)."""
    try:
        r = httpx.post(_url(), json={"messaging_product": "whatsapp", "recipient_type": "individual", **corps}, headers={"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}, timeout=15)
    except httpx.HTTPError as exc:
        log.warning("WhatsApp injoignable : %s", exc.__class__.__name__)
        raise ErreurWhatsApp("WhatsApp est injoignable, réessayez.", "whatsapp_indisponible", 503) from exc
    if r.status_code >= 400:
        raise _erreur_api(r)
    try:
        return r.json()["messages"][0]["id"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ErreurWhatsApp("Réponse inattendue de WhatsApp.", "whatsapp_reponse", 502) from exc


def _variable(valeur) -> str:
    """Un paramètre de modèle ne peut contenir ni retour à la ligne, ni tabulation, ni plus de 4 espaces consécutifs (erreur 132012)."""
    return re.sub(r"\s+", " ", str(valeur or "")).strip()[:1000] or "-"


def envoyer_texte(destinataire: str, texte: str) -> str:
    return _envoyer({"to": destinataire, "type": "text", "text": {"preview_url": True, "body": texte[:4096]}})


def envoyer_modele(destinataire: str, nom: str, variables: list[str], langue: str | None = None) -> str:
    corps = {"to": destinataire, "type": "template", "template": {"name": nom, "language": {"code": langue or settings.WHATSAPP_TEMPLATE_LANG},
             "components": [{"type": "body", "parameters": [{"type": "text", "text": _variable(v)} for v in variables]}]}}
    return _envoyer(corps)


def _envois_du_jour(db: Session, entreprise_id: int) -> int:
    debut = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return db.execute(select(func.count()).select_from(MessageWhatsApp).where(MessageWhatsApp.entreprise_id == entreprise_id, MessageWhatsApp.created_at >= debut)).scalar_one()


def envoyer_piece(db: Session, *, entreprise, utilisateur, piece, client, genre: str, telephone: str | None, texte: str | None, url: str | None) -> MessageWhatsApp:
    """Envoie la facture / la relance au client et garde une trace (statut mis à jour ensuite par le webhook)."""
    if not actif():
        raise ErreurWhatsApp("L'envoi WhatsApp n'est pas configuré sur ce serveur : utilisez le lien.", "whatsapp_non_configure", 503)
    numero = e164(telephone or (client.telephone if client else None), entreprise.pays)
    if not numero:
        raise ErreurWhatsApp("Numéro de téléphone absent ou invalide pour ce client.", "whatsapp_numero_invalide", 422)
    if _envois_du_jour(db, entreprise.id) >= settings.WHATSAPP_MAX_PAR_JOUR:
        raise ErreurWhatsApp("Limite quotidienne d'envois WhatsApp atteinte pour cette entreprise.", "whatsapp_plafond", 429)
    modele = modele_pour(genre)
    if modele:
        montant = piece.solde if genre == "relance" else piece.total
        wamid = envoyer_modele(numero, modele, [piece.client_nom or (client.nom if client else ""), piece.numero, formater(montant, piece.devise, entreprise.langue), url or "-"])
        mode = "modele"
    else:
        wamid = envoyer_texte(numero, (texte or "").strip() or messages.message(genre, piece, entreprise, url))
        mode = "texte"
    msg = MessageWhatsApp(entreprise_id=entreprise.id, piece_id=piece.id, utilisateur_id=getattr(utilisateur, "id", None), destinataire=numero, genre=genre, mode=mode, wamid=wamid, statut="accepte")
    db.add(msg)
    db.add(Journal(entreprise_id=entreprise.id, utilisateur_id=getattr(utilisateur, "id", None), action=f"whatsapp.{genre}", entite="piece", entite_id=piece.id, detail=f"{mode} · …{numero[-4:]}"))
    db.commit()
    return msg


# --------------------------------------------------------------------------- webhook
def signature_valide(corps: bytes, en_tete: str | None) -> bool:
    """X-Hub-Signature-256 = « sha256= » + HMAC-SHA256 du corps brut avec le secret de l'application Meta."""
    secret = settings.WHATSAPP_APP_SECRET
    if not secret or not en_tete or not en_tete.startswith("sha256="):
        return False
    attendu = hmac.new(secret.encode(), corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendu, en_tete[7:].strip().lower())


_STATUTS_META = {"sent": "envoye", "delivered": "remis", "read": "lu", "failed": "echec"}


def traiter_statuts(db: Session, charge: dict) -> int:
    """Met à jour les messages d'après les « statuses » du webhook. Les statuts peuvent arriver dans le désordre ou en double : on n'avance jamais en arrière."""
    modifies = 0
    for entree in charge.get("entry", []) if isinstance(charge, dict) else []:
        for changement in (entree.get("changes", []) if isinstance(entree, dict) else []):
            valeur = changement.get("value", {}) if isinstance(changement, dict) else {}
            for st in valeur.get("statuses", []) if isinstance(valeur, dict) else []:
                if not isinstance(st, dict):
                    continue
                nouveau = _STATUTS_META.get(st.get("status"))
                msg = db.execute(select(MessageWhatsApp).where(MessageWhatsApp.wamid == st.get("id"))).scalar_one_or_none() if st.get("id") else None
                if msg is None or nouveau is None:
                    continue
                if nouveau == "echec":
                    if msg.statut in ("remis", "lu"):
                        continue
                    e = (st.get("errors") or [{}])[0] or {}
                    msg.statut, msg.erreur = "echec", f"{e.get('code', '')} {e.get('title', '')}".strip()[:255] or "échec"
                    modifies += 1
                elif RANG[nouveau] > RANG[msg.statut] or msg.statut == "echec":
                    msg.statut, msg.erreur = nouveau, None
                    modifies += 1
    if modifies:
        db.commit()
    return modifies
