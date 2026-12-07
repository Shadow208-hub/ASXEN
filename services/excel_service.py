from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


class ExcelService:
    """Lit les classeurs Excel sans faire appel à un LLM."""

    EXTENSIONS_AUTORISEES = {".xlsx", ".xlsm"}
    TAILLE_MAXIMUM = 20 * 1024 * 1024
    NOMBRE_FEUILLES_MAXIMUM = 30
    NOMBRE_LIGNES_MAXIMUM = 5000
    NOMBRE_COLONNES_MAXIMUM = 100

    def lire_classeur(self, chemin_fichier: str) -> list[dict[str, Any]]:
        chemin = Path(chemin_fichier)
        self._verifier_fichier(chemin)
        classeur = None

        try:
            classeur = load_workbook(
                filename=chemin, read_only=True, data_only=True, keep_links=False
            )
            if len(classeur.worksheets) > self.NOMBRE_FEUILLES_MAXIMUM:
                raise ValueError("Le classeur contient trop de feuilles.")

            resultats = []
            for feuille in classeur.worksheets:
                if feuille.max_row > self.NOMBRE_LIGNES_MAXIMUM:
                    raise ValueError(f"La feuille '{feuille.title}' contient trop de lignes.")
                if feuille.max_column > self.NOMBRE_COLONNES_MAXIMUM:
                    raise ValueError(f"La feuille '{feuille.title}' contient trop de colonnes.")

                valeurs = list(feuille.iter_rows(values_only=True))
                if not valeurs:
                    resultats.append({"nom": feuille.title, "colonnes": [], "lignes": []})
                    continue

                entetes = self._preparer_entetes(valeurs[0])
                lignes = []
                for ligne in valeurs[1:]:
                    if not any(valeur is not None for valeur in ligne):
                        continue
                    donnees = {}
                    for index, entete in enumerate(entetes):
                        valeur = ligne[index] if index < len(ligne) else None
                        donnees[entete] = self._normaliser_valeur(valeur)
                    lignes.append(donnees)

                resultats.append({"nom": feuille.title, "colonnes": entetes, "lignes": lignes})
            return resultats
        except InvalidFileException as erreur:
            raise ValueError("Le fichier Excel est invalide ou non pris en charge.") from erreur
        except KeyError as erreur:
            raise ValueError("Le classeur est endommagé ou non pris en charge.") from erreur
        finally:
            if classeur is not None:
                classeur.close()

    def _verifier_fichier(self, chemin: Path) -> None:
        if not chemin.is_file():
            raise FileNotFoundError("Le fichier du document est introuvable.")
        if chemin.stat().st_size == 0:
            raise ValueError("Le fichier est vide.")
        if chemin.stat().st_size > self.TAILLE_MAXIMUM:
            raise ValueError("Le fichier dépasse la taille maximale de 20 Mo.")
        if chemin.suffix.lower() not in self.EXTENSIONS_AUTORISEES:
            raise ValueError("Formats acceptés : .xlsx et .xlsm. Les fichiers .xls ne sont pas pris en charge.")

    def _preparer_entetes(self, premiere_ligne: tuple) -> list[str]:
        entetes = []
        occurrences = {}
        for index, valeur in enumerate(premiere_ligne):
            nom = str(valeur).strip() if valeur is not None else ""
            nom = nom or f"colonne_{index + 1}"
            occurrences[nom] = occurrences.get(nom, 0) + 1
            if occurrences[nom] > 1:
                nom = f"{nom}_{occurrences[nom]}"
            entetes.append(nom)
        return entetes

    def _normaliser_valeur(self, valeur: Any) -> Any:
        if isinstance(valeur, (datetime, date, time)):
            return valeur.isoformat()
        if isinstance(valeur, Decimal):
            return str(valeur)
        if isinstance(valeur, (str, int, float, bool)) or valeur is None:
            return valeur
        return str(valeur)