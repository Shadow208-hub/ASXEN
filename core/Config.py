"""Configuration centralisée (variables d'environnement + fichier .env)."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False)

    # --- Application -------------------------------------------------------
    APP_NAME: str = "IAPME"
    VERSION: str = "4.0.0"
    ENV: str = "development"            # development | production
    DEBUG: bool = False
    PUBLIC_URL: str = "http://localhost:8000"   # utilisé pour les liens (factures publiques, retours de paiement)
    CORS_ORIGINS: str = ""              # liste séparée par des virgules ; vide = même origine uniquement
    DEFAULT_LANGUAGE: str = "fr"
    LOG_LEVEL: str = "INFO"
    BASE_CURRENCY: str = "EUR"          # devise de référence de la plateforme (tarifs, reporting)
    TRIAL_DAYS: int = 14

    # --- Sécurité ----------------------------------------------------------
    SECRET_KEY: str = "CHANGE_ME_WITH_A_LONG_RANDOM_SECRET_KEY"
    ALGORITHM: str = "HS256"
    ACCES_TOKEN_EXPIRE_MINUTES: int = Field(default=60 * 12, validation_alias=AliasChoices("ACCES_TOKEN_EXPIRE_MINUTES", "ACCESS_TOKEN_EXPIRE_MINUTES"))
    RATE_LIMIT_AUTH_PER_MINUTE: int = 10
    RATE_LIMIT_API_PER_MINUTE: int = 600
    TRUSTED_PROXIES: int = 0            # nombre de proxys de confiance devant l'application (0 = on ignore X-Forwarded-For, qui est falsifiable)
    LOGIN_MAX_ECHECS: int = 5           # échecs consécutifs avant verrouillage temporaire du compte
    LOGIN_VERROU_MINUTES: int = 15      # durée du premier verrouillage (doublée à chaque nouvelle série, plafonnée à 24 h)
    MOBILE_APP_ENABLED: bool = True     # autorise l'origine de l'application Android/iOS (Capacitor) dans CORS

    # --- Données -----------------------------------------------------------
    DATA_DIR: str = "data"
    DATABASE_URL: str = ""              # vide → sqlite dans DATA_DIR ; PostgreSQL : postgresql+psycopg://...
    REDIS_URL: str | None = None
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024

    # --- OCR (local, 0 token) ---------------------------------------------
    OCR_ENGINE: str = "auto"            # auto | tesseract | rapidocr
    OCR_MAX_PAGES: int = 12
    OCR_CONFIDENCE_THRESHOLD: float = 0.62   # en dessous : l'IA peut compléter les champs manquants

    # --- IA (facultative : sans clé, l'assistant fonctionne en mode local) --
    IA_PROVIDER: str = "openai"         # openai (compatible OpenAI : OpenAI, Mistral, DeepSeek, Groq, Gemini, Ollama…) | anthropic
    IA_API_KEY: str | None = Field(default=None, validation_alias=AliasChoices("IA_API_KEY", "OPEN_API_KEY", "ANTHROPIC_API_KEY"))
    IA_BASE_URL: str = "https://api.openai.com/v1"
    IA_MODEL: str = Field(default="gpt-4o-mini", validation_alias=AliasChoices("IA_MODEL", "OPEN_TEXT_MODEL"))
    IA_VISION_MODEL: str = Field(default="gpt-4o-mini", validation_alias=AliasChoices("IA_VISION_MODEL", "OPEN_VISION_MODEL"))
    IA_MAX_INPUT_CHARS: int = 1800      # taille maximale du texte envoyé au modèle
    IA_MAX_OUTPUT_TOKENS: int = 350
    IA_TIMEOUT_SECONDS: float = 30.0

    # --- Paiements (abonnements IAPME) ------------------------------------
    SANDBOX_PAYMENTS_ENABLED: bool = True   # passerelle de test intégrée ; mettre false en production
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    PAYPAL_CLIENT_ID: str | None = None
    PAYPAL_CLIENT_SECRET: str | None = None
    PAYPAL_WEBHOOK_ID: str | None = None
    PAYPAL_ENV: str = "sandbox"             # sandbox | live
    FLW_SECRET_KEY: str | None = None       # Flutterwave
    FLW_SECRET_HASH: str | None = None      # valeur « Secret hash » configurée dans le tableau de bord Flutterwave
    STRIPE_ENABLED: bool = False            # Stripe est codé mais affiché « pas encore disponible » tant que ce drapeau est false
    # Payunit (Cameroun) — doc : developer.payunit.net ; identifiants dans le tableau de bord marchand
    PAYUNIT_API_USER: str | None = None
    PAYUNIT_API_PASSWORD: str | None = None
    PAYUNIT_API_KEY: str | None = None      # « application token » (clé sandbox ou live)
    PAYUNIT_MODE: str = "test"              # test | live
    PAYUNIT_BASE_URL: str = "https://gateway.payunit.net"
    PAYUNIT_COUNTRIES: str = "CM"
    # MTN MoMo — Collection API (momodeveloper.mtn.com) : demande de paiement poussée sur le téléphone du client
    MTN_MOMO_SUBSCRIPTION_KEY: str | None = None    # Ocp-Apim-Subscription-Key du produit « Collections »
    MTN_MOMO_API_USER: str | None = None
    MTN_MOMO_API_KEY: str | None = None
    MTN_MOMO_ENV: str = "sandbox"           # X-Target-Environment : sandbox | mtncameroon | mtnivorycoast | …
    MTN_MOMO_BASE_URL: str = ""             # vide → bac à sable (sandbox.momodeveloper.mtn.com) ou production (proxy.momoapi.mtn.com) selon MTN_MOMO_ENV
    MTN_MOMO_CURRENCY: str = "XAF"          # le bac à sable n'accepte que EUR (forcé automatiquement)
    MTN_MOMO_COUNTRIES: str = "CM"
    # Orange Money — Web Payment (developer.orange.com/apis/om-webpay) : redirection vers la page de paiement Orange
    OM_AUTH_HEADER: str | None = None       # valeur base64 « client_id:client_secret » fournie par le portail Orange (sinon OM_CLIENT_ID / OM_CLIENT_SECRET)
    OM_CLIENT_ID: str | None = None
    OM_CLIENT_SECRET: str | None = None
    OM_MERCHANT_KEY: str | None = None
    OM_COUNTRY: str = "dev"                 # segment d'URL : dev (bac à sable, devise OUV) | cm (Cameroun, XAF) | ci | sn | …
    OM_CURRENCY: str = ""                   # vide → OUV si OM_COUNTRY=dev, sinon XAF
    OM_API_BASE: str = "https://api.orange.com"
    OM_TOKEN_URL: str = ""                  # vide → {OM_API_BASE}/oauth/v3/token (repli automatique sur /oauth/v2/token si v3 est introuvable)
    OM_COUNTRIES: str = "CM"
    # WhatsApp Business Cloud API (Meta) — envoi de factures, relances, liens de paiement
    WHATSAPP_TOKEN: str | None = None       # jeton d'accès permanent (utilisateur système)
    WHATSAPP_PHONE_NUMBER_ID: str | None = None
    WHATSAPP_APP_SECRET: str | None = None  # vérifie X-Hub-Signature-256 des webhooks
    WHATSAPP_VERIFY_TOKEN: str | None = None
    WHATSAPP_API_VERSION: str = "v26.0"
    WHATSAPP_TEMPLATE_FACTURE: str | None = None    # nom d'un modèle approuvé (hors fenêtre de 24 h) ; variables : {{1}} client, {{2}} numéro, {{3}} montant, {{4}} lien
    WHATSAPP_TEMPLATE_RELANCE: str | None = None    # modèle approuvé pour les relances ; mêmes variables ({{3}} = solde restant dû)
    WHATSAPP_TEMPLATE_LANG: str = "fr"
    WHATSAPP_API_BASE: str = "https://graph.facebook.com"
    WHATSAPP_MAX_PAR_JOUR: int = 100        # plafond d'envois par entreprise et par jour : protège le numéro d'envoi partagé de la plateforme

    # --- E-mail ------------------------------------------------------------
    SMTP_SERVER: str | None = None
    SMTP_PORT: int = 587
    EMAIL_USERNAME: str | None = None
    EMAIL_PASSWORD: str | None = None
    EMAIL_FROM: str | None = None

    # --- Taux de change ----------------------------------------------------
    FX_URL: str = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
    FX_REFRESH_HOURS: int = 24

    @model_validator(mode="after")
    def _finaliser(self) -> "Settings":
        data = Path(self.DATA_DIR)
        data.mkdir(parents=True, exist_ok=True)
        if not self.DATABASE_URL:
            self.DATABASE_URL = f"sqlite:///{(data / 'iapme.db').as_posix()}"
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgres://", "postgresql://", 1)
        faible = len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith("CHANGE_ME")
        if faible:
            if self.is_production:
                raise ValueError("SECRET_KEY doit contenir au moins 32 caractères aléatoires en production.")
            # Développement : clé persistée localement pour que les sessions survivent aux redémarrages.
            fichier = data / ".secret_key"
            if not fichier.exists():
                fichier.write_text(secrets.token_urlsafe(48), encoding="utf-8")
                try:
                    fichier.chmod(0o600)
                except OSError:
                    pass
            self.SECRET_KEY = fichier.read_text(encoding="utf-8").strip()
        if self.is_production and self.SANDBOX_PAYMENTS_ENABLED:
            self.SANDBOX_PAYMENTS_ENABLED = False
        return self

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"

    @property
    def ACCESS_TOKEN_EXPIRE_MINUTES(self) -> int:  # alias de compatibilité
        return self.ACCES_TOKEN_EXPIRE_MINUTES

    @property
    def upload_dir(self) -> Path:
        chemin = Path(self.DATA_DIR) / "uploads"
        chemin.mkdir(parents=True, exist_ok=True)
        return chemin

    @property
    def cors_list(self) -> list[str]:
        origines = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.MOBILE_APP_ENABLED:      # WebView Capacitor : Android = https://localhost, iOS = capacitor://localhost (http://localhost en développement)
            origines += [o for o in ("https://localhost", "capacitor://localhost", "http://localhost") if o not in origines]
        return origines

    @staticmethod
    def _liste(valeur: str) -> frozenset[str]:
        return frozenset(x.strip().upper() for x in valeur.split(",") if x.strip())

    @property
    def payunit_pays(self) -> frozenset[str]:
        return self._liste(self.PAYUNIT_COUNTRIES)

    @property
    def mtn_pays(self) -> frozenset[str]:
        return self._liste(self.MTN_MOMO_COUNTRIES)

    @property
    def om_pays(self) -> frozenset[str]:
        return self._liste(self.OM_COUNTRIES)

    @property
    def whatsapp_active(self) -> bool:
        return bool(self.WHATSAPP_TOKEN and self.WHATSAPP_PHONE_NUMBER_ID)

    @property
    def ia_activee(self) -> bool:
        return bool(self.IA_API_KEY)

    def getconfig(self) -> dict[str, object]:
        """Configuration non secrète."""
        return {
            "APP_NAME": self.APP_NAME, "VERSION": self.VERSION, "ENV": self.ENV,
            "DATABASE_URL": make_url(self.DATABASE_URL).render_as_string(hide_password=True).split("?")[0],
            "BASE_CURRENCY": self.BASE_CURRENCY, "OCR_ENGINE": self.OCR_ENGINE, "IA_ACTIVE": self.ia_activee,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
