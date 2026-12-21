"""Servicio del módulo dashboard: agregaciones del panel financiero.

Multi-moneda (Fase 2): cada movimiento se convierte a la moneda de
visualización con el servicio centralizado ``exchange_rates`` usando su
propia fecha (tasa histórica determinística). Los valores originales en
la base de datos nunca se modifican; solo los agregados se expresan en
la moneda pedida.
"""

import calendar
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.analysis import service as analysis
from app.modules.categories.models import Category
from app.modules.dashboard.schemas import (
    CategoriaGastoOut,
    EvolucionOut,
    PanelBaseOut,
    PanelCompletoOut,
    ResumenOut,
)
from app.modules.exchange_rates import service as tasas
from app.modules.transactions.models import Transaction

MESES_EVOLUCION = 6  # ventana del gráfico de línea


def _rango_mes(anio: int, mes: int) -> tuple[date, date]:
    """Primer y último día del mes indicado."""
    inicio = date(anio, mes, 1)
    fin = date(anio, mes, calendar.monthrange(anio, mes)[1])
    return inicio, fin


def _restar_meses(base: date, n: int) -> date:
    """Fecha equivalente a 'base' menos n meses (día 1)."""
    total = base.year * 12 + (base.month - 1) - n
    return date(total // 12, total % 12 + 1, 1)


async def _leer(
    db: AsyncSession,
    usuario_id: int,
    moneda: str,
    rangos: list[tuple[date, date]],
    *,
    categorias: bool = False,
    solo_gastos: bool = False,
):
    """Lee solo el mes elegido y/o la ventana del gráfico, sin duplicar sus intersecciones."""
    consulta = select(Transaction.fecha, Transaction.tipo, Transaction.monto, Transaction.moneda)
    if categorias:
        consulta = consulta.add_columns(
            Transaction.categoria_id, Category.nombre, Category.color
        ).join(Category, Category.id == Transaction.categoria_id)
    if solo_gastos:
        consulta = consulta.where(Transaction.tipo == "gasto")
    consulta = consulta.where(
        Transaction.usuario_id == usuario_id,
        or_(*(Transaction.fecha.between(inicio, fin) for inicio, fin in rangos)),
    )
    filas = list(await db.execute(consulta))
    conversiones = await tasas.convertir_lote(db, filas, moneda)
    return [(fila, c.monto_convertido) for fila, c in zip(filas, conversiones, strict=True)]


def _resumen(filas, anio: int, mes: int, moneda: str) -> ResumenOut:
    ingresos = Decimal("0")
    gastos = Decimal("0")
    for fila, valor in filas:
        if fila.tipo == "ingreso":
            ingresos += valor
        else:
            gastos += valor

    return ResumenOut(
        mes=f"{anio:04d}-{mes:02d}",
        total_ingresos=ingresos,
        total_gastos=gastos,
        balance=ingresos - gastos,
        cantidad_movimientos=len(filas),
        moneda=moneda,
    )


def _categorias(filas) -> list[CategoriaGastoOut]:
    agregados: dict[int, dict] = {}
    for fila, valor in filas:
        if fila.tipo != "gasto":
            continue
        actual = agregados.setdefault(
            fila.categoria_id, {"nombre": fila.nombre, "color": fila.color, "total": Decimal("0")}
        )
        actual["total"] += valor

    total_gastos = sum((a["total"] for a in agregados.values()), Decimal("0"))
    resultado = [
        CategoriaGastoOut(
            categoria_id=categoria_id,
            nombre=a["nombre"],
            color=a["color"],
            total=a["total"],
            porcentaje=round(float(a["total"] / total_gastos * 100), 2)
            if total_gastos > 0
            else 0.0,
        )
        for categoria_id, a in agregados.items()
    ]
    resultado.sort(key=lambda c: c.total, reverse=True)
    return resultado


def _ventana(hoy: date) -> tuple[date, date]:
    return _restar_meses(hoy, MESES_EVOLUCION - 1), _rango_mes(hoy.year, hoy.month)[1]


def _evolucion(filas, hoy: date) -> EvolucionOut:
    meses = [_restar_meses(hoy, i) for i in reversed(range(MESES_EVOLUCION))]
    ingresos = dict.fromkeys(meses, Decimal("0"))
    gastos = dict.fromkeys(meses, Decimal("0"))
    for fila, valor in filas:
        mes = fila.fecha.replace(day=1)
        serie = ingresos if fila.tipo == "ingreso" else gastos
        if mes in serie:
            serie[mes] += valor
    return EvolucionOut(
        meses=[m.strftime("%Y-%m") for m in meses],
        ingresos=list(ingresos.values()),
        gastos=list(gastos.values()),
    )


async def resumen_mensual(
    db: AsyncSession, usuario_id: int, anio: int, mes: int, moneda: str = "COP"
) -> ResumenOut:
    filas = await _leer(db, usuario_id, moneda, [_rango_mes(anio, mes)])
    return _resumen(filas, anio, mes, moneda)


async def gastos_por_categoria(
    db: AsyncSession, usuario_id: int, anio: int, mes: int, moneda: str = "COP"
) -> list[CategoriaGastoOut]:
    filas = await _leer(
        db, usuario_id, moneda, [_rango_mes(anio, mes)], categorias=True, solo_gastos=True
    )
    return _categorias(filas)


async def evolucion_mensual(db: AsyncSession, usuario_id: int, moneda: str = "COP") -> EvolucionOut:
    hoy = date.today()
    filas = await _leer(db, usuario_id, moneda, [_ventana(hoy)])
    return _evolucion(filas, hoy)


async def panel_base(
    db: AsyncSession, usuario_id: int, anio: int, mes: int, moneda: str = "COP"
) -> PanelBaseOut:
    hoy = date.today()
    inicio, fin = _rango_mes(anio, mes)
    filas = await _leer(db, usuario_id, moneda, [(inicio, fin), _ventana(hoy)], categorias=True)
    del_mes = [(fila, valor) for fila, valor in filas if inicio <= fila.fecha <= fin]
    return PanelBaseOut(
        resumen=_resumen(del_mes, anio, mes, moneda),
        gastos_por_categoria=_categorias(del_mes),
        evolucion=_evolucion(filas, hoy),
        moneda=moneda,
    )


async def panel_completo(
    db: AsyncSession, usuario_id: int, anio: int, mes: int, moneda: str = "COP"
) -> PanelCompletoOut:
    """Agrupa los datos del panel en una sola respuesta (datos reales)."""
    base = await panel_base(db, usuario_id, anio, mes, moneda)
    prediccion, anomalias = await analysis.analizar(db, usuario_id, moneda)
    return PanelCompletoOut(
        resumen=base.resumen,
        gastos_por_categoria=base.gastos_por_categoria,
        evolucion=base.evolucion,
        prediccion=prediccion,
        anomalias=anomalias,
        moneda=moneda,
    )
