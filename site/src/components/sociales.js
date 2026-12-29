import { varios } from "./archivos.js";
import { num, meur, aniosDisponibles } from "./fmt.js";
import { agrupar, asc, desc, dia, dinero, hay, suma, unicos } from "./modelo.js";
import {
  div,
  leve,
  h2,
  nota,
  alerta,
  tabla,
  enlace,
  oficial,
  indicadores,
  panel,
  pestanas,
  param,
  direccion,
  consulta,
  convocatoria,
  receptor,
  links,
} from "./ui.js";
import { fuente } from "./estado.js";
import { vigente } from "./cuentasModelo.js";

const bloques = {
  A: "Atención primaria básica",
  B: "Atención primaria específica local",
  C: "Atención primaria específica de la Generalitat",
  D: "Atención secundaria",
};
const euro = (campo, nombre) => [campo, nombre, dinero, "derecha"];
const pdf = (url, pagina, titulo = "Pág.") =>
  url ? oficial(url + (pagina ? "#page=" + pagina : ""), pagina ? titulo + " " + pagina : "PDF") : null;
const original = (v, f) => (v ? pdf(v, f.pagina_es ?? f.pagina, "Ficha ·") : null);
const cambio = (v, f) => (v ? pdf(v, f.pag_cambio_es ?? f.pag_cambio, f.cambio + " ·") : null);
const nombre = ["nombre", "Entidad", (v, f) => div("", receptor(f.nif, v), leve(f.nif)), "ancha"];
const linea = ["linea", "Línea", (v, f) => div("", v, leve(bloques[f.bloque])), "ancha"];
const ciclo = [
  "inicio",
  "Periodo",
  {
    valor: "ultimo",
    obligatorio: true,
    url: "inicio",
    formato: (v, r) => v + "–" + r.find((f) => f.inicio === v).fin,
  },
];
const territorio = ["provincia", "Provincia", { todos: "Todas", url: "provincia" }];
const ente = [
  "nif",
  "Entidad",
  { todos: "Todas", url: "nif", formato: (v, r) => r.find((f) => f.nif === v).nombre + " · " + v },
];
const tipo = ["bloque", "Atención", { url: "bloque", formato: (v) => v + " · " + bloques[v] }];
const extra = [
  ["nif", "NIF"],
  ["provincia", "Provincia"],
  ["inicio", "Inicio"],
  ["fin", "Fin"],
  ["expediente", "Expediente"],
];
const base = [
  ...extra,
  ["pagina", "Página VAL"],
  ["pagina_es", "Página ES"],
  ["pag_cambio", "Página del cambio"],
  ["pag_cambio_es", "Página del cambio ES"],
];
const resumen = (v) => (hay(v) ? meur(v) : "—");
const porEntidad = (v) => num(unicos(v, "nif").length) + " entidades";
const procedencia = (r) =>
  r[0]?.ine ? links(["./cuentas?ine=" + r[0].ine, "Ver las cuentas del ayuntamiento →"]) : null;

function anuales(r) {
  const gva = suma(r, "revisado"),
    local = suma(r, "revisado_local"),
    delta = suma(r, "variacion");
  const periodo = agrupar(r, "anio", (v, anio) => ({
    anio,
    generalitat: suma(v, "generalitat"),
    variacion: suma(v, "variacion"),
    revisado: suma(v, "revisado"),
    revisado_local: suma(v, "revisado_local"),
  })).sort(asc("anio"));
  return [
    indicadores(
      ["Aportación GVA revisada", resumen(gva), dinero(gva)],
      ["Cambio neto", resumen(delta), dinero(delta)],
      ["Aportación local", resumen(local), dinero(local)],
      ["Entidades", num(unicos(r, "nif").length), num(r.length) + " líneas anuales"],
    ),
    nota(
      "El compromiso revisado incorpora las adendas, subsanaciones y extinciones descargadas. Las anualidades futuras son previsiones. Los pagos se consultan en ",
      enlace(
        "./sociales?vista=ayudas" + (unicos(r, "nif").length === 1 ? "&nif=" + r[0].nif : ""),
        "Concesiones y pagos",
      ),
      ".",
    ),
    periodo.length > 1 &&
      tabla(
        periodo,
        [
          ["anio", "Año"],
          euro("generalitat", "GVA inicial"),
          euro("variacion", "Cambio GVA"),
          euro("revisado", "GVA revisado"),
          euro("revisado_local", "Entidad local"),
        ],
        { nombre: "Financiación por año", buscar: false },
      ),
    tabla(
      [...r].sort(desc("revisado")),
      [
        nombre,
        ["anio", "Año"],
        linea,
        euro("generalitat", "GVA inicial"),
        euro("variacion", "Cambio GVA"),
        euro("revisado", "GVA revisado"),
        euro("revisado_local", "Local revisado"),
        ["url", "Contrato", original],
        ["documento", "Modificación", cambio],
      ],
      {
        nombre: "Financiación anual por bloque",
        placeholder: "Buscar entidad, NIF o expediente…",
        extra: [
          ...base,
          ["local", "Local inicial"],
          ["variacion_local", "Cambio local"],
          ["cambio", "Tipo de cambio"],
        ],
      },
    ),
    unicos(r, "nif").length === 1 && procedencia(r),
  ];
}

function cambios(r) {
  const adendas = r.filter((d) => d.cambio === "Adenda");
  return [
    indicadores(
      ["Documentos", num(unicos(r, "documento").length), porEntidad(r)],
      ["Incremento por adendas", resumen(suma(adendas, "variacion")), dinero(suma(adendas, "variacion"))],
      ["Cambio neto", resumen(suma(r, "variacion")), dinero(suma(r, "variacion"))],
    ),
    leve(
      "El detalle de servicio solo se indica cuando la adenda lo desglosa. La última columna abre el documento que modifica el acuerdo.",
    ),
    tabla(
      [...r].sort(desc("variacion")),
      [
        nombre,
        ["anio", "Año"],
        linea,
        ["cambio", "Modificación"],
        euro("anterior", "Servicio previo"),
        euro("servicio", "Servicio revisado"),
        euro("variacion", "Diferencia GVA"),
        ["url", "Contrato", original],
        ["documento", "Cambio", cambio],
      ],
      {
        nombre: "Cambios documentados de los contratos programa",
        extra: [
          ...base,
          ["pag_servicio", "Página de servicio"],
          ["servicios", "Servicios"],
          ["revisado", "GVA revisado del bloque"],
          ["variacion_local", "Cambio local"],
        ],
      },
    ),
  ];
}

function ayudas(r) {
  const bd = r.filter((f) => f.concesion);
  const completo = bd.filter((f) => f.coincide_gva);
  const distintos = bd.filter((f) => f.filas_gva === 1 && !f.coincide_gva);
  return [
    indicadores(
      ["Concesiones BDNS", num(bd.length), dinero(suma(bd, "importe"))],
      ["Mismo importe en GVA", num(completo.length), "NIF, convocatoria y fecha comunes"],
      ["Pago con importe cotejado", resumen(suma(completo, "pagado")), dinero(suma(completo, "pagado"))],
      ["Sin concesión enlazada", num(r.length - bd.length), "Bloques del ciclo"],
    ),
    nota(
      "Cada fila reúne las anualidades de una entidad y una línea del periodo completo. El importe pagado de GVA solo se incluye en el indicador si coincide el importe concedido en ambas fuentes. Se conservan por separado las cifras de cada organismo.",
    ),
    distintos.length > 0 &&
      alerta(
        distintos.map((f) =>
          div(
            "",
            f.nombre +
              " · " +
              f.linea +
              " · BDNS " +
              dinero(f.importe) +
              " y concesión GVA " +
              dinero(f.concedido_gva) +
              ". ",
            "GVA registra " + dinero(f.pagado_gva) + " en pagos. Las cuantías concedidas difieren.",
          ),
        ),
      ),
    tabla(
      [...r].sort(desc("importe")),
      [
        nombre,
        linea,
        euro("generalitat", "Ficha original"),
        euro("revisado", "GVA revisado"),
        ["bdns", "Convocatoria", convocatoria],
        [
          "importe",
          "Concesión BDNS",
          (v, f) => div("", dinero(v), f.concesion && leve(f.concesion)),
          "derecha",
        ],
        euro("concedido_gva", "Concesión GVA"),
        euro("pagado_gva", "Pago publicado por GVA"),
        ["contraste", "Cotejo"],
        ["url", "Acuerdo", (u, f) => pdf(u, f.pagina_es ?? f.pagina)],
      ],
      {
        nombre: "Concesiones y pagos de servicios sociales",
        extra: [
          ...extra,
          ["fecha", "Fecha de concesión"],
          ["concesion", "Concesión"],
          ["identificador", "Identificador GVA"],
          ["fichero_mes", "Fichero GVA"],
          ["pagado", "Pago con concesión cotejada"],
          ["coincide_gva", "Cotejo GVA"],
          ["reintegros", "Reintegros"],
          ["devoluciones", "Devoluciones"],
          ["diferencia", "BDNS menos original"],
          ["diferencia_revisado", "BDNS menos revisado"],
          ["documento", "Modificación"],
          ["pagina_es", "Página de la ficha"],
        ],
      },
    ),
    leve(
      "Cada concesión se busca por NIF, línea y periodo. Una misma entidad puede tener varias líneas. La ausencia de una concesión enlazada no determina si se ha realizado un pago.",
    ),
    unicos(r, "nif").length === 1 && procedencia(r),
  ];
}

function documentos(r) {
  return [
    indicadores(
      ["Documentos", num(r.length), porEntidad(r)],
      ["Contratos", num(r.filter((f) => f.tipo === "Contrato").length)],
      [
        "Con observaciones",
        num(r.filter((f) => f.nota).length),
        "Referencias o importes que conviene revisar",
      ],
    ),
    leve(
      "En caso de discrepancia entre la cláusula sexta y la ficha económica se conserva la ficha, que desglosa el bloque y cada anualidad. El NIF permite distinguir referencias repetidas.",
    ),
    tabla(
      [...r].sort((a, b) => Number(!!b.nota) - Number(!!a.nota) || asc("nombre")(a, b)),
      [
        nombre,
        ["provincia", "Provincia"],
        ["tipo", "Documento"],
        ["expediente", "Expediente"],
        ["nota", "Observaciones", null, "ancha"],
        ["url", "Original", (v, f) => pdf(v, f.pagina)],
        ["consulta", "Descarga", dia],
      ],
      {
        nombre: "Documentos de servicios sociales",
        extra: [
          ...extra.slice(0, 1),
          ["inicio", "Inicio"],
          ["fin", "Fin"],
          ["pagina", "Página"],
          ["paginas", "Páginas"],
          ["huella", "SHA-256"],
        ],
      },
    ),
  ];
}

export async function sociales() {
  const {
    programa_anual: a,
    programa_documentos: d,
    programa_contraste: c,
    programas_sociales: b,
    invens,
    estado,
  } = await varios(
    "programa_anual",
    "programa_documentos",
    "programa_contraste",
    "programas_sociales",
    "invens",
    "estado",
  );
  const entidades = new Map([...invens].sort(asc("anio")).map((e) => [e.nif, e]));
  const acuerdos = new Map(d.filter((f) => f.tipo === "Contrato").map((f) => [f.inicio + ":" + f.nif, f]));
  const claves = (f) => [f.inicio, f.nif, f.bloque].join(":");
  const fichas = new Map(a.map((f) => [claves(f), f]));
  const enriquecer = (f) => {
    const ref = acuerdos.get(f.inicio + ":" + f.nif),
      e = entidades.get(f.nif);
    return {
      ...f,
      nombre: e?.nombre ?? f.nif,
      ine: e?.tipo === "Ajuntament" ? e.ine : null,
      expediente: f.expediente ?? ref?.expediente,
      provincia: ref?.provincia === "Castellon" ? "Castellón" : ref?.provincia,
    };
  };
  const financiacion = a.map(enriquecer);
  const concesiones = c.map((f) => ({
    ...enriquecer(f),
    pagina_es: fichas.get(claves(f))?.pagina_es,
    pagina: fichas.get(claves(f))?.pagina,
    contraste: !f.concesion
      ? "Sin enlace BDNS"
      : f.diferencia === 0
        ? "Coincide con el original"
        : f.diferencia_revisado === 0
          ? "Coincide tras cambio"
          : "Difiere de la ficha",
    cotejo: !f.concesion
      ? "Sin enlace BDNS"
      : f.coincide_gva
        ? "Coincide"
        : f.filas_gva === 1
          ? "Difiere el importe"
          : "Sin ficha única",
  }));
  const cambiosAnuales = financiacion.filter((f) => f.cambio);
  const anual = (r) => ["anio", "Ejercicio", { url: "anio", valor: vigente(aniosDisponibles(r)) }];
  const vistas = {
    anual: [
      "Financiación anual",
      () => consulta(financiacion, [ciclo, anual(financiacion), territorio, ente, tipo], anuales),
    ],
    cambios: [
      "Cambios firmados",
      () =>
        consulta(
          cambiosAnuales,
          [ciclo, anual(cambiosAnuales), territorio, ente, ["cambio", "Modificación"], tipo],
          cambios,
        ),
    ],
    ayudas: [
      "Concesiones y pagos",
      () =>
        consulta(
          concesiones,
          [
            ciclo,
            territorio,
            ente,
            tipo,
            ["contraste", "Ficha y BDNS", { url: "contraste" }],
            ["cotejo", "BDNS y GVA", { url: "cotejo" }],
          ],
          ayudas,
        ),
    ],
    documentos: [
      "Documentos",
      () =>
        consulta(
          d.map((f) => ({ ...enriquecer(f), control: f.nota ? "Con observaciones" : "Sin observaciones" })),
          [ciclo, territorio, ente, ["tipo", "Documento"], ["control", "Revisión", { url: "control" }]],
          documentos,
        ),
    ],
  };
  const inicial = Object.hasOwn(vistas, param("vista")) ? param("vista") : "anual";
  const destino = div("", vistas[inicial][1]());
  const nav = pestanas(
    Object.entries(vistas).map(([v, [nombre]]) => [v, nombre]),
    inicial,
    (k) => {
      direccion({ vista: k });
      destino.replaceChildren(vistas[k][1]());
    },
  );
  const aFecha = estado.fuentes.find((f) => f.id === "programas_sociales");
  const usadas = new Set(c.map((f) => f.concesion).filter(Boolean));
  const sueltas = b.filter((f) => !usadas.has(f.concesion));
  return div(
    "ogv",
    nav,
    destino,
    leve(
      "Documentos consultados el " +
        dia(unicos(d, "consulta").at(-1)) +
        " · Última consulta de la BDNS el " +
        dia(aFecha?.verificado) +
        " · " +
        num(b.length) +
        " concesiones en " +
        num(unicos(b, "bdns").length) +
        " convocatorias.",
    ),
    sueltas.length > 0 &&
      panel(
        "Otras concesiones de las líneas consultadas",
        tabla(
          sueltas,
          [
            ["nif", "NIF"],
            linea,
            ["concesion", "Concesión"],
            ["bdns", "Convocatoria", convocatoria],
            euro("importe", "Concedido BDNS"),
          ],
          { nombre: "Concesiones sin ficha del periodo" },
        ),
      ),
    fuente(estado, "contratos_programa", "programas_sociales", "gva_oberta"),
  );
}
