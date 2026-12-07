"""IAPME — gestion commerciale mondiale : API + application web (PWA) servies par le même processus."""
import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from api import public
from api.router import api_router
from core.Config import settings
from core.database import SessionLocal, engine, init_db
from core.i18n_serveur import champ_defaut, langue_de, message_mot_de_passe, traduire
from core.exceptions import ErreurCodee, ErreurMetier, ModuleInactifException, MotDePasseFaibleException, PlanLimitException
from core.logging import configure_logging
from services import maintenance

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("iapme")


async def _boucle_maintenance():
    await asyncio.sleep(3)
    while True:
        def tache():
            with SessionLocal() as db:
                maintenance.cycle(db)
        try:
            await asyncio.to_thread(tache)
        except Exception:
            log.exception("Échec du cycle de maintenance")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    init_db()
    tache = asyncio.create_task(_boucle_maintenance())
    log.info("%s %s démarré (%s) — base : %s", settings.APP_NAME, settings.VERSION, settings.ENV, settings.getconfig()["DATABASE_URL"])
    yield
    tache.cancel()


app = FastAPI(title=settings.APP_NAME, version=settings.VERSION, lifespan=lifespan, description="Gestion commerciale pour PME du monde entier : stock, ventes, créances, OCR local, IA économe.",
              docs_url="/docs" if not settings.is_production else None, redoc_url=None)

if settings.cors_list:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list, allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "Accept-Language"], max_age=600)


@app.middleware("http")
async def en_tetes_securite(request: Request, call_next):
    reponse = await call_next(request)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["X-Frame-Options"] = "DENY"
    reponse.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    reponse.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=(), payment=(self)"
    reponse.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    reponse.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    chemin = request.url.path
    if chemin.startswith(("/p/", "/api/v1/billing/sandbox")):
        reponse.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:; form-action 'self'; frame-ancestors 'none'"
    elif not chemin.startswith("/docs") and not chemin.startswith("/openapi"):
        reponse.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                                      "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
    if settings.is_production:
        reponse.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if chemin.startswith("/api/") and request.method == "GET":
        reponse.headers.setdefault("Cache-Control", "no-store")
    return reponse


# Les messages d'erreur sont écrits en français dans le code ; ils sont traduits ici selon `Accept-Language` (voir core/i18n_serveur.py).
@app.exception_handler(StarletteHTTPException)
async def erreur_http(request: Request, exc: StarletteHTTPException):
    if exc.status_code in (204, 304):
        return Response(status_code=exc.status_code, headers=getattr(exc, "headers", None))
    return JSONResponse(status_code=exc.status_code, content={"detail": traduire(exc.detail, langue_de(request))}, headers=getattr(exc, "headers", None))


@app.exception_handler(PlanLimitException)
async def limite_plan(request: Request, exc: PlanLimitException):
    return JSONResponse(status_code=402, content={"detail": traduire(exc.detail, langue_de(request)), "code": exc.code})


@app.exception_handler(MotDePasseFaibleException)
async def mot_de_passe_faible(request: Request, exc: MotDePasseFaibleException):
    return JSONResponse(status_code=422, content={"detail": message_mot_de_passe(exc.criteres, langue_de(request), exc.detail), "code": "mot_de_passe_faible", "criteres": exc.criteres})


@app.exception_handler(ErreurCodee)
async def erreur_codee(request: Request, exc: ErreurCodee):
    return JSONResponse(status_code=exc.status_code, content={"detail": traduire(exc.detail, langue_de(request)), "code": exc.code, **exc.extra}, headers=exc.headers)


@app.exception_handler(ErreurMetier)
async def erreur_metier(request: Request, exc: ErreurMetier):
    return JSONResponse(status_code=422, content={"detail": traduire(str(exc), langue_de(request))})


@app.exception_handler(ModuleInactifException)
async def module_inactif(request: Request, exc: ModuleInactifException):
    return JSONResponse(status_code=403, content={"detail": traduire(exc.detail, langue_de(request)), "code": "module_inactif", "module": exc.module})


@app.exception_handler(IntegrityError)
async def integrite(request: Request, exc: IntegrityError):
    log.warning("Violation d'intégrité : %s", exc.orig)
    return JSONResponse(status_code=409, content={"detail": traduire("Conflit : cet élément existe déjà ou est référencé ailleurs.", langue_de(request))})


@app.exception_handler(RequestValidationError)
async def validation(request: Request, exc: RequestValidationError):
    langue = langue_de(request)
    erreurs = exc.errors()
    premiere = erreurs[0] if erreurs else {}
    champ = ".".join(str(x) for x in premiere.get("loc", [])[1:]) or champ_defaut(langue)
    detail = traduire(f"Champ invalide « {champ} » : {premiere.get('msg', 'valeur incorrecte')}", langue)
    return JSONResponse(status_code=422, content={"detail": detail, "erreurs": [{"champ": ".".join(map(str, e["loc"][1:])), "message": e["msg"]} for e in erreurs[:10]]})


@app.get("/health", tags=["Santé"])
def sante():
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
        return {"status": "ok", "version": settings.VERSION}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "base indisponible"})


app.include_router(api_router, prefix="/api/v1")
app.include_router(public.router)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
