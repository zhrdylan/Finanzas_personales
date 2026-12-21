/** El módulo UMD local registra Chart en globalThis y comparte la descarga. */
export function cargarChart() {
  return import("../../../vendor/chart.umd.js");
}

/**
 * Gráficos del panel con Chart.js (servido localmente, sin CDN).
 * Encapsula la construcción y destrucción de los gráficos.
 */

/** CSS controla la paleta de los canvas igual que la de sus leyendas. */
function aplicarPaleta({ type, data, options }) {
  const estilos = getComputedStyle(document.documentElement);
  const color = nombre => estilos.getPropertyValue("--" + nombre).trim();
  options.plugins.tooltip.backgroundColor = color("grafico-tooltip");
  if (type === "doughnut") {
    // Los segmentos conservan los colores elegidos para cada categoría.
    data.datasets[0].borderColor = color("color-superficie");
    return;
  }
  for (const eje of [options.scales.x, options.scales.y]) {
    eje.ticks.color = color("color-texto-suave");
  }
  options.scales.y.grid.color = color("grafico-grilla");
  const colores = data.datasets.length === 1 ? ["color-menta"] : ["color-primario", "color-rojo"];
  data.datasets.forEach((serie, indice) => {
    serie.borderColor = serie.pointBackgroundColor = color(colores[indice]);
  });
}

function crearGrafico(canvas, config) {
  aplicarPaleta(config);
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    config.options.animation = false;
  }
  return new Chart(canvas, config);
}

window.addEventListener("flux:tema", () => {
  if (!globalThis.Chart) return;
  for (const canvas of document.querySelectorAll("canvas")) {
    const grafico = Chart.getChart(canvas);
    if (!grafico) continue;
    aplicarPaleta(grafico.config);
    grafico.update("none");
  }
});

/** Opciones comunes: sin animaciones excesivas, tooltip formateado. */
function opcionesBase(formateador) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        padding: 10,
        cornerRadius: 10,
        callbacks: {
          label: (ctx) => ` ${formateador(ctx.parsed)}`,
        },
      },
    },
  };
}

/** Gráfico de dona: gastos por categoría. */
export function crearDona(canvas, datos, formateador) {
  return crearGrafico(canvas, {
    type: "doughnut",
    data: {
      labels: datos.map((d) => d.nombre),
      datasets: [{
        data: datos.map((d) => Number(d.total)),
        backgroundColor: datos.map((d) => d.color),
        borderWidth: 2,
        hoverOffset: 6,
        cutout: "72%",
      }],
    },
    options: {
      ...opcionesBase(formateador),
      onClick: (_evt, elementos) => {
        // foco accesible: nada que hacer, tooltip nativo
      },
    },
  });
}

/** Gráfico de línea: ingresos vs gastos (6 meses). */
export function crearLinea(canvas, evolucion, formateador) {
  return crearGrafico(canvas, {
    type: "line",
    data: {
      labels: evolucion.meses,
      datasets: [
        {
          label: "Ingresos",
          data: evolucion.ingresos.map(Number),
          backgroundColor: "rgba(81, 217, 254, 0.12)",
          fill: true,
          tension: 0.4,
          borderWidth: 3,
          pointRadius: 3,
        },
        {
          label: "Gastos",
          data: evolucion.gastos.map(Number),
          borderDash: [6, 6],
          fill: false,
          tension: 0.4,
          borderWidth: 2.5,
          pointRadius: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          padding: 10,
          cornerRadius: 10,
          callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${formateador(ctx.parsed.y)}` },
        },
      },
      scales: {
        y: {
          grid: {},
          ticks: { callback: (v) => formateador(v), font: { size: 11 } },
        },
        x: { ticks: { font: { size: 11 } }, grid: { display: false } },
      },
    },
  });
}

/** Gráfico de línea: ahorro mensual (%). */
export function crearLineaPorcentaje(canvas, etiquetas, valores) {
  return crearGrafico(canvas, {
    type: "line",
    data: {
      labels: etiquetas,
      datasets: [{
        label: "Ahorro",
        data: valores,
        backgroundColor: "rgba(85, 221, 172, 0.25)",
        fill: true,
        tension: 0.4,
        borderWidth: 3,
        pointRadius: 3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          padding: 10,
          cornerRadius: 10,
          callbacks: { label: (ctx) => ` ${ctx.parsed.y.toFixed(1)}%` },
        },
      },
      scales: {
        y: {
          grid: {},
          ticks: { callback: (v) => `${v}%`, font: { size: 11 } },
        },
        x: { ticks: { font: { size: 11 } }, grid: { display: false } },
      },
    },
  });
}

/** Destruye un gráfico de forma segura. */
export function destruir(grafico) {
  grafico?.destroy?.();
}
