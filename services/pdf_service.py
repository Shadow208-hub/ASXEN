"""PDF des devis, factures et avoirs (reportlab, polices standard : aucune installation de police nécessaire)."""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.money import formater

L = {
    "fr": {"devis": "DEVIS", "facture": "FACTURE", "avoir": "AVOIR", "date": "Date", "echeance": "Échéance", "validite": "Valable jusqu'au", "client": "Facturé à", "desc": "Désignation",
           "qte": "Qté", "pu": "P.U. HT", "tva": "TVA", "total": "Total HT", "sous": "Total HT", "taxe": "TVA", "ttc": "Total TTC", "paye": "Déjà réglé", "reste": "Reste à payer",
           "paiement": "Moyens de paiement", "cond": "Conditions", "fiscal": "N° fiscal", "gen": "Document généré avec IAPME"},
    "en": {"devis": "QUOTE", "facture": "INVOICE", "avoir": "CREDIT NOTE", "date": "Date", "echeance": "Due date", "validite": "Valid until", "client": "Bill to", "desc": "Description",
           "qte": "Qty", "pu": "Unit price", "tva": "Tax", "total": "Total", "sous": "Subtotal", "taxe": "Tax", "ttc": "Total", "paye": "Already paid", "reste": "Balance due",
           "paiement": "Payment details", "cond": "Terms", "fiscal": "Tax ID", "gen": "Generated with IAPME"},
    "es": {"devis": "PRESUPUESTO", "facture": "FACTURA", "avoir": "NOTA DE CRÉDITO", "date": "Fecha", "echeance": "Vencimiento", "validite": "Válido hasta", "client": "Cliente", "desc": "Descripción",
           "qte": "Cant.", "pu": "P. unit.", "tva": "IVA", "total": "Total", "sous": "Base imponible", "taxe": "IVA", "ttc": "Total", "paye": "Ya pagado", "reste": "Pendiente",
           "paiement": "Medios de pago", "cond": "Condiciones", "fiscal": "ID fiscal", "gen": "Generado con IAPME"},
    "pt": {"devis": "ORÇAMENTO", "facture": "FATURA", "avoir": "NOTA DE CRÉDITO", "date": "Data", "echeance": "Vencimento", "validite": "Válido até", "client": "Cliente", "desc": "Descrição",
           "qte": "Qtd.", "pu": "Preço un.", "tva": "IVA", "total": "Total", "sous": "Subtotal", "taxe": "IVA", "ttc": "Total", "paye": "Já pago", "reste": "Em dívida",
           "paiement": "Meios de pagamento", "cond": "Condições", "fiscal": "NIF", "gen": "Gerado com IAPME"},
}


def _fmt_date(d, langue):
    return d.strftime("%m/%d/%Y") if langue == "en" and False else d.strftime("%d/%m/%Y") if d else ""


def generer_pdf_piece(piece, entreprise, client=None, marque: bool = False) -> BytesIO:
    lg = entreprise.langue if entreprise.langue in L else "en"
    t = L[lg]
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title=f"{piece.numero or t[piece.type_piece.value]}")
    st = getSampleStyleSheet()
    petit = ParagraphStyle("petit", parent=st["Normal"], fontSize=8.5, textColor=colors.HexColor("#555555"), leading=11)
    normal = ParagraphStyle("n", parent=st["Normal"], fontSize=9.5, leading=12.5)
    gras = ParagraphStyle("g", parent=normal, fontName="Helvetica-Bold")
    titre = ParagraphStyle("t", parent=st["Title"], fontSize=22, alignment=2, textColor=colors.HexColor("#0f172a"), spaceAfter=2)
    accent = colors.HexColor("#0f766e")
    esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    f = lambda v: formater(v, piece.devise, lg)

    entete_g = [Paragraph(f"<b>{esc(entreprise.nom)}</b>", ParagraphStyle("e", parent=normal, fontSize=13))]
    for ligne in (entreprise.adresse, " ".join(x for x in (entreprise.code_postal, entreprise.ville) if x), entreprise.telephone, entreprise.email,
                  f"{t['fiscal']} : {entreprise.numero_fiscal}" if entreprise.numero_fiscal else None):
        if ligne:
            entete_g.append(Paragraph(esc(ligne), petit))
    entete_d = [Paragraph(t[piece.type_piece.value], titre), Paragraph(f"<b>{esc(piece.numero or '—')}</b>", ParagraphStyle("nn", parent=normal, alignment=2, fontSize=12)),
                Paragraph(f"{t['date']} : {_fmt_date(piece.date_emission, lg)}", ParagraphStyle("d", parent=petit, alignment=2))]
    if piece.date_echeance:
        lbl = t["validite"] if piece.type_piece.value == "devis" else t["echeance"]
        entete_d.append(Paragraph(f"{lbl} : {_fmt_date(piece.date_echeance, lg)}", ParagraphStyle("d2", parent=petit, alignment=2)))
    haut = Table([[entete_g, entete_d]], colWidths=[95 * mm, 79 * mm])
    haut.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1.2, accent), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))

    nom_client = (client.nom if client else piece.client_nom) or ""
    bloc_client = [Paragraph(t["client"].upper(), petit), Paragraph(f"<b>{esc(nom_client)}</b>", normal)]
    if client is not None:
        for ligne in (client.adresse, client.ville, client.email, client.telephone, f"{t['fiscal']} : {client.numero_fiscal}" if client.numero_fiscal else None):
            if ligne:
                bloc_client.append(Paragraph(esc(ligne), petit))

    donnees = [[t["desc"], t["qte"], t["pu"], t["tva"], t["total"]]]
    for l in piece.lignes:
        donnees.append([Paragraph(esc(l.designation), normal), f"{float(l.quantite):g}", f(l.prix_unitaire) if not l.remise_pct else f"{f(l.prix_unitaire)}\n-{float(l.remise_pct):g}%",
                        f"{float(l.tva_taux):g}%", f(l.total_ht)])
    tab = Table(donnees, colWidths=[78 * mm, 18 * mm, 32 * mm, 16 * mm, 30 * mm], repeatRows=1)
    tab.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), accent), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
                             ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7f7")]),
                             ("LINEBELOW", (0, -1), (-1, -1), 0.6, colors.HexColor("#cbd5d5")), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))

    lignes_tot = [[t["sous"], f(piece.sous_total)], [t["taxe"], f(piece.total_tva)], [t["ttc"], f(piece.total)]]
    if piece.type_piece.value == "facture" and piece.montant_paye:
        lignes_tot += [[t["paye"], f(piece.montant_paye)], [t["reste"], f(piece.solde)]]
    tot = Table(lignes_tot, colWidths=[40 * mm, 38 * mm], hAlign="RIGHT")
    tot.setStyle(TableStyle([("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTSIZE", (0, 0), (-1, -1), 9.5), ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"), ("FONTSIZE", (0, 2), (-1, 2), 11.5),
                             ("LINEABOVE", (0, 2), (-1, 2), 0.8, accent), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold" if len(lignes_tot) > 3 else "Helvetica"),
                             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))

    el = [haut, Spacer(1, 8 * mm), *bloc_client, Spacer(1, 7 * mm), tab, Spacer(1, 5 * mm), tot]
    if entreprise.coordonnees_paiement and piece.type_piece.value != "avoir":
        el += [Spacer(1, 7 * mm), Paragraph(f"<b>{t['paiement']}</b>", normal), Paragraph(esc(entreprise.coordonnees_paiement).replace("\n", "<br/>"), petit)]
    cond = piece.conditions or ""
    if piece.notes or cond:
        el += [Spacer(1, 5 * mm), Paragraph(esc("\n".join(x for x in (piece.notes, cond) if x)).replace("\n", "<br/>"), petit)]
    pied = " · ".join(x for x in (entreprise.mentions, t["gen"] if marque else None) if x)
    if pied:
        el += [Spacer(1, 8 * mm), Paragraph(esc(pied), ParagraphStyle("p", parent=petit, alignment=1, fontSize=7.5))]
    doc.build(el)
    buf.seek(0)
    return buf
