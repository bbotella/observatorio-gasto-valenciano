import { datos, varios } from "./archivos.js";
import {
  MEDIDAS,
  PROVINCIAS,
  porEjercicio,
  cartografia,
  escala,
  pintarValores,
  serieMunicipal,
} from "./geografia.js";
import { normal, hay, mediana, comparar, desc, unicos, dia } from "./modelo.js";
import { num, aniosDisponibles, MESES, tramoTexto } from "./fmt.js";
import {
  el,
  div,
  leve,
  fuerte,
  boton,
  selector,
  param,
  direccion,
  tabla,
  ficha,
  enlace,
  cargarEn,
  barras,
  oficial,
} from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, texto = null) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (texto != null) n.textContent = texto;
  return n;
}
export async function geografia() {
  const { municipios_mapa, eell_entidades } = await varios("municipios_mapa", "eell_entidades");
  return cartografia(municipios_mapa, eell_entidades);
}
const capitales = [
  ["12040", "Castelló", 7840, 2940],
  ["46250", "València", 7270, 6220],
  ["03014", "Alacant", 6610, 11080],
];

export function dibujo(municipios, medida, seleccionar, { mini = false, activo = null } = {}) {
  const { tono, leyenda } = escala(municipios, medida);
  const formato = MEDIDAS[medida][2];
  const marco = div("lienzo" + (mini ? " mini" : ""));
  const segmento = div(
    "escala",
    leyenda.map(([color, t]) => {
      const i = el("i");
      i.style.background = color;
      return el("span", "", i, t);
    }),
  );
  const { ancho, alto } = municipios[0];
  const superficie = svg("svg", {
    role: "img",
    "aria-label": MEDIDAS[medida][0] + " por municipio",
    preserveAspectRatio: "xMidYMid meet",
  });
  const grupo = svg("g", {
    stroke: "#fffdf7",
    "stroke-width": 13,
    "stroke-linejoin": "round",
    "fill-rule": "evenodd",
  });
  const puntero = svg("g", { "pointer-events": "none" });
  const labels = svg("g", { "pointer-events": "none" });
  let zoom = 1,
    cx = ancho / 2,
    cy = alto / 2;
  const actualizar = () => {
    const w = ancho / zoom,
      h = alto / zoom;
    cx = Math.max(w / 2, Math.min(ancho - w / 2, cx));
    cy = Math.max(h / 2, Math.min(alto - h / 2, cy));
    const borde = 120 / zoom;
    superficie.setAttribute(
      "viewBox",
      [
        cx - w / 2 - borde - (mini ? 820 : 0),
        cy - h / 2 - borde,
        w + 2 * borde + (mini ? 3300 : 0),
        h + 2 * borde,
      ].join(" "),
    );
    grupo.setAttribute("stroke-width", String(13 / Math.sqrt(zoom)));
  };
  const texto = div("globo");
  texto.hidden = true;
  const elegir = (m) => {
    puntero.replaceChildren();
    if (!m) return;
    puntero.append(
      svg("path", {
        d: m.d,
        fill: "#ef794d",
        stroke: "#76381e",
        "stroke-width": 20 / zoom,
        "fill-rule": "evenodd",
      }),
    );
    if (!mini)
      puntero.append(
        svg("circle", {
          cx: m.x,
          cy: m.y,
          r: 101 / zoom,
          fill: "#dd562f",
          stroke: "white",
          "stroke-width": 38 / zoom,
        }),
      );
  };
  const ubicar = (ev, m) => {
    const rect = marco.getBoundingClientRect();
    texto.hidden = false;
    texto.replaceChildren(fuerte(m.nombre), leve(formato(m.valor)));
    texto.style.left =
      Math.max(2, Math.min(ev.clientX - rect.left + 12, rect.width - texto.offsetWidth - 5)) + "px";
    texto.style.top = Math.max(2, ev.clientY - rect.top - texto.offsetHeight - 12) + "px";
  };
  let arrastre = null,
    movido = false;
  for (const m of municipios) {
    const path = svg("path", { d: m.d, fill: tono(m.valor), "data-ine": m.ine });
    path.onpointermove = (ev) => {
      if (!arrastre) ubicar(ev, m);
    };
    path.onpointerleave = () => {
      texto.hidden = true;
    };
    path.onclick = () => {
      if (movido) return;
      elegir(m);
      seleccionar(m);
    };
    grupo.append(path);
  }
  superficie.append(grupo, puntero, labels);
  if (mini)
    for (const [ine, n, tx, ty] of capitales) {
      const { x, y } = municipios.find((m) => m.ine === ine);
      labels.append(
        svg("path", {
          d: `M${x},${y} L${tx - 550},${ty} H${tx - 100}`,
          fill: "none",
          stroke: "#516964",
          "stroke-width": 20,
        }),
        svg("circle", { cx: x, cy: y, r: 111, fill: "#d94e25", stroke: "#fff", "stroke-width": 49 }),
        svg(
          "text",
          {
            x: tx,
            y: ty + 128,
            fill: "#23443e",
            "font-size": "384",
            "font-family": "var(--sans-serif)",
            "font-weight": "600",
          },
          n,
        ),
      );
    }
  marco.append(superficie, texto);
  actualizar();
  elegir(activo);
  if (!mini) {
    const enfocar = (m, z) => {
      zoom = Math.min(8, Math.max(1, z));
      if (m) {
        cx = m.x;
        cy = m.y;
      }
      actualizar();
      elegir(activo);
    };
    const btn = (t, label, fn) => Object.assign(boton(t, fn, "zoom"), { title: label, ariaLabel: label });
    marco.append(
      div(
        "botones-mapa",
        btn("+", "Acercar", () => enfocar(zoom === 1 ? activo : null, zoom * 2)),
        btn("−", "Alejar", () => enfocar(null, zoom / 2)),
        btn("⤢", "Ver toda la Comunitat", () => enfocar(null, 1)),
      ),
    );
    superficie.onpointerdown = (ev) => {
      movido = false;
      if (zoom <= 1) return;
      arrastre = { x: ev.clientX, y: ev.clientY, cx, cy, escala: superficie.getScreenCTM().a };
    };
    superficie.addEventListener("pointermove", (ev) => {
      if (!arrastre) return;
      const dx = ev.clientX - arrastre.x,
        dy = ev.clientY - arrastre.y;
      if (!movido && Math.hypot(dx, dy) < 4) return;
      if (!movido) superficie.setPointerCapture(ev.pointerId);
      movido = true;
      texto.hidden = true;
      cx = arrastre.cx - dx / arrastre.escala;
      cy = arrastre.cy - dy / arrastre.escala;
      actualizar();
    });
    superficie.onpointerup = superficie.onpointercancel = () => {
      arrastre = null;
    };
    const gestos = () => {
      superficie.style.touchAction = zoom > 1 ? "none" : "pan-y";
    };
    marco.addEventListener("click", gestos);
    marco.activar = (m) => {
      activo = m;
      elegir(m);
      if (zoom > 1) enfocar(m, zoom);
    };
  }
  return { marco, segmento };
}

const corte413 = (t) => (Number(t) === 0 ? "Liquidación" : "T" + t);
const etiquetaMes = (m) => MESES[m];
const preferido = (medida, valores) => {
  if (medida === "pmp") return valores.filter((m) => Number(m) % 3 === 0).at(-1) ?? valores.at(-1);
  if (medida === "saldo") return valores.find((t) => !Number(t)) ?? valores.at(-1);
  return valores.includes("General") ? "General" : valores[0];
};
export async function mapaMunicipal() {
  const municipios = (await geografia()).sort((a, b) => comparar(a.nombre, b.nombre));
  const padron = porEjercicio(await datos("eell_capitulos"));
  const filtros = div("filtros"),
    zona = div("");
  const raiz = div("ogv mapa", filtros, zona);
  let carga = 0;
  let medida = Object.hasOwn(MEDIDAS, param("medida")) ? param("medida") : "gasto";
  let ine = param("ine") ?? "46250",
    anio = Number(param("anio")),
    corte = param("corte");
  const pintar = async () => {
    const [titulo, archivo, formato, descripcion, fuente] = MEDIDAS[medida];
    const version = ++carga;
    const origen = await datos(archivo);
    if (version !== carga) return [];
    const serie = serieMunicipal(medida, origen);
    const anios = aniosDisponibles(serie);
    if (!anios.includes(anio)) anio = anios[0];
    const dimension = {
      pmp: "mes",
      saldo: "trimestre",
      fcm: "linea",
      dana_estado: "linea",
      ue: "fondo",
    }[medida];
    const anual = anios.length ? serie.filter((d) => d.anio === anio) : serie;
    const opciones = dimension ? unicos(anual, dimension) : [];
    if (!opciones.map(String).includes(corte)) corte = String(preferido(medida, opciones) ?? "");
    const visibles = dimension ? anual.filter((d) => String(d[dimension]) === corte) : anual;
    const censo = anio
      ? municipios.map((m) => ({ ...m, ...(padron(anio, m.ine) ?? { poblacion: null, tramo: null }) }))
      : municipios;
    const valores = pintarValores(censo, visibles);
    let elegido = valores.find((m) => m.ine === ine) ?? valores[0];
    if (version > 1 || param("medida"))
      direccion({ medida, anio, corte: dimension ? corte : null, ine: elegido.ine });
    const actualizar = () => {
      direccion({ medida, anio, corte: dimension ? corte : null, ine });
      cargarEn(zona, pintar);
    };
    const selMedida = selector(
      "Indicador",
      Object.entries(MEDIDAS).map(([k, [t]]) => [k, t]),
      medida,
      (v) => {
        medida = v;
        anio = null;
        corte = null;
        actualizar();
      },
    );
    const controles = [selMedida];
    if (anios.length)
      controles.push(
        selector("Ejercicio", anios, anio, (v) => {
          anio = Number(v);
          actualizar();
        }),
      );
    if (dimension)
      controles.push(
        selector(
          { mes: "Mes", trimestre: "Corte", linea: "Línea", fondo: "Fondo" }[dimension],
          opciones.map((x) => [
            x,
            dimension === "mes" ? etiquetaMes(x) : dimension === "trimestre" ? corte413(x) : x,
          ]),
          corte,
          (v) => {
            corte = v;
            actualizar();
          },
        ),
      );
    const selMun = selector(
      "Municipio",
      valores.map((m) => [m.ine, m.nombre]),
      elegido.ine,
      (v) => seleccionar(valores.find((m) => m.ine === v)),
    );
    controles.push(selMun);
    filtros.replaceChildren(...controles);
    const fichaMapa = div("lectura");
    fichaMapa.setAttribute("aria-live", "polite");
    function seleccionar(m) {
      elegido = m;
      ine = m.ine;
      selMun.controlInput.value = ine;
      direccion({ ine });
      mapa.marco.activar(m);
      lectura();
    }
    const mapa = dibujo(valores, medida, seleccionar, { activo: elegido });
    const conValor = valores.filter((m) => hay(m.valor));
    const ord = [...conValor].sort(desc("valor"));
    function lectura() {
      const m = elegido;
      const comparables = conValor.filter((p) => m.tramo && p.tramo === m.tramo && p.ine !== m.ine);
      const ref = mediana(comparables.map((p) => p.valor));
      const historial = serie
        .filter((f) => f.ine === m.ine && (!dimension || String(f[dimension]) === corte))
        .sort((a, b) => a.anio - b.anio);
      const cual =
        dimension === "mes" ? etiquetaMes(corte) : dimension === "trimestre" ? corte413(corte) : corte;
      const cab = el("div", "categoria", PROVINCIAS[m.provincia] + " · " + m.comarca);
      const instante = medida === "infodana" ? dia(serie[0]?.corte) : [cual, anio].filter(Boolean).join(" ");
      fichaMapa.replaceChildren(
        cab,
        el("h2", "", m.nombre),
        div("detalle", titulo + (instante ? " · " + instante : "")),
        div("grande", formato(m.valor)),
      );
      if (medida !== "riesgo" && comparables.length >= 5)
        fichaMapa.append(
          leve(
            `Mediana de otros ${num(comparables.length)} municipios de ${tramoTexto(m.tramo)} · ${formato(ref)}`,
          ),
        );
      if (historial.length > 1 && medida !== "riesgo")
        fichaMapa.append(barras(historial, "anio", "valor", formato));
      else fichaMapa.append(el("p", "detalle", descripcion));
      fichaMapa.append(enlace("./entidad?ine=" + ine, "Ver ficha municipal →", "boton"));
      if (medida === "ue")
        fichaMapa.append(
          enlace(
            "./europa?vista=territorio&ine=" + ine + "&fondo=" + encodeURIComponent(corte),
            "Contrastar las ubicaciones →",
          ),
        );
      if (medida === "feder" && hay(m.valor))
        fichaMapa.append(enlace("./europa?ine=" + ine, "Ver las operaciones FEDER →"));
      if (medida === "fcm") {
        const pago = visibles.find((r) => r.ine === ine);
        if (pago?.bdns)
          fichaMapa.append(
            enlace("./fondos?ine=" + ine + "&bdns=" + pago.bdns + "#asignacion", "Seguir la transferencia →"),
          );
        else if (pago) fichaMapa.append(oficial(pago.url, "Resolución " + pago.signatura));
        fichaMapa.append(enlace("./fondos?vista=historico&ine=" + ine, "Histórico del Fondo →"));
      }
      if (medida === "dana_estado" && hay(m.valor))
        fichaMapa.append(
          enlace(
            "./inversiones?" +
              new URLSearchParams({
                plan: "dana",
                fase: "concesiones",
                ine,
                anioAyuda: anio,
                linea: corte,
              }),
            "Ver las concesiones de esta línea →",
          ),
        );
      if (["infodana", "reconstruccion"].includes(medida))
        fichaMapa.append(enlace("./inversiones?plan=dana&ine=" + ine, "Desglose de la DANA →"));
    }
    lectura();
    const tablaDatos = [...ord, ...valores.filter((m) => !hay(m.valor))].map((m) => ({
      ...m,
      prov: PROVINCIAS[m.provincia],
    }));
    const fuenteActual = (await datos("estado")).fuentes.find((f) => f.id === fuente);
    const edicion = fuenteActual?.ediciones?.find(
      (e) =>
        e.anio === Number(anio) && e.tipo === (medida === "presupuesto" ? "Presupuestos" : "Liquidaciones"),
    );
    return [
      div(
        "entre",
        el(
          "span",
          "detalle",
          `${num(conValor.length)} de ${num(municipios.length)} municipios con cifra`,
          edicion?.avance ? " · Avance provisional de " + dia(edicion.avance) : "",
        ),
        fuenteActual ? oficial(fuenteActual.url, fuenteActual.organismo) : "",
      ),
      div("visor", div("mapa-grande", mapa.marco, mapa.segmento), fichaMapa),
      el(
        "p",
        "detalle",
        descripcion,
        " Los grupos de color se calculan con los valores disponibles en cada corte. La tabla permite consultar todos los municipios con el teclado.",
      ),
      el("h2", "", "Comparar municipios"),
      tabla(
        tablaDatos,
        [
          ["nombre", "Municipio", (v, r) => ficha(r.ine, v)],
          ["comarca", "Comarca"],
          ["prov", "Provincia"],
          ["valor", titulo, formato, "derecha"],
          ["poblacion", "Población de referencia", num, "derecha"],
        ],
        {
          nombre: [titulo, anio, corte].filter(Boolean).join(" "),
          limite: 12,
          extra: [["ine", "Código INE"]],
          placeholder: "Municipio, provincia o comarca",
        },
      ),
    ];
  };
  await cargarEn(zona, pintar);
  return raiz;
}

export function avanceMapa({ municipios, anio, avance, con_datos }) {
  const { marco } = dibujo(municipios, "gasto", (m) => location.assign("./entidad?ine=" + m.ine), {
    mini: true,
  });
  const titulo = div(
    "rotulo-mapa",
    div("categoria", "Gasto por habitante"),
    el("span", "", (avance ? "Avance " : "Liquidación ") + anio),
    el("span", "", num(con_datos) + " de " + num(municipios.length)),
  );
  const gradiente = div("gradiente", el("span", "", "Menos"), el("i"), el("span", "", "Más"));
  return div("ogv avance-mapa", marco, titulo, gradiente, enlace("./mapa", "Explorar mapa ↗", "abrir-mapa"));
}
