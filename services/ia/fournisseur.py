"""Client LLM minimal (httpx) : API compatible OpenAI (OpenAI, Mistral, DeepSeek, Groq, Gemini, Ollama…) ou Anthropic.

Aucune dépendance de SDK. Renvoie le texte et la consommation réelle de tokens pour alimenter les quotas.
"""
import logging
from dataclasses import dataclass

import httpx

from core.Config import settings

log = logging.getLogger("iapme.ia")


@dataclass
class Reponse:
    texte: str
    tokens_entree: int
    tokens_sortie: int


class IAIndisponible(RuntimeError):
    pass


def estimer_tokens(texte: str) -> int:
    """Approximation (≈ 4 caractères par token) pour estimer ce qu'un envoi brut aurait coûté."""
    return max(1, (len(texte) + 3) // 4)


def disponible() -> bool:
    return settings.ia_activee


def completer(systeme: str, utilisateur: str, *, max_tokens: int | None = None, json_mode: bool = False, historique: list[dict] | None = None) -> Reponse:
    if not settings.ia_activee:
        raise IAIndisponible("Aucun modèle IA n'est configuré sur ce serveur.")
    max_tokens = max_tokens or settings.IA_MAX_OUTPUT_TOKENS
    messages = [*(historique or []), {"role": "user", "content": utilisateur}]
    try:
        if settings.IA_PROVIDER == "anthropic":
            base = settings.IA_BASE_URL if "anthropic" in settings.IA_BASE_URL else "https://api.anthropic.com"
            r = httpx.post(f"{base.rstrip('/')}/v1/messages", timeout=settings.IA_TIMEOUT_SECONDS,
                           headers={"x-api-key": settings.IA_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                           json={"model": settings.IA_MODEL, "max_tokens": max_tokens, "system": systeme, "messages": messages})
            r.raise_for_status()
            data = r.json()
            texte = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            u = data.get("usage", {})
            return Reponse(texte, int(u.get("input_tokens", 0)), int(u.get("output_tokens", 0)))
        corps = {"model": settings.IA_MODEL, "max_tokens": max_tokens, "temperature": 0,
                 "messages": [{"role": "system", "content": systeme}, *messages]}
        if json_mode:
            corps["response_format"] = {"type": "json_object"}
        r = httpx.post(f"{settings.IA_BASE_URL.rstrip('/')}/chat/completions", timeout=settings.IA_TIMEOUT_SECONDS,
                       headers={"Authorization": f"Bearer {settings.IA_API_KEY}", "content-type": "application/json"}, json=corps)
        r.raise_for_status()
        data = r.json()
        u = data.get("usage", {})
        return Reponse(data["choices"][0]["message"]["content"] or "", int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)))
    except httpx.HTTPStatusError as exc:
        log.warning("Erreur fournisseur IA %s", exc.response.status_code)
        raise IAIndisponible(f"Le fournisseur IA a répondu avec l'erreur {exc.response.status_code}.") from exc
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        log.warning("Fournisseur IA injoignable : %s", exc)
        raise IAIndisponible("Le fournisseur IA est injoignable pour le moment.") from exc
