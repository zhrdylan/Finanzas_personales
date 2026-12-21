"""Recursos públicos compilados en memoria una vez por proceso, sin escribir en disco."""

from hashlib import sha256
from pathlib import Path


def preparar_recursos(static: Path, template: Path):
    css = static / "css"
    orden = (css / "orden.txt").read_text(encoding="utf-8").splitlines()
    estilos = b"\n".join((css / ruta).read_bytes() for ruta in orden)
    html = template.read_text(encoding="utf-8")
    # Solo código estático propio. No añadir una petición bloqueante antes del CSS.
    tema = (static / "js/core/tema.js").read_text(encoding="utf-8")
    html = html.replace("{{tema.js}}", tema)
    recursos = {}
    for nombre, contenido, tipo in (
        ("flux.css", estilos, "text/css"),
        ("logo-ui.webp", (static / "img/logo-ui.webp").read_bytes(), "image/webp"),
        ("icon-ui.png", (static / "img/icon-ui.png").read_bytes(), "image/png"),
    ):
        clave = f"{sha256(contenido).hexdigest()[:16]}-{nombre}"
        recursos[clave] = (contenido, tipo)
        html = html.replace("{{" + nombre + "}}", "/assets/" + clave)
    return html, recursos
