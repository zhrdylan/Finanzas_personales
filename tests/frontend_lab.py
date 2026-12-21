"""Prueba de carga contra la instancia local con los datos de la fase 0."""

import os

from playwright.sync_api import expect, sync_playwright


def check(browser):
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.set_default_timeout(6000)
    page.add_init_script("Object.defineProperty(AbortSignal, 'any', {value: undefined})")
    errors = []
    urls = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("request", lambda req: urls.append(req.url))
    page.goto("http://127.0.0.1:8123/")
    page.wait_for_selector("#login-usuario")
    assert not any("chart.umd" in u or ("/modules/" in u and "/auth/" not in u) for u in urls)
    assert len(page.locator("link[rel=stylesheet]").all()) == 1
    page.fill("#login-usuario", "fluxlab")
    page.fill("#login-password", os.environ["LAB_PASSWORD"])
    paused = []
    page.route("**/panel/base?*", lambda route: paused.append(route))
    page.click("#form-login button[type=submit]")
    expect(page.locator("#recientes-contenido tbody tr")).to_have_count(5)
    assert len(paused) == 1
    expect(page.locator(".rejilla-graficos")).to_have_attribute("aria-busy", "true")
    expect(page.locator("#kpis")).to_have_attribute("aria-busy", "true")
    analisis = []
    page.route("**/panel/analitica?*", lambda route: analisis.append(route))
    paused.pop().continue_()
    page.wait_for_function("window.Chart && !!Chart.getChart('grafico-linea')")
    expect(page.locator("#kpi-balance")).not_to_have_text("—")
    expect(page.locator(".rejilla-graficos")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#kpi-prediccion-valor")).to_have_attribute("aria-busy", "true")
    assert len(analisis) == 1
    analisis.pop().fulfill(status=503, json={"detail": "Prueba"})
    expect(page.locator("#error-analitica button")).to_be_visible()
    expect(page.locator("#kpi-balance")).not_to_have_text("—")
    page.unroute("**/panel/analitica?*")
    page.click("#error-analitica button")
    page.wait_for_function(
        "document.querySelector('#kpi-prediccion-valor').textContent.match(/[0-9]/)"
    )
    page.evaluate("location.hash='/analisis'")
    page.wait_for_function("!!Chart.getChart('grafico-ahorro')")
    assert sum("chart.umd" in u for u in urls) == 1
    for route in ("categorias", "movimientos", "metas", "perfil"):
        with page.expect_request("**/modules/**/" + route + ".js"):
            page.evaluate("route=>location.hash='/'+route", route)
        page.wait_for_load_state("networkidle")
    page.evaluate("location.hash='/panel'")
    expect(page.locator("#recientes-contenido tbody tr")).to_have_count(5)
    page.evaluate("location.hash='/perfil'")
    expect(page.locator("#form-perfil")).to_be_visible()
    assert len(paused) == 1
    paused.pop().abort()
    page.wait_for_load_state("networkidle")
    page.unroute("**/panel/base?*")
    page.route(
        "**/panel/base?*", lambda route: route.fulfill(status=503, json={"detail": "Prueba"})
    )
    page.evaluate("location.hash='/panel'")
    expect(page.locator("#error-panel button")).to_be_visible()
    expect(page.locator(".rejilla-graficos")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#kpi-prediccion-valor")).to_have_attribute("aria-busy", "false")
    expect(page.locator("#recientes-contenido tbody tr")).to_have_count(5)
    page.unroute("**/panel/base?*")
    page.click("#error-panel button")
    page.wait_for_function("!!Chart.getChart('grafico-linea')")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        check(chromium)
        chromium.close()
