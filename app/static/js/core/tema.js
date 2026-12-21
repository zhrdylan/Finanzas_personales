/** Se incluye en el head antes del CSS para aplicar el tema desde el primer dibujo. */
(() => {
  const clave = "flux.theme";
  const raiz = document.documentElement;
  const sistema = matchMedia("(prefers-color-scheme: dark)");
  const validar = valor => ["light", "dark", "system"].includes(valor) ? valor : "system";
  let preferencia = "system";

  function aplicar() {
    const tema = preferencia === "system" ? (sistema.matches ? "dark" : "light") : preferencia;
    raiz.dataset.themePreference = preferencia;
    document.querySelectorAll("flux-tema").forEach(sincronizar);
    if (raiz.dataset.theme === tema) return;
    raiz.dataset.theme = tema;
    window.dispatchEvent(new Event("flux:tema"));
  }

  function sincronizar(control) {
    const boton = control.querySelector(".tema-disparador");
    if (!boton) return;
    const opciones = control.querySelectorAll("[data-modo]");
    for (const opcion of opciones) {
      const activa = opcion.dataset.modo === preferencia;
      opcion.setAttribute("aria-checked", String(activa));
      if (activa) {
        const nombre = opcion.querySelector("span").textContent;
        boton.querySelector(".tema-actual").textContent = nombre;
        boton.title = "Tema: " + nombre;
        boton.setAttribute("aria-label", "Tema de la aplicación: " + nombre);
      }
    }
  }

  try {
    preferencia = validar(localStorage.getItem(clave));
  } catch { /* En navegación restringida se conserva la preferencia en memoria. */ }
  aplicar();

  sistema.addEventListener("change", () => {
    if (preferencia === "system") aplicar();
  });
  window.addEventListener("storage", event => {
    if (event.key !== clave && event.key !== null) return;
    try {
      if (event.storageArea !== localStorage) return;
      preferencia = validar(localStorage.getItem(clave));
      aplicar();
    } catch { /* El acceso al almacenamiento puede cambiar durante la sesión. */ }
  });

  customElements.define("flux-tema", class extends HTMLElement {
    connectedCallback() {
      if (!this.firstElementChild) {
        this.append(document.getElementById("tpl-tema").content.cloneNode(true));
      }
      sincronizar(this);
      this.eventos = new AbortController();
      const { signal } = this.eventos;
      const boton = this.querySelector(".tema-disparador");
      const menu = this.querySelector(".tema-menu");
      const opciones = [...menu.querySelectorAll("[data-modo]")];
      const abrir = () => {
        menu.hidden = false;
        menu.style.translate = "";
        const limites = menu.getBoundingClientRect();
        const desplazamiento = Math.max(12 - limites.left, 0) +
          Math.min(innerWidth - 12 - limites.right, 0);
        if (desplazamiento) menu.style.translate = desplazamiento + "px";
        boton.setAttribute("aria-expanded", "true");
        opciones.find(opcion => opcion.dataset.modo === preferencia).focus();
      };
      const cerrar = (foco = false) => {
        menu.hidden = true;
        boton.setAttribute("aria-expanded", "false");
        if (foco) boton.focus();
      };
      boton.addEventListener("click", () => menu.hidden ? abrir() : cerrar(), { signal });
      boton.addEventListener("keydown", event => {
        if (["ArrowDown", "ArrowUp"].includes(event.key)) {
          event.preventDefault();
          abrir();
        }
      }, { signal });
      menu.addEventListener("click", event => {
        const opcion = event.target.closest("[data-modo]");
        if (!opcion) return;
        preferencia = validar(opcion.dataset.modo);
        aplicar();
        try {
          localStorage.setItem(clave, preferencia);
        } catch { /* No bloquear el cambio de tema si Storage no está disponible. */ }
        cerrar(true);
      }, { signal });
      menu.addEventListener("keydown", event => {
        const indice = opciones.indexOf(document.activeElement);
        const destino = {
          ArrowDown: (indice + 1) % opciones.length,
          ArrowUp: (indice + opciones.length - 1) % opciones.length,
          Home: 0,
          End: opciones.length - 1,
        }[event.key];
        if (event.key === "Escape") {
          event.preventDefault();
          cerrar(true);
        } else if (destino !== undefined) {
          event.preventDefault();
          opciones[destino].focus();
        }
      }, { signal });
      document.addEventListener("pointerdown", event => {
        if (!this.contains(event.target)) cerrar();
      }, { signal });
      window.addEventListener("resize", () => cerrar(), { signal });
      this.addEventListener("focusout", event => {
        if (!this.contains(event.relatedTarget)) cerrar();
      }, { signal });
      cerrar();
    }
    disconnectedCallback() {
      this.eventos?.abort();
    }
  });
})();
