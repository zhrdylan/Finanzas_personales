"""Pruebas de contrato en una base desechable. Ejecutar con unittest."""

import asyncio
import secrets
import unittest
from datetime import timedelta
from unittest.mock import patch

import httpx
import jwt
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine, utcnow
from app.core.rate_limit import limiter
from app.main import app
from app.modules.auth.models import RefreshToken
from sqlalchemy import update

BASE = "https://flux.example/api/v1/"
CSRF = {"X-Flux-CSRF": "1", "Origin": "https://flux.example"}


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, headers=CSRF)


@unittest.skipUnless(
    engine.url.host == "127.0.0.1" and engine.url.database == "fluxlab" and not engine.url.query,
    "Requiere MySQL local fluxlab",
)
class Sessions(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        limiter.reset()
        self.addAsyncCleanup(engine.dispose)
        self.c = await self.enterAsyncContext(client())
        name = "lab" + secrets.token_hex(6)
        self.credentials = {"username": name, "password": secrets.token_hex(14) + "X3"}
        r = await self.c.post(
            "auth/registro",
            json={
                **self.credentials,
                "email": name + "@example.com",
                "nombre_completo": "Prueba local",
            },
        )
        self.assertEqual(r.status_code, 201)

    async def login(self, c=None, remember=False):
        r = await (c or self.c).post(
            "auth/login", data={**self.credentials, "recordarme": remember}
        )
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("refresh_token", r.json())
        self.assertIn("no-store", r.headers["cache-control"])
        return r

    @staticmethod
    def bearer(r):
        return {"Authorization": "Bearer " + r.json()["access_token"]}

    async def test_cookie_rotation_and_logout(self):
        r = await self.login()
        cookie = r.headers["set-cookie"].lower()
        for attr in ("httponly", "secure", "samesite=strict", "path=/api/v1/auth"):
            self.assertIn(attr, cookie)
        self.assertNotIn("max-age", cookie)
        data = r.json()
        token = jwt.decode(
            data["access_token"], settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        self.assertEqual(token["exp"] - token["iat"], 600)
        self.assertAlmostEqual(data["absolute_in"], 28800, delta=3)
        self.assertAlmostEqual(data["idle_in"], 900, delta=3)
        old = self.c.cookies["flux_refresh"]
        fresh = await self.c.post("auth/refresh")
        self.assertEqual(fresh.status_code, 200)
        self.assertNotEqual(self.c.cookies["flux_refresh"], old)
        self.assertEqual(fresh.json()["session_id"], data["session_id"])
        async with client() as other:
            other.cookies.set("flux_refresh", old)
            self.assertEqual((await other.post("auth/refresh")).status_code, 401)
        self.assertEqual((await self.c.get("usuarios/me", headers=self.bearer(r))).status_code, 200)
        self.assertEqual((await self.c.post("auth/logout")).status_code, 204)
        self.assertNotIn("flux_refresh", self.c.cookies)
        self.assertEqual(
            (await self.c.get("usuarios/me", headers=self.bearer(fresh))).status_code, 401
        )

    async def test_csrf(self):
        for headers in (
            {"Origin": "https://otro.example"},
            {"X-Flux-CSRF": ""},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            r = await self.c.post("auth/login", data=self.credentials, headers=headers)
            self.assertEqual(r.status_code, 403)
        await self.login()
        for route in ("refresh", "logout", "actividad"):
            self.assertEqual(
                (await self.c.post("auth/" + route, headers={"X-Flux-CSRF": ""})).status_code, 403
            )

    async def change(self, r, **values):
        async with AsyncSessionLocal.begin() as db:
            await db.execute(
                update(RefreshToken)
                .where(RefreshToken.id == r.json()["session_id"])
                .values(**values)
            )

    async def test_remember_idle_and_absolute(self):
        r = await self.login(remember=True)
        self.assertIn("Max-Age=", r.headers["set-cookie"])
        self.assertAlmostEqual(r.json()["absolute_in"], 604800, delta=3)
        await self.change(
            r, ultima_actividad=utcnow().replace(microsecond=0) - timedelta(seconds=860)
        )
        fresh = await self.c.post("auth/refresh")
        self.assertLessEqual(fresh.json()["idle_in"], 40)
        active = await self.c.post(
            "auth/actividad", headers={"X-Flux-Session": str(r.json()["session_id"])}
        )
        self.assertGreater(active.json()["idle_in"], 895)
        await self.change(r, expira=utcnow().replace(microsecond=0) + timedelta(seconds=25))
        self.assertLessEqual((await self.c.post("auth/refresh")).json()["absolute_in"], 25)
        for values in (
            {"expira": utcnow().replace(microsecond=0)},
            {"ultima_actividad": utcnow().replace(microsecond=0) - timedelta(minutes=15)},
        ):
            await self.change(r, **values)
            self.assertEqual(
                (await self.c.get("usuarios/me", headers=self.bearer(r))).status_code, 401
            )
            self.assertEqual((await self.c.post("auth/refresh")).status_code, 401)
            r = await self.login()

    async def test_concurrent_rotation(self):
        await self.login()
        async with client() as other:
            other.cookies.update(self.c.cookies)
            responses = await asyncio.gather(
                self.c.post("auth/refresh"), other.post("auth/refresh")
            )
            self.assertEqual(sorted(r.status_code for r in responses), [200, 401])

    async def test_other_devices(self):
        async with client() as other:
            for action in ("logout-todos", "password"):
                r = await self.login()
                second = await self.login(other)
                if action == "password":
                    res = await self.c.patch(
                        "usuarios/me/password",
                        headers=self.bearer(r),
                        json={
                            "password_actual": self.credentials["password"],
                            "password_nueva": secrets.token_hex(12) + "B2",
                        },
                    )
                else:
                    res = await self.c.post("auth/logout-todos", headers=self.bearer(r))
                self.assertEqual(res.status_code, 204)
                self.assertNotIn("flux_refresh", self.c.cookies)
                self.assertEqual(
                    (await other.get("usuarios/me", headers=self.bearer(second))).status_code, 401
                )
                self.assertEqual((await other.post("auth/refresh")).status_code, 401)

    async def test_google(self):
        claims = {
            "email_verified": True,
            "email": self.credentials["username"] + "@example.com",
            "sub": secrets.token_hex(12),
        }
        with patch("app.modules.auth.router.verificar_id_token", return_value=claims):
            r = await self.c.post("auth/google", json={"id_token": "a" * 64, "recordarme": True})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("refresh_token", r.json())
        self.assertIn("Max-Age=", r.headers["set-cookie"])

    async def test_stale_tabs_and_uncached_profile(self):
        first = await self.login()
        second = await self.login()
        stale = {"X-Flux-Session": str(first.json()["session_id"])}
        for action in ("refresh", "actividad", "logout"):
            self.assertEqual((await self.c.post("auth/" + action, headers=stale)).status_code, 401)
        self.assertEqual(
            (await self.c.get("usuarios/me", headers=self.bearer(first))).status_code, 401
        )
        response = await self.c.get("usuarios/me", headers=self.bearer(second))
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers.get("cache-control", ""))

    async def test_expired_cannot_resume(self):
        r = await self.login(remember=True)
        headers = {"X-Flux-Session": str(r.json()["session_id"])}
        await self.change(r, ultima_actividad=utcnow() - timedelta(minutes=16))
        self.assertEqual((await self.c.post("auth/actividad", headers=headers)).status_code, 401)
        self.assertEqual((await self.c.post("auth/refresh")).status_code, 401)

    async def test_google_only_requires_google(self):
        from app.modules.users.models import User

        async with AsyncSessionLocal.begin() as db:
            await db.execute(
                update(User)
                .where(User.username == self.credentials["username"])
                .values(hashed_password=None, google_sub=secrets.token_hex(10))
            )
        with patch("app.modules.auth.service.verify_password", return_value=True):
            response = await self.c.post("auth/login", data=self.credentials)
        self.assertEqual(response.status_code, 401)
