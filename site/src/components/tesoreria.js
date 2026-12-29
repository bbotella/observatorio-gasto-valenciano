import { num, meur, CAPITULOS, MESES } from "./fmt.js";
import { datos, varios } from "./archivos.js";
import {
  suma,
  razon,
  desc,
  cuota,
  porcentaje,
  dinero,
  dias,
  dia,
  agrupar,
  hay,
  unicos,
  asc,
} from "./modelo.js";
import {
  div,
  el,
  h2,
  leve,
  consulta,
  tabla,
  indicadores,
  oficial,
  enlace,
  receptor,
  nota,
  vacio,
  links,
  badge,
  param,
  direccion,
  pestanas,
  barras,
  panel,
  cargarEn,
} from "./ui.js";
import { diccionario, conNombres, nombreReceptor } from "./ficha.js";
import { rastroPorContrato } from "./cuentasModelo.js";
import { fuente } from "./estado.js";

const capitulo = (v) => CAPITULOS[v] ?? v;
const serieFiltro = ["serie", "Serie", { valor: "Movimientos", obligatorio: true, url: "serie" }];
const anioFiltro = ["anio", "Ejercicio", { valor: "ultimo", obligatorio: true, url: "anio" }];
const mesFiltro = ["mes", "Mes", { formato: (v) => MESES[v] }];
const capFiltro = ["capitulo", "Capítulo", { formato: capitulo }];
const colCap = ["capitulo", "Capítulo", capitulo];
const orgFiltro = ["organo", "Sección", { todos: "Todas" }];
const colOrg = ["organo", "Órgano", null, "ancha"];
const colApuntes = ["apuntes", "Apuntes", num, "derecha"];
const colEuros = ["euros", "Pago neto", dinero, "derecha"];
const colNombre = ["nombre", "Entidad vinculada", nombreReceptor, "ancha"];
const extras = [
  ["nif", "NIF vinculado"],
  ["seccion", "Código de sección"],
];
async function series(sufijo) {
  const [m, c] = await Promise.all(["movimientos", "caja"].map((k) => datos(k + "_" + sufijo)));
  return [...m, ...c];
}

export async function flujo() {
  const meses = await series("mes");
  const centros = await series("centros");
  return div(
    "",
    h2("Evolución y centros gestores"),
    leve(
      "Los movimientos son apuntes de gasto presupuestario. La caja fija publica pagos de anticipos. Las dos series pueden solaparse y se consultan por separado.",
    ),
    consulta(meses, [serieFiltro, anioFiltro, orgFiltro, capFiltro, mesFiltro], (r, s) => {
      const v = agrupar(r, "mes", (a, mes) => ({
        mes,
        euros: suma(a, "euros"),
        apuntes: suma(a, "apuntes"),
      })).sort(asc("mes"));
      const detalle = centros.filter((d) => Object.entries(s).every(([k, x]) => !x || String(d[k]) === x));
      const plazo = razon(suma(r, "suma_dias"), suma(r, "con_plazo"));
      const movimientos = s.serie === "Movimientos";
      const top = agrupar(r, "organo", (v, organo) => ({ organo, euros: suma(v, "euros") }))
        .sort(desc("euros"))
        .slice(0, 7);
      return [
        indicadores(
          ["Pago neto", meur(suma(r, "euros")), "Incluye apuntes negativos"],
          ["Apuntes", num(suma(r, "apuntes")), num(v.length) + " meses observados"],
          [
            "Tercero vinculado",
            cuota(suma(r, "con_entidad"), suma(r, "apuntes")),
            "Por nombre unívoco, sin endosos",
          ],
          movimientos
            ? [
                "Registro a movimiento",
                dias(plazo),
                "Media simple de " + num(suma(r, "con_plazo")) + " apuntes",
              ]
            : null,
        ),
        div(
          "mitades",
          panel(
            "Pago neto por mes",
            barras(v, (d) => MESES[d.mes], "euros", meur),
          ),
          panel("Principales secciones", barras(top, "organo", "euros", meur)),
        ),
        movimientos
          ? leve(
              "El lapso entre el registro de la factura y el movimiento se calcula por apunte. Se apartan " +
                num(suma(r, "fechas_invertidas")) +
                " fechas invertidas. El indicador oficial de plazo medio se ofrece al final de la página.",
            )
          : null,
        el("h3", "", "Desglose por sección y capítulo"),
        tabla(
          r,
          [
            ["mes", "Mes", (v) => MESES[v]],
            colOrg,
            colCap,
            colApuntes,
            colEuros,
            ["con_entidad", "Con vínculo", num, "derecha"],
            ["endosos", "Endosos", num, "derecha"],
            ["url", "Archivo", (v) => oficial(v)],
          ],
          {
            nombre: s.serie + " " + s.anio,
            orden: ["euros", -1],
            limite: 7,
            extra: [
              ["anio", "Año"],
              ["seccion", "Código de sección"],
            ],
          },
        ),
        el("h3", "", "Centros gestores"),
        tabla(
          detalle,
          [
            ["mes", "Mes", (v) => MESES[v]],
            ["centro", "Código"],
            ["unidad", "Centro gestor", null, "ancha"],
            colCap,
            colApuntes,
            colEuros,
          ],
          {
            nombre: "Centros gestores " + s.serie + " " + s.anio,
            orden: ["euros", -1],
            limite: 6,
            extra: [["anio", "Año"], colOrg],
          },
        ),
      ];
    }),
  );
}

export async function concentracion() {
  const [origen, entidades] = await Promise.all([series("concentracion"), datos("directorio")]);
  const nombre = diccionario(entidades);
  const items = conNombres(origen, nombre);
  return div(
    "",
    h2("Concentración de pagos"),
    nota(
      "Se agrupan pagos positivos por sección, capítulo y año. La cuota del primero usa todos los importes positivos. El índice de Herfindahl (IHH) solo usa los vinculados por nombre, sin endosos. Si la cobertura es baja el índice puede sobrestimar la concentración.",
    ),
    consulta(items, [serieFiltro, anioFiltro, orgFiltro, capFiltro], (r) => [
      indicadores(
        ["Grupos con algún vínculo", num(r.length)],
        [
          "Cobertura en esos grupos",
          cuota(suma(r, "reconocido"), suma(r, "total_positivo")),
          "Importe positivo vinculado",
        ],
        ["Con un solo receptor vinculado", num(r.filter((d) => d.entidades === 1).length)],
      ),
      tabla(
        r,
        [
          colOrg,
          colCap,
          colNombre,
          ["primero", "Primer receptor", dinero, "derecha"],
          ["cuota", "Cuota del primero", porcentaje, "derecha"],
          ["cobertura", "Cobertura", porcentaje, "derecha"],
          ["entidades", "Receptores", num, "derecha"],
          ["hhi", "IHH", num, "derecha"],
          ["total_positivo", "Total positivo", dinero, "derecha"],
        ],
        {
          nombre: "Concentración por sección y capítulo",
          orden: ["primero", -1],
          extra: [...extras, ["serie", "Registro"], ["anio", "Año"]],
        },
      ),
      leve(
        "El IHH suma los cuadrados de las cuotas porcentuales y llega a 10.000 si un único tercero concentra todos los pagos identificados. Los grupos sin ningún vínculo quedan fuera.",
      ),
    ]),
  );
}
export async function repetidos() {
  const { caja_repeticiones, directorio } = await varios("caja_repeticiones", "directorio");
  const items = conNombres(caja_repeticiones, diccionario(directorio));
  return div(
    "",
    h2("Pagos pequeños repetidos en caja fija"),
    nota(
      "En el mismo mes, caja, centro, sección, concepto y entidad vinculada aparecen al menos tres códigos de factura distintos. Cada importe agrupado es positivo e inferior a 5.000 € y suman al menos 5.000 €. Es un criterio de exploración, sin presunción de fraccionamiento.",
    ),
    consulta(items, [anioFiltro, orgFiltro, mesFiltro], (r) => [
      indicadores(
        ["Grupos que cumplen el criterio", num(r.length)],
        ["Importe de los grupos", meur(suma(r, "euros"))],
        ["Entidades vinculadas", num(unicos(r, "nif").length)],
      ),
      tabla(
        r,
        [
          ["mes", "Mes", (v) => MESES[v]],
          ["caja", "Caja"],
          ["unidad", "Centro", null, "ancha"],
          colNombre,
          ["concepto", "Concepto"],
          ["codigos", "Códigos distintos", num, "derecha"],
          ["minimo", "Mínimo", dinero, "derecha"],
          ["maximo", "Máximo", dinero, "derecha"],
          ["euros", "Importe", dinero, "derecha"],
          ["desde", "Primer registro", dia],
          ["hasta", "Último registro", dia],
          ["url", "Archivo", (v) => oficial(v)],
        ],
        {
          nombre: "Repeticiones en caja fija",
          orden: ["euros", -1],
          extra: [
            ...extras,
            colOrg,
            ["anio", "Año"],
            ["centro", "Código de centro"],
            ["economica", "Partida"],
          ],
        },
      ),
      leve(
        "Antes del recuento se reúnen las líneas de cada código por caja, centro, tercero, ejercicio y fecha de registro. Se excluyen códigos con varios conceptos o meses dentro de esa agrupación. La fecha de registro puede ser anterior al mes de pago. Los códigos de factura no se publican.",
      ),
    ]),
  );
}

export function tipoConciliacion(r) {
  return r.material == null
    ? "Solo NEFIS"
    : r.pagado == null
      ? "Solo movimientos"
      : r.diferencia === 0
        ? "Coinciden al céntimo"
        : "Importes distintos";
}
export async function conciliar() {
  const datosBase = await datos("ejecucion_pagos");
  const filas = datosBase.map((r) => ({
    ...r,
    situacion: tipoConciliacion(r),
    distancia: hay(r.diferencia) ? Math.abs(r.diferencia) : null,
  }));
  return div(
    "",
    h2("Del presupuesto al movimiento de tesorería"),
    leve(
      "Cada partida combina ejercicio, ente, sección, centro gestor y subconcepto económico. Se compara el último acumulado de NEFIS compatible con los meses completos de movimientos del mismo ejercicio.",
    ),
    consulta(
      filas,
      [
        anioFiltro,
        ["ente", "Ente", { url: "ente" }],
        orgFiltro,
        ["centro", "Centro", { url: "centro" }],
        ["economica", "Subconcepto", { url: "eco" }],
        ["situacion", "Contraste", { todos: "Todos" }],
      ],
      (v) => {
        if (!v.length) return vacio();
        const comunes = v.filter((d) => hay(d.diferencia));
        return [
          indicadores(
            ["Corte común", MESES[v[0].mes] + " " + v[0].anio],
            ["Partidas en ambas fuentes", num(comunes.length), "De " + num(v.length) + " claves"],
            ["Coinciden al céntimo", num(comunes.filter((d) => !d.diferencia).length)],
            ["Diferencia neta", meur(suma(comunes, "diferencia")), "Solo en partidas compartidas"],
          ),
          div(
            "pasos",
            ...Object.entries({
              inicial: "Inicial",
              definitivo: "Definitivo",
              comprometido: "Comprometido",
              reconocido: "Reconocido",
              pagado: "Pagado NEFIS",
              material: "Movimientos",
            }).map(([k, t], i) =>
              div(
                "fase",
                el("small", "", String(i + 1).padStart(2, "0") + " · " + t),
                el("strong", "", meur(suma(v, k))),
              ),
            ),
          ),
          leve(
            "Se muestran los importes disponibles en cada fase para la selección. Los movimientos pueden incluir pagos de otros ejercicios o ajustes. La coincidencia de una partida no identifica la factura ni el contrato.",
          ),
          tabla(
            [...v].sort(desc("distancia")),
            [
              ["situacion", "Contraste", (t) => badge(t, t.startsWith("Coinciden") ? "" : "neutro")],
              ["centro", "Centro"],
              ["unidad", "Unidad", null, "ancha"],
              ["economica", "Subconcepto"],
              ["concepto", "Concepto"],
              ["pagado", "Pagado NEFIS", dinero, "derecha"],
              ["material", "Movimientos", dinero, "derecha"],
              ["diferencia", "Movimientos − NEFIS", dinero, "derecha"],
              ["inicial", "Inicial", dinero, "derecha"],
              ["definitivo", "Definitivo", dinero, "derecha"],
              ["comprometido", "Comprometido", dinero, "derecha"],
              ["reconocido", "Reconocido", dinero, "derecha"],
            ],
            {
              nombre: "Conciliación de partidas",
              limite: 8,
              extra: [["anio", "Año"], ["mes", "Mes"], ["ente", "Ente"], ["seccion", "Sección"], colOrg],
            },
          ),
        ];
      },
    ),
  );
}

export async function expedientes() {
  const {
    caja_expedientes: c,
    movimientos_mes: m,
    caja_mes: a,
  } = await varios("caja_expedientes", "movimientos_mes", "caja_mes");
  const alcance = [...m, ...a].filter((r) => ["2", "6"].includes(r.capitulo));
  return div(
    "",
    h2("Del expediente al apunte de caja fija"),
    nota(
      "Se exige referencia explícita del expediente en el texto de la factura, un único contrato menor de REGCON sin lotes, órgano compatible, denominación exacta de una persona jurídica unívoca y registro en fecha igual o posterior a la adjudicación. La suma de los apuntes localizados no puede superar el precio con IVA salvo redondeo.",
    ),
    consulta(
      c,
      [
        ["nif", "NIF del proveedor", { url: "proveedor" }],
        ["contratante", "Órgano"],
        ["registro_id", "Inscripción de REGCON", { url: "inscripcion" }],
      ],
      (r) => {
        const contratos = rastroPorContrato(r);
        const n = contratos.filter((d) => d.cerca_total).length;
        return [
          indicadores(
            ["Contratos enlazados", num(contratos.length), "Una fila por inscripción"],
            ["Apuntes localizados", num(r.length), "En anticipos de caja fija"],
            ["Importe de los apuntes", dinero(suma(r, "importe")), "Sin sumar la adjudicación"],
            ["Próximos al total", num(n), "Diferencia de hasta 0,05 €"],
          ),
          tabla(
            contratos,
            [
              [
                "expediente",
                "Expediente",
                (v, d) => div("", enlace("./explorar?q=" + encodeURIComponent(v), v), leve(d.registro_id)),
              ],
              ["contratante", "Órgano", null, "ancha"],
              ["nif", "Proveedor", (v) => receptor(v)],
              ["adjudicacion", "Adjudicación", dia],
              ["con_iva", "Precio con IVA", dinero, "derecha"],
              ["apuntes", "Apuntes", num, "derecha"],
              ["importe", "Caja fija", dinero, "derecha"],
              ["cerca_total", "Alcance", (v) => (v ? "Próximo al total" : "Parcial")],
            ],
            { nombre: "Contratos con apuntes identificados", extra: [["registro_id", "Inscripción"]] },
          ),
          leve(
            "REGCON redondea esta serie a una décima de euro. La proximidad al precio no acredita que el contrato esté saldado. Un pago parcial puede corresponder a otras facturas o periodos.",
          ),
          panel(
            "Localizar cada apunte en el fichero oficial",
            leve(
              "El registro es la fecha contable que consta en caja fija. La fila es la posición del registro CSV, contando la cabecera como primera fila. El portal omite las descripciones libres y los códigos de factura.",
            ),
            tabla(
              r,
              [
                ["expediente", "Expediente"],
                ["anio", "Año"],
                ["mes", "Mes", (v) => MESES[v]],
                ["registro", "Registro", dia],
                ["economica", "Económica"],
                ["importe", "Apunte", dinero, "derecha"],
                ["url", "CSV oficial", (v, f) => oficial(v, "Fila " + num(f.fila_csv))],
              ],
              {
                nombre: "Apuntes con expediente",
                limite: 6,
                extra: [
                  ["fila_csv", "Fila"],
                  ["nif", "NIF"],
                  ["registro_id", "Inscripción"],
                  ["centro", "Centro"],
                  ["seccion", "Sección"],
                ],
              },
            ),
          ),
        ];
      },
    ),
    h2("Cuánto se puede identificar por nombre"),
    leve(
      "Capítulos 2 y 6, solo importes positivos. Vincular un nombre con una empresa no identifica el expediente. Movimientos y caja fija son series que se pueden solapar.",
    ),
    consulta(alcance, [serieFiltro, anioFiltro, capFiltro], (r) => {
      const porMes = agrupar(r, "mes", (v, mes) => ({
        mes,
        positivos: suma(v, "positivos"),
        vinculado: suma(v, "vinculado"),
        url: v[0].url,
      })).sort(asc("mes"));
      return [
        indicadores(
          ["Importe positivo", dinero(suma(r, "positivos"))],
          ["Con NIF por nombre", dinero(suma(r, "vinculado"))],
          ["Cobertura por importe", cuota(suma(r, "vinculado"), suma(r, "positivos"))],
        ),
        tabla(
          porMes,
          [
            ["mes", "Mes", (v) => MESES[v]],
            ["positivos", "Importe positivo", dinero, "derecha"],
            ["vinculado", "Vinculado por nombre", dinero, "derecha"],
            ["url", "Origen", (u) => oficial(u)],
          ],
          { nombre: "Cobertura por nombre", limite: 12, buscar: false },
        ),
      ];
    }),
  );
}

export async function tesoreria() {
  const { plazos_gva, estado } = await varios("plazos_gva", "estado");
  const vista = div("");
  const secciones = {
    pagos: ["Pagos por mes", flujo],
    expedientes: ["Expedientes y apuntes", expedientes],
    contraste: ["Presupuesto y pagos", conciliar],
    concentracion: ["Concentración", concentracion],
    repetidos: ["Caja fija y repeticiones", repetidos],
  };
  const clave = param("vista") ?? location.hash.slice(1);
  const inicial = Object.hasOwn(secciones, clave) ? clave : "pagos";
  const nav = pestanas(
    Object.entries(secciones).map(([k, [t]]) => [k, t]),
    inicial,
    (k) => {
      direccion({ vista: k });
      cargarEn(vista, secciones[k][1]);
    },
  );
  await cargarEn(vista, secciones[inicial][1]);
  const plazos = consulta(
    plazos_gva,
    [
      ["serie", "Indicador oficial", { obligatorio: true, valor: "Proveedores", url: "indicador" }],
      ["anio", "Ejercicio del plazo", { obligatorio: true, valor: "ultimo", url: "anioPlazo" }],
    ],
    (r) =>
      div(
        "mitades",
        panel(
          "Periodo medio de pago",
          barras([...r].sort(asc("mes")), (d) => MESES[d.mes], "dias", dias),
        ),
        tabla(
          r,
          [
            ["mes", "Mes", (v) => MESES[v]],
            ["dias", "Días", dias, "derecha"],
          ],
          {
            nombre: "Plazo medio GVA",
            buscar: false,
            limite: 12,
            extra: [
              ["anio", "Ejercicio"],
              ["serie", "Indicador"],
            ],
          },
        ),
      ),
  );
  return div(
    "ogv tesoreria",
    nav,
    vista,
    h2("Plazos oficiales de la Generalitat", "plazos"),
    leve("El indicador a proveedores y el de ayudas tienen poblaciones de referencia y calendarios propios."),
    plazos,
    links(
      ["./subvenciones#primaria", "Convenios y apuntes de Atención Primaria →"],
      ["./investigaciones#sanidad", "Conciertos y compras de Sanidad →"],
      ["./mapa?medida=pmp", "Pago a proveedores en los ayuntamientos →"],
    ),
    fuente(estado, "movimientos", "caja", "plazos_gva", "presupuesto_gva"),
  );
}
