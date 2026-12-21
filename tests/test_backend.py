"""Regresiones de consultas y de redondeo del panel."""

import unittest
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.modules.exchange_rates import service as tasas
from app.modules.exchange_rates.exceptions import ProveedorTasasCaido, TasaNoDisponible

DIA = date(2026, 1, 15)


def fila(moneda="COP", fecha=DIA):
    return SimpleNamespace(moneda=moneda, fecha=fecha, monto=Decimal("1.00"))


def cotizacion(fecha=DIA, rate="0.035"):
    return SimpleNamespace(
        base_currency="COP", quote_currency="USD", rate_date=fecha, rate=Decimal(rate)
    )


class Tasas(unittest.IsolatedAsyncioTestCase):
    async def test_lote_por_fecha_redondea_cada_fila(self):
        db = AsyncMock()
        ayer = DIA - timedelta(days=1)
        db.scalars.return_value = [cotizacion(ayer, "0.21"), cotizacion()]
        filas = [fila(), fila("USD"), fila(fecha=ayer), fila()]
        with patch.object(tasas.client, "obtener_tasa") as proveedor:
            resultado = await tasas.convertir_lote(db, filas, "USD")
            proveedor.assert_not_called()
        db.scalars.assert_awaited_once()
        self.assertEqual(
            [r.monto_convertido for r in resultado],
            list(map(Decimal, ["0.04", "1.00", "0.21", "0.04"])),
        )

    async def test_fin_de_semana_con_historial_descendente(self):
        db = AsyncMock()
        db.scalars.return_value = []
        viernes = date(2026, 1, 16)
        sabado = viernes + timedelta(days=1)
        guardadas = {}

        async def proveedor(base, quote, dia):
            if dia == sabado:
                raise ProveedorTasasCaido
            return Decimal("0.035"), dia

        async def guardar(db, **datos):
            guardadas[datos["rate_date"]] = cotizacion(datos["rate_date"])
            return guardadas[datos["rate_date"]]

        with (
            patch.object(tasas.client, "obtener_tasa", proveedor),
            patch.object(tasas.repository, "guardar", guardar),
            patch.object(
                tasas.repository, "ultima_hasta", side_effect=lambda *_: guardadas.get(viernes)
            ),
        ):
            resultado = await tasas.convertir_lote(
                db, [fila(fecha=sabado), fila(fecha=viernes)], "USD"
            )
        self.assertEqual([r.origen_tasa for r in resultado], ["fallback", "proveedor"])
        self.assertEqual([r.fecha_tasa for r in resultado], [viernes, viernes])

    async def test_misma_moneda_sin_consultas(self):
        db = AsyncMock()
        resultado = await tasas.convertir_lote(db, [fila()], "COP")
        self.assertEqual(resultado[0].monto_convertido, Decimal("1"))
        self.assertFalse(db.mock_calls)

    async def test_fallback_unico_y_sin_cache_entre_llamadas(self):
        db = AsyncMock()
        db.scalars.return_value = []
        ayer = DIA - timedelta(days=1)
        with (
            patch.object(
                tasas.client, "obtener_tasa", side_effect=ProveedorTasasCaido
            ) as proveedor,
            patch.object(
                tasas.repository, "ultima_hasta", side_effect=[cotizacion(ayer), None]
            ) as ultima,
        ):
            resultado = await tasas.convertir_lote(db, [fila(), fila()], "USD")
            proveedor.assert_awaited_once_with("COP", "USD", DIA)
            ultima.assert_awaited_once_with(db, "COP", "USD", DIA)
            self.assertEqual(
                [(r.fecha_tasa, r.origen_tasa) for r in resultado], [(ayer, "fallback")] * 2
            )
            with self.assertRaises(TasaNoDisponible):
                await tasas.convertir_lote(db, [fila()], "USD")


class Panel(unittest.IsolatedAsyncioTestCase):
    async def test_base_excluye_analitica_y_separa_mes_historico(self):
        from app.main import app  # noqa: F401
        from app.modules.dashboard import service

        db = AsyncMock()
        hoy = date.today().replace(day=1)
        anterior = hoy.replace(year=hoy.year - 1)

        def gasto(fecha):
            return SimpleNamespace(
                fecha=fecha,
                tipo="gasto",
                moneda="COP",
                monto=Decimal("1.45"),
                categoria_id=9,
                nombre="Casa",
                color="#112233",
            )

        db.execute.return_value = [gasto(anterior), gasto(hoy), gasto(hoy)]
        with patch.object(service.analysis, "analizar", side_effect=AssertionError):
            base = await service.panel_base(db, 5, anterior.year, anterior.month)
        db.execute.assert_awaited_once()
        self.assertEqual(base.resumen.balance, Decimal("-1.45"))
        self.assertEqual(base.gastos_por_categoria[0].total, Decimal("1.45"))
        self.assertEqual(base.evolucion.gastos, [0] * 5 + [Decimal("2.90")])
        self.assertNotIn("anomalias", base.model_dump())
