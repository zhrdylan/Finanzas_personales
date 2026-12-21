"""Mide servicios sobre fluxlab ya sembrada por fase 0, sin volver a crear datos."""

import asyncio
import json
import os
import sys
from datetime import date
from time import perf_counter

from app.core.database import AsyncSessionLocal, engine
from app.main import app  # noqa: F401
from app.modules.dashboard import service
from app.modules.users.models import User
from sqlalchemy import event, select
from sqlalchemy.engine import make_url


async def main():
    url = make_url(os.environ["DATABASE_URL"])
    if (url.host, url.database, url.port) != ("127.0.0.1", "fluxlab", 33619) or url.query:
        raise RuntimeError("Solo 127.0.0.1:33619/fluxlab, sin parámetros.")
    if engine.url != url:
        raise RuntimeError("El motor no apunta al laboratorio.")
    async with AsyncSessionLocal() as db:
        uid = await db.scalar(select(User.id).where(User.username == "fluxlab"))
        assert uid is not None
    queries = []

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def record(conn, cursor, statement, parameters, context, many):
        queries.append("exchange_rates" in statement)

    today = date.today()
    for currency in ("COP", "USD"):
        for fn in (service.panel_base, service.panel_completo):
            for n in range(6):
                async with AsyncSessionLocal() as db:
                    queries.clear()
                    start = perf_counter()
                    panel = await fn(db, uid, today.year, today.month, currency)
                    elapsed = (perf_counter() - start) * 1000
                    print(
                        json.dumps(
                            {
                                "panel": fn.__name__,
                                "currency": currency,
                                "run": n,
                                "ms": round(elapsed, 2),
                                "sql": len(queries),
                                "rates": sum(queries),
                            }
                        ),
                        flush=True,
                    )
                    if fn == service.panel_base:
                        base = panel
                        assert len(queries) == 1 + int(currency == "USD")
                        if currency == "COP":
                            assert not {"pandas", "sklearn", "reportlab"}.intersection(sys.modules)
                    else:
                        assert (
                            panel.anomalias.total_analizados == 600 and panel.prediccion.disponible
                        )
                        assert base.model_dump() == panel.model_dump(
                            exclude={"prediccion", "anomalias"}
                        )
                        assert len(queries) <= 5
                    assert sum(queries) == (
                        0 if currency == "COP" else (1 if fn == service.panel_base else 2)
                    )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
