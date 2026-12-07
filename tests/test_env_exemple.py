"""`.env.example` doit rester fidèle à la configuration : chaque clé existe vraiment et le fichier se charge tel quel."""
import re
from pathlib import Path

from core.Config import Settings

RACINE = Path(__file__).resolve().parents[1]


def _cles_exemple() -> set[str]:
    return set(re.findall(r"^([A-Z][A-Z0-9_]+)=", (RACINE / ".env.example").read_text(), re.M))


def test_chaque_cle_de_l_exemple_existe_dans_la_configuration():
    champs = set(Settings.model_fields)
    alias = {a for f in Settings.model_fields.values() for a in (getattr(f.validation_alias, "choices", None) or [])}
    inconnues = sorted(k for k in _cles_exemple() if k not in champs and k not in alias)
    assert not inconnues, f"Clés de .env.example absentes de core/Config.py (faute de frappe ?) : {inconnues}"


def test_chaque_reglage_de_paiement_et_de_securite_est_documente():
    """Les réglages qui comptent en production ne doivent pas rester cachés."""
    attendus = {k for k in Settings.model_fields if k.startswith(("PAYUNIT_", "MTN_MOMO_", "OM_", "WHATSAPP_", "PAYPAL_", "FLW_", "STRIPE_", "LOGIN_", "RATE_LIMIT_"))}
    attendus |= {"TRUSTED_PROXIES", "MOBILE_APP_ENABLED", "SECRET_KEY", "PUBLIC_URL", "DATABASE_URL"}
    # réglages techniques volontairement non listés : adresses d'API par défaut, version d'API
    techniques = {"PAYUNIT_BASE_URL", "MTN_MOMO_BASE_URL", "OM_API_BASE", "OM_TOKEN_URL", "OM_CURRENCY", "OM_AUTH_HEADER", "WHATSAPP_API_VERSION", "WHATSAPP_API_BASE"}
    manquants = sorted(attendus - techniques - _cles_exemple())
    assert not manquants, f"À ajouter à .env.example : {manquants}"


def test_l_exemple_se_charge_sans_erreur(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SECRET_KEY", "x" * 48)
    for cle in _cles_exemple():
        monkeypatch.delenv(cle, raising=False) if cle not in ("DATA_DIR", "SECRET_KEY") else None
    s = Settings(_env_file=str(RACINE / ".env.example"))
    assert s.LOGIN_MAX_ECHECS == 5 and s.STRIPE_ENABLED is False and s.MOBILE_APP_ENABLED is True
