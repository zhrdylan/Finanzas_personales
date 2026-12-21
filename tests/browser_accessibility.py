"""Comprobaciones automáticas con axe-core en el laboratorio local de Flux."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWS = {
    "movimientos": "#tabla-contenido tbody tr",
    "categorias": "#categorias-contenido .tarjeta-categoria",
    "metas": "#metas-contenido .estado-titulo",
    "analisis": "#hero-prediccion .prediccion-valor",
    "perfil": "#form-perfil",
}


def run(browser):
    page = browser.new_page(viewport={"width": 1366, "height": 960}, reduced_motion="reduce")
    page.set_default_timeout(10000)
    page.goto("http://127.0.0.1:8123/")
    page.wait_for_selector("#login-usuario")
    page.add_script_tag(path=os.environ["AXE_PATH"])
    issues = []
    evidence = os.getenv("FLUX_SCREENSHOT_DIR")

    def snapshot(view, mode):
        if evidence:
            page.screenshot(path=Path(evidence) / f"{view}-{mode}.png", full_page=True)

    def scan(view, *, drawer=False):
        page.wait_for_load_state("networkidle")
        for mode in ("dark", "light"):
            control = page.locator("flux-tema").first
            control.locator(".tema-disparador").click()
            control.locator(f"[data-modo={mode}]").click()
            page.wait_for_function(
                "mode => document.documentElement.dataset.theme === mode", arg=mode
            )
            if drawer:
                page.locator("#btn-nuevo-movimiento").click()
                page.locator("dialog.drawer-dialog[open]").wait_for()
            snapshot(view, mode)
            violations = page.evaluate("""async () => {
                const results = await axe.run({
                    runOnly: { type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'] }
                });
                return results.violations.map(v => [v.id, v.nodes.map(n => [n.target, n.failureSummary])]);
            }""")
            print(view, mode, len(violations))
            if violations:
                issues.append((view, mode, violations))
            if drawer:
                page.keyboard.press("Escape")
                page.locator("dialog.drawer-dialog[open]").wait_for(state="detached")

    scan("login")
    page.click("#tab-registro")
    page.wait_for_selector("#form-registro")
    scan("registro")
    page.click("#tab-login")
    page.fill("#login-usuario", "fluxlab")
    page.fill("#login-password", os.environ["LAB_PASSWORD"])
    page.click("#form-login button[type=submit]")
    page.wait_for_function("window.Chart && Chart.getChart('grafico-linea')")
    page.wait_for_selector("#banner-anomalias")
    assert page.evaluate("Chart.getChart('grafico-linea').options.animation === false")
    scan("panel")
    scan("nuevo-movimiento", drawer=True)
    for route, selector in VIEWS.items():
        page.evaluate("route => location.hash = '/' + route", route)
        page.wait_for_selector(selector)
        if route == "analisis":
            page.wait_for_function("Boolean(Chart.getChart('grafico-ahorro'))")
        scan(route)
    page.close()
    assert not issues, str(issues)[:1000]


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        run(chromium)
        chromium.close()
