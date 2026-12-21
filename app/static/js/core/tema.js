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
    document.querySelectorAll("flux-tema select").forEach(sincronizar);
    if (raiz.dataset.theme === tema) return;
    raiz.dataset.theme = tema;
    window.dispatchEvent(new Event("flux:tema"));
  }

  function sincronizar(select) {
    select.value = preferencia;
    select.title = "Tema: " + select.selectedOptions[0].textContent;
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
        this.querySelector("select").addEventListener("change", event => {
          preferencia = validar(event.target.value);
          aplicar();
          try {
            localStorage.setItem(clave, preferencia);
          } catch { /* No bloquear el cambio de tema si se supera la cuota. */ }
        });
      }
      sincronizar(this.querySelector("select"));
    }
  });
})();
