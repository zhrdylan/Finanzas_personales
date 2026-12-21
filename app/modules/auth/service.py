"""Sesiones con rotación de credenciales y dos límites independientes."""

from datetime import timedelta
from math import ceil

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import utcnow
from app.core.security import (
    crear_access_token,
    generar_token_opaco,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.auth import repository
from app.modules.auth.google import derivar_username_base
from app.modules.auth.models import RefreshToken
from app.modules.auth.schemas import EstadoSesion, TokenOut
from app.modules.users import repository as usuarios_repo
from app.modules.users import service as usuarios_service
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate

# Hash de una contraseña inexistente: se usa para gastar el mismo tiempo de
# cómputo cuando el usuario NO existe (mitigación de ataques de timing).
_HASH_SENYUELO = hash_password("contraseña-senyuelo-no-usar")

# Excepciones reutilizables: mensajes genéricos (no filtran la causa).
_ERROR_CREDENCIALES = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Usuario o contraseña incorrectos",
    headers={"WWW-Authenticate": "Bearer"},
)
_ERROR_SESION = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sesión expirada o token inválido. Inicia sesión de nuevo.",
    headers={"WWW-Authenticate": "Bearer"},
)


def estado(sesion: RefreshToken) -> EstadoSesion:
    ahora = utcnow().replace(microsecond=0)
    if not sesion.vigente(ahora):
        raise _ERROR_SESION
    return EstadoSesion(
        session_id=sesion.id,
        idle_in=ceil((sesion.limite_inactivo - ahora).total_seconds()),
        absolute_in=ceil((sesion.expira - ahora).total_seconds()),
    )


async def emitir(
    db: AsyncSession, usuario: User, sesion: RefreshToken | None = None, *, recordarme: bool = False
) -> tuple[TokenOut, str, int | None]:
    secreto = generar_token_opaco()
    if sesion is None:
        ahora = utcnow().replace(microsecond=0)
        vida = (
            timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
            if recordarme
            else timedelta(hours=settings.SESSION_MAX_HOURS)
        )
        sesion = RefreshToken(
            usuario_id=usuario.id,
            token_hash=hash_token(secreto),
            expira=ahora + vida,
            ultima_actividad=ahora,
            recordarme=recordarme,
        )
        await repository.guardar_sesion(db, sesion)
    else:
        # El id y los plazos sobreviven a la rotación de la cookie.
        sesion.token_hash = hash_token(secreto)
    preferencia = await usuarios_repo.obtener_preferencia(db, usuario.id)
    tiempos = estado(sesion)
    salida = TokenOut(
        **tiempos.model_dump(),
        access_token=crear_access_token(usuario.id, sesion.id, sesion.expira),
        usuario=usuarios_service.a_out(usuario, preferencia.moneda),
    )
    return salida, secreto, tiempos.absolute_in if sesion.recordarme else None


async def resolver(
    db: AsyncSession, secreto: str, esperado: str | None
) -> tuple[RefreshToken, User]:
    sesion = (
        await repository.buscar_por_hash_para_actualizar(db, hash_token(secreto))
        if secreto
        else None
    )
    if (
        sesion is None
        or not sesion.vigente(utcnow())
        or (esperado is not None and esperado != str(sesion.id))
    ):
        raise _ERROR_SESION
    usuario = await db.get(User, sesion.usuario_id)
    if usuario is None or not usuario.is_active:
        raise _ERROR_SESION
    return sesion, usuario


async def cerrar_sesion(db: AsyncSession, secreto: str, esperado: str | None = None) -> None:
    if secreto:
        sesion = await repository.buscar_por_hash_para_actualizar(db, hash_token(secreto))
        if sesion and esperado is not None and esperado != str(sesion.id):
            raise _ERROR_SESION
        if sesion and sesion.revocado is None:
            sesion.revocado = utcnow()


async def registrar(db: AsyncSession, datos: UserCreate) -> User:
    """Crea la cuenta nueva (delega las reglas en el módulo users)."""
    return await usuarios_service.registrar(db, datos)


async def autenticar(db: AsyncSession, identificador: str, password: str) -> User:
    """Autentica con usuario o correo + contraseña.

    La comparación bcrypt se ejecuta SIEMPRE (aunque el usuario no exista)
    para igualar el tiempo de respuesta entre ambos casos.
    """
    usuario = await usuarios_repo.buscar_por_identificador(db, identificador)

    # Las cuentas solo-Google no tienen hash: se usa el señuelo para igualar
    # tiempos y responder el mismo 401 genérico (nunca 500).
    hash_a_verificar = (
        usuario.hashed_password if (usuario and usuario.hashed_password) else _HASH_SENYUELO
    )
    password_ok = verify_password(password, hash_a_verificar)

    if usuario is None or not usuario.hashed_password or not password_ok or not usuario.is_active:
        raise _ERROR_CREDENCIALES

    return usuario


async def cerrar_sesion_en_todos(db: AsyncSession, usuario: User) -> None:
    """Revoca TODOS los refresh tokens activos del usuario autenticado."""
    await repository.revocar_todos(db, usuario.id)


async def autenticar_con_google(db: AsyncSession, claims: dict) -> User:
    """Autentica con un ID token de Google ya verificado.

    ``claims`` viene de ``google.verificar_id_token`` (firma, audiencia y
    expiración ya comprobadas). Aquí solo se aplica la política de cuenta:
    1. Si el ``sub`` ya está vinculado => entra directo.
    2. Si el correo verificado existe (cuenta con contraseña) => se vincula
       el ``sub`` (la contraseña queda intacta) y entra.
    3. Si no existe => se crea la cuenta (sin contraseña) y entra.
    El email debe estar verificado por Google; si no, 401 genérico.
    """
    google_sub = str(claims.get("sub") or "")
    email = str(claims.get("email") or "").strip().lower()
    if not google_sub or not email or claims.get("email_verified") is not True:
        raise _ERROR_SESION

    usuario = await usuarios_repo.buscar_por_google_sub(db, google_sub)
    if usuario is None:
        usuario = await usuarios_repo.buscar_por_email(db, email)
        if usuario is not None:
            # Vinculación automática: Google ya probó la propiedad del correo.
            usuario.google_sub = google_sub
            await db.flush()
        else:
            usuario = await _crear_cuenta_google(
                db,
                email=email,
                google_sub=google_sub,
                nombre=str(claims.get("name") or "").strip() or email.split("@")[0],
            )

    if not usuario.is_active:
        raise _ERROR_SESION
    return usuario


async def _crear_cuenta_google(
    db: AsyncSession, *, email: str, google_sub: str, nombre: str
) -> User:
    """Crea la cuenta de un usuario nuevo de Google (sin contraseña).

    Resistente a condiciones de carrera: si dos peticiones paralelas
    intentan registrar la misma cuenta de Google, se captura IntegrityError
    en un savepoint para recuperar la cuenta ya creada o reintentar el username.
    """
    base = derivar_username_base(email)
    username = base
    sufijo = 0

    for _ in range(10):
        while await usuarios_repo.existe_usuario_o_email(db, username, email):
            existente = await usuarios_repo.buscar_por_email(db, email)
            if existente is not None:
                if existente.google_sub != google_sub:
                    existente.google_sub = google_sub
                    await db.flush()
                return existente
            sufijo += 1
            username = f"{base}_{sufijo}"

        try:
            async with db.begin_nested():
                return await usuarios_repo.crear(
                    db,
                    username=username,
                    email=email,
                    nombre_completo=nombre[:100] or username,
                    hashed_password=None,
                    google_sub=google_sub,
                )
        except IntegrityError:
            existente = await usuarios_repo.buscar_por_email(db, email)
            if existente is not None:
                if existente.google_sub != google_sub:
                    existente.google_sub = google_sub
                    await db.flush()
                return existente
            sufijo += 1
            username = f"{base}_{sufijo}"

    existente = await usuarios_repo.buscar_por_email(db, email)
    if existente is not None:
        return existente
    raise _ERROR_SESION


async def registrar_actividad(db: AsyncSession, sesion: RefreshToken) -> EstadoSesion:
    ahora = utcnow().replace(microsecond=0)
    if not sesion.vigente(ahora):
        raise _ERROR_SESION
    sesion.ultima_actividad = ahora
    salida = estado(sesion)
    await db.commit()
    return salida
