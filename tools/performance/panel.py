"""Fase 0. Laboratorio local desechable, nunca usar una base real."""

import asyncio
import json
import os
from datetime import date
from time import perf_counter

from app.core.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.main import app  # noqa: F401 - registrar todos los modelos
from app.modules.analysis import motor
from app.modules.categories.models import Category
from app.modules.dashboard import service
from app.modules.exchange_rates.models import ExchangeRate
from app.modules.transactions.models import Transaction
from app.modules.users.models import User
from sqlalchemy import event, func, select
from sqlalchemy.engine import make_url


async def seed(db):
    if await db.scalar(select(func.count()).select_from(User)):
        raise RuntimeError("Se requiere una base de laboratorio vacía y migrada.")
    user = User(
        username="fluxlab",
        email="fluxlab@example.com",
        nombre_completo="Prueba Local",
        hashed_password=hash_password(os.environ["LAB_PASSWORD"]),
    )
    db.add(user)
    await db.flush()
    cats = [
        Category(usuario_id=user.id, nombre=t, tipo=t, color="#115599")
        for t in ("gasto", "ingreso")
    ]
    db.add_all(cats)
    await db.flush()
    for month in range(12):
        day = motor.restar_meses(date.today(), month)
        db.add(
            ExchangeRate(
                base_currency="COP",
                quote_currency="USD",
                rate="0.000250",
                rate_date=day,
                source="synthetic",
            )
        )
        for i in range(50):
            cat = cats[int(i % 5 == 0)]
            db.add(
                Transaction(
                    usuario_id=user.id,
                    categoria_id=cat.id,
                    tipo=cat.tipo,
                    monto=10000 + 137 * i + month,
                    moneda="COP",
                    fecha=day,
                    descripcion="Prueba",
                    metodo_pago="efectivo",
                )
            )
    uid = user.id
    await db.commit()
    return uid


async def main():
    url = make_url(os.environ["DATABASE_URL"])
    if (url.host, url.database, url.port) != ("127.0.0.1", "fluxlab", 33619) or url.query:
        raise RuntimeError("Solo 127.0.0.1:33619/fluxlab, sin parámetros.")
    if engine.url != url:
        raise RuntimeError("El motor no apunta al laboratorio.")
    async with AsyncSessionLocal() as db:
        uid = await seed(db)
    queries = []

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, many):
        queries.append("exchange_rates" in statement)

    for currency in ("COP", "USD"):
        for n in range(6):
            async with AsyncSessionLocal() as db:
                queries.clear()
                today = date.today()
                start = perf_counter()
                panel = await service.panel_completo(db, uid, today.year, today.month, currency)
                elapsed = (perf_counter() - start) * 1000
                assert panel.anomalias.total_analizados == 600 and panel.prediccion.disponible
                print(
                    json.dumps(
                        {
                            "currency": currency,
                            "run": n,
                            "ms": round(elapsed, 2),
                            "sql": len(queries),
                            "rates": sum(queries),
                        }
                    ),
                    flush=True,
                )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
