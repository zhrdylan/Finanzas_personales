"""Esquemas Pydantic del módulo auth (tokens)."""

from pydantic import BaseModel, Field

from app.modules.users.schemas import UserOut


class EstadoSesion(BaseModel):
    session_id: int
    idle_in: int
    absolute_in: int


class TokenOut(EstadoSesion):
    """La credencial de renovación solo se entrega en Set-Cookie."""

    access_token: str
    token_type: str = "bearer"  # noqa: S105
    usuario: UserOut


class GoogleLoginRequest(BaseModel):
    """Cuerpo de /auth/google: ID token obtenido con Google Identity Services."""

    recordarme: bool = False
    id_token: str = Field(min_length=20, max_length=8192)


class GoogleConfigOut(BaseModel):
    """Config pública para el botón de Google (sin secretos)."""

    habilitado: bool
    client_id: str | None = None
