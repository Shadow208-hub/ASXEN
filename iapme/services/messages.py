"""Messages types (relance, envoi) générés localement dans la langue de l'entreprise : 0 token."""
from core.money import formater

T = {
    "relance": {
        "fr": "Bonjour {client},\n\nSauf erreur de notre part, la facture {numero} de {montant} (échéance : {echeance}) reste impayée. Pourriez-vous procéder au règlement ? Merci d'avance.\n\n{entreprise}",
        "en": "Hello {client},\n\nOur records show invoice {numero} for {montant} (due {echeance}) is still unpaid. Could you please arrange payment? Thank you.\n\n{entreprise}",
        "es": "Hola {client},\n\nSegún nuestros registros, la factura {numero} por {montant} (vencimiento: {echeance}) sigue pendiente de pago. ¿Podría realizar el pago? Gracias.\n\n{entreprise}",
        "pt": "Olá {client},\n\nSegundo os nossos registos, a fatura {numero} de {montant} (vencimento: {echeance}) continua por pagar. Poderia efetuar o pagamento? Obrigado.\n\n{entreprise}",
    },
    "envoi": {
        "fr": "Bonjour {client},\n\nVeuillez trouver {type} {numero} d'un montant de {montant}. {lien}\n\nCordialement,\n{entreprise}",
        "en": "Hello {client},\n\nPlease find {type} {numero} for {montant}. {lien}\n\nBest regards,\n{entreprise}",
        "es": "Hola {client},\n\nAdjuntamos {type} {numero} por {montant}. {lien}\n\nSaludos,\n{entreprise}",
        "pt": "Olá {client},\n\nSegue {type} {numero} no valor de {montant}. {lien}\n\nCumprimentos,\n{entreprise}",
    },
}
TYPES = {"fr": {"devis": "le devis", "facture": "la facture", "avoir": "l'avoir"}, "en": {"devis": "quote", "facture": "invoice", "avoir": "credit note"},
         "es": {"devis": "el presupuesto", "facture": "la factura", "avoir": "la nota de crédito"}, "pt": {"devis": "o orçamento", "facture": "a fatura", "avoir": "a nota de crédito"}}
LIEN = {"fr": "Consultable ici : {url}", "en": "View it here: {url}", "es": "Consúltela aquí: {url}", "pt": "Consulte aqui: {url}"}


def _langue(l: str) -> str:
    return l if l in T["relance"] else "en"


def message(genre: str, piece, entreprise, url: str | None = None) -> str:
    l = _langue(entreprise.langue)
    solde = piece.solde if genre == "relance" else piece.total
    return T[genre][l].format(
        client=piece.client_nom or "", numero=piece.numero or "", montant=formater(solde, piece.devise, l),
        echeance=piece.date_echeance.strftime("%d/%m/%Y") if piece.date_echeance else "—", entreprise=entreprise.nom,
        type=TYPES[l][piece.type_piece.value], lien=LIEN[l].format(url=url) if url else "").strip()
