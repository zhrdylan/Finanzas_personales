"""Prueba de apariencia con Chromium y el laboratorio local de Flux."""

import os

from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8123/"
THEME = "flux-tema"


def elegir(page, selector, mode):
    control = page.locator(selector).first
    control.locator(".tema-disparador").click()
    control.locator(f"[data-modo={mode}]").click()


def check(page, mode, preference):
    expect(page.locator("html")).to_have_attribute("data-theme", mode)
    for control in page.locator(THEME).all():
        expect(control.locator(f"[data-modo={preference}]")).to_have_attribute("aria-checked", "true")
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
    trigger = page.locator(THEME + " .tema-disparador")
    trigger.focus()
    page.keyboard.press("ArrowDown")
    expect(page.locator(THEME + " [data-modo=system]")).to_be_focused()
    page.keyboard.press("Home")
    expect(page.locator(THEME + " [data-modo=light]")).to_be_focused()
    page.keyboard.press("Escape")
    expect(trigger).to_be_focused()
    expect(page.locator(THEME + " .tema-menu")).to_be_hidden()
    page.fill("#login-password", "prueba-ui")
    eye = page.locator("#form-login .btn-ojo")
    eye.click()
    expect(page.locator("#login-password")).to_have_attribute("type", "text")
    expect(eye).to_have_attribute("aria-pressed", "true")
    eye.click()
    expect(page.locator("#login-password")).to_have_attribute("type", "password")
    expect(eye).to_have_attribute("aria-pressed", "false")
    page.fill("#login-password", "")
    page.emulate_media(color_scheme="light")
    check(page, "light", "system")
    elegir(page, THEME, "dark")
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
    page.locator(".enlace-saltar").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#contenido-auth")).to_be_focused()
    assert page.url.endswith("#/login")
    page.locator("#tab-login").focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator("#tab-registro")).to_be_focused()
    expect(page.locator("#form-registro")).to_be_visible()
    check(page, "dark", "dark")
    page.keyboard.press("Home")
    expect(page.locator("#tab-login")).to_be_focused()
    expect(page.locator("#form-login")).to_be_visible()
    other = ctx.new_page()
    other.goto(BASE)
    other.wait_for_selector("#login-usuario")
    elegir(other, THEME, "light")
    check(page, "light", "light")
    other.close()
    page.fill("#login-usuario", "fluxlab")
    page.fill("#login-password", os.environ["LAB_PASSWORD"])
    page.click("#form-login button[type=submit]")
    page.wait_for_function("window.Chart && Chart.getChart('grafico-linea')")
    page.evaluate("window.linea = Chart.getChart('grafico-linea')")
    elegir(page, ".topbar " + THEME, "dark")
    check(page, "dark", "dark")
    page.wait_for_function("""() => Chart.getChart('grafico-linea') === window.linea &&
        linea.scales.x.options.ticks.color.toLowerCase() === '#94a3b8'""")
    assert (
        page.evaluate("Chart.getChart('grafico-dona').data.datasets[0].borderColor.toLowerCase()")
        == "#151f32"
    )
    for width in (320, 360, 390, 430, 768, 1024, 1366, 1920):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("""() => {
          const rect = s => document.querySelector(s).getBoundingClientRect();
          const a = rect('.topbar flux-tema'), b = rect('#input-mes');
          return document.documentElement.scrollWidth <= innerWidth &&
            rect('#titulo-seccion').width > 50 &&
            (a.left >= b.right || b.left >= a.right || a.top >= b.bottom || b.top >= a.bottom);
        }"""), width
        control = page.locator(".topbar " + THEME)
        control.locator(".tema-disparador").click()
        bounds = control.locator(".tema-menu").bounding_box()
        assert bounds and bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width, width
        page.keyboard.press("Escape")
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
    for width in (390, 1366):
        page.set_viewport_size({"width": width, "height": 640})
        trigger = page.locator("#btn-nuevo-movimiento")
        trigger.focus()
        before = page.locator("#contenido-main").bounding_box()
        trigger.click()
        expect(page.locator(".drawer")).to_have_css("background-color", "rgb(21, 31, 50)")
        after = page.locator("#contenido-main").bounding_box()
        assert before and after
        assert abs(before["x"] - after["x"]) <= 1
        assert abs(before["width"] - after["width"]) <= 1
        page.keyboard.press("Escape")
        expect(trigger).to_be_focused()
    page.click("#btn-avatar")
    page.wait_for_selector(".preferencia-fila " + THEME)
    elegir(page, ".preferencia-fila " + THEME, "system")
    check(page, "light", "system")
    page.emulate_media(color_scheme="dark")
    check(page, "dark", "system")
    page.evaluate("location.hash='/analisis'")
    page.wait_for_function("!!Chart.getChart('grafico-ahorro')")
    elegir(page, THEME, "light")
    elegir(page, THEME, "dark")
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
        elegir(p, THEME, "light")
        check(p, "light", "light")
        p.close()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        run(chromium)
        chromium.close()
