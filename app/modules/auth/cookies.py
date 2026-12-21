"""Transporte para la SPA del mismo origen."""

from fastapi import HTTPException, Request, Response

from app.core.config import settings

COOKIE = "flux_refresh"
PATH = f"{settings.API_V1_PREFIX}/auth"


def exigir_origen(request: Request) -> None:
    if request.method == "GET" or request.url.path.endswith("/registro"):
        return
    # Cabecera no simple. CORS no permite esta cabecera desde sitios externos.
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site")
    host = request.url.netloc
    expected = f"{request.url.scheme}://{host}"
    if (
        request.headers.get("x-flux-csrf") != "1"
        or site not in (None, "same-origin")
        or origin not in (None, expected, f"https://{host}")
    ):
        raise HTTPException(403, "Solicitud de sesión no permitida")


def enviar_cookie(
    request: Request, response: Response, value: str = "", max_age: int | None = 0
) -> None:
    local = (
        request.url.hostname in {"127.0.0.1", "localhost", "::1"} and request.url.scheme == "http"
    )
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        value,
        httponly=True,
        secure=not local,
        samesite="strict",
        path=PATH,
        max_age=max_age,
    )
