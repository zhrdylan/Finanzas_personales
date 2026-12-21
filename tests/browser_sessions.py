"""Prueba manual automatizada contra el servidor local de laboratorio."""

import os
import secrets

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8123/"
USER = "lab" + secrets.token_hex(6)
PASSWORD = secrets.token_hex(12) + "Z4"


def enter(page):
    page.fill("#login-usuario", USER)
    page.fill("#login-password", PASSWORD)
    page.check("#recordarme")
    page.click("#form-login button[type=submit]")
    expect(page.locator("#titulo-seccion")).to_be_visible()


def test_flow(browser):
    ctx = browser.new_context(viewport={"width": 390, "height": 844})
    errors = []
    ctx.on("page", lambda p: p.on("pageerror", lambda error: errors.append(str(error))))
    r = ctx.request.post(
        BASE + "api/v1/auth/registro",
        data={
            "username": USER,
            "password": PASSWORD,
            "nombre_completo": "Prueba local",
            "email": USER + "@example.com",
        },
    )
    assert r.status == 201
    a = ctx.new_page()
    a.set_default_timeout(5000)
    a.clock.install()
    a.goto(BASE)
    a.wait_for_selector("#login-usuario")
    a.wait_for_load_state("networkidle")
    a.evaluate("""() => {localStorage.setItem('flux.theme','dark');
        localStorage.setItem('flux.tokens','anterior'); localStorage.setItem('flux.usuario','anterior');}""")
    a.reload()
    enter(a)
    assert a.evaluate("Object.keys(localStorage).sort()") == ["flux.theme"]
    assert a.evaluate("sessionStorage.length") == 0
    assert a.evaluate("document.cookie.indexOf('flux_refresh')") == -1
    assert any(
        c["httpOnly"] and c["expires"] > 0 for c in ctx.cookies() if c["name"] == "flux_refresh"
    )
    b = ctx.new_page()
    b.goto(BASE)
    expect(b.locator("#titulo-seccion")).to_be_visible()
    for tab in (a, b):
        tab.wait_for_load_state("networkidle")
    a.evaluate("location.reload()")
    b.reload()
    for tab in (a, b):
        expect(tab.locator("#kpi-ingresos")).not_to_have_text("—")
        expect(tab.locator("#titulo-seccion")).to_be_visible()
    # La API responde 401 a dos consultas paralelas. Solo se debe rotar una vez.
    requests = []

    def first_two(route):
        requests.append("perfil")
        if len(requests) <= 2:
            route.fulfill(status=401, json={"detail": "Acceso vencido"})
        else:
            route.continue_()

    a.route("**/usuarios/me", first_two)
    rotations = []
    a.on("request", lambda req: rotations.append(1) if req.url.endswith("/auth/refresh") else None)
    assert a.evaluate("""async () => {
        const {api}=await import('/static/js/services/endpoints.js');
        const profiles=await Promise.all([api.miPerfil(),api.miPerfil()]);
        return profiles[0].id === profiles[1].id;
    }""")
    assert len(rotations) == 1 and len(requests) == 4
    a.unroute("**/usuarios/me")
    a.route("**/auth/refresh", lambda route: route.abort())
    assert a.evaluate("""async () => {
        const session=await import('/static/js/core/sesion.js');
        try {await session.renovarTokens()} catch {return session.estaAutenticado()}
        return false;
    }""")
    a.unroute("**/auth/refresh")
    # Una pestaña suspendida perdió la ampliación de plazo de otra pestaña.
    a.evaluate("""async () => {
      const s = await import('/static/js/core/sesion.js');
      s.obtenerSesion().inactividad = Date.now() - 1;
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    }""")
    a.wait_for_function("""async () => {
      const s=await import('/static/js/core/sesion.js');
      return s.obtenerSesion()?.inactividad > Date.now() && !document.getElementById("app").hidden;
    }""")
    a.clock.fast_forward(845000)
    expect(a.locator("#aviso-sesion")).to_be_visible()
    a.click("#continuar-sesion")
    expect(a.locator("#aviso-sesion")).to_be_hidden()
    a.evaluate("document.querySelector('#btn-salir').click()")
    for tab in (a, b):
        expect(tab.locator("#login-usuario")).to_be_visible()
        assert tab.evaluate("localStorage.getItem('flux.theme')") == "dark"
    assert not any(c["name"] == "flux_refresh" for c in ctx.cookies())
    b.wait_for_load_state("networkidle")
    b.reload()
    expect(b.locator("#login-usuario")).to_be_visible()
    enter(a)
    a.clock.fast_forward(901000)
    expect(a.locator("#login-usuario")).to_be_visible()
    expect(a.locator("#contenido-main")).to_have_count(0)
    assert not errors, errors
    ctx.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        test_flow(chromium)
        chromium.close()
