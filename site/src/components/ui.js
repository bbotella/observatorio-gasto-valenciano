import { num, aniosDisponibles } from "./fmt.js";
import { normal, comparar, csv, hay, unicos } from "./modelo.js";

// Ningún valor descargado se interpreta como HTML ni como URL de script.
export function el(tag, clase, ...hijos) {
  const nodo = document.createElement(tag);
  if (clase) nodo.className = clase;
  for (const hijo of hijos.flat()) if (hijo != null && hijo !== false) nodo.append(hijo);
  return nodo;
}
export const div = (clase, ...h) => el("div", clase, ...h);
export const p = (...h) => el("p", "", ...h);
export const nota = (...h) => div("apunte", ...h);
export const alerta = (...h) => div("apunte cuidado", ...h);
export const leve = (...h) => el("small", "", ...h);
export const fuerte = (...h) => el("strong", "", ...h);
export const h2 = (texto, id) => Object.assign(el("h2", "", texto), id ? { id } : {});
export const panel = (titulo, ...contenido) => div("panel", titulo && el("h3", "", titulo), ...contenido);
export const badge = (texto, tipo = "") => el("span", "estado " + tipo, texto);
export const vacio = (texto = "No hay registros con estos filtros.") => div("vacio", texto);
export const cargando = (mensaje = "Cargando datos…") =>
  Object.assign(div("pendiente", mensaje), { role: "status" });
export function enlace(url, texto, clase = "") {
  if (!url || !/^(?:https?:\/\/|\.\/|#|\?)/i.test(url)) return el("span", "", "—");
  const a = el("a", clase, texto);
  a.href = url;
  if (/^https?:/i.test(url)) {
    a.rel = "noopener noreferrer";
    a.target = "_blank";
  }
  return a;
}
export const oficial = (url, etiqueta = "Fuente") => enlace(url, etiqueta + " ↗");
export const links = (...items) => div("enlaces", ...items.map(([url, t]) => enlace(url, t)));
export const ficha = (ine, nombre) =>
  ine ? enlace("./entidad?ine=" + encodeURIComponent(ine), nombre ?? ine) : (nombre ?? "—");
export const receptor = (nif, nombre) =>
  nif ? enlace("./explorar?nif=" + encodeURIComponent(nif), nombre ?? nif) : "—";
export function adjudicatario(nif, nombre, registro, anio, ambito) {
  const filtro = new URLSearchParams({ nif, fuente: registro });
  if (anio) filtro.set("anio", anio);
  if (ambito && registro === "PLACSP") filtro.set("ambito", ambito);
  return enlace("./explorar?" + filtro, nombre || nif);
}
export function urlReparto(registro, anio) {
  const filtro = new URLSearchParams({ fuente: "gva" });
  if (anio) filtro.set("anio", anio);
  if (registro) filtro.set("registro", registro);
  return "./contratos?" + filtro + "#reparto-regcon";
}
export const convocatoria = (ref) =>
  /^\d+$/.test(ref)
    ? oficial("https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/" + ref, ref)
    : ref || "—";
export const contrato = (token, ref) =>
  token && /^[\w+%/=-]+$/.test(token)
    ? oficial(
        "https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=" + token,
        ref || "Ficha",
      )
    : ref || "—";
export const indicadores = (...items) =>
  div(
    "indicadores",
    items
      .filter(Boolean)
      .map(([k, v, s]) => div("dato", div("etiqueta", k), el("span", "valor", v ?? "—"), s && leve(s))),
  );
export function boton(texto, accion, clase = "boton suave") {
  const b = el("button", clase, texto);
  b.type = "button";
  b.onclick = accion;
  return b;
}
export const param = (k) => new URL(location.href).searchParams.get(k);
export function direccion(cambios) {
  const u = new URL(location.href);
  for (const [k, v] of Object.entries(cambios)) {
    if (v == null || v === "") u.searchParams.delete(k);
    else u.searchParams.set(k, v);
  }
  history.replaceState(null, "", u);
}
export function selector(titulo, opciones, inicial, cambio) {
  const s = el("select", "");
  s.setAttribute("aria-label", titulo);
  for (const opt of opciones) {
    const [v, t] = Array.isArray(opt) ? opt : [opt, opt];
    s.add(new Option(String(t), String(v)));
  }
  if ([...s.options].some((o) => o.value === String(inicial))) s.value = String(inicial);
  s.onchange = () => cambio(s.value);
  const label = el("label", "campo", titulo, s);
  label.controlInput = s;
  return label;
}
export function buscador(placeholder, evento, valor = "") {
  const input = el("input");
  input.type = "search";
  input.placeholder = placeholder;
  input.setAttribute("aria-label", placeholder);
  input.value = valor;
  input.oninput = () => evento(input.value);
  return input;
}
export function pestanas(items, inicial, elegir) {
  const nav = div("pestanas");
  nav.setAttribute("role", "group");
  const marcar = (valor) =>
    [...nav.children].forEach((b) => b.setAttribute("aria-pressed", String(b.value === String(valor))));
  for (const item of items) {
    const [valor, texto] = Array.isArray(item) ? item : [item, item];
    const b = boton(
      texto,
      () => {
        marcar(valor);
        elegir(valor);
      },
      "",
    );
    b.value = valor;
    nav.append(b);
  }
  marcar(inicial);
  return nav;
}

// Para consultas arbitrarias con años y dimensiones que dependen de la fuente elegida.
export function consulta(datos, campos, pintar, opciones = {}) {
  const filtros = div("filtros"),
    resultado = div("resultados");
  const contenedor = div("ogv consulta", filtros, resultado);
  const valores = {};
  const dibujar = (actualizar = false) => {
    let visibles = datos;
    const cambios = {};
    const controles = [];
    for (const [campo, titulo, config = {}] of campos) {
      const todos = config.todos ?? "Todos";
      const lista = campo === "anio" ? aniosDisponibles(visibles) : unicos(visibles, campo);
      let valor = valores[campo] ?? (!actualizar && config.url ? param(config.url) : null) ?? config.valor;
      const ultimo = campo === "anio" ? lista[0] : lista.at(-1);
      if (valor === "ultimo") valor = ultimo;
      if (!lista.some((v) => String(v) === String(valor))) {
        valor = config.obligatorio ? (config.valor === "ultimo" ? ultimo : lista[0]) : "";
      }
      valores[campo] = valor == null ? "" : String(valor);
      // Al cambiar de serie, un ejercicio o centro anterior puede haber dejado de existir.
      // Solo guardar la selección válida que está viendo el usuario.
      if (config.url && actualizar)
        cambios[config.url] =
          valores[campo] || (config.valor === "ultimo" && !config.obligatorio ? "todos" : "");
      if (config.omitirVacio && !lista.length) continue;
      const opciones = lista.map((v) => [v, config.formato ? config.formato(v, visibles) : v]);
      if (!config.obligatorio) opciones.unshift(["", todos]);
      const control = selector(titulo, opciones, valor, (v) => {
        valores[campo] = v;
        if (config.reiniciar) for (const siguiente of config.reiniciar) delete valores[siguiente];
        dibujar(true);
        filtros.children[controles.indexOf(control)]?.controlInput.focus({ preventScroll: true });
      });
      controles.push(control);
      if (valores[campo] !== "") visibles = visibles.filter((r) => String(r[campo]) === valores[campo]);
    }
    if (Object.keys(cambios).length) direccion(cambios);
    filtros.replaceChildren(...controles);
    const contenido = pintar(visibles, valores);
    resultado.replaceChildren(...(Array.isArray(contenido) ? contenido : [contenido]).filter(Boolean));
  };
  if (opciones.titulo) contenedor.prepend(el("h3", "", opciones.titulo));
  dibujar();
  return contenedor;
}

export function descargarCsv(filas, cols, nombre) {
  const enlace = el("a");
  enlace.href = URL.createObjectURL(new Blob([csv(filas, cols)], { type: "text/csv;charset=utf-8" }));
  enlace.download = normal(nombre).replaceAll(" ", "-") + ".csv";
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 1500);
}

/** Columnas [campo, encabezado, formato(valor, fila), clase]. Filtra antes de paginar. */
export function tabla(
  datos,
  cols,
  {
    nombre = "Resultados",
    limite = 10,
    buscar = true,
    descarga = true,
    orden,
    placeholder,
    extra = [],
    mensaje,
  } = {},
) {
  if (!datos.length) return vacio(mensaje);
  const raiz = div("tabla");
  const total = el("span", "", "");
  total.setAttribute("aria-live", "polite");
  const tabla = el("table"),
    cab = el("tr"),
    cuerpo = el("tbody");
  tabla.setAttribute("aria-label", nombre);
  tabla.append(el("thead", "", cab), cuerpo);
  const marco = div("marco", tabla);
  marco.setAttribute("role", "region");
  marco.setAttribute("aria-label", nombre);
  marco.tabIndex = 0;
  let pagina = 0,
    texto = "",
    clave = orden?.[0],
    signo = orden?.[1] ?? 1,
    filtrados = datos;
  const paginas = div("paginas"),
    herramientas = div("herramientas");
  const btnCsv = boton("Descargar CSV", () => descargarCsv(filtrados, [...cols, ...extra], nombre));
  const filtro = buscador(placeholder || "Filtrar en la tabla…", (v) => {
    texto = normal(v);
    pagina = 0;
    actualizar();
  });
  if (buscar) herramientas.append(filtro);
  herramientas.append(total);
  if (descarga) herramientas.append(btnCsv);
  const encabezados = cols.map(([k, t, , clase]) => {
    const cel = el("th", clase);
    cel.scope = "col";
    const b = boton(
      t,
      () => {
        signo =
          k === clave
            ? -signo
            : datos.find((f) => f[k] != null) && typeof datos.find((f) => f[k] != null)[k] === "number"
              ? -1
              : 1;
        clave = k;
        pagina = 0;
        actualizar();
      },
      "",
    );
    b.title = "Ordenar por " + t;
    cel.append(b);
    cab.append(cel);
    return { k, t, cel, b };
  });
  const ordenar = selector(
    "Ordenar por",
    [["", "Orden inicial"], ...cols.map(([k, t]) => [k, t])],
    clave ?? "",
    (k) => {
      if (k) encabezados.find((c) => c.k === k)?.b.click();
      else {
        clave = orden?.[0];
        signo = orden?.[1] ?? 1;
        pagina = 0;
        actualizar();
      }
    },
  );
  const sentido = boton("Cambiar orden", () => {
    signo = -signo;
    pagina = 0;
    actualizar();
  });
  const formato = boton("Tabla", () => {
    const horizontal = raiz.classList.toggle("horizontal-movil");
    formato.textContent = horizontal ? "Fichas" : "Tabla";
    formato.setAttribute("aria-label", horizontal ? "Ver como fichas" : "Ver como tabla");
  });
  formato.setAttribute("aria-label", "Ver como tabla");
  const movil = div("orden-movil", ordenar, sentido, formato);
  const principales = new Set([0, 1]);
  const importe = cols.findIndex(
    ([k, , f, c], i) =>
      i > 1 &&
      c === "derecha" &&
      /eur|import|suma|total|valor|pagad|anexo|oblig|efectivo|previsi|financ|inversion|ayuda|equival|subvencion|inicio|concedid|adjudicado|coste|previsto|estimad|dotaci|nominal|placsp|saldo|dias|local|nominativas|definitivo/i.test(
        k,
      ),
  );
  principales.add(importe < 0 ? 2 : importe);
  if (cols.length <= 4) principales.add(3);
  const pintar = () => {
    cuerpo.replaceChildren();
    const ini = pagina * limite;
    for (const f of filtrados.slice(ini, ini + limite)) {
      const linea = el("tr");
      for (const [i, [k, t, formato, clase]] of cols.entries()) {
        const v = formato ? formato(f[k], f) : f[k];
        const celda = el(
          "td",
          clase,
          el("span", "rotulo-movil", t),
          v == null || v === "" ? "—" : String(v) === v || v instanceof Node ? v : String(v),
        );
        if (!principales.has(i)) celda.classList.add("opcional-movil");
        linea.append(celda);
      }
      if (cols.length > principales.size) {
        const detalle = boton(
          "Ver todos los campos",
          () => {
            const abierto = linea.classList.toggle("abierta");
            detalle.textContent = abierto ? "Ver menos" : "Ver todos los campos";
            detalle.setAttribute("aria-expanded", String(abierto));
          },
          "mas-campos",
        );
        detalle.setAttribute("aria-expanded", "false");
        linea.append(el("td", "accion-movil", detalle));
      }
      cuerpo.append(linea);
    }
    if (!filtrados.length)
      cuerpo.append(el("tr", "", Object.assign(el("td", "", vacio()), { colSpan: cols.length })));
    const n = Math.ceil(filtrados.length / limite);
    paginas.replaceChildren();
    if (n > 1) {
      const anterior = boton("← Anterior", () => {
        pagina--;
        pintar();
      });
      const siguiente = boton("Siguiente →", () => {
        pagina++;
        pintar();
      });
      anterior.disabled = pagina === 0;
      siguiente.disabled = pagina === n - 1;
      paginas.append(
        el(
          "span",
          "",
          `${num(ini + 1)}–${num(Math.min(ini + limite, filtrados.length))} de ${num(filtrados.length)}`,
        ),
        div("", anterior, siguiente),
      );
    }
  };
  const actualizar = () => {
    const tokens = texto.split(" ");
    filtrados = texto
      ? datos.filter((f) => {
          const v = normal([...cols, ...extra].map(([k]) => f[k]).join(" "));
          return tokens.every((t) => v.includes(t));
        })
      : datos;
    if (clave)
      filtrados = [...filtrados].sort((a, b) => {
        const x = a[clave],
          y = b[clave];
        if (x == null || y == null) return Number(x == null) - Number(y == null);
        return signo * (typeof x === "number" && typeof y === "number" ? x - y : comparar(x, y));
      });
    for (const { k, t, cel, b } of encabezados) {
      b.textContent = t + (k === clave ? (signo < 0 ? " ↓" : " ↑") : "");
      cel.setAttribute("aria-sort", k === clave ? (signo < 0 ? "descending" : "ascending") : "none");
    }
    total.textContent = num(filtrados.length) + (filtrados.length === 1 ? " resultado" : " resultados");
    ordenar.controlInput.value = clave ?? "";
    sentido.textContent = signo < 0 ? "↓" : "↑";
    sentido.title = signo < 0 ? "Descendente · cambiar a ascendente" : "Ascendente · cambiar a descendente";
    sentido.setAttribute("aria-label", sentido.title);
    sentido.disabled = !clave;
    btnCsv.disabled = !filtrados.length;
    pintar();
  };
  raiz.append(herramientas, movil, marco, paginas);
  actualizar();
  return raiz;
}

export function barras(filas, campo, valor, formato, referencia) {
  const max = Math.max(1, ...filas.map((f) => Math.max(Math.abs(f[valor] ?? 0), f[referencia] ?? 0)));
  if (!filas.length || !filas.some((f) => hay(f[valor]))) return vacio("Sin cifras en este periodo.");
  return div(
    "barras",
    filas.map((f) => {
      const linea = div("linea");
      const i = el("i", f[valor] < 0 ? "negativo" : "");
      i.style.width = (100 * Math.abs(f[valor] ?? 0)) / max + "%";
      linea.append(i);
      if (referencia && hay(f[referencia])) {
        const b = el("b");
        b.style.left = (100 * f[referencia]) / max + "%";
        linea.title = "Mediana de referencia · " + formato(f[referencia]);
        linea.append(b);
      }
      return div(
        "barra",
        el("span", "", typeof campo === "function" ? campo(f) : String(f[campo])),
        linea,
        fuerte(formato(f[valor])),
      );
    }),
  );
}

export async function cargarEn(destino, fn) {
  const espera = cargando();
  destino.replaceChildren(espera);
  try {
    const contenido = await fn();
    if (destino.contains(espera))
      destino.replaceChildren(...(Array.isArray(contenido) ? contenido : [contenido]).filter(Boolean));
  } catch (e) {
    if (destino.contains(espera))
      destino.replaceChildren(
        alerta(
          "No se han podido leer los datos. ",
          boton("Reintentar", () => cargarEn(destino, fn)),
        ),
      );
    console.error(e);
  }
  return destino;
}
