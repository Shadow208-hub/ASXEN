"""Page publique d'une facture / d'un devis (lien partageable, sans connexion) et son PDF."""
import html

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from core.database import get_db
from core.money import formater
from models.clients import Client
from models.entreprise import Entreprise
from models.piece import Piece, StatutPiece
from services.billing.plans import limites, plan_effectif
from services.pdf_service import L, generer_pdf_piece

router = APIRouter()


def _charger(db: Session, jeton: str) -> tuple[Piece, Entreprise]:
    piece = db.execute(select(Piece).where(Piece.jeton_public == jeton).options(selectinload(Piece.lignes))).scalar_one_or_none()
    if piece is None or piece.statut == StatutPiece.BROUILLON:
        raise HTTPException(404, "Document introuvable.")
    return piece, db.get(Entreprise, piece.entreprise_id)


@router.get("/p/{jeton}", response_class=HTMLResponse)
def page(jeton: str, db: Session = Depends(get_db)):
    piece, ent = _charger(db, jeton)
    lg = ent.langue if ent.langue in L else "en"
    t, e = L[lg], html.escape
    f = lambda v: e(formater(v, piece.devise, lg))
    lignes = "".join(f"<tr><td>{e(l.designation)}</td><td class=n>{float(l.quantite):g}</td><td class=n>{f(l.prix_unitaire)}</td><td class=n>{f(l.total_ht)}</td></tr>" for l in piece.lignes)
    paye = piece.statut == StatutPiece.PAYE
    badge = {"paye": "#0f766e", "partiel": "#b45309", "emis": "#334155", "accepte": "#0f766e", "refuse": "#b91c1c", "annule": "#b91c1c"}.get(piece.statut.value, "#334155")
    reste = f"<tr class=tot><td colspan=3>{t['reste']}</td><td class=n>{f(piece.solde)}</td></tr>" if piece.type_piece.value == "facture" and not paye else ""
    paiement = f"<section><h2>{t['paiement']}</h2><p>{e(ent.coordonnees_paiement).replace(chr(10), '<br>')}</p></section>" if ent.coordonnees_paiement and not paye and piece.type_piece.value != "avoir" else ""
    return HTMLResponse(f"""<!doctype html><html lang="{lg}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
<title>{e(piece.numero or '')} — {e(ent.nom)}</title>
<style>:root{{--a:#0f766e}}*{{box-sizing:border-box}}body{{margin:0;background:#f4f7f7;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;color:#0f172a}}
main{{max-width:760px;margin:24px auto;background:#fff;border-radius:16px;padding:32px;box-shadow:0 8px 30px #0001}}header{{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;border-bottom:2px solid var(--a);padding-bottom:16px}}
h1{{margin:0;font-size:24px}}.b{{display:inline-block;background:{badge};color:#fff;border-radius:99px;padding:2px 12px;font-size:12px;font-weight:600}}
table{{width:100%;border-collapse:collapse;margin:24px 0}}th{{text-align:left;background:var(--a);color:#fff;padding:8px 10px;font-size:13px}}td{{padding:9px 10px;border-bottom:1px solid #e5eaea}}.n{{text-align:right;white-space:nowrap}}th.n{{text-align:right}}
.tot td{{font-weight:700;border-bottom:0}}.grand td{{font-size:17px;border-top:2px solid var(--a)}}section{{background:#f4f7f7;border-radius:12px;padding:14px 18px;margin-top:18px}}h2{{font-size:14px;margin:0 0 6px}}
.actions{{display:flex;gap:10px;margin-top:24px;flex-wrap:wrap}}a.btn,button{{background:var(--a);color:#fff;border:0;border-radius:10px;padding:10px 18px;font:600 14px system-ui;text-decoration:none;cursor:pointer}}button.g{{background:#e5eaea;color:#0f172a}}
@media print{{body{{background:#fff}}main{{box-shadow:none;margin:0}}.actions{{display:none}}}}</style>
<main><header><div><h1>{e(ent.nom)}</h1><div style="color:#556">{e(ent.adresse or '')} {e(ent.ville or '')}<br>{e(ent.email)} {e(ent.telephone or '')}</div></div>
<div style="text-align:right"><div style="font-size:20px;font-weight:700">{t[piece.type_piece.value]} {e(piece.numero or '')}</div><div style="color:#556">{piece.date_emission.strftime('%d/%m/%Y')}</div><span class="b">{e(piece.statut.value)}</span></div></header>
<p style="margin:18px 0 0;color:#556">{t['client']}</p><p style="margin:0;font-weight:600">{e(piece.client_nom or '')}</p>
<table><tr><th>{t['desc']}</th><th class=n>{t['qte']}</th><th class=n>{t['pu']}</th><th class=n>{t['total']}</th></tr>{lignes}
<tr class=tot><td colspan=3>{t['sous']}</td><td class=n>{f(piece.sous_total)}</td></tr><tr class=tot><td colspan=3>{t['taxe']}</td><td class=n>{f(piece.total_tva)}</td></tr>
<tr class="tot grand"><td colspan=3>{t['ttc']}</td><td class=n>{f(piece.total)}</td></tr>{reste}</table>{paiement}
<div class="actions"><a class="btn" href="/p/{e(jeton)}/pdf">PDF</a><button class="g" onclick="print()">{'Imprimer' if lg=='fr' else 'Print'}</button></div></main></html>""")


@router.get("/p/{jeton}/pdf")
def pdf(jeton: str, db: Session = Depends(get_db)):
    piece, ent = _charger(db, jeton)
    client = db.get(Client, piece.client_id) if piece.client_id else None
    plan, _ = plan_effectif(ent)
    buf = generer_pdf_piece(piece, ent, client, marque=bool(limites(plan).get("pdf_marque")))
    return StreamingResponse(buf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{(piece.numero or "document").replace("/", "-")}.pdf"'})
