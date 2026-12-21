"""Bcrypt, JWT de acceso vinculado a una sesión y renovación opaca."""

import hashlib
import secrets
from datetime import datetime, timedelta

import bcrypt
import jwt  # PyJWT

from app.core.config import settings
from app.core.database import utcnow

# 12 rondas: ~250 ms por hash en hardware moderno (buen equilibrio)
_RONDAS_BCRYPT = 12


# --------------------------------------------------------------------------- #
# Contraseñas
# --------------------------------------------------------------------------- #
def hash_password(password: str) -> str:
    """Devuelve el hash bcrypt de la contraseña (con sal aleatoria)."""
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=_RONDAS_BCRYPT))
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Compara una contraseña en claro contra su hash bcrypt."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except (ValueError, TypeError):
        # Hash corrupto o formato inválido: fallo cerrado.
        return False


# --------------------------------------------------------------------------- #
# Tokens JWT
# --------------------------------------------------------------------------- #
def crear_access_token(usuario_id: int, session_id: int, limite: datetime) -> str:
    ahora = utcnow()
    return jwt.encode(
        {
            "sub": str(usuario_id),
            "sid": session_id,
            "type": "access",
            "iat": ahora,
            "exp": min(limite, ahora + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)),
            "iss": settings.APP_NAME,
            "jti": secrets.token_hex(16),
        },
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def decodificar_acceso(token: str) -> tuple[int, int] | None:
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.APP_NAME,
            options={"require": ["exp", "iat", "sub", "sid"]},
        )
        if claims.get("type") == "access":
            return int(claims["sub"]), int(claims["sid"])
    except (jwt.PyJWTError, TypeError, ValueError):
        return None
    return None


def hash_token(token: str) -> str:
    """Hash SHA-256 del refresh token (nunca se guarda el token crudo)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generar_token_opaco() -> str:
    """Cadena aleatoria criptográficamente segura (usos internos)."""
    return secrets.token_urlsafe(48)
