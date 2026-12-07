from fastapi import HTTPException, status


class AppException(HTTPException):

    def __init__(self,status_code: int,detail: str):
        super().__init__(
            status_code=status_code,
            detail=detail
        )
        
# ============================================================
# AUTHENTIFICATION
# ============================================================

class AuthenticationException(AppException):

    def __init__(self,detail: str = "Authentification requise"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail
        )
        
class InvalidTokenException(AppException):

    def __init__(self,detail: str = "Token invalide ou expiré"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail
        )
# ============================================================
# AUTORISATION
# ============================================================

class PermissionDeniedException(AppException):

    def __init__(self,detail: str = "Vous n'avez pas les permissions nécessaires"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )

# ============================================================
# RESSOURCES
# ============================================================

class ResourceNotFoundException(AppException):

    def __init__(self,detail: str = "Ressource introuvable"):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=detail
        )
# ============================================================
# CONFLITS
# ============================================================

class ResourceAlreadyExistsException(AppException):

    def __init__(self,detail: str = "Cette ressource existe déjà"):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail=detail
        )
# ============================================================
# VALIDATION
# ============================================================

class ValidationException(AppException):

    def __init__(self,detail: str = "Données invalides"):
        super().__init__(
            status_code=422,
            detail=detail
        )
# ============================================================
# ABONNEMENT
# ============================================================

class SubscriptionRequiredException(AppException):

    def __init__(self,detail: str = "Un abonnement actif est requis"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )


class SubscriptionExpiredException(AppException):

    def __init__(self, detail: str = "Votre abonnement a expiré"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )
# ============================================================
# QUOTA IA
# ============================================================

class AIQuotaExceededException(AppException):

    def __init__(self,detail: str = "Votre quota d'utilisation de l'IA a été dépassé"):
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail
        )
# ============================================================
# API EXTERNES
# ============================================================

class ExternalAPIException(AppException):

    def __init__(self,detail: str = "Une API externe est actuellement indisponible"):
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=detail
        )

# ============================================================
# LIMITES DU PLAN (ajout v1.0)
# ============================================================

class PlanLimitException(AppException):
    """Quota ou fonctionnalité non inclus dans le plan : l'interface propose de passer à un plan supérieur."""

    def __init__(self, detail: str = "Limite du plan atteinte", code: str = "plan_limit"):
        super().__init__(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail=detail)
        self.code = code


class TooManyRequestsException(AppException):

    def __init__(self, detail: str = "Trop de requêtes, réessayez dans un instant"):
        super().__init__(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=detail)


# ============================================================
# MODULES & RÈGLES MÉTIER
# ============================================================

class ErreurMetier(ValueError):
    """Règle métier non respectée : renvoyée en 422, le message est affichable tel quel."""


class ModuleInactifException(AppException):

    def __init__(self, module: str):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=f"Le module « {module} » n'est pas activé pour cette entreprise.")
        self.module = module


class MotDePasseFaibleException(AppException):
    """Mot de passe hors politique : 422 avec la liste des règles non respectées (l'interface les affiche, traduites)."""

    def __init__(self, criteres: list[str]):
        from core.mot_de_passe import message_erreur
        super().__init__(status_code=422, detail=message_erreur(criteres))
        self.criteres = criteres


class ErreurCodee(AppException):
    """Erreur HTTP portant un code stable lisible par l'application (ex. `2fa_requis`, `compte_verrouille`) et des champs additionnels."""

    def __init__(self, status_code: int, detail: str, code: str, headers: dict | None = None, **extra):
        super().__init__(status_code=status_code, detail=detail)
        self.code, self.extra = code, extra
        self.headers = headers
