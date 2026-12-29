addEventListener("DOMContentLoaded", () => {
  document.documentElement.lang = "es";
  const viewport = document.querySelector('meta[name="viewport"]');
  if (viewport) viewport.content = "width=device-width, initial-scale=1";
  const input = document.querySelector("#observablehq-search input");
  if (input) {
    input.placeholder = "Buscar en los artículos";
    input.setAttribute("aria-label", input.placeholder);
  }
  const toggle = document.querySelector("#observablehq-sidebar-toggle");
  const boton = document.querySelector("#abrir-menu");
  const menu = document.querySelector("#observablehq-sidebar");
  if (toggle && menu && boton) {
    toggle.onclick = null;
    toggle.indeterminate = false;
    toggle.checked = false;
    toggle.title = "Menú de secciones";
    toggle.tabIndex = -1;
    const sincronizar = () => boton.setAttribute("aria-expanded", String(toggle.checked));
    boton.onclick = () => {
      toggle.indeterminate = false;
      toggle.checked = !toggle.checked;
      sincronizar();
      if (toggle.checked) input?.focus();
    };
    const cerrar = document.getElementById("observablehq-sidebar-close");
    if (cerrar) {
      cerrar.title = "Cerrar menú";
      cerrar.setAttribute("aria-label", cerrar.title);
    }
    toggle.addEventListener("change", sincronizar);
    addEventListener(
      "keydown",
      (event) => {
        if (event.key === "Escape" && (toggle.checked || menu.contains(document.activeElement))) {
          event.stopImmediatePropagation();
          boton.focus();
          toggle.checked = false;
          sincronizar();
        }
      },
      true,
    );
    menu.querySelectorAll("a").forEach((a) =>
      a.addEventListener("click", () => {
        toggle.checked = false;
        sincronizar();
      }),
    );
  }
  for (const a of document.querySelectorAll(".cabecera nav a")) {
    if (new URL(a.href).pathname === location.pathname) a.setAttribute("aria-current", "page");
  }
});

// Observable vuelve a crear sus tablas y gráficos cuando cambia un filtro.
// Completar la semántica solo en estos elementos, sin modificar los datos.
addEventListener("DOMContentLoaded", () => {
  const contenido = document.getElementById("observablehq-main");
  if (!contenido) return;
  const vistos = new WeakSet();
  const selector = 'form[class*="-table"], svg:has(g[aria-label])';
  function adaptar(nodo) {
    if (vistos.has(nodo)) return;
    vistos.add(nodo);
    const titulo = nodo.closest(".card")?.querySelector("h2, h3, h4")?.textContent.trim();
    if (nodo.localName === "svg") {
      if (!nodo.hasAttribute("aria-label") || nodo.getAttribute("aria-label") === "plot") {
        nodo.setAttribute("aria-label", titulo || "Gráfico");
      }
      for (const g of nodo.querySelectorAll("g[aria-label]:not([role])")) g.setAttribute("role", "group");
      return;
    }
    const tabla = nodo.querySelector("table");
    if (!tabla) return;
    nodo.tabIndex = 0;
    if (titulo) tabla.setAttribute("aria-label", titulo);
    // Inputs reserva esta columna para seleccionar filas incluso si no está habilitada.
    tabla.querySelector("thead th:first-child:empty")?.setAttribute("role", "presentation");
    const columnas = [...tabla.querySelectorAll("thead th[title]")];
    function indicarOrden() {
      for (const celda of columnas) {
        const marca = celda.firstElementChild?.textContent;
        if (marca === "▾" || marca === "▴") {
          celda.setAttribute("aria-sort", marca === "▾" ? "descending" : "ascending");
        } else celda.removeAttribute("aria-sort");
      }
    }
    indicarOrden();
    for (const [i, celda] of columnas.entries()) {
      celda.tabIndex = i === 0 ? 0 : -1;
      celda.scope = "col";
      celda.setAttribute(
        "aria-description",
        "Flechas izquierda y derecha para cambiar de columna. Intro para ordenar.",
      );
      celda.addEventListener("click", indicarOrden);
      celda.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          celda.click();
        } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
          event.preventDefault();
          const delta = event.key === "ArrowRight" ? 1 : -1;
          const siguiente = columnas[(i + delta + columnas.length) % columnas.length];
          for (const c of columnas) c.tabIndex = c === siguiente ? 0 : -1;
          siguiente.focus();
        }
      });
    }
  }
  contenido.querySelectorAll(selector).forEach(adaptar);
  new MutationObserver((cambios) => {
    for (const cambio of cambios) {
      for (const nodo of cambio.addedNodes) {
        if (nodo.nodeType !== 1) continue;
        if (nodo.matches(selector)) adaptar(nodo);
        else if (nodo.childElementCount) nodo.querySelectorAll(selector).forEach(adaptar);
      }
    }
  }).observe(contenido, { childList: true, subtree: true });
});

// Las tablas que llegan después del HTML cambian la posición de las secciones.
// Mantener el destino de un enlace directo solo mientras el lector no se mueva.
addEventListener("DOMContentLoaded", () => {
  const hash = location.hash;
  const destino = document.getElementById(hash.slice(1));
  const main = document.querySelector("main");
  if (
    !hash ||
    !destino ||
    !main?.contains(destino) ||
    performance.getEntriesByType("navigation")[0]?.type === "back_forward"
  )
    return;
  const eventos = new AbortController();
  const alturas = new ResizeObserver(() => {
    if (location.hash === hash && destino.isConnected)
      destino.scrollIntoView({ block: "start", behavior: "instant" });
  });
  const terminar = () => {
    alturas.disconnect();
    eventos.abort();
    clearTimeout(limite);
  };
  const limite = setTimeout(terminar, 10000);
  for (const evento of ["wheel", "touchstart", "pointerdown", "keydown", "hashchange", "pagehide"]) {
    addEventListener(evento, terminar, { passive: true, signal: eventos.signal });
  }
  alturas.observe(main);
});
