"""Medir el formulario y el panel en una instancia local con datos sintéticos."""

import json
import os

from playwright.sync_api import sync_playwright

ORIGIN = "http://127.0.0.1:8123"
OBSERVER = """
const mark = (name, ok) => {
  if (ok && !performance.getEntriesByName(name).length) performance.mark(name);
};
new MutationObserver(() => {
  mark("form", document.querySelector("#login-usuario"));
  mark("balance", /[0-9]/.test(document.querySelector("#kpi-balance")?.textContent || ""));
  mark("rows", document.querySelectorAll("#recientes-contenido tbody tr").length === 5);
}).observe(document, {subtree:true, childList:true, characterData:true});
document.addEventListener("submit", () => performance.mark("submit"), true);
"""
MEASURE = """
() => {
  const at = name => performance.getEntriesByName(name)[0].startTime;
  const api = performance.getEntriesByType("resource")
    .filter(x => x.name.includes("/api/v1/"))
    .map(x => [new URL(x.name).pathname, Math.round(x.startTime), Math.round(x.duration)]);
  const login = performance.getEntriesByType("resource")
    .find(x => x.name.endsWith("/auth/login"));
  return {
    form: Math.round(at("form")),
    submit_to_balance: Math.round(at("balance") - at("submit")),
    submit_to_rows: Math.round(at("rows") - at("submit")),
    login_end_to_rows: Math.round(at("rows") - login.responseEnd),
    api
  };
}
"""


def sample(browser, path):
    context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
    page = context.new_page()
    page.add_init_script(OBSERVER)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda r: errors.append(r.status) if r.status >= 400 else None)
    page.goto(ORIGIN + path)
    page.fill("#login-usuario", "fluxlab")
    page.fill("#login-password", os.environ["LAB_PASSWORD"])
    page.click("#form-login button[type=submit]")
    page.wait_for_selector("#recientes-contenido tbody tr:nth-child(5)", timeout=10000)
    page.wait_for_load_state("networkidle")
    result = page.evaluate(MEASURE)
    if path == "/":
        page.reload()
        page.wait_for_selector("#recientes-contenido tbody tr:nth-child(5)", timeout=10000)
        page.wait_for_load_state("networkidle")
        result["reload_rows"] = page.evaluate(
            '() => Math.round(performance.getEntriesByName("rows")[0].startTime)'
        )
        result["reload_api"] = page.evaluate(
            """() => performance.getEntriesByType("resource")
            .filter(x => x.name.includes("/api/v1/"))
            .map(x => new URL(x.name).pathname)"""
        )
    context.close()
    if errors:
        raise RuntimeError(errors)
    return result


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        for i, path in enumerate(["/"] * 6 + ["/#/login"]):
            print(json.dumps(dict(run=i, path=path, **sample(browser, path))), flush=True)
        browser.close()
