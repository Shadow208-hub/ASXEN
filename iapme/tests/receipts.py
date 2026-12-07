"""Génère des tickets de test (images / PDF) dans plusieurs langues et formats de montants."""
from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter, ImageFont

POLICE = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
GRAS = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"


def ticket(lignes: list[str], bruit: bool = False, fmt: str = "PNG") -> bytes:
    f, fb = ImageFont.truetype(POLICE, 22), ImageFont.truetype(GRAS, 24)
    img = Image.new("RGB", (640, 50 + len(lignes) * 34), "white")
    d = ImageDraw.Draw(img)
    for i, t in enumerate(lignes):
        d.text((20, 20 + i * 34), t, font=fb if (i == 0 or t.upper().startswith("TOTAL")) else f, fill=(20, 20, 20))
    if bruit:
        img = img.rotate(1.5, expand=True, fillcolor="white").filter(ImageFilter.GaussianBlur(0.7))
    buf = BytesIO()
    img.save(buf, format=fmt, **({"quality": 60} if fmt == "JPEG" else {}))
    return buf.getvalue()


XAF = ["PHARMACIE DU CARREFOUR", "Bonamoussadi, Douala", "Tel 699 00 11 22", "", "Ticket de caisse N° 004512", "Date: 03/11/2026 09:15", "-" * 34,
       "Paracétamol 500mg   2 x 1 500   3 000", "Sirop toux          1 x 4 250   4 250", "-" * 34, "Montant HT           6 100", "TVA 19,25%           1 175",
       "TOTAL TTC          7 275 FCFA", "Payé: Orange Money"]
USD = ["CORNER GROCERY STORE", "45 Main Street", "", "Receipt #A-88213", "Date: 2026-10-28 18:40", "-" * 34, "Milk 1gal    2 x 3.49    6.98", "Bread        1 x 2.50    2.50",
       "-" * 34, "Subtotal              9.48", "Tax 8%                0.76", "TOTAL                10.24 USD", "Paid by VISA"]
ES = ["FERRETERIA EL TORNILLO", "Calle Mayor 12, Madrid", "", "Factura n° F-2026/118", "Fecha: 15 de octubre de 2026", "-" * 34, "Tornillos caja   3 x 4,20   12,60", "Taladro          1 x 59,90   59,90",
      "-" * 34, "Base imponible        72,50", "IVA 21%               15,23", "Total a pagar         87,73 EUR"]
SANS_DATE = ["MARCHE CENTRAL", "Achat divers", "", "Net à payer       15 000 FCFA"]
