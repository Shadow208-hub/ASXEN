"""Envoi d'e-mails par SMTP (facultatif). Sans configuration SMTP, les fonctions renvoient False sans erreur."""
import logging
import smtplib
from email.message import EmailMessage

from core.Config import settings

log = logging.getLogger("iapme.email")


def configure() -> bool:
    return bool(settings.SMTP_SERVER and settings.EMAIL_FROM)


def envoyer(destinataire: str, sujet: str, texte: str, pieces_jointes: list[tuple[str, bytes, str]] | None = None) -> bool:
    if not configure():
        log.info("SMTP non configuré : e-mail « %s » non envoyé à %s", sujet, destinataire)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.EMAIL_FROM, destinataire, sujet
    msg.set_content(texte)
    for nom, contenu, mime in pieces_jointes or []:
        principal, _, sous = mime.partition("/")
        msg.add_attachment(contenu, maintype=principal, subtype=sous or "octet-stream", filename=nom)
    try:
        with smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT, timeout=15) as s:
            s.starttls()
            if settings.EMAIL_USERNAME:
                s.login(settings.EMAIL_USERNAME, settings.EMAIL_PASSWORD or "")
            s.send_message(msg)
        return True
    except (smtplib.SMTPException, OSError) as exc:
        log.warning("Échec d'envoi d'e-mail : %s", exc)
        return False
