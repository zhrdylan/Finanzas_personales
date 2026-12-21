"""Repositorio del módulo auth: persistencia de refresh tokens y sesiones."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import utcnow
from app.modules.auth.models import RefreshToken
from app.modules.users.models import User


async def usuario_de_sesion(db: AsyncSession, uid: int, sid: int) -> User | None:
    row = (
        await db.execute(
            select(User, RefreshToken)
            .join(RefreshToken, RefreshToken.usuario_id == User.id)
            .where(User.id == uid, RefreshToken.id == sid, User.is_active.is_(True))
        )
    ).first()
    if row is None or not row[1].vigente(utcnow()):
        return None
    return row[0]


async def guardar_sesion(db: AsyncSession, sesion: RefreshToken) -> None:
    db.add(sesion)
    await db.flush()


async def buscar_por_hash_para_actualizar(db: AsyncSession, token_hash: str) -> RefreshToken | None:
    """La rotación sustituye el hash en la misma fila bajo bloqueo."""
    return await db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )


async def revocar_todos(db: AsyncSession, usuario_id: int) -> None:
    """Revoca TODOS los refresh tokens activos de un usuario."""
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.usuario_id == usuario_id,
            RefreshToken.revocado.is_(None),
        )
        .values(revocado=utcnow())
    )
