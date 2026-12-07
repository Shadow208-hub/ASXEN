from fastapi import HTTPException


def introuvable(nom: str = "Ressource") -> HTTPException:
    return HTTPException(404, f"{nom} introuvable.")


def liste(items, total: int) -> dict:
    return {"items": items, "total": total}
