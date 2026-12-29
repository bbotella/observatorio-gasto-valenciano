import { num, meur } from "./fmt.js";
import { varios } from "./archivos.js";
import { suma, dia, dinero, porcentaje, unicos, agrupar, desc, comparar } from "./modelo.js";
import {
  div,
  el,
  h2,
  leve,
  consulta,
  tabla,
  ficha,
  indicadores,
  oficial,
  nota,
  enlace,
  badge,
  param,
  direccion,
  selector,
  pestanas,
  barras,
  panel,
  vacio,
} from "./ui.js";
import { concesiones, actos, proyectos } from "./dana.js";
import { fuente } from "./estado.js";

const local = [
  "entidad",
  "Entidad",
  (nombre, r) => ficha(r.ine?.startsWith("DIP") ? null : r.ine, nombre),
  "ancha",
];
const anexo = ["pagina", "Documento", (v, r) => oficial(r.url + "#page=" + v, "Pág. " + v)];
const columnas = [
  ["ine", "Código INE"],
  ["url", "Documento"],
];

function pla(filas) {
  const v = filas.map((r) => ({
    ...r,
    estado: r.desestimacion
      ? "Renuncia o desestimación"
      : r.adjudicado > 0
        ? "Con adjudicación declarada"
        : "Sin importe adjudicado",
  }));
  return div(
    "",
    h2("Pla Obert · València"),
    leve(
      "Importes a contabilizar y de adjudicación según la Diputació. Una adjudicación puede incluir la aportación local. Las renuncias se conservan para consulta y se excluyen de los importes destacados.",
    ),
    consulta(
      v,
      [
        ["tipo", "Tipo de entidad"],
        ["estado", "Situación", { todos: "Todas" }],
      ],
      (r) => {
        const incluidas = r.filter((d) => !d.desestimacion);
        return [
          indicadores(
            ["Expedientes", num(r.length), num(unicos(r, "entidad").length) + " entidades"],
            ["A contabilizar", meur(suma(incluidas, "contabilizar"))],
            ["Adjudicado", meur(suma(incluidas, "adjudicado"))],
            ["Renuncias o desestimaciones", num(r.length - incluidas.length)],
          ),
          tabla(
            r,
            [
              local,
              ["expediente", "Expediente"],
              ["proyecto", "Actuación", null, "ancha"],
              [
                "estado",
                "Situación",
                (s, d) => badge(s, d.desestimacion ? "aviso" : d.adjudicado > 0 ? "" : "neutro"),
              ],
              ["contabilizar", "A contabilizar", dinero, "derecha"],
              ["adjudicado", "Adjudicado", dinero, "derecha"],
              ["financiacion", "Financiación", porcentaje, "derecha"],
            ],
            {
              nombre: "Pla Obert",
              orden: ["contabilizar", -1],
              extra: [
                ["ine", "INE"],
                ["desestimacion", "Desestimación"],
              ],
              placeholder: "Localidad, expediente u obra…",
            },
          ),
        ];
      },
    ),
  );
}

function contrastePlanifica(filas) {
  if (!filas.length) return vacio("Sin asignaciones ni concesiones para este municipio.");
  const pendientes = filas.filter((r) => r.diferencia !== 0).length;
  return div(
    "",
    el("h3", "", "Aportación provincial y concesiones · " + filas[0].periodo),
    leve(
      "Se compara la asignación del anexo y su ampliación con las concesiones de la BDNS por NIF. La diferencia es la suma de las concesiones menos la asignación. Una modificación puede dejar varias referencias para una obra. No acredita pagos ni gasto adicional.",
    ),
    div(
      "enlaces",
      oficial(
        "https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?vpd=GE&numeroConvocatoria=" +
          filas[0].referencia +
          "&pageSize=600&page=0",
        "BDNS " + filas[0].referencia + " · JSON",
      ),
      enlace(
        "./estado?editorDoc=" + encodeURIComponent("Diputación de Alicante · BDNS") + "#documentos",
        "Anexos y resoluciones →",
      ),
    ),
    indicadores(
      ["Entidades", num(filas.length)],
      ["Concesiones", num(suma(filas, "concesiones"))],
      ["Mismo importe", num(filas.length - pendientes)],
      ["Diferencia o sin cruce", num(pendientes)],
    ),
    consulta(
      filas.toSorted((a, b) => Math.abs(b.diferencia ?? 0) - Math.abs(a.diferencia ?? 0)),
      [["situacion", "Resultado", { url: "resultadoPlan", todos: "Todos los resultados" }]],
      (r) =>
        tabla(
          r,
          [
            local,
            [
              "situacion",
              "Resultado",
              (v, d) => badge(v, d.diferencia === 0 || v === "Revisión documentada" ? "" : "aviso"),
            ],
            ["asignacion", "Asignación", dinero, "derecha"],
            ["bdns", "BDNS", dinero, "derecha"],
            ["diferencia", "Diferencia", dinero, "derecha"],
            [
              "nota",
              "Qué explica el documento",
              (v, d) => (v ? div("", v, " ", oficial(d.url, "Ver documento")) : "—"),
              "ancha",
            ],
            ["detalle", "Concesiones", null, "ancha"],
          ],
          {
            nombre: "Planifica · contraste con la BDNS",
            placeholder: "Entidad, NIF o código de concesión…",
            extra: [
              ...columnas,
              ["nif", "NIF"],
              ["codigos", "Códigos BDNS"],
              ["periodo", "Plan"],
              ["referencia", "Convocatoria"],
              ["origen", "Anexo"],
            ],
          },
        ),
    ),
  );
}

function planifica(inicial, altas, ajustes, contraste) {
  const f = [
    ...inicial.map((r) => ({ ...r, origen: "Anexo inicial" })),
    ...altas.map((r) => ({ ...r, origen: "Ampliación" })),
  ];
  const modos = [
    ["obras", "Obras aprobadas"],
    ["bdns", "Contraste con la BDNS"],
    ["ajustes", "Reajustes por anualidad"],
  ];
  const vista = modos.some(([k]) => k === param("vistaPlan")) ? param("vistaPlan") : "obras";
  const cuerpo = div("");
  const ver = (k) => {
    if (k === "bdns") cuerpo.replaceChildren(contrastePlanifica(contraste));
    else if (k === "ajustes") cuerpo.replaceChildren(reajustesPlanifica(ajustes));
    else cuerpo.replaceChildren(obrasPlanifica(f, contraste));
  };
  ver(vista);
  const menu = pestanas(modos, vista, (k) => {
    direccion({ vistaPlan: k, resultadoPlan: null });
    ver(k);
  });
  menu.setAttribute("aria-label", "Información de Planifica");
  return div("", h2("Planifica · Alicante"), menu, cuerpo);
}

function obrasPlanifica(f, contraste) {
  if (!f.length) return vacio("Sin obras en los anexos para este municipio.");
  const r = contraste.length === 1 ? contraste[0] : null;
  return div(
    "",
    leve(
      "La asignación incluye el anexo inicial y las obras nuevas de la ampliación. Las resoluciones posteriores pueden cambiar el destino o el importe. Consulta el contraste con la BDNS para ver las diferencias.",
    ),
    r?.nota ? nota(r.nota, " ", oficial(r.url, "Ver documento")) : null,
    consulta(
      f,
      [
        ["periodo", "Plan", { obligatorio: true }],
        ["origen", "Asignación", { todos: "Ambas" }],
        ["ejecucion", "Ejecución"],
      ],
      (r) => [
        indicadores(
          ["Obras", num(r.length)],
          ["Presupuesto", meur(suma(r, "total"))],
          ["Diputación", meur(suma(r, "diputacion"))],
          ["Resto", meur(suma(r, "otros"))],
        ),
        tabla(
          r,
          [
            local,
            ["obra", "N.º", num],
            ["origen", "Asignación"],
            ["proyecto", "Actuación", null, "ancha"],
            ["total", "Presupuesto", dinero, "derecha"],
            ["diputacion", "Diputación", dinero, "derecha"],
            ["otros", "Otros", dinero, "derecha"],
            ["ejecucion", "Ejecuta"],
            anexo,
          ],
          { nombre: "Planifica · obras", orden: ["total", -1], extra: columnas },
        ),
      ],
    ),
  );
}

function reajustesPlanifica(ajustes) {
  if (!ajustes.length) return vacio("Sin reajustes por anualidad en los anexos consultados.");
  return div(
    "",
    leve(
      "Las publicaciones pueden modificar varias veces la misma obra. No acumules revisiones ni las sumes al presupuesto inicial.",
    ),
    consulta(
      ajustes,
      [
        ["fecha", "Resolución", { obligatorio: true, valor: unicos(ajustes, "fecha").at(-1), formato: dia }],
        ["anio", "Anualidad"],
      ],
      (r) =>
        tabla(
          r,
          [
            local,
            ["obra", "Obra"],
            ["fecha", "Revisión", dia],
            ["anio", "Año"],
            ["diputacion", "Diputación", dinero, "derecha"],
            ["otros", "Otros", dinero, "derecha"],
            anexo,
          ],
          { nombre: "Planifica · reajustes", extra: columnas },
        ),
    ),
  );
}

function impulsa(f) {
  return div(
    "",
    h2("Impulsa · Castellón"),
    leve(
      "Cuantía máxima para cada ayuntamiento en las bases del plan. La tabla municipal excluye las mancomunidades. El máximo no acredita adjudicación, ejecución ni pago.",
    ),
    consulta(f, [["periodo", "Edición", { obligatorio: true, valor: unicos(f, "periodo").at(-1) }]], (r) => [
      indicadores(["Ayuntamientos", num(r.length)], ["Suma de máximos", meur(suma(r, "maximo"))]),
      tabla(r, [local, ["periodo", "Plan"], ["maximo", "Máximo", dinero, "derecha"], anexo], {
        nombre: "Impulsa",
        orden: ["maximo", -1],
        extra: columnas,
      }),
    ]),
  );
}

function infoDana(serie, municipios, ine) {
  const f = serie
    .filter((r) => !ine || r.adm === ine)
    .map((r) => ({ ...r, ine: r.adm, entidad: municipios.get(r.adm) ?? "Diputación de València" }));
  if (!f.length) return vacio("Este municipio no tiene un desglose propio en la capa de InfoDANA.");
  const campos = [
    ["n1", "Consorcio de Compensación de Seguros"],
    ["n2", "Infraestructuras afectadas"],
    ["n3", "Ciclo del agua y cauces"],
    ["n4", "Empresas, trabajadores y autónomos"],
    ["n5", "Atención a personas afectadas"],
    ["n6", "Agricultura"],
    ["n7", "Otras partidas (n7)"],
  ];
  const municipiosConDatos = f.filter((x) => x.adm !== "DIP46");
  return div(
    "",
    h2("InfoDANA · " + dia(f[0].corte)),
    indicadores(
      ["Inversión territorial", meur(suma(f, "inversion")), ine ? f[0].entidad : "Comunitat Valenciana"],
      !ine
        ? [
            "Municipios",
            meur(suma(municipiosConDatos, "inversion")),
            num(municipiosConDatos.length) + " registros municipales",
          ]
        : null,
      !ine
        ? [
            "Diputación",
            meur(
              suma(
                f.filter((x) => x.adm === "DIP46"),
                "inversion",
              ),
            ),
            "València",
          ]
        : null,
    ),
    nota(
      "El visor del Estado incluye indemnizaciones de seguros, fondos transferidos y actuaciones ejecutadas o en curso. El importe territorial no equivale al dinero recibido por el ayuntamiento. Puede incluir partidas de los programas del resto de esta página.",
    ),
    panel(
      "Desglose de la inversión",
      barras(
        campos.map(([k, nombre]) => ({ nombre, importe: suma(f, k) })),
        "nombre",
        "importe",
        meur,
      ),
      leve(
        "La capa contiene siete bloques que cuadran con el total. La leyenda general identifica seis. El séptimo mantiene su código de origen, n7.",
      ),
    ),
    tabla(
      f,
      [
        local,
        ["inversion", "Total", dinero, "derecha"],
        ...campos.map(([k, t]) => [k, t, dinero, "derecha"]),
      ],
      {
        nombre: "InfoDANA Comunitat Valenciana " + f[0].corte,
        orden: ["inversion", -1],
        extra: [
          ["adm", "Código"],
          ["corte", "Corte"],
        ],
        limite: 6,
        buscar: !ine,
      },
    ),
    div(
      "enlaces",
      enlace("./mapa?medida=infodana" + (ine ? "&ine=" + ine : ""), "Ver distribución en el mapa →"),
      oficial("https://infodanarecuperacion.es/visor/", "Visor del Gobierno"),
    ),
  );
}

function tributos(obras, compensaciones, ine) {
  const totales = agrupar(compensaciones, "anio", (v, anio) => ({
    anio,
    t: suma(v, "euros"),
  })).sort(desc("anio"));
  return div(
    "",
    h2("Reconstrucción y tributos locales"),
    nota(
      "La orden estatal concede ayudas para obras. Las resoluciones de Hacienda compensan beneficios fiscales en tributos locales. Las cifras representan conceptos diferentes y se presentan por separado.",
    ),
    indicadores(
      ["Municipios con asignación", num(obras.length), "Anexo inicial"],
      ["Reconstrucción", meur(suma(obras, "concesion")), "Concesión inicial para obras"],
      ...totales.map((d) => ["Compensado en " + d.anio, meur(d.t), "Resoluciones publicadas"]),
    ),
    el("h3", "", "Ayudas para reparar infraestructuras municipales"),
    leve(
      "Anexo inicial de la Orden TMD/101/2025, de 31 de enero. El importe recoge la concesión original para cada municipio, con independencia de las obras que se hayan adjudicado o terminado desde entonces.",
    ),
    tabla(obras, [local, ["ine", "INE"], ["concesion", "Concesión inicial", dinero, "derecha"]], {
      orden: ["concesion", -1],
      nombre: "Reconstrucción de infraestructuras",
      limite: 7,
    }),
    div(
      "enlaces",
      oficial("https://www.boe.es/eli/es/o/2025/01/31/tmd101", "Anexo inicial"),
      oficial("https://www.boe.es/buscar/doc.php?id=BOE-A-2026-605", "Modificación de la orden"),
      enlace(
        "./inversiones?plan=dana&fase=actos&bdns=813044" + (ine ? "&ine=" + ine : ""),
        "Contrastar la orden con la BDNS →",
      ),
      enlace("./investigaciones#dana", "Seguimiento de la DANA →"),
    ),
    el("h3", "", "Compensaciones tributarias por resolución"),
    consulta(
      compensaciones,
      [
        ["anio", "Ejercicio", { url: "anioTributo" }],
        ["resolucion", "Resolución", { todos: "Todas", formato: dia, url: "resolucion" }],
      ],
      (r) =>
        tabla(r, [local, ["resolucion", "Resolución", dia], ["euros", "Compensado", dinero, "derecha"]], {
          nombre: "Compensación de tributos",
          orden: ["resolucion", -1],
          extra: [["ine", "INE"]],
        }),
    ),
  );
}

export async function inversiones() {
  const d = await varios(
    "eell_entidades",
    "pla_obert",
    "planifica",
    "planifica_reajustes",
    "planifica_ampliacion",
    "planifica_contraste",
    "impulsa",
    "compensaciones",
    "reconstruccion",
    "infodana",
    "dana_estado",
    "dana_anexos",
    "dana_proyectos",
    "estado",
  );
  const municipios = new Map(d.eell_entidades.map((f) => [f.codigo_ine, f.nombre]));
  let ine = municipios.has(param("ine")) ? param("ine") : "";
  let seccion = param("plan");
  const detalle = div(""),
    pestana = div("");
  const planes = [
    ["pla", "Pla Obert"],
    ["planifica", "Planifica"],
    ["impulsa", "Impulsa"],
    ["dana", "DANA"],
  ];
  function preferido() {
    return { "03": "planifica", 12: "impulsa", 46: "pla" }[ine.slice(0, 2)] ?? "pla";
  }
  if (!planes.some(([k]) => k === seccion)) seccion = preferido();
  function dana(filas) {
    const modos = [
      ["visor", "InfoDANA"],
      ["concesiones", "Ayudas estatales"],
      ["actos", "Resoluciones y renuncias"],
      ["proyectos", "Proyectos provinciales"],
      ["obras", "Obras y tributos"],
    ];
    const fase = modos.some(([k]) => k === param("fase")) ? param("fase") : "visor";
    const cuerpo = div("");
    const anexos = filas("dana_anexos");
    const ver = (k) => {
      const vista = {
        visor: () => infoDana(d.infodana, municipios, ine),
        obras: () => tributos(filas("reconstruccion"), filas("compensaciones"), ine),
        concesiones: () =>
          concesiones(
            d.dana_estado.filter((r) => !ine || r.adm_bdns === ine),
            ine,
            anexos,
          ),
        actos: () => actos(anexos, municipios, ine),
        proyectos: () => proyectos(filas("dana_proyectos")),
      };
      cuerpo.replaceChildren(vista[k]());
    };
    ver(fase);
    const menu = pestanas(modos, fase, (k) => {
      direccion({
        fase: k,
        provinciaObra: null,
        estadoObra: null,
        bdns: null,
        acto: null,
        contraste: null,
        linea: null,
        anioAyuda: null,
      });
      ver(k);
    });
    menu.setAttribute("aria-label", "Información sobre la DANA");
    return div("", menu, cuerpo);
  }
  function pintar() {
    const filas = (k) =>
      d[k]
        .filter((r) => !ine || r.ine === ine)
        .map((r) => ({ ...r, entidad: municipios.get(r.ine) ?? r.entidad }));
    const fns = {
      pla: () => pla(filas("pla_obert")),
      planifica: () =>
        planifica(
          filas("planifica"),
          filas("planifica_ampliacion"),
          filas("planifica_reajustes"),
          filas("planifica_contraste"),
        ),
      impulsa: () => impulsa(filas("impulsa")),
      dana: () => dana(filas),
    };
    pestana.replaceChildren(
      pestanas(planes, seccion, (k) => {
        seccion = k;
        direccion({ plan: k });
        pintar();
      }),
    );
    const vinculos = ine
      ? div(
          "enlaces",
          ficha(ine, "Ficha de " + municipios.get(ine) + " →"),
          enlace("./fondos?ine=" + ine, "Ver también el Fondo de Cooperación →"),
        )
      : null;
    detalle.replaceChildren(...[vinculos, fns[seccion]()].filter(Boolean));
  }
  const opciones = [["", "Todas las entidades"], ...[...municipios].sort((a, b) => comparar(a[1], b[1]))];
  const sel = selector("Municipio", opciones, ine, (v) => {
    ine = v;
    if (seccion !== "dana") seccion = preferido();
    direccion({
      ine,
      plan: seccion,
      resultadoPlan: null,
      bdns: null,
      linea: null,
      anioAyuda: null,
      acto: null,
      contraste: null,
      provinciaObra: null,
      estadoObra: null,
      anioTributo: null,
      resolucion: null,
    });
    pintar();
  });
  pintar();
  return div(
    "ogv inversiones",
    div("filtros", sel),
    pestana,
    detalle,
    fuente(
      d.estado,
      "pla_obert",
      "impulsa",
      "planifica",
      "planifica_actos",
      "infodana",
      "dana_estado",
      "reconstruccion",
      "compensaciones",
    ),
  );
}
