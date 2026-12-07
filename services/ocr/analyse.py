"""Analyse locale d'un texte OCR de ticket / facture : zéro token, zéro réseau.

Constat (benchmarks publics sur les reçus) : un moteur OCR lit bien le texte mais extrait mal les champs. Cette couche
transforme le texte en données structurées (fournisseur, date, total, TVA, devise…) avec un score de confiance. L'IA n'est
sollicitée ensuite que pour les champs manquants, sur un texte compact (voir services/ia/extracteur.py).
"""
import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

# --------------------------------------------------------------------------- utilitaires texte


def sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", sans_accents(s).lower()).strip()


# --------------------------------------------------------------------------- montants
_TOKEN_MONTANT = re.compile(r"(?<![\w/])[-+]?(?:\d{1,3}(?:[   ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d+)*)(?![\w/]|[.,]\d)")


def parse_montant(token: str) -> Decimal | None:
    t = token.strip().replace(" ", " ").replace(" ", " ").replace("'", "")
    neg = t.startswith("-")
    t = t.lstrip("+-")
    if re.fullmatch(r"\d{1,3}(?: \d{3})+(?:[.,]\d{1,2})?", t):
        t = t.replace(" ", "")
    elif " " in t:
        return None
    try:
        if "," in t and "." in t:
            dec = "," if t.rfind(",") > t.rfind(".") else "."
            t = t.replace("." if dec == "," else ",", "").replace(dec, ".")
        elif "," in t or "." in t:
            sep = "," if "," in t else "."
            if t.count(sep) > 1:
                t = t.replace(sep, "")
            else:
                ent, frac = t.split(sep)
                t = ent + frac if (len(frac) == 3 and ent not in ("0", "") and len(ent) <= 3) else ent + "." + frac
        v = Decimal(t)
    except InvalidOperation:
        return None
    return -v if neg else v


def montants_ligne(ligne: str) -> list[Decimal]:
    # On retire les pourcentages (taux de TVA) et les dates avant de chercher les montants.
    nettoyee = re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", ligne)
    nettoyee = re.sub(r"\b\d{1,4}[/.\-]\d{1,2}[/.\-]\d{2,4}\b", " ", nettoyee)
    nettoyee = re.sub(r"\b\d{1,2}[:h]\d{2}(?::\d{2})?\b", " ", nettoyee)
    nettoyee = re.sub(r"\+?\d[\d ()./-]{8,}\d", lambda m: " " if len(re.sub(r"\D", "", m.group())) >= 9 and not re.search(r"[.,]\d{1,2}$", m.group()) else m.group(), nettoyee)
    res = []
    for m in _TOKEN_MONTANT.finditer(nettoyee):
        v = parse_montant(m.group())
        if v is not None and abs(v) < Decimal("1e10"):
            res.append(v)
    return res


# --------------------------------------------------------------------------- mots-clés multilingues (sans accents, minuscules)
KW_TTC_FORT = ["net a payer", "montant a payer", "total a payer", "total ttc", "montant ttc", "total t.t.c", "total t t c", "amount due", "total due",
               "balance due", "grand total", "total general", "total a pagar", "total geral", "valor total", "importe total", "a pagar", "total amount",
               "total price", "net payable", "total toutes taxes", "total (ttc)", "ttc"]
KW_TOTAL_FAIBLE = ["total", "montant total", "montant", "amount", "importe", "valor", "somme", "a regler", "to pay"]
KW_EXCLUS_TOTAL = ["sous-total", "sous total", "subtotal", "sub total", "sub-total", "total ht", "montant ht", "hors taxe", "h.t", "tva", "vat", "iva", "tax",
                   "taxe", "rendu", "monnaie", "change", "recu", "especes", "cash", "tendered", "remise", "discount", "economie", "points", "articles", "qte",
                   "quantite", "items", "pieces", "avance", "acompte", "deja paye", "deposit"]
KW_HT = ["total ht", "montant ht", "sous-total ht", "sous total ht", "total hors taxe", "hors taxes", "net ht", "subtotal", "sub total", "sub-total",
         "total before tax", "total excl", "excl. vat", "excl vat", "base imponible", "base imposable", "sous-total", "sous total", "subtotal", "ht"]
KW_TVA = ["tva", "vat", "iva", "taxe", "tax", "t.v.a", "gst", "icms", "igv", "impuesto"]

CATEGORIES = {
    "carburant": ["essence", "gasoil", "diesel", "carburant", "fuel", "petrol", "gasolina", "combustivel", "station service", "total energies", "totalenergies", "shell", "oilibya", "tradex", "texaco"],
    "restauration": ["restaurant", "resto", "cafe", "boulangerie", "pizza", "burger", "snack", "traiteur", "menu", "brasserie", "patisserie", "bar ", "grill", "kebab", "sandwich", "bistro"],
    "telecom": ["mtn", "orange", "camtel", "nexttel", "vodafone", "airtel", "internet", "forfait", "recharge", "sfr", "bouygues", "free mobile", "telecom", "safaricom", "moov", "wave"],
    "energie": ["electricite", "eneo", "senelec", "edf", "engie", "camwater", "water", "electric", "energie", "gaz", "sonel", "eau ", "cie ", "sodeci"],
    "loyer": ["loyer", "bail", "rent", "alquiler", "aluguel", "location de local"],
    "transport": ["taxi", "uber", "bolt", "bus", "train", "billet", "transport", "airline", "sncf", "fret", "livraison", "dhl", "fedex", "ups", "taxi-brousse"],
    "fournitures": ["papeterie", "fourniture", "office", "staples", "stationery", "cartouche", "imprimante", "bureau"],
    "marketing": ["publicite", "facebook ads", "google ads", "flyer", "marketing", "affiche", "sponsor", "impression", "banderole"],
    "salaires": ["salaire", "paie", "payroll", "wages", "bulletin de paie"],
    "taxes": ["impot", "dgi", "irs", "urssaf", "cnps", "douane", "patente", "timbre"],
    "equipement": ["ordinateur", "laptop", "machine", "materiel", "equipement", "outillage", "meuble", "imprimante", "telephone portable"],
    "services": ["honoraires", "consultant", "comptable", "avocat", "maintenance", "abonnement", "logiciel", "software", "hosting", "ovh", "aws", "hebergement", "assurance"],
    "achats": ["marchandise", "grossiste", "achat", "wholesale", "mayorista", "atacado", "stock", "supermarche", "marche", "epicerie", "boutique", "supermarket", "pharmacie"],
}

MODES = {"especes": ["especes", "cash", "efectivo", "dinheiro", "liquide"], "carte": ["carte", " cb ", "visa", "mastercard", "card", "tarjeta", "cartao", "debit", "credit"],
         "mobile_money": ["mobile money", "momo", "orange money", "m-pesa", "mpesa", "wave", "airtel money"], "virement": ["virement", "transfer", "wire", "transferencia", "transferencia"],
         "cheque": ["cheque", "check"]}

MOIS = {"janv": 1, "jan": 1, "enero": 1, "ene": 1, "janeiro": 1, "fevr": 2, "fev": 2, "feb": 2, "febrero": 2, "fevereiro": 2, "mars": 3, "mar": 3, "marzo": 3, "marco": 3,
        "avr": 4, "apr": 4, "abr": 4, "abril": 4, "april": 4, "mai": 5, "may": 5, "mayo": 5, "maio": 5, "juin": 6, "jun": 6, "junio": 6, "junho": 6, "juil": 7, "jul": 7, "julio": 7, "julho": 7,
        "aout": 8, "aug": 8, "ago": 8, "agosto": 8, "sept": 9, "sep": 9, "set": 9, "septiembre": 9, "setembro": 9, "oct": 10, "out": 10, "octubre": 10, "outubro": 10,
        "nov": 11, "noviembre": 11, "novembro": 11, "dec": 12, "dic": 12, "dez": 12, "diciembre": 12, "dezembro": 12}

SYMBOLES_DEVISE = [("€", "EUR"), ("£", "GBP"), ("₦", "NGN"), ("₹", "INR"), ("r$", "BRL"), ("fcfa", "XAF"), ("f cfa", "XAF"), ("cfa", "XAF"), ("eur", "EUR"), ("euro", "EUR"),
                   ("usd", "USD"), ("gbp", "GBP"), ("chf", "CHF"), ("xaf", "XAF"), ("xof", "XOF"), ("mad", "MAD"), ("ngn", "NGN"), ("ghs", "GHS"), ("kes", "KES"),
                   ("zar", "ZAR"), ("cad", "CAD"), ("aud", "AUD"), ("brl", "BRL"), ("mxn", "MXN"), ("inr", "INR"), ("dirham", "MAD"), ("$", "USD")]
FAMILLE_DOLLAR = {"USD", "CAD", "AUD", "NZD", "MXN", "ARS", "CLP", "COP", "SGD", "HKD"}


# --------------------------------------------------------------------------- extraction des champs
def _date_valide(j: int, m: int, a: int) -> date | None:
    if a < 100:
        a += 2000
    try:
        v = date(a, m, j)
    except ValueError:
        return None
    return v if 2000 <= v.year <= date.today().year + 1 else None


def _mois(mot: str) -> int | None:
    return MOIS.get(mot) or MOIS.get(mot[:4]) or MOIS.get(mot[:3])


def extraire_dates(lignes: list[str], jour_en_premier: bool = True) -> list[tuple[int, date]]:
    """Retourne (index_ligne, date) pour toutes les dates plausibles."""
    trouvees = []
    for i, ligne in enumerate(lignes):
        n = norm(ligne)
        for m in re.finditer(r"(?<!\d)(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2})(?!\d)", n):
            v = _date_valide(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if v:
                trouvees.append((i, v))
        for m in re.finditer(r"(?<![\d.])(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})(?!\d)", n):
            a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if len(m.group(3)) == 3:
                continue
            jf = jour_en_premier if a <= 12 and b <= 12 else a > 12
            v = _date_valide(a, b, c) if jf else _date_valide(b, a, c)
            if v:
                trouvees.append((i, v))
        # « 15 octobre 2026 », « 15 de octubre de 2026 », « 15th Oct. 2026 »
        for m in re.finditer(r"(?<!\d)(\d{1,2})\s*(?:er|st|nd|rd|th)?\s+(?:de\s+|del\s+)?([a-z]{3,10})\.?,?\s+(?:de\s+|del\s+)?(\d{4})(?!\d)", n):
            mois = _mois(m.group(2))
            if mois:
                v = _date_valide(int(m.group(1)), mois, int(m.group(3)))
                if v:
                    trouvees.append((i, v))
        # « October 15, 2026 », « Oct 15 2026 »
        for m in re.finditer(r"(?<![a-z])([a-z]{3,10})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})(?!\d)", n):
            mois = _mois(m.group(1))
            if mois:
                v = _date_valide(int(m.group(2)), mois, int(m.group(3)))
                if v:
                    trouvees.append((i, v))
    return trouvees


def detecter_devise(texte: str, devise_defaut: str) -> str:
    t = norm(texte)
    for symbole, code in SYMBOLES_DEVISE:
        if symbole in ("$", "r$", "cfa", "eur", "usd", "mad", "kes", "cad", "aud", "inr", "gbp", "chf", "zar", "ngn", "ghs", "mxn", "brl", "xaf", "xof", "euro", "dirham", "fcfa", "f cfa"):
            motif = re.escape(symbole) if not symbole[0].isalpha() or len(symbole) > 3 or " " in symbole else r"\b" + re.escape(symbole) + r"\b"
        else:
            motif = re.escape(symbole)
        if re.search(motif, t):
            if code == "USD" and devise_defaut in FAMILLE_DOLLAR:
                return devise_defaut
            if code in ("XAF", "XOF") and devise_defaut in ("XAF", "XOF"):
                return devise_defaut
            return code
    return devise_defaut


def _contient(ligne_norm: str, mots: list[str]) -> bool:
    return any((re.search(r"(?<![a-z])" + re.escape(m) + r"(?![a-z])", ligne_norm) if m.isalpha() or " " in m else m in ligne_norm) for m in mots)


def _montant_ligne_ou_suivante(lignes: list[str], i: int) -> Decimal | None:
    m = montants_ligne(lignes[i])
    if m:
        return m[-1]
    for k in (1, 2):
        if i + k < len(lignes):
            m = montants_ligne(lignes[i + k])
            if m and not _contient(norm(lignes[i + k]), KW_TOTAL_FAIBLE + KW_TVA + ["ht"]):
                return m[0]
    return None


def trouver_total(lignes: list[str]) -> tuple[Decimal | None, str | None]:
    """(montant, niveau) — niveau : fort | faible | repli."""
    fort, faible = [], []
    for i, l in enumerate(lignes):
        n = norm(l)
        if not n:
            continue
        exclu = _contient(n, KW_EXCLUS_TOTAL) and not _contient(n, ["total ttc", "net a payer", "montant ttc", "total a payer", "montant a payer", "total t.t.c", "total (ttc)"])
        if _contient(n, KW_TTC_FORT) and not (_contient(n, ["ht", "hors taxe"]) and "ttc" not in n):
            v = _montant_ligne_ou_suivante(lignes, i)
            if v is not None and v > 0:
                fort.append((i, v))
        elif _contient(n, KW_TOTAL_FAIBLE) and not exclu:
            v = _montant_ligne_ou_suivante(lignes, i)
            if v is not None and v > 0:
                faible.append((i, v))
    if fort:
        return max(v for _, v in fort[-3:]), "fort"
    if faible:
        return max(v for _, v in faible), "faible"
    tous = [v for l in lignes for v in montants_ligne(l) if v > 0 and not _contient(norm(l), ["tel", "siret", "tva intra", "iban", "n°"])]
    return (max(tous), "repli") if tous else (None, None)


def trouver_ht_tva(lignes: list[str], total: Decimal | None) -> tuple[Decimal | None, Decimal | None, Decimal | None]:
    ht = tva = taux = None
    for i, l in enumerate(lignes):
        n = norm(l)
        if ht is None and _contient(n, KW_HT) and not _contient(n, ["tva", "vat"] ) or (ht is None and _contient(n, ["total ht", "montant ht", "subtotal", "sous total", "sous-total"])):
            v = _montant_ligne_ou_suivante(lignes, i)
            if v is not None and v > 0 and (total is None or v <= total):
                ht = v
        if _contient(n, KW_TVA):
            pct = re.search(r"(\d{1,2}(?:[.,]\d{1,3})?)\s*%", l)
            if pct and taux is None:
                try:
                    taux = Decimal(pct.group(1).replace(",", "."))
                except InvalidOperation:
                    pass
            if tva is None and not _contient(n, ["ttc", "total"]):
                m = montants_ligne(l)
                if m:
                    v = m[-1]
                    if v >= 0 and (total is None or v < total):
                        tva = v
    return ht, tva, taux


def trouver_fournisseur(lignes: list[str]) -> str | None:
    interdits = ["facture", "invoice", "ticket", "recu", "receipt", "date", "tel", "tél", "www", "@", "http", "client", "merci", "bienvenue", "caisse", "n°", "siret", "tva", "page", "factura", "fatura"]
    meilleur, score_max = None, 0.0
    for i, l in enumerate(lignes[:8]):
        s = l.strip()
        lettres = sum(c.isalpha() for c in s)
        if len(s) < 3 or lettres < 3 or lettres / max(len(s), 1) < 0.55:
            continue
        n = norm(s)
        if any(m in n for m in interdits) or re.match(r"^\d+\s", s) or re.search(r"\b(rue|avenue|av\.|bd|boulevard|street|st\.|road|quartier|bp)\b", n):
            continue
        score = 1.0 - i * 0.1 + (0.3 if s.isupper() else 0) + min(lettres, 25) / 100
        if score > score_max:
            meilleur, score_max = s, score
    return re.sub(r"\s{2,}", " ", meilleur).strip(" -*_:") if meilleur else None


def trouver_numero(texte: str) -> str | None:
    motif_cle = (r"(?i)\b(?:facture|invoice|factura|fatura|fact\.?|inv\.?|ticket(?:\s+de\s+caisse)?|re[cç]u|receipt|bon(?:\s+de\s+\w+)?|commande|ref(?:erence)?\.?)"
                 r"\s*(?:n[°ºo]\.?|num[eé]ro|no\.?|#)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/_.]{2,24})")
    motif_n = r"(?i)\bn[°º]\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/_.]{2,24})"
    for motif in (motif_cle, motif_n):
        for m in re.finditer(motif, texte):          # première capture contenant un chiffre (évite « Bonamoussadi », « de caisse »…)
            valeur = m.group(1).strip(".-/_")
            if any(c.isdigit() for c in valeur):
                return valeur
    return None


def _iban_valide(iban: str) -> bool:
    iban = iban.replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", iban):
        return False
    r = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in r)) % 97 == 1


def trouver_iban(texte: str) -> str | None:
    for m in re.finditer(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b", texte.upper()):
        if _iban_valide(m.group()):
            return m.group().replace(" ", "")
    return None


def trouver_lignes(lignes: list[str]) -> list[dict]:
    """Articles de la forme « désignation  qté x prix  total » (qté × prix vérifié)."""
    res = []
    for l in lignes:
        m = re.match(r"^\s*(?P<d>.*?[A-Za-zÀ-ÿ].*?)\s+(?P<q>\d+(?:[.,]\d{1,3})?)\s*[x×*]\s*(?P<p>\d[\d .,]*?)\s+(?P<t>\d[\d .,]*)\s*[A-Za-z€$£]{0,4}\s*$", l)
        if not m:
            continue
        q_, p_, t_ = parse_montant(m["q"]), parse_montant(m["p"]), parse_montant(m["t"])
        if None in (q_, p_, t_) or q_ <= 0:
            continue
        if abs(q_ * p_ - t_) <= Decimal("0.05") * max(Decimal(1), t_) / 10 + Decimal("0.02"):
            res.append({"designation": re.sub(r"\s{2,}", " ", m["d"]).strip(" -.:"), "quantite": float(q_), "prix_unitaire": float(p_), "total": float(t_)})
    return res


_PAIEMENT = re.compile(r"\b(?:paye|payee|paid|pago|pagado|pagamento|paid by)\b[^\n]*|\b(?:orange|mtn|airtel|moov|wave)\s+(?:money|momo)\b|\bmobile\s+money\b|\bm-?pesa\b|\bmomo\b")


def _mot_present(mot: str, n: str) -> bool:
    """Mot-clé avec frontières : les mots courts doivent être entiers (« bus » ≠ « abus »), les longs acceptent un suffixe."""
    mot = mot.strip()
    motif = r"(?<![a-z0-9])" + re.escape(mot) + (r"[a-z]{0,4}(?![a-z0-9])" if len(mot) >= 6 else r"s?(?![a-z0-9])")
    return re.search(motif, n) is not None


def deviner_categorie(texte: str, fournisseur: str | None) -> str:
    """Catégorie la plus probable. Le moyen de paiement (« Orange Money ») est ignoré ; le nom du fournisseur compte double."""
    corps = norm(_PAIEMENT.sub(" ", sans_accents(texte[:600]).lower()))
    nom = norm(fournisseur or "")
    meilleur, nb = "autres", 0
    for cat, mots in CATEGORIES.items():
        c = sum((2 if _mot_present(m, nom) else 0) + (1 if _mot_present(m, corps) else 0) for m in mots)
        if c > nb:
            meilleur, nb = cat, c
    return meilleur


def deviner_mode(texte: str) -> str | None:
    n = " " + norm(texte) + " "
    for mode, mots in MODES.items():
        if any(m in n for m in mots):
            return mode
    return None


def deviner_type(texte: str) -> str:
    n = norm(texte)
    if re.search(r"\bdevis\b|quotation|\bquote\b|presupuesto|orcamento", n):
        return "devis"
    if re.search(r"\bfacture\b|\binvoice\b|\bfactura\b|\bfatura\b", n):
        return "facture"
    if re.search(r"ticket|\brecu\b|receipt|caisse|recibo", n):
        return "ticket"
    return "inconnu"


# --------------------------------------------------------------------------- orchestration
CHAMPS_REQUIS = ("total_ttc", "date", "fournisseur")


def analyser_texte(texte: str, *, devise: str = "EUR", pays: str = "FR", confiance_ocr: float = 0.8) -> dict:
    lignes = [l.strip() for l in texte.splitlines() if l.strip()]
    total, niveau = trouver_total(lignes)
    ht, tva, taux = trouver_ht_tva(lignes, total)
    # Cohérence : on complète ce qui se déduit, on vérifie ce qui se recoupe.
    coherent = False
    if total is not None:
        if ht is not None and tva is not None:
            coherent = abs(ht + tva - total) <= max(Decimal("0.05"), total * Decimal("0.005"))
        if not coherent and ht is not None and tva is None and ht < total:
            tva, coherent = total - ht, True
        if not coherent and tva is not None and ht is None and tva < total:
            ht, coherent = total - tva, True
        if not coherent and taux is not None and ht is None:
            ht = (total / (1 + taux / 100)).quantize(Decimal("0.01"))
            tva = total - ht
            coherent = True
    dates = extraire_dates(lignes, jour_en_premier=pays not in ("US", "PH"))
    date_doc, date_ech = None, None
    for i, v in dates:
        n = norm(lignes[i])
        if re.search(r"echeance|due|vencimiento|vencimento|a regler avant|payable", n):
            date_ech = date_ech or v
        elif date_doc is None:
            date_doc = v
    fournisseur = trouver_fournisseur(lignes)
    numero = trouver_numero(texte)
    devise_det = detecter_devise(texte, devise)

    score = {"fort": 0.40, "faible": 0.30, "repli": 0.12}.get(niveau, 0.0)
    score += 0.18 if date_doc else 0
    score += 0.10 if fournisseur else 0
    score += 0.17 if coherent else 0
    score += 0.05 if numero else 0
    score += 0.10 * max(0.0, min(1.0, confiance_ocr))
    score = round(min(score, 1.0), 2)

    donnees = {
        "type_document": deviner_type(texte),
        "fournisseur": fournisseur, "numero": numero,
        "date": date_doc.isoformat() if date_doc else None, "date_echeance": date_ech.isoformat() if date_ech else None,
        "devise": devise_det,
        "total_ttc": float(total) if total is not None else None, "total_ht": float(ht) if ht is not None else None,
        "tva_montant": float(tva) if tva is not None else None, "tva_taux": float(taux) if taux is not None else None,
        "mode_paiement": deviner_mode(texte), "categorie": deviner_categorie(texte, fournisseur),
        "iban": trouver_iban(texte), "lignes": trouver_lignes(lignes),
        "niveau_total": niveau, "coherent": coherent,
        "sources": {},
    }
    donnees["sources"] = {k: "regles" for k in ("total_ttc", "date", "fournisseur", "numero", "total_ht", "tva_montant") if donnees.get(k) is not None}
    donnees["confiance"] = score
    donnees["champs_manquants"] = [c for c in CHAMPS_REQUIS if donnees.get(c) is None]
    return donnees
