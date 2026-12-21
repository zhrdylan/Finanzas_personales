"""Servicio del módulo analysis: lectura de datos y orquestación.

FRONTERA ARQUITECTÓNICA: este módulo SOLO LEE movimientos (SELECT) para
agregarlos y analizarlos. NUNCA crea, modifica ni elimina transacciones.

- La lectura de datos usa el ORM (consultas parametrizadas, seguras).
- El cálculo estadístico vive en ``motor.py`` (puro y testeable).
"""

import asyncio
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.analysis import motor
from app.modules.analysis.schemas import AnomaliasOut, PrediccionOut
from app.modules.exchange_rates import service as tasas
from app.modules.transactions.models import Transaction


async def _leer_gastos(db: AsyncSession, usuario_id: int, moneda: str = "COP"):
    """Lee (fecha, monto convertido) de los gastos del usuario (solo lectura)."""
    filas = (
        await db.execute(
            select(Transaction.fecha, Transaction.monto, Transaction.moneda)
            .where(
                Transaction.usuario_id == usuario_id,
                Transaction.tipo == "gasto",
            )
            .order_by(Transaction.fecha)
        )
    ).all()
    conversiones = await tasas.convertir_lote(db, filas, moneda)
    return [(f.fecha, c.monto_convertido) for f, c in zip(filas, conversiones, strict=True)]


async def _leer_movimientos(db: AsyncSession, usuario_id: int, moneda: str = "COP") -> list[dict]:
    """Lee los movimientos del usuario con montos en la moneda indicada."""
    movimientos = list(
        (
            await db.scalars(
                select(Transaction)
                .where(Transaction.usuario_id == usuario_id)
                .options(selectinload(Transaction.categoria))
                .order_by(Transaction.fecha.desc())
            )
        ).all()
    )
    leidos = []
    conversiones = await tasas.convertir_lote(db, movimientos, moneda)
    for m, conversion in zip(movimientos, conversiones, strict=True):
        leidos.append(
            {
                "id": m.id,
                "fecha": m.fecha,
                "descripcion": m.descripcion,
                "notas": m.notas,
                "tipo": m.tipo,
                "monto": conversion.monto_convertido,
                "moneda": moneda,
                "categoria": m.categoria.nombre,
                "metodo_pago": m.metodo_pago,
            }
        )
    return leidos


async def predecir_gasto(db: AsyncSession, usuario_id: int, moneda: str = "COP") -> PrediccionOut:
    """Predicción del gasto del próximo mes (regresión lineal)."""
    filas = await _leer_gastos(db, usuario_id, moneda)
    return await asyncio.to_thread(motor.calcular_prediccion, filas)


async def detectar_anomalias(
    db: AsyncSession, usuario_id: int, moneda: str = "COP"
) -> AnomaliasOut:
    """Detección de movimientos anómalos (IsolationForest / Z modificado)."""
    movimientos = await _leer_movimientos(db, usuario_id, moneda)
    return await asyncio.to_thread(motor.calcular_anomalias, movimientos)


def mes_actual() -> str:
    """Mes vigente en formato YYYY-MM (fecha del servidor)."""
    return date.today().strftime("%Y-%m")


async def analizar(
    db: AsyncSession, usuario_id: int, moneda: str
) -> tuple[PrediccionOut, AnomaliasOut]:
    """Ambos modelos comparten una lectura. Solo datos simples pasan al hilo."""
    movimientos = await _leer_movimientos(db, usuario_id, moneda)
    gastos = [(m["fecha"], m["monto"]) for m in reversed(movimientos) if m["tipo"] == "gasto"]
    prediccion = await asyncio.to_thread(motor.calcular_prediccion, gastos)
    anomalias = await asyncio.to_thread(motor.calcular_anomalias, movimientos)
    return prediccion, anomalias
