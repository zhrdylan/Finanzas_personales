"""Contratos de la API con cuentas sintéticas en MySQL local desechable."""

import csv
import io
import secrets
import unittest
from datetime import date
from decimal import Decimal

import httpx
from app.core.database import engine
from app.core.rate_limit import limiter
from app.main import app


@unittest.skipUnless(
    engine.url.host == "127.0.0.1" and engine.url.database == "fluxlab" and not engine.url.query,
    "Requiere MySQL local fluxlab",
)
class FinancialFlow(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        limiter.reset()
        self.addAsyncCleanup(engine.dispose)
        self.owner = await self.account()

    async def account(self):
        client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="https://flux.example/api/v1/",
                headers={"Origin": "https://flux.example", "X-Flux-CSRF": "1"},
            )
        )
        username = "lab" + secrets.token_hex(6)
        credentials = {"username": username, "password": secrets.token_hex(14) + "X3"}
        r = await client.post(
            "auth/registro",
            json={
                **credentials,
                "nombre_completo": "Prueba de flujo",
                "email": username + "@example.com",
            },
        )
        self.assertEqual(r.status_code, 201)
        login = await client.post("auth/login", data=credentials)
        self.assertEqual(login.status_code, 200)
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        return client

    async def create(self, path, **values):
        r = await self.owner.post(path, json=values)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    async def movement(self, tipo, monto):
        cat = await self.create("categorias", nombre="Prueba " + tipo, tipo=tipo, color="#008877")
        item = await self.create(
            "movimientos",
            categoria_id=cat,
            fecha=date.today().isoformat(),
            tipo=tipo,
            monto=monto,
            descripcion="Concepto " + tipo,
            metodo_pago="efectivo",
        )
        return cat, item

    async def test_panel_filters_and_exports(self):
        c = self.owner
        await self.movement("ingreso", "125.40")
        cat, item = await self.movement("gasto", "20.10")
        r = await c.patch(f"movimientos/{item}", json={"monto": "25.35"})
        self.assertEqual(r.status_code, 200)
        panel = (await c.get("panel/base")).raise_for_status().json()
        self.assertEqual(Decimal(panel["resumen"]["balance"]), Decimal("100.05"))
        self.assertEqual(panel["gastos_por_categoria"][0]["porcentaje"], 100)
        self.assertEqual(Decimal(panel["evolucion"]["gastos"][-1]), Decimal("25.35"))
        combined = (await c.get("panel/completo")).raise_for_status().json()
        self.assertEqual(
            combined, panel | (await c.get("panel/analitica")).raise_for_status().json()
        )
        for ext in ("csv", "pdf"):
            report = await c.get("exports/transactions." + ext, params={"tipo": "gasto"})
            self.assertEqual(report.status_code, 200)
            self.assertIn("no-store", report.headers["cache-control"])
            if ext == "pdf":
                self.assertTrue(report.content.startswith(b"%PDF-"))
            else:
                rows = list(csv.DictReader(io.StringIO(report.content.decode("utf-8-sig"))))
                self.assertEqual([r["descripcion"] for r in rows], ["Concepto gasto"])
                self.assertEqual(Decimal(rows[0]["monto_convertido"]), Decimal("25.35"))
        self.assertEqual((await c.delete(f"movimientos/{item}")).status_code, 204)
        self.assertEqual((await c.delete(f"categorias/{cat}")).status_code, 204)
        self.assertEqual((await c.get("panel/base")).json()["resumen"]["cantidad_movimientos"], 1)

    async def test_account_isolation_and_goals(self):
        cat, item = await self.movement("gasto", "9.50")
        goal = await self.create("metas", nombre="Ahorro", monto_objetivo="50", monto_inicial="5")
        other = await self.account()
        for path in (f"categorias/{cat}", f"movimientos/{item}", f"metas/{goal}"):
            self.assertEqual((await other.get(path)).status_code, 404)
        self.assertEqual((await other.get("movimientos")).json()["items"], [])
        self.assertEqual(
            (await other.get("panel/base")).json()["resumen"]["cantidad_movimientos"], 0
        )
        csv_file = await other.get("exports/transactions.csv")
        self.assertEqual(csv_file.status_code, 200)
        self.assertNotIn("Concepto gasto", csv_file.text)
        path = f"metas/{goal}/aportes"
        self.assertEqual((await other.post(path, json={"monto": "5"})).status_code, 404)
        for amount, progress, state in [("15", 40, "activa"), ("30", 100, "cumplida")]:
            data = (await self.owner.post(path, json={"monto": amount})).raise_for_status().json()
            self.assertEqual((data["porcentaje"], data["estado"]), (progress, state))
        self.assertEqual((await self.owner.delete(f"metas/{goal}")).status_code, 204)
