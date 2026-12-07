"""Import de produits / clients depuis Excel ou CSV : détection automatique des colonnes (FR/EN/ES/PT), aperçu puis import.

Migrer son catalogue depuis un tableur est le principal frein à l'adoption d'un outil de gestion : l'import est donc 100 % local et gratuit.
"""
import csv
import io
from decimal import Decimal
from pathlib import Path

from sqlalchemy.exc import IntegrityError

from core.dependencies import Ctx
from core.exceptions import PlanLimitException
from models.clients import Client
from models.produit import Produit, Typeproduit
from models.stock import MotifStock
from schemas.client import ClientCreate
from services.excel_service import ExcelService
from pydantic import ValidationError as PydanticValidationError
from services.ocr.analyse import norm, parse_montant
from services.stock_service import StockService
from services.usage_service import UsageService

SYNONYMES = {
    "produits": {
        "nom": ["nom", "name", "produit", "article", "designation", "libelle", "item", "product", "producto", "produto", "description"],
        "prix_vente": ["prix de vente", "prix vente", "prix", "pv", "price", "selling price", "sale price", "prix ht", "prix unitaire", "tarif", "precio", "preco", "pvp"],
        "prix_achat": ["prix d'achat", "prix achat", "cout", "cost", "purchase price", "pa", "precio compra", "preco compra", "buying price", "cout d'achat"],
        "stock": ["stock", "quantite", "qty", "quantity", "qte", "existencias", "cantidad", "quantidade", "en stock"],
        "reference": ["reference", "ref", "sku", "code", "code article", "code produit"],
        "code_barres": ["ean", "barcode", "code barre", "code-barres", "code barres", "gtin", "upc"],
        "categorie": ["categorie", "category", "famille", "categoria", "rayon"],
        "tva": ["tva", "vat", "tax", "iva", "taxe", "taux tva"],
        "unite": ["unite", "unit", "unidad", "unidade", "conditionnement"],
        "seuil_alerte": ["seuil", "seuil alerte", "alerte", "min", "minimum", "stock min", "reorder", "stock minimum", "reorder level"],
    },
    "clients": {
        "nom": ["nom", "name", "client", "customer", "cliente", "raison sociale", "societe", "entreprise", "company"],
        "contact": ["contact", "personne", "responsable", "interlocuteur"],
        "email": ["email", "e-mail", "mail", "courriel", "correo"],
        "telephone": ["telephone", "tel", "phone", "mobile", "whatsapp", "portable", "telefono", "telefone", "gsm"],
        "adresse": ["adresse", "address", "direccion", "morada"],
        "ville": ["ville", "city", "ciudad", "cidade", "localite"],
        "pays": ["pays", "country", "pais"],
        "numero_fiscal": ["niu", "nif", "tva intra", "tax id", "siret", "numero fiscal", "vat number", "rfc", "cnpj"],
    },
}
OBLIGATOIRES = {"produits": ["nom"], "clients": ["nom"]}
MAX_LIGNES = 5000


class ImportError_(ValueError):
    pass


def lire_tableau(chemin: Path) -> tuple[list[str], list[dict]]:
    ext = chemin.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        feuilles = ExcelService().lire_classeur(str(chemin))
        feuille = next((f for f in feuilles if f["lignes"]), None)
        if feuille is None:
            raise ImportError_("Le classeur est vide.")
        return feuille["colonnes"], feuille["lignes"]
    if ext in (".csv", ".txt"):
        brut = chemin.read_bytes()
        for enc in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texte = brut.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialecte = csv.Sniffer().sniff(texte[:4096], delimiters=",;\t|")
        except csv.Error:
            dialecte = csv.excel
        lecteur = csv.DictReader(io.StringIO(texte), dialect=dialecte)
        lignes = [dict(l) for l in lecteur][:MAX_LIGNES]
        return list(lecteur.fieldnames or []), lignes
    raise ImportError_("Formats acceptés : .xlsx, .xlsm, .csv")


def detecter_mapping(entite: str, colonnes: list[str]) -> dict[str, str | None]:
    """champ IAPME → nom de colonne du fichier (ou None)."""
    cols = {c: norm(str(c)) for c in colonnes}
    res: dict[str, str | None] = {}
    pris: set[str] = set()
    for champ, syns in SYNONYMES[entite].items():
        trouve = None
        for syn in syns:                       # priorité à la correspondance exacte, puis « contient »
            trouve = next((c for c, n in cols.items() if n == syn and c not in pris), None)
            if trouve:
                break
        if not trouve:
            for syn in syns:
                trouve = next((c for c, n in cols.items() if len(syn) >= 4 and syn in n and c not in pris), None)
                if trouve:
                    break
        if trouve:
            pris.add(trouve)
        res[champ] = trouve
    return res


def _nombre(v) -> Decimal | None:
    if v is None or str(v).strip() == "":
        return None
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v))
    return parse_montant(str(v).replace("%", "").strip())


def apercu(entite: str, chemin: Path, mapping: dict | None = None) -> dict:
    colonnes, lignes = lire_tableau(chemin)
    mapping = mapping or detecter_mapping(entite, colonnes)
    manquants = [c for c in OBLIGATOIRES[entite] if not mapping.get(c)]
    return {"colonnes": colonnes, "mapping": mapping, "total": len(lignes), "champs_obligatoires_manquants": manquants,
            "apercu": [{k: l.get(col) for k, col in mapping.items() if col} for l in lignes[:8]]}


def importer(ctx: Ctx, entite: str, chemin: Path, mapping: dict | None = None) -> dict:
    colonnes, lignes = lire_tableau(chemin)
    mapping = mapping or detecter_mapping(entite, colonnes)
    if any(not mapping.get(c) for c in OBLIGATOIRES[entite]):
        raise ImportError_("Impossible de repérer la colonne « nom » : renommez-la ou indiquez la correspondance.")
    usage, db = UsageService(ctx.db, ctx.entreprise.id), ctx.db
    crees = ignores = 0
    erreurs: list[str] = []
    limite_atteinte = False
    existants_ref = {r for (r,) in db.query(Produit.reference).filter(Produit.entreprise_id == ctx.entreprise.id, Produit.reference.is_not(None))} if entite == "produits" else set()
    existants_nom = {norm(n) for (n,) in db.query(Client.nom).filter(Client.entreprise_id == ctx.entreprise.id)} if entite == "clients" else set()
    stock = StockService(db, ctx.entreprise)
    cle_limite = "produits" if entite == "produits" else "clients"
    dispo = None if ctx.limites.get(cle_limite) is None else max(0, ctx.limites[cle_limite] - usage.effectifs()[cle_limite])
    def creer(val) -> bool:
        """Crée une ligne ; False si doublon (ignoré)."""
        nom = val("nom")
        if entite == "produits":
            ref = val("reference")
            if ref and ref in existants_ref:
                return False
            p = Produit(entreprise_id=ctx.entreprise.id, nom=nom[:150], reference=ref, code_barres=val("code_barres"), categorie=val("categorie"), unite=val("unite"),
                        prix_vente=max(_nombre(val("prix_vente")) or Decimal(0), Decimal(0)), prix_achat=max(_nombre(val("prix_achat")) or Decimal(0), Decimal(0)),
                        tva=_nombre(val("tva")), seuil_alerte=max(_nombre(val("seuil_alerte")) or Decimal(0), Decimal(0)), type_produit=Typeproduit.PRODUIT, suivi_stock=True)
            db.add(p)
            db.flush()
            s = _nombre(val("stock"))
            if s and s > 0:
                stock.mouvement(p, s, MotifStock.INITIAL, note="Import", utilisateur_id=ctx.user.id)
            if ref:
                existants_ref.add(ref)
            return True
        if norm(nom) in existants_nom:
            return False
        email = val("email")
        pays = val("pays")
        c = ClientCreate(nom=nom[:150], contact=val("contact"), email=email if email and "@" in email else None, telephone=val("telephone"), adresse=val("adresse"),
                         ville=val("ville"), pays=pays.upper() if pays and len(pays) == 2 else None, numero_fiscal=val("numero_fiscal"))
        db.add(Client(entreprise_id=ctx.entreprise.id, **c.model_dump()))
        existants_nom.add(norm(nom))
        return True

    for n, l in enumerate(lignes[:MAX_LIGNES], start=2):
        val = lambda champ, l=l: (str(l.get(mapping[champ])).strip() if mapping.get(champ) and l.get(mapping[champ]) not in (None, "") else None)
        if not val("nom"):
            ignores += 1
            continue
        if dispo is not None and crees >= dispo:
            limite_atteinte = True
            break
        sp = db.begin_nested()               # un échec n'annule que cette ligne
        try:
            if creer(val):
                crees += 1
            else:
                ignores += 1
            sp.commit()
        except (IntegrityError, ValueError, ArithmeticError) as exc:
            sp.rollback()
            # Messages d'utilisateur uniquement : jamais le texte SQL / Pydantic / Decimal brut (illisible, en anglais, et révèle le schéma).
            if isinstance(exc, IntegrityError):
                motif = "Conflit : cet élément existe déjà ou est référencé ailleurs."
            elif isinstance(exc, ArithmeticError):
                motif = "Valeur numérique invalide."
            elif isinstance(exc, PydanticValidationError):
                motif = "Valeur invalide."
            else:
                motif = str(exc)
            erreurs.append(f"Ligne {n} : {motif}")
            if len(erreurs) >= 20:
                break
    ctx.journaliser(f"import.{entite}", None, None, f"{crees} créés, {ignores} ignorés")
    db.commit()
    return {"crees": crees, "ignores": ignores, "erreurs": erreurs, "limite_plan_atteinte": limite_atteinte}
