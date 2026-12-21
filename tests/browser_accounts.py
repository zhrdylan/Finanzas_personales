"""Cambio de cuenta y desconexión en un navegador del laboratorio local."""

import os
import secrets

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8123/"


def run(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    page = ctx.new_page()
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    name = "qa" + secrets.token_hex(6)
    password = secrets.token_hex(12) + "Z4"
    registration = ctx.request.post(
        BASE + "api/v1/auth/registro",
        data={
            "username": name,
            "password": password,
            "email": name + "@example.com",
            "nombre_completo": "Segunda cuenta",
        },
    )
    assert registration.status == 201

    def enter(user, key):
        page.fill("#login-usuario", user)
        page.fill("#login-password", key)
        page.click("#form-login button[type=submit]")
        expect(page.locator("#kpi-balance")).not_to_have_text("—")

    page.goto(BASE)
    page.locator("flux-tema .tema-disparador").click()
    page.locator("flux-tema [data-modo=dark]").click()
    enter("fluxlab", os.environ["LAB_PASSWORD"])
    expect(page.locator("#recientes-contenido tbody tr")).to_have_count(5)
    page.click("#btn-menu")
    ctx.set_offline(True)
    page.click("#btn-salir")
    expect(page.locator(".toast-error")).to_contain_text("No se pudo cerrar")
    expect(page.locator("#titulo-seccion")).to_be_visible()
    ctx.set_offline(False)
    page.click("#btn-salir")
    expect(page.locator("#login-usuario")).to_be_visible()
    assert "Prueba Local" not in page.locator("body").inner_text()
    enter(name, password)
    expect(page.locator("#sidebar")).not_to_be_in_viewport()
    expect(page.locator("#usuario-alias")).to_have_text("@" + name)
    expect(page.locator("#recientes-contenido")).to_contain_text("No hay movimientos")
    expect(page.locator("#kpi-balance")).to_have_text("$ 0", use_inner_text=True)
    expect(page.locator("#banner-anomalias")).to_be_hidden()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    assert page.evaluate("Object.keys(localStorage)") == ["flux.theme"]
    assert page.evaluate("sessionStorage.length") == 0
    page.click("#btn-avatar")
    page.wait_for_selector("#pass-actual[data-ojo-instalado]")
    new_password = secrets.token_hex(12) + "X9"
    page.fill("#pass-actual", password)
    page.fill("#pass-nueva", new_password)
    page.fill("#pass-confirmar", new_password)
    page.click('#form-password button[type="submit"]')
    expect(page.locator("#login-usuario")).to_be_visible()
    expect(page.locator(".toast-exito")).to_contain_text(
        "Contraseña actualizada. Inicia sesión de nuevo."
    )
    assert not any(c["name"] == "flux_refresh" for c in ctx.cookies())
    assert not errors, errors
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        run(chromium)
        chromium.close()
