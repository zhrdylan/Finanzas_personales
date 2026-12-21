"""Prueba de apariencia con Chromium y el laboratorio local de Flux."""

import os

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8123/"
THEME = "flux-tema select"


def check(page, mode, preference):
    expect(page.locator("html")).to_have_attribute("data-theme", mode)
    for select in page.locator(THEME).all():
        expect(select).to_have_value(preference)
    assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == mode


def run(browser):
    ctx = browser.new_context(color_scheme="dark", viewport={"width": 390, "height": 844})
    errors = []
    ctx.on("page", lambda p: p.on("pageerror", lambda error: errors.append(str(error))))
    page = ctx.new_page()
    page.set_default_timeout(7000)
    page.goto(BASE)
    page.wait_for_selector("#login-usuario")
    check(page, "dark", "system")
    assert page.evaluate("localStorage.getItem('flux.theme')") is None
    page.emulate_media(color_scheme="light")
    check(page, "light", "system")
    page.select_option(THEME, "dark")
    # Capturar el tema al terminar de analizar el HTML, antes de iniciar el router.
    page.add_init_script("""document.addEventListener("readystatechange", () => {
        if (document.readyState === "interactive") {
            window.temaInicial = document.documentElement.dataset.theme;
            window.cargaInicial = Boolean(document.querySelector(".pantalla-carga"));
        }
    })""")
    page.reload()
    assert page.evaluate("window.cargaInicial && window.temaInicial === 'dark'")
    page.wait_for_selector("#login-usuario")
    check(page, "dark", "dark")
    expect(page.locator(".auth-tarjeta")).to_have_css("background-color", "rgb(21, 31, 50)")
    page.click("#tab-registro")
    expect(page.locator("#form-registro")).to_be_visible()
    check(page, "dark", "dark")
    page.click("#tab-login")
    other = ctx.new_page()
    other.goto(BASE)
    other.wait_for_selector("#login-usuario")
    other.select_option(THEME, "light")
    check(page, "light", "light")
    other.close()
    page.fill("#login-usuario", "fluxlab")
    page.fill("#login-password", os.environ["LAB_PASSWORD"])
    page.click("#form-login button[type=submit]")
    page.wait_for_function("window.Chart && Chart.getChart('grafico-linea')")
    page.evaluate("window.linea = Chart.getChart('grafico-linea')")
    page.select_option(".topbar " + THEME, "dark")
    check(page, "dark", "dark")
    page.wait_for_function("""() => Chart.getChart('grafico-linea') === window.linea &&
        linea.scales.x.options.ticks.color.toLowerCase() === '#94a3b8'""")
    assert (
        page.evaluate("Chart.getChart('grafico-dona').data.datasets[0].borderColor.toLowerCase()")
        == "#151f32"
    )
    for width in (320, 390, 768, 1024, 1350):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("""() => {
          const rect = s => document.querySelector(s).getBoundingClientRect();
          const a = rect('.topbar flux-tema'), b = rect('#input-mes');
          return document.documentElement.scrollWidth <= innerWidth &&
            rect('#titulo-seccion').width > 50 &&
            (a.left >= b.right || b.left >= a.right || a.top >= b.bottom || b.top >= a.bottom);
        }"""), width
    page.set_viewport_size({"width": 1200, "height": 844})
    assert page.evaluate("""() => {
      const balance = document.querySelector('#kpi-balance');
      const original = balance.textContent;
      balance.textContent = '-$ 9.999.999.999,99';
      const cabe = balance.scrollWidth <= balance.clientWidth;
      balance.textContent = original;
      return cabe;
    }"""), "Balance recortado"
    page.set_viewport_size({"width": 390, "height": 844})
    page.click("#btn-nuevo-movimiento")
    expect(page.locator(".drawer")).to_have_css("background-color", "rgb(21, 31, 50)")
    page.keyboard.press("Escape")
    page.click("#btn-avatar")
    page.wait_for_selector(".preferencia-fila " + THEME)
    page.select_option(".preferencia-fila " + THEME, "system")
    check(page, "light", "system")
    page.emulate_media(color_scheme="dark")
    check(page, "dark", "system")
    page.evaluate("location.hash='/analisis'")
    page.wait_for_function("!!Chart.getChart('grafico-ahorro')")
    page.select_option(THEME, "light")
    page.select_option(THEME, "dark")
    check(page, "dark", "dark")
    assert page.evaluate("Object.keys(localStorage)") == ["flux.theme"]
    ctx.close()

    for blocked in (False, True):
        p = browser.new_page(color_scheme="dark")
        p.on("pageerror", lambda error: errors.append(str(error)))
        p.add_init_script(
            """Object.defineProperty(window, 'localStorage', {
            get() {throw new DOMException('Blocked','SecurityError')} })"""
            if blocked
            else "localStorage.setItem('flux.theme', 'unexpected')"
        )
        p.goto(BASE)
        p.wait_for_selector("#login-usuario")
        check(p, "dark", "system")
        p.select_option(THEME, "light")
        check(p, "light", "light")
        p.close()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        run(chromium)
        chromium.close()
