import { num, meur, MESES, pctOrDash, periodoAnual } from "./fmt.js";
import { varios } from "./archivos.js";
import { suma, dinero, unicos, agrupar, desc, dia, hay, porcentaje, cuota } from "./modelo.js";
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
  links,
  badge,
  param,
  pestanas,
  cargarEn,
  receptor,
  alerta,
  barras,
  panel,
  vacio,
  contrato,
} from "./ui.js";
import { fuente } from "./estado.js";
import { proveedoresElectorales } from "./proveedoresElectorales.js";
import { diccionario, nombreReceptor, conNombres } from "./ficha.js";

const anio = ["anio", "Ejercicio", { obligatorio: true, valor: "ultimo" }];
const receptorCol = ["nombre", "Entidad", nombreReceptor, "ancha"];
const nifCol = ["nif", "NIF"];
const fichaLocal = ["municipio", "Municipio", (v, r) => ficha(r.ine, v)];
const lideres = (filas, clave, valor, limite = 7) =>
  agrupar(filas, clave, (g, k) => ({ nombre: k || "Sin clasificar", total: suma(g, valor) }))
    .sort(desc("total"))
    .slice(0, limite);
function conLocalidad(filas, eell) {
  const nombres = new Map(eell.map((f) => [f.codigo_ine, f.nombre]));
  return filas.map((r) => ({
    ...r,
    ine: nombres.has(r.ine) ? r.ine : null,
    municipio: nombres.get(r.ine) ?? (r.ine ? "Código de origen " + r.ine : null),
  }));
}

function operaciones(d, categorias, { origen = "GVA", edad = false, lista, extra = [] } = {}) {
  const grupo = conNombres(
    d.sectores.filter((f) => categorias.includes(f.sector)),
    d.nombre,
  );
  if (!grupo.length) return vacio("Sin operaciones atribuibles en los registros de este ciclo.");
  const marcadas = lista ? grupo.map((f) => ({ ...f, ...lista.get(f.nif) })) : grupo;
  const filtros = [
    ["sector", "Selección", { obligatorio: true, valor: categorias[0] }],
    ["fuente", "Registro", { obligatorio: true, valor: origen }],
    anio,
  ];
  if (edad) filtros.push(["tramo", "Relación con el alta"]);
  if (edad)
    for (const r of marcadas)
      r.tramo = r.recientes
        ? "Con actividad en el primer año"
        : r.anteriores
          ? "Antes del alta registrada"
          : r.alta
            ? "Después del primer año"
            : "Sin fecha";
  return consulta(marcadas, filtros, (v, { fuente }) => {
    const ayuda = fuente === "BDNS" || fuente === "GVA";
    const columnas = [
      receptorCol,
      ["euros", ayuda ? "Concedido" : "Adjudicado sin IVA", dinero, "derecha"],
      ["operaciones", "Registros", num, "derecha"],
      ...extra,
      ["primera", "Primero del ejercicio", dia],
    ];
    if (edad)
      columnas.push(
        ["alta", "Alta en registro", dia],
        ["recientes", "En los primeros 365 días", num, "derecha"],
        ["importe_reciente", "Importe inicial", dinero, "derecha"],
        ["anteriores", "Previos al alta", num, "derecha"],
      );
    if (fuente === "GVA") columnas.push(["pagado", "Pago declarado", dinero, "derecha"]);
    if (!ayuda)
      columnas.push(["menores", "Menores", num, "derecha"], ["emergencias", "Emergencias", num, "derecha"]);
    columnas.push(["via", "Vínculo"], ["con_importe", "Con importe", num, "derecha"]);
    return [
      indicadores(
        ["Entidades", num(v.length)],
        ["Registros", num(suma(v, "operaciones"))],
        ["Con importe", num(suma(v, "con_importe"))],
        [ayuda ? "Concedido" : "Adjudicado sin IVA", meur(suma(v, "euros"))],
      ),
      tabla(v, columnas, {
        nombre: "Entidades por sector",
        orden: ["euros", -1],
        extra: [nifCol, ["sector", "Selección"], ["fuente", "Registro"], ["anio", "Año"]],
        limite: 8,
        placeholder: "Buscar entidad, NIF…",
      }),
      leve(
        "Solo personas jurídicas. Selecciona una para ver todas sus operaciones. Los registros nacionales y autonómicos pueden coincidir. Cada uno se consulta por separado.",
      ),
    ];
  });
}

function pagos(d, categorias, { titulares } = {}) {
  const totales = d.sectores_pagos.filter((r) => categorias.includes(r.sector));
  if (!totales.length) return vacio();
  const celdas = [
    ["sector", "Tipo de movimiento", { obligatorio: true, valor: categorias[0] }],
    anio,
    ["mes", "Mes", { formato: (v) => MESES[v] }],
    ["concepto", "Concepto de gasto"],
  ];
  return consulta(totales, celdas, (filas, filtros) => {
    const coinciden = d.sectores_terceros.filter((f) =>
      Object.entries(filtros).every(([k, v]) => v === "" || v === String(f[k])),
    );
    const detalle = agrupar(coinciden, "nif", (v, nif) => ({
      nif,
      nombre: d.nombre(nif),
      meses: unicos(v, "mes").length,
      apuntes: suma(v, "apuntes"),
      euros: suma(v, "euros"),
      partidas: unicos(v, "economica").length,
      concertados: titulares?.get(nif)?.concertados,
    }));
    const resumen = agrupar(filas, "economica", (v, economica) => ({
      economica,
      concepto: unicos(v, "concepto").join(" · "),
      apuntes: suma(v, "apuntes"),
      euros: suma(v, "euros"),
      endosos: suma(v, "endosos"),
    }));
    const exportar = detalle.map((f) => ({ ...f, ...filtros }));
    return [
      indicadores(
        ["Apuntes", num(suma(filas, "apuntes")), num(unicos(filas, "mes").length) + " meses con movimientos"],
        ["Pagos netos", meur(suma(filas, "euros")), "Incluyen correcciones de signo"],
        ["Con vínculo por nombre", meur(suma(detalle, "euros")), num(detalle.length) + " personas jurídicas"],
        [
          "Cobertura",
          cuota(suma(detalle, "apuntes"), suma(filas, "apuntes")),
          "Porcentaje de apuntes identificados",
        ],
      ),
      tabla(
        resumen,
        [
          ["economica", "Partida"],
          ["concepto", "Concepto", null, "ancha"],
          ["apuntes", "Apuntes", num, "derecha"],
          ["euros", "Neto", dinero, "derecha"],
          ["endosos", "Endosos", num, "derecha"],
        ],
        { nombre: "Conceptos de tesorería", orden: ["euros", -1], buscar: false, limite: 5 },
      ),
      el("h3", "", "Posibles destinatarios"),
      leve(
        "Se exige una coincidencia exacta del nombre normalizado con una sola persona jurídica y se excluyen endosos. El NIF procede del directorio. El total de movimientos incluye también los que quedan sin identificar.",
      ),
      tabla(
        exportar,
        [
          receptorCol,
          ["euros", "Importe neto", dinero, "derecha"],
          ["apuntes", "Apuntes", num, "derecha"],
          ["meses", "Meses", num, "derecha"],
          ["partidas", "Partidas", num, "derecha"],
          ...(titulares ? [["concertados", "Centros concertados", num, "derecha"]] : []),
        ],
        {
          nombre: "Movimientos por sector y entidad",
          orden: ["euros", -1],
          extra: [nifCol, ...celdas.map((f) => f.slice(0, 2))],
          limite: 7,
        },
      ),
    ];
  });
}

const base = async (...extra) => {
  const d = await varios("estado", "directorio", "sectores", ...extra);
  d.nombre = diccionario(d.directorio);
  return d;
};
const cargarPagos = (...extra) => base("sectores_pagos", "sectores_terceros", ...extra);
const h3 = (t) => el("h3", "", t);

async function dana() {
  const d = await cargarPagos(
    "reconstruccion",
    "compensaciones",
    "dana_contratos_resumen",
    "dana_contratistas",
    "dana_beneficiarios",
    "subv_dana",
  );
  const contratos = d.dana_contratos_resumen[0] ?? {};
  const contratistas = new Map(d.dana_contratistas.map((f) => [f.nif, f]));
  const comunes = d.dana_beneficiarios
    .filter((f) => contratistas.has(f.nif))
    .map((f) => {
      const c = contratistas.get(f.nif);
      return { ...f, contratos: c.contratos, adjudicado: c.importe, primer_contrato: c.primer_contrato };
    });
  return div(
    "",
    h2("Tras la DANA del 29 de octubre de 2024"),
    nota(
      "La reconstrucción municipal, las compensaciones por impuestos, las ayudas a damnificados y los contratos de emergencia tienen circuitos distintos. Coincidir en una lista de receptores no demuestra que dos operaciones financien la misma obra.",
    ),
    indicadores(
      [
        "Reconstrucción municipal",
        meur(suma(d.reconstruccion, "concesion")),
        num(d.reconstruccion.length) + " municipios del anexo estatal inicial",
      ],
      [
        "Compensaciones",
        meur(suma(d.compensaciones, "euros")),
        "Tributos municipales · " + periodoAnual(d.compensaciones),
      ],
      ["Contratos GVA", num(contratos.contratos), num(contratos.emergencias) + " de emergencia"],
      ["Adjudicado de emergencia", meur(contratos.importe_emergencia), "REGCON · sin IVA"],
    ),
    links(
      ["./inversiones?plan=dana", "InfoDANA municipio a municipio →"],
      ["./inversiones?plan=dana&fase=concesiones", "Ayudas estatales y convenios →"],
      ["./inversiones?plan=dana&fase=actos", "Contrastar resoluciones, recursos y renuncias →"],
      ["./inversiones?plan=dana&fase=proyectos", "Proyectos tramitados por las diputaciones →"],
      ["./mapa?medida=infodana", "Inversión sobre el mapa →"],
      ["./europa?vista=programas&programa=FEDER&prioridad=P2E", "FEDER · prioridad RESTORE →"],
      ["./europa?vista=feder&ambitoFeder=CV&ejeFeder=P2E", "Operaciones de reconstrucción del FEDER →"],
      ["./europa?vista=programas&programa=FSE%2B&prioridad=R", "FSE+ · respuesta a catástrofes →"],
      ["./subvenciones", "Decretos, programas y revisión de pagos →"],
    ),
    h3("Entidades con ayudas y contratos de la Generalitat"),
    leve(
      "Cruce por el mismo NIF entre los beneficiarios de programas de la DANA y los adjudicatarios de REGCON. Se incluyen programas identificados por su decreto, incluso si el título de la ayuda omite la palabra DANA.",
    ),
    tabla(
      comunes,
      [
        receptorCol,
        ["programas", "Programas", num, "derecha"],
        ["importe", "Concedido", dinero, "derecha"],
        ["pagado", "Pago declarado", dinero, "derecha"],
        ["contratos", "Contratos", num, "derecha"],
        ["adjudicado", "Adjudicado", dinero, "derecha"],
        ["primer_contrato", "Primer contrato", dia],
      ],
      { nombre: "Ayudas y contratos DANA", orden: ["importe", -1], extra: [nifCol], limite: 6 },
    ),
    h3("Programas de la Generalitat"),
    leve(
      "Convocatorias localizadas por las menciones del título. El año corresponde al primer ejercicio de la convocatoria. El porcentaje de personas físicas se calcula sobre el número de concesiones.",
    ),
    consulta(
      d.subv_dana,
      [
        ["anio", "Primer ejercicio"],
        ["concedente", "Concedente"],
      ],
      (v) =>
        tabla(
          v,
          [
            ["cod_convocatoria", "Código GVA", (v) => enlace("./explorar?q=" + v, v)],
            ["convocatoria", "Convocatoria", null, "ancha"],
            ["anio", "Año"],
            ["n", "Concesiones", num, "derecha"],
            ["importe", "Concedido", dinero, "derecha"],
            ["pagado", "Pago declarado", dinero, "derecha"],
            ["cuota_personas_fisicas", "A personas físicas", pctOrDash, "derecha"],
          ],
          {
            nombre: "Ayudas por la DANA",
            extra: [["concedente", "Concedente"]],
            orden: ["importe", -1],
            limite: 5,
          },
        ),
    ),
    h2("Contratación y ayudas en los cuatro registros"),
    leve(
      "Esta consulta aplica la etiqueta de cada registro o busca menciones a la DANA en el objeto o la convocatoria desde el 29 de octubre. Puede dejar fuera programas identificados solo por su decreto.",
    ),
    operaciones(d, ["DANA"], { origen: "REGCON" }),
    h2("Pagos de la Generalitat con la DANA en el concepto"),
    leve(
      "La descripción contable puede omitir esa referencia aunque el gasto se destine a la reconstrucción. El resultado depende del texto de la partida.",
    ),
    pagos(d, ["DANA"]),
    fuente(
      d.estado,
      "reconstruccion",
      "compensaciones",
      "movimientos",
      "gva_oberta",
      "regcon",
      "bdns",
      "placsp",
    ),
  );
}

function compras(d) {
  const cruce = new Map(d.compras_contraste.map((r) => [r.enlace, r]));
  const lista = d.compras_sanidad.map((r) => ({
    ...r,
    ...cruce.get(r.enlace),
    situacion: r.actual ? "En el último índice" : "Visto en cortes anteriores",
  }));
  const enlaces = new Set(lista.filter((t) => t.actual).map((t) => t.enlace));
  const vistas = d.compras_contraste.filter((r) => enlaces.has(r.enlace));
  return div(
    "",
    h2("Compra centralizada sanitaria"),
    indicadores(
      ["Expedientes en los índices", num(enlaces.size), "Enlaces únicos en el último corte"],
      ["En PLACSP", num(vistas.filter((x) => x.placsp > 0).length), "Identificador idEvl común"],
      ["En REGCON", num(vistas.filter((x) => x.regcon > 0).length), "Expedientes con registros autonómicos"],
    ),
    nota(
      "Un expediente puede figurar en las dos fases. El acuerdo marco y los contratos derivados pueden referirse a las mismas compras, por eso se muestran los importes de cada expediente por separado. Desaparecer del índice no acredita cancelación.",
    ),
    consulta(
      lista,
      [
        ["situacion", "Presencia", { valor: "En el último índice", obligatorio: true }],
        ["fase", "Índice"],
        ["estado", "Estado PLACSP"],
      ],
      (r) =>
        tabla(
          r,
          [
            ["descripcion", "Publicación", (v, f) => contrato(f.enlace, v), "ancha"],
            ["fase", "Fase"],
            ["estado", "PLACSP"],
            ["regcon", "Filas REGCON", num, "derecha"],
            ["presupuesto", "Presupuesto sin IVA", dinero, "derecha"],
            ["importe", "Adjudicación sin IVA", dinero, "derecha"],
            ["ofertas", "Máximo de ofertas", null, "derecha"],
            ["ultima", "Última consulta", dia],
          ],
          {
            nombre: "Compra centralizada sanitaria",
            limite: 6,
            extra: [
              ["enlace", "idEvl"],
              ["referencia", "Referencia"],
              ["primera", "Primera consulta"],
            ],
          },
        ),
    ),
    fuente(d.estado, "compras_sanidad", "placsp", "regcon"),
  );
}

async function sanidad() {
  const d = await varios(
    "estado",
    "directorio",
    "sectores_pagos",
    "sectores_terceros",
    "centros_salud",
    "eell_entidades",
    "sanidad_feder",
    "incliva",
    "compras_sanidad",
    "compras_contraste",
  );
  d.nombre = diccionario(d.directorio);
  const centros = conLocalidad(d.centros_salud, d.eell_entidades);
  const proyectos = d.incliva.map((f) => ({
    ...f,
    control: f.referencia_unica
      ? "Referencia única"
      : f.referencia
        ? "Referencia repetida"
        : "Sin referencia",
  }));
  return div(
    "",
    h2("Conciertos y compras de Sanidad"),
    leve(
      "En la tesorería de los órganos sanitarios separamos las partidas de asistencia sanitaria del artículo 25 que indican conciertos, el resto del mismo artículo y los suministros con código 221. Las menciones expresas a la DANA se consultan en su propia sección.",
    ),
    pagos(d, ["Conciertos sanitarios", "Otra asistencia sanitaria", "Suministros de Sanidad"]),
    links(
      ["./tesoreria?vista=contraste", "Seguir los pagos hasta la partida de gasto →"],
      ["./contratos", "Contratación pública →"],
    ),
    compras(d),
    h2("Operaciones sanitarias del FEDER"),
    nota(
      "El coste subvencionable delimita los gastos que el programa admite. La tasa de cofinanciación corresponde al programa y por sí sola no acredita el ingreso de fondos europeos.",
    ),
    consulta(
      d.sanidad_feder,
      [
        ["programa", "Programa"],
        ["beneficiario", "Beneficiario"],
      ],
      (r) => [
        indicadores(
          ["Operaciones", num(r.length)],
          ["Coste subvencionable", meur(suma(r, "subvencionable"))],
        ),
        tabla(
          r,
          [
            ["operacion", "Operación", null, "ancha"],
            ["subvencionable", "Elegible", dinero, "derecha"],
            ["cofinanciacion", "Cofinanciación", pctOrDash, "derecha"],
            ["municipio", "Municipio"],
            ["inicio", "Inicio", dia],
            ["fin", "Fin", dia],
            ["beneficiario", "Beneficiario", null, "ancha"],
          ],
          {
            nombre: "FEDER en Sanidad",
            orden: ["subvencionable", -1],
            extra: [["programa", "Programa"]],
            limite: 6,
          },
        ),
      ],
    ),
    h2("Proyectos de investigación de INCLIVA"),
    leve(
      "Corte del catálogo · " +
        unicos(d.incliva, "corte").join(", ") +
        ". Una misma referencia puede figurar varias veces. Se ofrece el presupuesto declarado en cada fila sin calcular un total ni publicar datos clínicos o nombres de investigadores.",
    ),
    consulta(
      proyectos,
      [
        ["anio", "Año de inicio"],
        ["ambito", "Ámbito"],
        ["area", "Área"],
        ["control", "Referencia"],
      ],
      (v) =>
        tabla(
          v,
          [
            ["referencia", "Referencia"],
            ["area", "Área", null, "ancha"],
            ["tipo", "Tipo"],
            ["ambito", "Ámbito"],
            ["anio", "Inicio"],
            ["fin", "Fin"],
            ["presupuesto", "Presupuesto", dinero, "derecha"],
            ["control", "Identificación"],
          ],
          {
            nombre: "Investigación INCLIVA",
            orden: ["presupuesto", -1],
            extra: [["corte", "Corte"]],
            limite: 6,
          },
        ),
    ),
    h2("Dónde están los centros de salud"),
    leve(
      "Directorio de centros de salud por departamento. El código municipal permite ir a la ficha del ayuntamiento. La localización del centro no identifica qué gasto corresponde a su municipio.",
    ),
    consulta(centros, [["departamento", "Departamento"]], (v) => [
      indicadores(
        ["Centros", num(suma(v, "centros"))],
        ["Departamentos", num(unicos(v, "departamento").length)],
        ["Municipios", num(unicos(v, "ine").length)],
      ),
      tabla(
        v,
        [fichaLocal, ["departamento", "Departamento"], ["centros", "Centros de salud", num, "derecha"]],
        { nombre: "Centros de salud", orden: ["centros", -1], limite: 6, extra: [["ine", "INE"]] },
      ),
    ]),
    fuente(d.estado, "movimientos", "sanidad_feder", "incliva", "centros_salud"),
  );
}

async function educacion() {
  const d = await cargarPagos("docentes_titulares", "docentes_oferta");
  const titulares = new Map(d.docentes_titulares.map((f) => [f.nif, f]));
  const concertados = d.docentes_oferta.filter((f) => f.regimen === "PRIV. CONC.");
  return div(
    "",
    h2("Titulares de centros concertados"),
    indicadores(
      ["Centros concertados", num(suma(concertados, "centros"))],
      ["Con NIF de titular", num(suma(concertados, "con_nif"))],
      [
        "Titulares identificados",
        num(d.docentes_titulares.filter((f) => f.concertados > 0).length),
        "Personas jurídicas con centros concertados",
      ],
    ),
    nota(
      "El vínculo con el directorio de centros se hace por NIF del titular. Se muestran todas las ayudas y contratos de esa entidad. Un titular puede tener varios centros o actividades y el régimen actual de un centro puede diferir del de años anteriores.",
    ),
    operaciones(d, ["Titulares de concertados", "Otros titulares docentes"], {
      lista: titulares,
      extra: [
        ["concertados", "Concertados", num, "derecha"],
        ["centros", "Centros totales", num, "derecha"],
      ],
    }),
    h2("Transferencias de Educación"),
    leve(
      "Capítulos 4 y 7 de los órganos de Educación. Elige un concepto para aislar una línea. La columna de centros concertados se obtiene del NIF que sugiere la coincidencia del nombre con el directorio, sin asignar a cada centro una parte de los pagos.",
    ),
    pagos(d, ["Transferencias de Educación"], { titulares }),
    h2("Centros por localidad y régimen"),
    consulta(
      d.docentes_oferta,
      [
        ["regimen", "Régimen", { valor: "PRIV. CONC." }],
        ["provincia", "Provincia", { todos: "Todas" }],
      ],
      (r) =>
        tabla(
          r,
          [
            ["localidad", "Localidad"],
            ["provincia", "Provincia"],
            ["regimen", "Régimen"],
            ["centros", "Centros", num, "derecha"],
            ["con_nif", "Con NIF identificado", num, "derecha"],
          ],
          { nombre: "Centros docentes", orden: ["centros", -1], limite: 6 },
        ),
    ),
    fuente(d.estado, "docentes", "movimientos", "gva_oberta", "regcon", "bdns", "placsp"),
  );
}

async function deporte() {
  const d = await base("deporte_local", "deporte_registro", "eell_entidades");
  const altas = new Map(d.deporte_registro.map((f) => [f.nif, f]));
  const actividad = d.sectores.filter((f) => f.sector === "Deporte");
  const locales = conLocalidad(d.deporte_local, d.eell_entidades);
  const registro = conLocalidad(conNombres(d.deporte_registro, d.nombre), d.eell_entidades);
  return div(
    "",
    h2("Entidades deportivas y primeras ayudas"),
    indicadores(
      ["Inscripciones", num(suma(d.deporte_local, "inscripciones")), "Con municipio identificado"],
      ["Personas jurídicas", num(altas.size), "NIF distintos del registro deportivo"],
      ["Con actividad observada", num(unicos(actividad, "nif").length), "Algún contrato o concesión"],
      [
        "Durante el primer año",
        num(
          unicos(
            actividad.filter((f) => f.recientes > 0),
            "nif",
          ).length,
        ),
        "Entre el alta y los 365 días siguientes",
      ],
    ),
    nota(
      "Usamos la primera inscripción deportiva del NIF. El club puede haberse constituido antes o haber cambiado de sección. Una fecha anterior al alta invita a revisar los antecedentes del registro.",
    ),
    operaciones(d, ["Deporte"], { edad: true, lista: altas, extra: [["federacion", "Federación"]] }),
    h2("Primera inscripción por entidad"),
    leve(
      "Cada NIF figura una vez. Se utiliza la denominación del directorio de gasto cuando existe. Se reúnen todos los tipos y federaciones que constan para ese NIF. El municipio se indica si es único.",
    ),
    consulta(
      registro,
      [
        ["tipo", "Tipo registral"],
        ["federacion", "Federación", { todos: "Todas" }],
        ["municipio", "Municipio"],
      ],
      (v) =>
        tabla(
          v,
          [
            receptorCol,
            ["alta", "Primera alta", dia],
            fichaLocal,
            ["federacion", "Federación"],
            ["tipo", "Tipo"],
            ["inscripciones", "Inscripciones", num, "derecha"],
          ],
          { nombre: "Registro deportivo", orden: ["alta", -1], limite: 7, extra: [nifCol, ["ine", "INE"]] },
        ),
    ),
    h2("Cobertura territorial"),
    tabla(
      locales,
      [
        fichaLocal,
        ["inscripciones", "Inscripciones", num, "derecha"],
        ["identificadas", "NIF jurídicos distintos", num, "derecha"],
      ],
      { nombre: "Cobertura deportiva", orden: ["inscripciones", -1], limite: 6, extra: [["ine", "INE"]] },
    ),
    fuente(d.estado, "deporte", "gva_oberta", "bdns", "placsp", "regcon"),
  );
}

async function social() {
  const d = await base("cooperativas", "laborales", "asociaciones_vinculos", "cooperacion", "eell_entidades");
  const asociaciones = conLocalidad(conNombres(d.asociaciones_vinculos, d.nombre), d.eell_entidades);
  const proyectos = d.cooperacion.map((r) => ({ ...r, nombre: r.nif ? d.nombre(r.nif) : null }));
  return div(
    "",
    h2("Economía social y cooperación"),
    indicadores(
      ["Cooperativas", num(d.cooperativas.length), "NIF distintos del directorio"],
      ["Sociedades laborales", num(d.laborales.length), "NIF distintos del directorio"],
      ["Asociaciones", num(asociaciones.length), "Coincidencias unívocas por nombre"],
      ["Proyectos", num(proyectos.length), "Cooperación y acción humanitaria"],
    ),
    nota(
      "Se cruza por NIF en cooperativas y sociedades laborales. Las asociaciones y las entidades de cooperación se proponen por denominación normalizada unívoca. Las clasificaciones pueden solaparse y reflejan el estado del registro consultado.",
    ),
    operaciones(d, ["Asociaciones", "Cooperativas", "Sociedades laborales", "Cooperación"], { edad: true }),
    h2("Asociaciones activas con posible correspondencia"),
    tabla(asociaciones, [receptorCol, fichaLocal, ["actividad", "Actividad"], ["alta", "Inscripción", dia]], {
      nombre: "Asociaciones por nombre",
      orden: ["alta", -1],
      limite: 7,
      extra: [nifCol, ["ine", "INE"]],
    }),
    h2("Proyectos de cooperación y acción humanitaria"),
    leve(
      "El catálogo aporta el destino y el expediente de cada proyecto. Cuando hay una posible correspondencia, puedes consultar las operaciones de la entidad. No se asigna a un proyecto una ayuda solo por coincidir el nombre de la organización.",
    ),
    consulta(
      proyectos,
      [
        ["ambito", "Programa"],
        ["anio", "Año"],
        ["pais", "País"],
        ["estado", "Situación", { todos: "Todas" }],
      ],
      (r) =>
        tabla(
          r,
          [
            ["expediente", "Expediente"],
            ["anio", "Año"],
            ["pais", "País"],
            ["sector", "Sector"],
            ["estado", "Situación"],
            ["nombre", "Entidad sugerida", nombreReceptor, "ancha"],
          ],
          {
            nombre: "Proyectos de cooperación",
            orden: ["anio", -1],
            limite: 8,
            extra: [nifCol, ["ambito", "Ámbito"]],
          },
        ),
    ),
    fuente(d.estado, "cooperativas", "laborales", "asociaciones", "cooperacion"),
  );
}

function publicidadMunicipal(meses, acciones) {
  const periodo = (f) => f.anio + "-" + String(f.mes).padStart(2, "0");
  const publicados = meses.map((d) => ({ ...d, periodo: periodo(d) }));
  const formato = new Intl.NumberFormat("es-ES", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 3,
  });
  const euros = (v) => (hay(v) ? formato.format(v) : "—");
  const sumar = (v) => (v.some((f) => hay(f.euros)) ? euros(v.reduce((a, f) => a + (f.euros ?? 0), 0)) : "—");
  const origen = ["fila", "Libro", (v, r) => oficial(r.url, "Fila " + v)];
  return div(
    "ogv",
    h2("Campañas del Ayuntamiento de Alicante", "publicidad-alicante"),
    leve(
      "Los libros trimestrales del Ayuntamiento indican el importe asociado a cada mes. Algunas hojas desglosan el coste de cada acción. Si una celda agrupa varias campañas, el importe se muestra una sola vez en la tabla mensual.",
    ),
    indicadores(
      ["Periodo", periodoAnual(meses), num(meses.length) + " meses cubiertos"],
      ["Suma de importes publicados", sumar(meses), "Sin imputar cifras ausentes"],
      ["Con importe", num(meses.filter((f) => hay(f.euros)).length), "Meses con una cifra explícita"],
      ["Conceptos", num(acciones.length), "Incluye comisiones si están desglosadas"],
    ),
    nota(
      "El contraste busca una única licitación de la Junta de Gobierno del Ayuntamiento en la división 79 de PLACSP por razón social normalizada y fecha de formalización. Compara los dos NIF tal como se publicaron. Una fecha posterior al mes o una discrepancia pueden deberse a un error de transcripción. El anuncio no demuestra qué factura se pagó y el coste no se suma al contrato.",
    ),
    consulta(
      publicados,
      [
        ["anio", "Año"],
        ["mes", "Mes", { formato: (v) => MESES[v] }],
        ["contraste", "Contraste con PLACSP"],
      ],
      (v) => {
        const seleccion = new Set(v.map(periodo));
        const lineas = acciones
          .filter((a) => seleccion.has(periodo(a)))
          .map((a) => ({ ...a, periodo: periodo(a) }));
        return [
          indicadores(
            ["Meses de la selección", num(v.length)],
            ["Importe publicado", sumar(v)],
            ["Con NIF diferente", num(v.filter((f) => f.contraste === "Difiere el NIF").length)],
            [
              "Formalización posterior",
              num(v.filter((f) => f.contraste.startsWith("Formalización posterior")).length),
            ],
          ),
          tabla(
            v,
            [
              ["periodo", "Mes", dia],
              ["euros", "Importe", euros, "derecha"],
              ["contraste", "Contraste"],
              ["agencia", "Agencia"],
              ["formalizacion", "Formalización", dia],
              ["codigo", "NIF del libro"],
              ["codigo_placsp", "NIF de PLACSP"],
              ["referencia", "Candidato", (v, r) => (r.enlace ? contrato(r.enlace, v) : "—")],
              ["estado", "Desglose"],
              ["conceptos", "Conceptos", num, "derecha"],
              origen,
            ],
            {
              nombre: "Publicidad municipal de Alicante por mes",
              orden: ["periodo", -1],
              extra: [
                ["url", "Libro ODS"],
                ["enlace", "idEvl"],
              ],
              limite: 6,
            },
          ),
          el("h3", "", "Conceptos incluidos en los meses seleccionados"),
          tabla(
            lineas,
            [
              ["periodo", "Mes", dia],
              ["accion", "Concepto", null, "ancha"],
              ["soporte", "Soporte publicado"],
              ["euros", "Importe individual", euros, "derecha"],
              origen,
            ],
            {
              nombre: "Acciones de comunicación de Alicante",
              orden: ["periodo", -1],
              extra: [["url", "Libro ODS"]],
              limite: 6,
            },
          ),
        ];
      },
    ),
  );
}

async function medios() {
  const { campanas_alc_contraste: mensual, acciones_alc: acciones } = await varios(
    "campanas_alc_contraste",
    "acciones_alc",
  );
  const {
    campanas_alicante: detalle,
    campanas_contraste: resumen,
    medios_contratos,
    estado,
  } = await varios("campanas_alicante", "campanas_contraste", "medios_contratos", "estado");
  const periodos = unicos(detalle, "periodo");
  const comprobaciones = resumen.map((f) => ({
    ...f,
    control: !hay(f.diferencia) ? "Sin desglose de comisión" : f.diferencia === 0 ? "Coincide" : "Diferencia",
    magnitud: Math.abs(f.diferencia ?? 0),
  }));
  const diferencias = comprobaciones.filter((f) => f.magnitud > 0);
  const agencias = medios_contratos.filter((f) => f.tipo_receptor === "agencia");
  return div(
    "",
    h2("Publicidad de la Diputación de Alicante"),
    leve(
      "Cada edición comprende de diciembre a noviembre. El Excel de detalle permite comprobar el coste de cada inserción en la fila de origen. Cabeceras y grupos son clasificaciones del Observatorio. «Otros» reúne medios sin grupo identificado.",
    ),
    indicadores(
      ["Ediciones", num(periodos.length), periodos[0] + " a " + periodos.at(-1)],
      ["Inserciones", num(detalle.length)],
      ["Comparables", num(resumen.filter((f) => hay(f.diferencia)).length), "Pares de edición y soporte"],
      ["Con diferencia", num(diferencias.length), "Al redondear a céntimos"],
    ),
    consulta(
      detalle,
      [
        ["periodo", "Edición", { obligatorio: true, valor: periodos.at(-1) }],
        ["soporte", "Soporte"],
        ["area", "Área", { todos: "Todas" }],
        ["grupo", "Grupo"],
      ],
      (v) => {
        const grupos = lideres(v, "grupo", "coste");
        return [
          div(
            "mitades",
            panel("Coste por grupo", barras(grupos, "nombre", "total", meur)),
            panel("Soportes", barras(lideres(v, "soporte", "coste", 15), "nombre", "total", meur)),
          ),
          indicadores(
            ["Coste publicado", dinero(suma(v, "coste"))],
            ["Campañas", num(unicos(v, "campana").length)],
            ["Medios y soportes", num(unicos(v, "medio").length)],
          ),
          tabla(
            v,
            [
              ["medio", "Medio", null, "ancha"],
              ["coste", "Coste", dinero, "derecha"],
              ["campana", "Campaña", null, "ancha"],
              ["soporte", "Soporte"],
              ["area", "Área"],
              ["grupo", "Grupo"],
              ["cabecera", "Cabecera"],
              ["fila", "Documento", (i, r) => oficial(r.url, "Fila " + i)],
            ],
            {
              nombre: "Inserciones publicitarias en Alicante",
              limite: 7,
              extra: [
                ["periodo", "Periodo"],
                ["url", "Archivo"],
              ],
              orden: ["coste", -1],
            },
          ),
        ];
      },
    ),
    h2("Contraste entre el resumen y el detalle"),
    nota(
      "La comisión de agencia solo se descuenta del resumen cuando el documento indica su porcentaje y los soportes afectados. Comparamos el detalle con el resumen dividido por uno más la tasa. Las diferencias pueden deberse a redondeos, coberturas o ajustes del informe.",
    ),
    consulta(
      comprobaciones,
      [
        ["control", "Resultado", { valor: "Diferencia" }],
        ["periodo", "Edición", { todos: "Todas" }],
        ["soporte", "Soporte"],
      ],
      (r) =>
        tabla(
          r,
          [
            ["periodo", "Edición"],
            ["soporte", "Soporte"],
            ["diferencia", "Detalle − ajustado", dinero, "derecha"],
            ["detalle", "Detalle", dinero, "derecha"],
            ["resumen", "Resumen", dinero, "derecha"],
            ["comision", "Comisión", porcentaje, "derecha"],
            ["ajustado", "Ajustado", dinero, "derecha"],
            ["url", "Documento", (u) => oficial(u, "Resumen")],
          ],
          {
            nombre: "Comparación de campañas",
            orden: ["magnitud", -1],
            extra: [["control", "Resultado"]],
            limite: 10,
          },
        ),
    ),
    publicidadMunicipal(mensual, acciones),
    h2("Agencias contratadas por las administraciones"),
    leve(
      "Contratos de comunicación del conjunto del Observatorio. Una agencia puede adquirir espacios en varios medios y un mismo medio puede trabajar con distintas agencias. Sin un identificador común no se puede repartir el precio del contrato entre las inserciones.",
    ),
    consulta(
      agencias,
      [
        ["anio", "Ejercicio"],
        ["ambito", "Ámbito"],
        ["receptor", "Agencia", { todos: "Todas" }],
      ],
      (r) =>
        tabla(
          r,
          [
            ["receptor", "Agencia", null, "ancha"],
            ["organo", "Contratante", null, "ancha"],
            ["anio", "Año"],
            ["importe", "Contrato", dinero, "derecha"],
            ["objeto", "Objeto", null, "ancha"],
            ["fuente", "Origen", (v, f) => (f.link ? oficial(f.link, v) : v)],
          ],
          { nombre: "Contratos de agencias", orden: ["importe", -1], extra: [["link", "Enlace"]], limite: 6 },
        ),
    ),
    links(
      ["./medios", "Reparto de la Generalitat, audiencias y ayudas a medios →"],
      ["./partidos", "Comunicación de entes instrumentales →"],
    ),
    fuente(estado, "campanas", "campanas_alc", "regcon", "placsp"),
  );
}

async function partidos() {
  const d = await base(
    "partidos_grupos_nif_partido",
    "partidos_proveedores_contratistas",
    "partidos_instrumentales_comunicacion",
  );
  const porNif = (cadena) =>
    cadena ? div("enlaces", ...cadena.split(/,\s*/).map((n) => receptor(n, n))) : "—";
  return div(
    "",
    h2("Partidos, grupos y proveedores de campaña"),
    nota(
      "La marca de partido político procede de GVA Oberta. «Ayuda a partidos» muestra solo las concesiones marcadas. Las otras selecciones reúnen todas las operaciones de las entidades identificadas, incluso las ajenas a la actividad electoral.",
    ),
    operaciones(d, [
      "Ayuda a partidos",
      "Partidos en GVA",
      "Proveedores de campaña",
      "Comunicación de entes públicos",
    ]),
    h2("Dotaciones a grupos municipales con NIF del partido"),
    leve(
      "Cruce entre el NIF de la BDNS y el de la formación. Consulta la comprobación documental de cada municipio. El NIF por sí solo no permite identificar al titular de una cuenta bancaria o el uso del dinero.",
    ),
    tabla(
      d.partidos_grupos_nif_partido,
      [
        ["concedente", "Ayuntamiento", (t, r) => ficha(r.administracion, t)],
        ["partido", "Partido"],
        ["nif_partido", "NIF", porNif],
        ["concesiones", "Concesiones", num, "derecha"],
        ["importe", "Importe", dinero, "derecha"],
        ["desde", "Desde"],
        ["hasta", "Hasta"],
        ["comprobacion", "Comprobación", null, "ancha"],
      ],
      { nombre: "Dotaciones a grupos", extra: [["beneficiario", "Beneficiario"]] },
    ),
    h2("De las cuentas de campaña a los contratos"),
    leve(
      "La muestra proviene de informes de fiscalización que citan proveedores o entidades financieras. El cruce puede sugerir varios adjudicatarios por nombre. Estas coincidencias no prueban contraprestación, relación personal ni trato de favor.",
    ),
    proveedoresElectorales(d.partidos_proveedores_contratistas),
    h2("Comunicación en entes instrumentales"),
    leve(
      "Los importes proceden de adjudicaciones únicas o de lotes que cuadran con el total. Los contratos menores se cuentan por NIF del ente y del proveedor en ventanas de 365 días.",
    ),
    tabla(
      d.partidos_instrumentales_comunicacion,
      [
        ["ente", "Ente", null, "ancha"],
        ["proveedor", "Proveedor", (v, r) => receptor(r.nif, v), "ancha"],
        ["importe", "Importe", dinero, "derecha"],
        ["contratos", "Contratos", num, "derecha"],
        ["menores", "Menores", num, "derecha"],
        ["max_menores_12m", "Máximo en 12 meses", num, "derecha"],
        ["cuota_en_ente", "Cuota del proveedor", pctOrDash, "derecha"],
      ],
      {
        nombre: "Contratos de comunicación",
        orden: ["importe", -1],
        extra: [nifCol, ["nif_ente", "NIF del ente"]],
        limite: 6,
      },
    ),
    links(
      ["./partidos", "Informes, cuentas y financiación electoral →"],
      ["./contraste", "Contratación y cambio de gobierno →"],
      ["./cargos", "Grupos de interés y reuniones →"],
    ),
    fuente(d.estado, "gva_oberta", "bdns", "placsp", "regcon"),
  );
}

export async function investigaciones() {
  const secciones = {
    dana: ["DANA", dana],
    sanidad: ["Sanidad", sanidad],
    educacion: ["Educación", educacion],
    medios: ["Medios", medios],
    partidos: ["Partidos", partidos],
    deporte: ["Deporte", deporte],
    social: ["Economía social", social],
  };
  const clave = location.hash.slice(1) || param("tema");
  const inicial = Object.hasOwn(secciones, clave) ? clave : "dana";
  const zona = div("");
  const nav = pestanas(
    Object.entries(secciones).map(([k, [t]]) => [k, t]),
    inicial,
    (k) => {
      const url = new URL(location.href);
      url.searchParams.delete("tema");
      url.hash = k;
      history.replaceState(null, "", url);
      cargarEn(zona, secciones[k][1]);
    },
  );
  await cargarEn(zona, secciones[inicial][1]);
  return div("ogv investigaciones", nav, zona);
}
