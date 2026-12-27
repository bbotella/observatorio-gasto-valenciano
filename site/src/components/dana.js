import { num, meur } from "./fmt.js";
import { suma, dinero, dia, unicos, agrupar, desc } from "./modelo.js";
import {
  el,
  div,
  h2,
  leve,
  nota,
  alerta,
  enlace,
  oficial,
  convocatoria,
  consulta,
  tabla,
  ficha,
  indicadores,
  badge,
  vacio,
  links,
} from "./ui.js";

const consultaBdns = (r) =>
  "https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?" +
  new URLSearchParams({
    vpd: "GE",
    page: "0",
    pageSize: "5",
    numeroConvocatoria: r.bdns,
    codConcesion: r.registro,
  });
const pagina = (url, n, texto) => oficial(url + (n ? "#page=" + n : ""), texto + (n ? " · p. " + n : ""));
const registro = (v, r) =>
  v ? div("", oficial(consultaBdns(r), v), r.archivo_bdns && leve("Archivo de " + dia(r.archivo_bdns))) : "—";
const destino = (r, fase) =>
  "./inversiones?" +
  new URLSearchParams({
    plan: "dana",
    fase,
    ...(r.ine ? { ine: r.ine } : {}),
    ...(r.bdns ? { bdns: r.bdns } : {}),
  });
const enlaceMunicipio = (v, r) => (r.ine ? ficha(r.ine, v) : v);

export function resultadosDana(filas) {
  return [
    h2("Ayudas estatales por la DANA"),
    leve(
      "Concesiones del Estado a entidades locales, aparte de los órganos concedentes valencianos de la consulta ordinaria. La referencia abre el detalle. Las discrepancias de titular se mantienen separadas.",
    ),
    tabla(
      filas,
      [
        ["registro", "Referencia", (v, r) => enlace(destino(r, "concesiones"), v)],
        [
          "titular",
          "Titular en la BDNS",
          (v, r) => (r.discrepancia ? badge(v + " · pendiente", "aviso") : enlaceMunicipio(v, r)),
        ],
        ["linea", "Línea"],
        ["fecha", "Concesión", dia],
        ["importe", "Importe registrado", dinero, "derecha"],
        ["bdns", "Convocatoria", convocatoria],
      ],
      {
        nombre: "Concesiones estatales DANA",
        buscar: false,
        limite: 6,
        extra: [
          ["nif", "NIF"],
          ["discrepancia", "Atribución pendiente"],
        ],
      },
    ),
  ];
}

function pendientes(filas) {
  if (!filas.length) return null;
  return div(
    "",
    el("h3", "", "Atribución pendiente"),
    alerta(
      "El titular de la concesión en la BDNS difiere del convenio o no se ha podido confirmar. Los importes de esta tabla quedan fuera de las sumas y del mapa.",
    ),
    tabla(
      filas,
      [
        ["titular", "Titular en la BDNS"],
        ["firmante", "Entidad del convenio"],
        ["importe", "Sin atribuir", dinero, "derecha"],
        ["bdns", "Convocatoria", convocatoria],
        ["registro", "Registro", registro],
        ["convenio", "Documento", (v) => (v ? pagina(v, 1, "Convenio") : "—")],
      ],
      {
        nombre: "Atribución pendiente de comprobación",
        buscar: false,
        extra: [
          ["nif", "NIF de la BDNS"],
          ["fecha", "Concesión"],
        ],
      },
    ),
  );
}

export function concesiones(filas, ine, anexos) {
  const cotejadas = new Set(anexos.map((r) => r.bdns));
  if (!filas.length) return vacio("No consta una concesión estatal a esta entidad en las líneas revisadas.");
  return div(
    "",
    h2("Concesiones estatales a entidades locales"),
    nota(
      "La BDNS identifica como destinatarios a ayuntamientos y diputaciones. Las concesiones incluyen las obras de la Orden TMD/101. Evita sumarlas al anexo inicial o a InfoDANA. Una concesión por sí sola no acredita el pago.",
    ),
    consulta(
      filas,
      [
        ["anio", "Año de concesión", { url: "anioAyuda" }],
        ["linea", "Línea de ayuda", { url: "linea", todos: "Todas" }],
        [
          "bdns",
          "Convocatoria BDNS",
          {
            url: "bdns",
            todos: "Todas",
            formato: (v, datos) => {
              const r = datos.find((d) => d.bdns === v);
              return v + " · " + (r.firmante || r.linea);
            },
          },
        ],
      ],
      (v, valores) => {
        const atribuidas = v.filter((r) => !r.discrepancia);
        const lineas = agrupar(atribuidas, "linea", (t, linea) => ({
          linea,
          entidades: unicos(t, "adm").length,
          n: t.length,
          importe: suma(t, "importe"),
        })).sort(desc("importe"));
        const total = suma(atribuidas, "importe");
        const seleccionado = { ine, bdns: valores.bdns };
        const antiguas = atribuidas.filter((d) => d.anterior_orden);
        const linea = valores.linea || (lineas.length === 1 ? lineas[0].linea : null);
        const mapa =
          "./mapa?" +
          new URLSearchParams({
            medida: "dana_estado",
            ...(ine ? { ine } : {}),
            ...(valores.anio ? { anio: valores.anio } : {}),
            ...(linea ? { corte: linea } : {}),
          });
        return [
          pendientes(v.filter((r) => r.discrepancia)),
          atribuidas.length
            ? indicadores(
                [
                  "Concesiones",
                  num(atribuidas.length),
                  num(unicos(atribuidas, "bdns").length) + " convocatorias",
                ],
                ["Entidades", num(unicos(atribuidas, "adm").length), "Titular identificado en DIR3"],
                ["Concedido", meur(total), dinero(total)],
              )
            : null,
          div(
            "enlaces",
            atribuidas.some((r) => r.ine) && enlace(mapa, "Mapa por año y línea →"),
            atribuidas.some((r) => r.bdns === "816415") &&
              enlace(destino({}, "proyectos"), "Ver las obras provinciales →"),
            (!valores.bdns || cotejadas.has(valores.bdns)) &&
              enlace(destino(seleccionado, "actos"), "Comparar con las resoluciones →"),
          ),
          !ine && lineas.length > 1
            ? tabla(
                lineas,
                [
                  ["linea", "Línea"],
                  ["entidades", "Entidades", num, "derecha"],
                  ["n", "Concesiones", num, "derecha"],
                  ["importe", "Concedido", dinero, "derecha"],
                ],
                {
                  nombre: "Ayudas de la DANA por línea",
                  buscar: false,
                  limite: 5,
                },
              )
            : null,
          antiguas.length
            ? nota(
                "En esta selección hay ",
                num(antiguas.length),
                antiguas.length === 1
                  ? " concesión del Plan DANA Ocupación con fecha anterior a la "
                  : " concesiones del Plan DANA Ocupación con fecha anterior a la ",
                oficial("https://www.boe.es/buscar/doc.php?id=BOE-A-2025-23347", "orden de convocatoria"),
                " de ",
                dia(antiguas[0].fecha_orden),
                ". Se conserva el ejercicio del registro pendiente de aclaración. Revisa también la fecha de alta.",
              )
            : null,
          !atribuidas.length
            ? null
            : tabla(
                atribuidas,
                [
                  ["titular", "Entidad", enlaceMunicipio],
                  [
                    "linea",
                    "Línea",
                    (v, r) =>
                      div(
                        "",
                        cotejadas.has(r.bdns) ? enlace(destino(r, "actos"), v) : v,
                        r.convenio ? pagina(r.convenio, 6, "Convenio") : null,
                      ),
                    "ancha",
                  ],
                  ["importe", "Concedido", dinero, "derecha"],
                  [
                    "fecha",
                    "Concesión",
                    (v, r) => (r.anterior_orden ? div("", dia(v), leve("Anterior a la orden")) : dia(v)),
                  ],
                  ["bdns", "Convocatoria", convocatoria],
                  ["registro", "Registro", registro],
                  ["alta", "Alta en BDNS", dia],
                  ["organo", "Concedente", null, "ancha"],
                ],
                {
                  nombre: "Concesiones estatales por la DANA",
                  limite: 7,
                  orden: ["fecha", -1],
                  extra: [
                    ["nif", "NIF"],
                    ["dir3", "DIR3"],
                    ["ine", "INE"],
                    ["convenio", "Convenio"],
                    ["fecha_orden", "Orden de ocupación"],
                    ["anterior_orden", "Anterior a la orden"],
                    ["archivo_bdns", "Fecha de archivo"],
                  ],
                },
              ),
        ];
      },
    ),
  );
}

function contexto(v) {
  if (v.acto === "Recurso")
    return nota(
      "En ",
      v.titular,
      " el recurso añade ",
      dinero(v.final - v.inicial),
      " a la cuantía de la resolución inicial. ",
      pagina(v.resolucion, v.pag_final, "Resolución del recurso"),
    );
  if (v.acto === "Renuncia parcial") {
    if (v.bdns === "831557")
      return nota(
        v.titular,
        " figura en los dos anexos de accesibilidad. La resolución distingue ",
        dinero(v.final),
        " concedidos de ",
        dinero(v.inicial),
        " a los que se renunció. ",
        pagina(v.documento, v.pagina, "Anexo de renuncias"),
      );
    return nota(
      v.titular,
      " renunció a ",
      dinero(v.inicial - v.final),
      " de los ",
      dinero(v.inicial),
      " previstos para la adaptación al riesgo de inundación. ",
      pagina(v.resolucion, 4, "Renuncia parcial"),
      " · ",
      pagina(v.resolucion, v.pag_final, "Importe final"),
    );
  }
  return null;
}

export function actos(anexos, municipios, ine) {
  const filas = anexos.map((r) => ({
    ...r,
    titular:
      municipios.get(r.adm) ??
      { DIP12: "Diputación de Castellón", DIP46: "Diputación de València" }[r.adm] ??
      r.adm,
  }));
  if (!filas.length) return vacio("No hay asignación individualizada en los anexos examinados.");
  return div(
    "",
    h2("Del anexo a la concesión"),
    leve(
      "Las resoluciones se comparan por entidad y convocatoria. En empleo e infancia el BOE fija máximos. Una concesión inferior no implica un error. La ausencia de registro no se interpreta como una renuncia.",
    ),
    consulta(
      filas,
      [
        [
          "bdns",
          "Convocatoria contrastada",
          {
            url: "bdns",
            todos: "Todas",
            formato: (v, datos) => v + " · " + datos.find((d) => d.bdns === v).linea,
          },
        ],
        ["acto", "Tipo de acto", { url: "acto" }],
        ["estado", "Contraste con BDNS", { url: "contraste" }],
      ],
      (v, seleccion) => [
        indicadores(
          ["Anexos", num(v.length), "Asignaciones y límites por entidad"],
          ["Mismo importe", num(v.filter((d) => d.estado === "Coincide").length), "Resolución y concesión"],
          [
            "Sin concesión localizada",
            num(v.filter((d) => d.estado === "Sin concesión localizada").length),
            "Sin incluir las renuncias documentadas",
          ],
        ),
        ...v.filter((d) => ["Renuncia parcial", "Recurso"].includes(d.acto)).map(contexto),
        tabla(
          v,
          [
            ["titular", "Entidad", enlaceMunicipio],
            ["linea", "Línea", (x, r) => div("", x, leve(convocatoria(r.bdns)))],
            ["importe", "En BDNS", dinero, "derecha"],
            ["estado", "Contraste", (x) => badge(x, x === "Coincide" ? "ok" : "")],
            ["acto", "Tipo de acto"],
            [
              "inicial",
              "Referencia inicial",
              (x, r) =>
                x == null
                  ? "—"
                  : div(
                      "",
                      dinero(x),
                      leve(
                        pagina(
                          r.documento,
                          r.pagina,
                          r.bdns === "831557" ? "Renuncia" : r.acto === "Máximo" ? "Máximo" : "Anexo",
                        ),
                      ),
                    ),
              "derecha",
            ],
            [
              "final",
              "Resolución final",
              (x, r) =>
                x == null ? "—" : div("", dinero(x), leve(pagina(r.resolucion, r.pag_final, "Resolución"))),
              "derecha",
            ],
            ["registro", "Concesión", registro],
          ],
          {
            nombre: "Contraste con los anexos de la DANA",
            limite: 7,
            orden: ["importe", -1],
            extra: [
              ["adm", "Administración"],
              ["bdns", "Convocatoria"],
              ["documento", "Documento de referencia"],
              ["pagina", "Página"],
              ["resolucion", "Resolución"],
              ["pag_final", "Página final"],
              ["archivo_bdns", "Fecha de archivo"],
            ],
          },
        ),
        leve(
          "En accesibilidad, la columna de referencia muestra únicamente la cuantía de la renuncia documentada. En el ciclo del agua se toma la parte del ayuntamiento y se excluyen las de operadores y otras entidades.",
        ),
        links(
          [destino({ ine, bdns: seleccion.bdns }, "concesiones"), "Ver las concesiones en la BDNS →"],
          ["./metodologia#ayudas-estatales", "Cómo se hace el contraste →"],
        ),
      ],
    ),
  );
}

export function proyectos(filas) {
  if (!filas.length)
    return vacio("No consta un proyecto de esta entidad en los anexos I y II de la convocatoria provincial.");
  return div(
    "",
    h2("Proyectos tramitados por las diputaciones"),
    nota(
      "La convocatoria ",
      convocatoria("816415"),
      " cubre daños en infraestructuras fuera del ámbito de la orden de reconstrucción de los 78 municipios. La subvención se concede a la diputación. El filtro municipal localiza a la entidad ejecutora o solicitante. Las obras de la propia diputación se consultan en «Todas las entidades».",
    ),
    consulta(
      filas,
      [
        ["diputacion", "Diputación", { todos: "Todas", url: "provinciaObra" }],
        ["estado", "Resultado del proyecto", { url: "estadoObra" }],
      ],
      (v) => {
        const financiados = v.filter((r) => r.estado === "Financiado");
        const coste = suma(financiados, "presupuesto");
        const ayuda = suma(financiados, "asignado");
        return [
          indicadores(
            [
              "Financiados",
              num(financiados.length),
              num(v.length - financiados.length) + " solicitudes desestimadas",
            ],
            ["Presupuesto de obras", coste == null ? "—" : meur(coste), dinero(coste)],
            ["Subvención asignada", ayuda == null ? "—" : meur(ayuda), dinero(ayuda)],
          ),
          leve(
            "El detalle de proyectos explica la concesión provincial. Sumar ambos importes duplicaría la ayuda. Las asignaciones no prueban la ejecución de las obras.",
          ),
          tabla(
            v,
            [
              ["entidad", "Entidad", enlaceMunicipio],
              ["proyecto", "Proyecto", (n, r) => pagina(r.url, r.pagina, "N.º " + n)],
              ["asignado", "Subvención", dinero, "derecha"],
              ["presupuesto", "Presupuesto", dinero, "derecha"],
              ["estado", "Resultado"],
              ["observacion", "Observaciones o motivos", (v) => v || "—", "ancha"],
              ["diputacion", "Tramitación"],
              ["registro", "Concesión provincial", registro],
            ],
            {
              nombre: "Proyectos provinciales DANA",
              orden: ["asignado", -1],
              limite: 8,
              extra: [
                ["ine", "Código INE"],
                ["bdns", "Convocatoria"],
                ["codigos", "Códigos del BOE"],
                ["url", "Documento"],
                ["pagina", "Página"],
                ["archivo_bdns", "Fecha de archivo"],
              ],
            },
          ),
          links(
            ["./inversiones?plan=dana&fase=actos&bdns=816415", "Contrastar los totales provinciales →"],
            [
              "https://www.boe.es/buscar/doc.php?id=BOE-A-2025-21715",
              "Resolución del 14 de octubre de 2025 ↗",
            ],
            ["https://www.boe.es/buscar/doc.php?id=BOE-A-2026-225", "Corrección para Granada ↗"],
          ),
        ];
      },
    ),
  );
}
