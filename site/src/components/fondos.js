import { num, meur, MESES } from "./fmt.js";
import { varios } from "./archivos.js";
import { suma, dinero, unicos, agrupar, desc, comparar, dia, hay } from "./modelo.js";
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
  direccion,
  selector,
  pestanas,
  cargarEn,
  convocatoria,
  receptor,
  boton,
  alerta,
} from "./ui.js";
import { fuente } from "./estado.js";
import { diccionario, nombreReceptor, conNombres } from "./ficha.js";

const documento = (r) => oficial(r.pdf + "#page=" + r.pagina, "Anexo · pág. " + r.pagina);
const estadoFondo = (v, r) => badge(v, r.diferencia ? "aviso" : r.hay_gva ? "" : "neutro");
function otrosMovimientos(f, historial) {
  const lista = historial
    .filter((r) => r.nif === f.nif && r.fecha >= f.recepcion && r.anio <= f.anio + 1)
    .map((r) => ({
      ...r,
      ejercicio: r.anio === f.anio ? "Mismo año" : "Año siguiente",
      euros: r.centimos / 100,
      suma: r.apuntes === 1 && r.centimos === Math.round(f.anexo * 100),
    }));
  if (!lista.length) return null;
  return el(
    "details",
    "credito",
    el(
      "summary",
      "",
      "Transferencias a esta entidad en el ejercicio y el siguiente · " +
        num(lista.length) +
        " fechas y centros",
    ),
    leve(
      "Todos los movimientos de Presidencia en la partida 46001 vinculados por nombre desde el alta de la convocatoria. Se incluyen otras ayudas, centros y ejercicios. Los importes se agrupan por fecha y centro. Un apunte posterior con la misma cuantía solo ofrece una pista.",
    ),
    tabla(
      lista,
      [
        ["fecha", "Movimiento", dia],
        ["ejercicio", "Periodo"],
        ["centro", "Centro"],
        ["apuntes", "Apuntes", num, "derecha"],
        ["euros", "Importe", dinero, "derecha"],
        ["suma", "Cuantía del anexo", (v) => (v ? badge("Misma cifra", "neutro") : "—")],
        ["url", "Documento", (v) => oficial(v, "ZIP")],
      ],
      {
        nombre: "Transferencias de Presidencia · " + f.municipio + " · BDNS " + f.bdns,
        buscar: false,
        limite: 8,
        orden: ["fecha", 1],
        extra: [
          ["nif", "NIF vinculado"],
          ["mes", "Fichero mensual"],
        ],
      },
    ),
  );
}
function trazado(f, historial) {
  const paso = (titulo, valor, texto, prueba) =>
    div("hito", div("categoria", titulo), el("strong", "", valor), leve(texto), prueba);
  const conMov = hay(f.movimiento_1);
  const conCentro = f.centro && hay(f.obligaciones);
  const contexto = conCentro
    ? el(
        "details",
        "credito",
        el("summary", "", "Crédito y ejecución del programa " + f.programa + " · " + f.anio),
        leve(
          "Transferencias a ayuntamientos del centro " +
            f.centro +
            " · G46001. Incluye otras ayudas. Cada importe comprende el programa y se comparte entre municipios.",
        ),
        indicadores(
          ["Presupuesto inicial", dinero(f.inicial)],
          ["Definitivo", dinero(f.definitivo)],
          ["Obligaciones reconocidas", dinero(f.obligaciones)],
          ["Pagado en NEFIS", dinero(f.pagos_nefis), "Acumulado a " + MESES[f.acumulado] + " de " + f.anio],
        ),
        f.hay_movimientos
          ? enlace(
              "./tesoreria?vista=contraste&anio=" + f.anio + "&ente=G001&centro=" + f.centro + "&eco=46001",
              "Comparar la partida completa, con todos sus programas →",
            )
          : null,
      )
    : null;
  return div(
    "rastro",
    div("entre", el("h3", "", f.municipio + " · " + f.linea + " " + f.anio), estadoFondo(f.estado, f)),
    div(
      "recorrido",
      paso(
        "01 · Convocatoria",
        dinero(f.presupuesto_bdns),
        "Presupuesto de la convocatoria completa. Alta el " + dia(f.recepcion) + ".",
        convocatoria(f.bdns),
      ),
      paso("02 · Asignación", dinero(f.anexo), "Anexo de la resolución · fila " + f.orden, documento(f)),
      paso(
        "03 · Concesión",
        dinero(f.registro),
        f.concesion ? "Referencia BDNS · " + f.concesion : "Sin fila en BDNS",
        f.concesion ? enlace("./explorar?q=" + encodeURIComponent(f.concesion), "Buscar concesión →") : null,
      ),
      paso(
        "04 · GVA Oberta",
        dinero(f.gva),
        f.hay_gva ? "Cruce por código BDNS y NIF" : "La convocatoria no figura en esta serie",
        enlace("./explorar?q=" + f.bdns, "Ver convocatoria →"),
      ),
      paso(
        "05 · Pago declarado",
        dinero(f.pagado),
        hay(f.pagado) ? "Campo de la misma concesión de la Generalitat" : "Sin dato en esta concesión de GVA",
        receptor(f.nif, f.nif),
      ),
    ),
    leve(
      "Entidad local · " +
        f.dir3 +
        " · " +
        f.nif +
        ". El código de la convocatoria y el NIF enlazan los registros. Un cero en «Pagado» no prueba que falte el pago.",
    ),
    f.archivo_bdns
      ? alerta(
          "El registro de la BDNS procede de la copia del " +
            dia(f.archivo_bdns) +
            ". La consulta actual ya no devuelve el detalle de esta convocatoria.",
        )
      : null,
    f.credito
      ? div(
          "enlaces",
          oficial(
            f.pdf + "#page=" + f.pag_credito,
            "Línea " +
              f.credito +
              (f.programa ? " · Programa " + f.programa : "") +
              " · pág. " +
              f.pag_credito,
          ),
        )
      : null,
    contexto,
    div(
      "tesoreria-fcm",
      div("entre", el("h4", "", "Contraste con tesorería"), badge(f.tesoreria, conMov ? "" : "neutro")),
      conMov
        ? div(
            "apuntes-fcm",
            [1, 2]
              .filter((i) => hay(f["movimiento_" + i]))
              .map((i) =>
                div(
                  "",
                  el("strong", "", dinero(f["movimiento_" + i])),
                  leve(dia(f["fecha_" + i])),
                  oficial(f["archivo_" + i], "Movimientos · " + MESES[f["fichero_" + i]]),
                ),
              ),
          )
        : null,
      conMov
        ? leve(
            "El nombre del tercero corresponde a un único NIF del directorio. La cuantía coincide con el anexo. El fichero de tesorería no incluye la referencia de la concesión, por lo que la relación sigue sin confirmar.",
          )
        : leve(
            f.tesoreria === "Sin cruce disponible"
              ? "Falta el programa de la resolución, un centro inequívoco o la serie de movimientos para ese año y tipo de entidad."
              : "El cruce no permite seleccionar un conjunto único de apuntes. No se puede deducir si se pagó la ayuda.",
          ),
      f.otras_convocatorias && conMov
        ? alerta(
            "La misma entidad figura con esta cuantía en otras convocatorias del Fondo (" +
              f.otras_convocatorias +
              "). Los movimientos pueden corresponder a otro ejercicio.",
          )
        : null,
    ),
    otrosMovimientos(f, historial),
    div(
      "enlaces",
      f.ine ? ficha(f.ine, "Ficha municipal →") : null,
      enlace("./inversiones" + (f.ine ? "?ine=" + f.ine : ""), "Inversiones en el territorio →"),
    ),
  );
}

function revisiones(datos, ine) {
  const todas = datos.filter((r) => (!ine || r.ine === ine) && (r.version > 1 || r.diferencia));
  const filas = todas.sort(
    (a, b) => comparar(b.observada, a.observada) || b.version - a.version || b.anio - a.anio,
  );
  return div(
    "",
    h2("Evolución de las diferencias", "revisiones"),
    leve(
      "Cada fecha indica cuándo se observó el resultado en el portal. Se conservan las diferencias de la primera lectura y las revisiones posteriores por convocatoria y NIF. El motivo del cambio puede estar en cualquiera de las fuentes.",
    ),
    consulta(
      filas,
      [
        ["cambio", "Lectura", { todos: "Todas" }],
        ["anio", "Ejercicio"],
        ["estado", "Contraste"],
      ],
      (v) =>
        tabla(
          v,
          [
            ["observada", "Observada", dia],
            [
              "municipio",
              "Entidad",
              (t, r) =>
                enlace(
                  "./fondos?bdns=" +
                    r.bdns +
                    "&dir3=" +
                    r.dir3 +
                    (r.ine ? "&ine=" + r.ine : "") +
                    "#asignacion",
                  t + " →",
                ),
              "ancha",
            ],
            ["cambio", "Lectura"],
            ["anio", "Ejercicio"],
            ["linea", "Línea"],
            ["estado", "Contraste", estadoFondo],
            ["anexo", "Anexo", dinero, "derecha"],
            ["registro", "BDNS", dinero, "derecha"],
            ["gva", "GVA", dinero, "derecha"],
            ["bdns", "Convocatoria", (v) => convocatoria(v)],
            ["version", "Versión", num, "derecha"],
          ],
          {
            nombre: "Revisiones de las asignaciones del Fondo",
            limite: 6,
            mensaje: "Sin diferencias o revisiones registradas en esta selección.",
            extra: [
              ["nif", "NIF"],
              ["ine", "Código INE"],
              ["concesion", "Concesión"],
            ],
          },
        ),
    ),
  );
}

export async function municipal() {
  const {
    seguimiento_fcm: fcm,
    revisiones_fcm,
    estado,
    movimientos_mes,
    transferencias_aa,
  } = await varios("seguimiento_fcm", "revisiones_fcm", "estado", "movimientos_mes", "transferencias_aa");
  const archivos = new Map(movimientos_mes.map((r) => [r.anio + "-" + r.mes, r.url]));
  const historial = transferencias_aa.map((r) => ({ ...r, url: archivos.get(r.anio + "-" + r.mes) }));
  const aniosMov = new Set(movimientos_mes.map((r) => r.anio));
  const lista = fcm.map((r) => ({
    ...r,
    archivo_1: archivos.get(r.anio + "-" + r.fichero_1),
    archivo_2: archivos.get(r.anio + "-" + r.fichero_2),
    hay_movimientos: aniosMov.has(r.anio),
    grupo: r.diferencia ? "Para revisar" : "Coinciden",
    delta: hay(r.registro) ? r.registro - r.anexo : null,
  }));
  const diferencias = lista.filter((d) => d.diferencia);
  const resumen = agrupar(lista, "bdns", (v, bdns) => ({
    bdns,
    anio: v[0].anio,
    linea: v[0].linea,
    filas: v.length,
    anexo: suma(v, "anexo"),
    en_bdns: v.filter((d) => hay(d.registro)).length,
    archivo_bdns: v[0].archivo_bdns,
    en_gva: v[0].hay_gva ? v.filter((d) => hay(d.gva)).length : null,
    compatibles: v.some((r) => r.tesoreria !== "Sin cruce disponible")
      ? v.filter((r) => hay(r.movimiento_1)).length
      : null,
    faltan: v.filter((d) => d.diferencia && d.estado !== "Cuantías distintas").length,
    distintas: v.filter((d) => d.estado === "Cuantías distintas").length,
  })).sort((a, b) => b.anio - a.anio || b.faltan - a.faltan || comparar(a.linea, b.linea));
  const filtro = param("ine"),
    setMun = new Map(lista.filter((d) => d.ine).map((d) => [d.ine, d.municipio]));
  const seleccion = div(""),
    contenedor = div(""),
    cambios = div(""),
    encabezado = div("");
  let actual;
  const mostrar = (r) => {
    actual = r;
    seleccion.replaceChildren(trazado(r, historial));
  };
  const elegir = (r) => {
    direccion({ bdns: r.bdns, dir3: r.dir3 });
    mostrar(r);
    seleccion.scrollIntoView({ block: "start" });
  };
  function pintar(ine) {
    const base = ine ? lista.filter((r) => r.ine === ine) : lista;
    cambios.replaceChildren(revisiones(revisiones_fcm, ine));
    const ejemplo =
      base.find((d) => (!param("dir3") || d.dir3 === param("dir3")) && d.bdns === param("bdns")) ??
      base.filter((d) => d.diferencia).sort(desc("anio"))[0] ??
      [...base].sort(desc("anio"))[0];
    mostrar(ejemplo);
    contenedor.replaceChildren(
      consulta(
        base,
        [
          ["grupo", "Resultado", { valor: ine || !ejemplo.diferencia ? "" : "Para revisar" }],
          ["anio", "Año"],
          ["linea", "Línea", { todos: "Todas" }],
          ["estado", "Detalle"],
          ["tesoreria", "Tesorería"],
        ],
        (v) => {
          const ordenadas = [...v].sort(desc("anio"));
          if (v.length && !v.includes(actual)) {
            mostrar(ordenadas[0]);
            direccion({ bdns: actual.bdns, dir3: actual.dir3 });
          }
          return tabla(
            ordenadas,
            [
              ["municipio", "Entidad", (t, r) => boton(t + " →", () => elegir(r), "texto-boton"), "ancha"],
              ["anio", "Año"],
              ["linea", "Línea"],
              ["estado", "Contraste", estadoFondo],
              ["tesoreria", "Tesorería"],
              ["anexo", "Anexo", dinero, "derecha"],
              ["registro", "BDNS", dinero, "derecha"],
              ["gva", "GVA", dinero, "derecha"],
              ["delta", "BDNS − anexo", dinero, "derecha"],
              ["pagado", "Pago GVA", dinero, "derecha"],
              ["bdns", "Convocatoria", (v) => convocatoria(v)],
              ["pagina", "Prueba", (_, r) => documento(r)],
            ],
            {
              nombre: "Fondo de Cooperación Municipal",
              extra: [
                ["dir3", "DIR3"],
                ["archivo_bdns", "Copia histórica de BDNS"],
                ["nif", "NIF"],
                ["ine", "Código INE"],
                ["concesion", "Concesión"],
                ["pdf", "PDF"],
                ["credito", "Línea de crédito"],
                ["programa", "Programa"],
                ["otras_convocatorias", "Otras convocatorias con la misma cuantía"],
                ["fecha_1", "Día 1"],
                ["movimiento_1", "Movimiento compatible 1"],
                ["archivo_1", "Fichero de movimientos 1"],
                ["fecha_2", "Día 2"],
                ["movimiento_2", "Movimiento compatible 2"],
                ["archivo_2", "Fichero de movimientos 2"],
              ],
              limite: 8,
              placeholder: "Municipio, NIF o convocatoria…",
            },
          );
        },
      ),
    );
  }
  encabezado.append(
    selector(
      "Municipio",
      [["", "Todos y entidades menores"], ...[...setMun].sort((a, b) => comparar(a[1], b[1]))],
      filtro,
      (v) => {
        direccion({ ine: v, bdns: null, dir3: null });
        pintar(v);
      },
    ),
  );
  pintar(setMun.has(filtro) ? filtro : "");
  return div(
    "ogv",
    h2("Fondo de Cooperación Municipal"),
    links([
      "./fondos?vista=historico" + (setMun.has(filtro) ? "&ine=" + filtro : ""),
      "Ver series anteriores y municipios turísticos →",
    ]),
    indicadores(
      ["Convocatorias", num(resumen.length), "Generales, despoblamiento y complementarias"],
      ["Asignaciones", num(lista.length), "Ayuntamientos y entidades locales menores"],
      [
        "Importes distintos",
        num(diferencias.filter((d) => d.estado === "Cuantías distintas").length),
        "Comparación al céntimo",
      ],
      [
        "Faltan filas",
        num(diferencias.filter((d) => d.estado !== "Cuantías distintas").length),
        "En uno o ambos registros",
      ],
    ),
    leve(
      "Se contrasta cada asignación del anexo oficial con la Base de Datos Nacional de Subvenciones y las concesiones publicadas por la Generalitat. Las diferencias pueden obedecer a revisiones, plazos o cobertura.",
    ),
    resumen.some((r) => r.archivo_bdns)
      ? alerta(
          "La BDNS ya no devuelve todas las convocatorias antiguas. Se indica la última copia de cada serie archivada.",
        )
      : null,
    tabla(
      resumen,
      [
        ["anio", "Año"],
        ["linea", "Línea"],
        ["bdns", "BDNS", (v) => convocatoria(v)],
        ["filas", "Asignaciones", num, "derecha"],
        ["anexo", "Anexo", dinero, "derecha"],
        ["en_bdns", "En BDNS", num, "derecha"],
        ...(resumen.some((r) => r.archivo_bdns)
          ? [["archivo_bdns", "Copia BDNS", (v) => (v ? dia(v) : "Actual")]]
          : []),
        ["en_gva", "En GVA", num, "derecha"],
        ["faltan", "Faltan filas", num, "derecha"],
        ["distintas", "Cuantía distinta", num, "derecha"],
        ["compatibles", "Con apuntes compatibles", num, "derecha"],
      ],
      { nombre: "Contraste por convocatoria", limite: 12, buscar: false },
    ),
    nota(
      "Si GVA Oberta todavía no registra una convocatoria entera, se compara solo con BDNS. Ese desfase se indica con un guion y queda fuera de las diferencias individuales. Los apuntes compatibles de tesorería se muestran aparte porque no identifican la concesión.",
    ),
    h2("Seguir una asignación", "asignacion"),
    leve("Selecciona una entidad en la tabla para abrir su recorrido y los documentos que lo respaldan."),
    encabezado,
    seleccion,
    contenedor,
    cambios,
    fuente(estado, "fcm", "bdns", "gva_oberta", "presupuesto_gva", "movimientos"),
  );
}

async function convocatorias() {
  const { convocatorias_gva, estado } = await varios("convocatorias_gva", "estado");
  const filas = convocatorias_gva.map((d) => ({
    ...d,
    anio: Number(d.primera.slice(0, 4)),
    tipo: d.pago_superior ? "Con algún pago superior" : "Sin pagos superiores",
  }));
  return div(
    "",
    h2("Convocatorias, concesiones y pagos"),
    leve(
      "El año corresponde a la primera concesión observada. Los importes incluyen todas las filas de la convocatoria en los ficheros de GVA Oberta del portal, incluidas las ayudas a personas físicas agregadas.",
    ),
    consulta(
      filas,
      [
        ["anio", "Primera concesión"],
        ["organo", "Organismo"],
        ["finalidad", "Finalidad"],
        ["tipo", "Pago declarado"],
      ],
      (r) => [
        indicadores(
          ["Convocatorias GVA", num(r.length)],
          ["Concedido", meur(suma(r, "concedido"))],
          ["Pagado declarado", meur(suma(r, "pagado"))],
          ["Con pago superior", num(suma(r, "pago_superior")), "Filas individuales de concesión"],
        ),
        tabla(
          r,
          [
            ["codigo", "Código GVA", (v) => enlace("./explorar?q=" + v, v)],
            ["bdns", "BDNS", (v) => convocatoria(v)],
            ["organo", "Concedente", null, "ancha"],
            ["finalidad", "Finalidad"],
            ["primera", "Desde", dia, "derecha"],
            ["ultima", "Hasta", dia, "derecha"],
            ["concesiones", "Filas", num, "derecha"],
            ["concedido", "Concedido", dinero, "derecha"],
            ["pagado", "Pagado", dinero, "derecha"],
            ["pago_superior", "Con exceso", num, "derecha"],
            ["reintegros", "Reintegros", dinero, "derecha"],
            ["devoluciones", "Devoluciones", dinero, "derecha"],
          ],
          { nombre: "Convocatorias GVA", orden: ["concedido", -1] },
        ),
      ],
    ),
    alerta(
      "Un pago declarado superior a la concesión puede deberse a ampliaciones, pagos de varios ejercicios o duplicaciones en origen. Conviene consultar el decreto y la ejecución presupuestaria antes de interpretarlo.",
    ),
    fuente(estado, "gva_oberta", "bdns"),
  );
}

async function europeos() {
  const { financiacion_convocatorias, sectores, directorio, estado } = await varios(
    "financiacion_convocatorias",
    "sectores",
    "directorio",
    "estado",
  );
  const operaciones = conNombres(
    sectores.filter((d) => ["Fondos UE", "PRTR o MRR"].includes(d.sector)),
    diccionario(directorio),
  );
  return div(
    "",
    h2("Financiación europea en las ayudas"),
    nota(
      "GVA Oberta puede repetir la misma financiación europea en cada concesión. Aquí se conserva una sola cifra por código BDNS cuando hay un único valor positivo. Si hay varias cuantías se deja sin cifra. No se asigna el importe europeo a un beneficiario individual.",
    ),
    consulta(
      financiacion_convocatorias,
      [
        ["anio", "Primera concesión"],
        ["conselleria", "Conselleria"],
      ],
      (r) => [
        indicadores(
          ["Convocatorias", num(r.length)],
          ["Concesiones con marca UE", num(suma(r, "concesiones"))],
          ["Varias cuantías UE", num(r.filter((d) => d.versiones > 1).length)],
        ),
        tabla(
          r,
          [
            ["codigo", "BDNS", (v) => convocatoria(v)],
            ["anio", "Desde"],
            ["hasta", "Hasta"],
            ["conselleria", "Conselleria", null, "ancha"],
            ["concesiones", "Concesiones", num, "derecha"],
            ["financiacion", "Financiación UE declarada", dinero, "derecha"],
            ["concedido", "Concedido en esas filas", dinero, "derecha"],
            ["versiones", "Valores UE", num, "derecha"],
          ],
          { nombre: "Fondos UE por convocatoria", orden: ["financiacion", -1] },
        ),
      ],
    ),
    h2("Operaciones con marca europea"),
    leve(
      "Solo personas jurídicas. PLACSP y REGCON marcan contratos con financiación europea. La BDNS identifica convocatorias MRR y PLACSP también informa del PRTR. Los importes son los del contrato o ayuda, no la parte financiada por Europa. Las etiquetas pueden coincidir.",
    ),
    consulta(
      operaciones,
      [
        ["sector", "Marca", { obligatorio: true }],
        ["fuente", "Fuente", { obligatorio: true }],
        ["anio", "Ejercicio", { obligatorio: true, valor: "ultimo" }],
      ],
      (v) => [
        indicadores(
          ["Entidades", num(v.length)],
          ["Registros", num(suma(v, "operaciones"))],
          ["Con importe", num(suma(v, "con_importe"))],
          ["Importe atribuible", meur(suma(v, "euros"))],
        ),
        tabla(
          v,
          [
            ["nombre", "Entidad", nombreReceptor, "ancha"],
            ["fuente", "Registro"],
            ["anio", "Año"],
            ["operaciones", "Registros", num, "derecha"],
            ["euros", "Total atribuible", dinero, "derecha"],
          ],
          {
            nombre: "Operaciones europeas",
            orden: ["euros", -1],
            extra: [
              ["sector", "Marca"],
              ["nif", "NIF"],
            ],
          },
        ),
      ],
    ),
    links(
      ["./europa", "Consultar las operaciones regionales →"],
      ["./europa?vista=cordis", "Participaciones en CORDIS →"],
      ["./investigaciones#sanidad", "Operaciones FEDER de Sanidad →"],
    ),
    fuente(estado, "placsp", "regcon", "bdns", "gva_oberta"),
  );
}

export async function fondos() {
  const secciones = {
    municipal: ["Fondo municipal", municipal],
    historico: ["Histórico del Fondo", historico],
    provincial: ["Diputación de Valencia", provincial],
    gva: ["Ayudas de la Generalitat", convocatorias],
    planes: ["Planes estratégicos", planes],
    regimenes: ["Regímenes de ayuda", regimenes],
    ue: ["Fondos europeos", europeos],
  };
  const inicial = Object.hasOwn(secciones, param("vista")) ? param("vista") : "municipal";
  const zona = div("");
  const nav = pestanas(
    Object.entries(secciones).map(([k, [t]]) => [k, t]),
    inicial,
    (k) => {
      direccion({ vista: k });
      cargarEn(zona, secciones[k][1]);
    },
  );
  await cargarEn(zona, secciones[inicial][1]);
  return div("ogv fondos", nav, zona);
}

const rutaBDNS = "https://www.infosubvenciones.es/bdnstrans/api/planesestrategicos";
const administracion = { A: "Autonómica", L: "Local", O: "Otros organismos" };
const condiciones = (estado, k) =>
  div(
    "antecedentes",
    leve(
      "Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas · IGAE. Consulta del " +
        dia(estado.fuentes.find((f) => f.id === k)?.verificado) +
        ". Los datos pueden sufrir rectificaciones o retiradas.",
    ),
    oficial("https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal", "Condiciones de reutilización"),
  );
async function planes() {
  const {
    planes_ayudas: planes,
    planes_documentos: documentos,
    estado,
  } = await varios("planes_ayudas", "planes_documentos", "estado");
  const agruparDocs = new Map();
  for (const d of documentos) {
    if (!agruparDocs.has(d.plan)) agruparDocs.set(d.plan, []);
    agruparDocs.get(d.plan).push(d);
  }
  const adm = param("adm");
  const lista = adm ? planes.filter((p) => p.adm === adm) : planes;
  const enlaceDoc = (n, r) => {
    if (!n) return "—";
    const enlaces = agruparDocs
      .get(r.plan)
      .map((d) =>
        oficial(
          rutaBDNS + "/documentos?idDocumento=" + d.documento,
          (d.clase ?? "Documento") + (d.ejercicio ? " · " + d.ejercicio : ""),
        ),
      );
    if (n === 1) return enlaces[0];
    return el("details", "", el("summary", "", num(n) + " documentos"), div("enlaces", ...enlaces));
  };
  return div(
    "",
    h2("Planes estratégicos de subvenciones"),
    nota(
      "Un plan explica qué pretende conseguir cada administración y durante qué periodo. Sus previsiones pueden cambiar. Para verificar una concesión hay que contrastar la convocatoria y el registro de ayudas.",
    ),
    adm ? links(["./fondos?vista=planes", "Ver todos los ámbitos →"]) : null,
    lista.length
      ? consulta(
          lista,
          [
            ["tipo", "Administración", { formato: (v) => administracion[v] }],
            ["ambito", "Ámbito"],
            ["anio", "Vigencia desde"],
            ["hasta", "Vigencia hasta"],
          ],
          (v) => [
            indicadores(
              ["Planes", num(v.length)],
              ["Ámbitos", num(unicos(v, "ambito").length)],
              ["Documentos", num(suma(v, "documentos")), "Incluye anexos y revisiones"],
            ),
            tabla(
              v,
              [
                ["descripcion", "Plan", (t, r) => oficial(rutaBDNS + "?idPES=" + r.plan, t), "ancha"],
                ["ambito", "Ámbito", (v, r) => (r.adm && r.adm !== "GVA" ? ficha(r.adm, v) : v)],
                ["anio", "Desde"],
                ["hasta", "Hasta"],
                ["aprobado", "Aprobación", dia],
                ["documentos", "Plan y anexos", enlaceDoc, "ancha"],
              ],
              {
                nombre: "Planes estratégicos",
                limite: 8,
                orden: ["aprobado", -1],
                extra: [
                  ["plan", "ID del plan"],
                  ["tipo", "Administración"],
                  ["clase", "Clase"],
                ],
              },
            ),
          ],
        )
      : nota("No consta un plan con el código de esta administración en los ámbitos consultados."),
    condiciones(estado, "planes_ayudas"),
    fuente(estado, "planes_ayudas"),
  );
}

async function regimenes() {
  const { estado, regimen_contraste } = await varios("estado", "regimen_contraste");
  const vistas = { ayudasestado: "Ayudas de Estado", minimis: "De minimis" };
  const nif = param("nif")?.toUpperCase();
  const filtro = /^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$/.test(nif) ? nif : "";
  let tipo = Object.hasOwn(vistas, param("tipo")) ? param("tipo") : "ayudasestado";
  const zona = div("");
  const ver = async () => {
    const k = tipo,
      d = await varios(k, k + "_resumen");
    const marcadas = new Map(regimen_contraste.filter((t) => t.regimen === k).map((t) => [t.codigo, t]));
    const serie = filtro ? d[k].filter((r) => r.nif === filtro) : d[k];
    const datos = serie.map((r) => {
      const c = marcadas.get(r.codigo);
      return {
        ...r,
        cruce:
          c?.publicaciones === 1
            ? "Concesión vinculada"
            : c?.publicaciones > 1
              ? "Varias coincidencias"
              : "Sin cruce exacto",
        nombre: r.nombre ?? r.nif,
      };
    });
    const resumen = d[k + "_resumen"];
    return [
      h2(vistas[k] + (filtro ? " · " + filtro : "")),
      !filtro
        ? leve(
            "El registro recoge " +
              num(suma(resumen, "apuntes")) +
              " entradas de los órganos consultados. La tabla incluye " +
              num(datos.length) +
              " con NIF de persona jurídica.",
          )
        : links(
            ["./explorar?nif=" + filtro, "Volver a la ficha →"],
            ["./fondos?vista=regimenes&tipo=" + k, "Ver todas las entidades →"],
          ),
      datos.length
        ? consulta(
            datos,
            [
              ["anio", "Año", { valor: filtro ? "" : "ultimo" }],
              ["tipo", "Administración", { formato: (v) => administracion[v] }],
              ["convocante", "Convocante"],
              ["cruce", "Cruce con BDNS"],
            ],
            (v) => [
              indicadores(
                ["Concesiones", num(v.length)],
                ["Entidades", num(unicos(v, "nif").length)],
                ["Ayuda equivalente", meur(suma(v, "equivalente"))],
                ["Con cruce exacto", num(v.filter((r) => r.cruce === "Concesión vinculada").length)],
              ),
              tabla(
                v,
                [
                  ["nombre", "Entidad", nombreReceptor, "ancha"],
                  ["bdns", "Convocatoria", convocatoria],
                  ["codigo", "Concesión"],
                  ["fecha", "Fecha", dia],
                  ["equivalente", "Equivalente", dinero, "derecha"],
                  ...(k === "ayudasestado"
                    ? [
                        ["nominal", "Nominal", dinero, "derecha"],
                        [
                          "expediente_ue",
                          "Expediente UE",
                          (x) =>
                            /^SA\.\d+$/.test(x)
                              ? oficial("https://competition-cases.ec.europa.eu/cases/" + x, x)
                              : x,
                        ],
                      ]
                    : []),
                  ["cruce", "Cruce con BDNS"],
                  ["instrumento", "Instrumento"],
                  ["reglamento", "Reglamento", null, "ancha"],
                  ["sector", "Actividad", null, "ancha"],
                ],
                {
                  nombre: vistas[k],
                  orden: ["equivalente", -1],
                  extra: [
                    ["nif", "NIF"],
                    ["convocante", "Convocante"],
                    ["objetivo", "Objetivo"],
                    ["anio", "Año"],
                  ],
                },
              ),
            ],
          )
        : nota("No constan filas para esta entidad en el régimen seleccionado."),
      leve(
        "El enlace exacto requiere el mismo código de concesión, convocatoria, fecha y NIF en la tabla general de BDNS. Las coberturas pueden diferir. El equivalente de ayuda representa la ventaja económica declarada, que puede ser inferior al nominal de un préstamo o garantía.",
      ),
      condiciones(estado, k),
      fuente(estado, k, "bdns"),
    ];
  };
  const nav = pestanas(Object.entries(vistas), tipo, (v) => {
    tipo = v;
    direccion({ tipo: v });
    cargarEn(zona, ver);
  });
  await cargarEn(zona, ver);
  return div(
    "",
    nota(
      "Ambos regímenes describen concesiones ya publicadas en otros registros. Evita sumar sus importes a los de BDNS o GVA Oberta.",
    ),
    nav,
    zona,
  );
}

async function historico() {
  const {
    ediciones_fcm: ediciones,
    historico_fcm: anexos,
    estado,
  } = await varios("ediciones_fcm", "historico_fcm", "estado");
  const municipios = new Map(anexos.filter((d) => d.ine).map((d) => [d.ine, d.municipio]));
  const elegido = municipios.has(param("ine")) ? param("ine") : "";
  const abierto = div("");
  const verMunicipio = (ine) => {
    const v = ine ? anexos.filter((d) => d.ine === ine) : anexos;
    abierto.replaceChildren(
      consulta(
        v,
        [
          ["linea", "Línea", { todos: "Todas" }],
          ["anio", "Año"],
          ["vinculo", "Identificación"],
        ],
        (filas) => [
          tabla(
            filas,
            [
              ["municipio", "Entidad", (t, r) => ficha(r.ine, t), "ancha"],
              ["anio", "Año"],
              ["linea", "Línea"],
              ["anexo", "Asignación", dinero, "derecha"],
              ["signatura", "DOGV", (x, r) => oficial(r.url, x)],
              ["orden", "Fila", num, "derecha"],
              ["vinculo", "Identificación"],
              [
                "bdns",
                "Contraste",
                (x, r) =>
                  x
                    ? enlace(
                        "./fondos?bdns=" +
                          x +
                          "&dir3=" +
                          r.dir3 +
                          (r.ine ? "&ine=" + r.ine : "") +
                          "#asignacion",
                        x + " →",
                      )
                    : "—",
              ],
              ["pagina", "PDF", (x, r) => (r.pdf ? documento(r) : "—")],
              ["dir3", "DIR3"],
            ],
            {
              nombre: "Asignaciones históricas del Fondo",
              orden: ["anio", -1],
              placeholder: "Localidad, DIR3 o convocatoria…",
              extra: [
                ["ine", "Código INE"],
                ["nif", "NIF"],
                ["literal", "Topónimo del anexo"],
                ["provincia", "Provincia en el texto"],
                ["url", "Disposición"],
                ["pdf", "PDF del anexo"],
              ],
            },
          ),
        ],
      ),
    );
  };
  verMunicipio(elegido);
  const control = selector(
    "Municipio",
    [["", "Todos y entidades menores"], ...[...municipios].sort((a, b) => comparar(a[1], b[1]))],
    elegido,
    (v) => {
      direccion({ ine: v });
      verMunicipio(v);
    },
  );
  const inciertas = anexos.filter((d) => !d.dir3);
  const convocatorias = ediciones.filter((d) => d.bdns);
  return div(
    "",
    h2("Histórico del Fondo de Cooperación Municipal"),
    nota(
      "El DOGV incluye convocatorias anteriores al registro autonómico de subvenciones y una línea específica para municipios turísticos. La dotación de cada línea y el reparto de sus anexos se muestran por separado.",
    ),
    indicadores(
      ["Líneas anuales", num(ediciones.length)],
      ["Con reparto extraído", num(ediciones.filter((d) => d.filas).length)],
      ["Asignaciones", num(anexos.length), "Una fila por entidad y anexo"],
      ["Con contraste BDNS", num(convocatorias.length), "Líneas con concesiones consultadas"],
    ),
    el("h3", "", "Asignaciones por entidad"),
    control,
    abierto,
    inciertas.length
      ? alerta(
          "Hay filas cuyo topónimo y provincia no concuerdan. Se mantienen en el total del anexo y quedan fuera de las fichas municipales.",
          el(
            "ul",
            "",
            inciertas.map((r) =>
              el(
                "li",
                "",
                r.literal + " · " + r.provincia + " · " + dinero(r.anexo) + " · ",
                oficial(r.url, "DOGV " + r.signatura),
              ),
            ),
          ),
        )
      : null,
    h2("Dotación y cobertura de cada ejercicio"),
    leve(
      "Todas las localidades. Un importe máximo fija un límite. Si no se ha recuperado el anexo, el reparto queda en blanco. La diferencia se calcula restando la dotación a la suma de las filas del anexo. Ninguna de las dos cantidades acredita pagos.",
    ),
    consulta(
      ediciones,
      [
        ["linea", "Línea", { todos: "Todas" }],
        ["anio", "Año"],
        ["origen", "Reparto disponible"],
      ],
      (v) =>
        tabla(
          v,
          [
            ["anio", "Año"],
            ["linea", "Línea"],
            ["dotacion", "Dotación", (x, r) => dinero(x) + (r.maximo ? " (máx.)" : ""), "derecha"],
            ["filas", "Filas", num, "derecha"],
            ["reparto", "Suma del anexo", dinero, "derecha"],
            ["desfase", "Diferencia", dinero, "derecha"],
            ["origen", "Detalle"],
            ["partida", "Línea de crédito"],
            ["signatura", "DOGV", (x, r) => oficial(r.url, x)],
            ["correccion", "Corrección", (x, r) => (x ? oficial(r.url_cambio, x) : "—")],
            ["bdns", "BDNS", (x) => convocatoria(x)],
          ],
          {
            nombre: "Resoluciones del Fondo de Cooperación Municipal",
            orden: ["anio", -1],
            buscar: false,
            extra: [
              ["fecha", "Publicación"],
              ["rectificada", "Rectificación"],
              ["maximo", "Cuantía máxima"],
              ["sin_identificar", "Sin identificación"],
              ["url", "Disposición"],
              ["url_cambio", "Rectificación en el DOGV"],
            ],
          },
        ),
    ),
    leve(
      "La tabla reúne las resoluciones de asignación y sus correcciones. Para cada ejercicio y línea se contrasta el anexo publicado por la BDNS con el texto del DOGV cuando ambos incluyen el reparto. Si solo se dispone de uno, se indica cuál. Las asignaciones de los PDF históricos sin detalle de concesiones se incluyen únicamente en esta serie.",
    ),
    links(
      ["./mapa?medida=fcm", "Ver mapa del Fondo →"],
      ["./fondos", "Comparar con BDNS, GVA y tesorería →"],
    ),
    fuente(estado, "dogv_fcm", "fcm"),
  );
}

function actosProvinciales(anuncios) {
  const describir = (d) => {
    if (d.sustituida) return "Sustituida por " + d.sustituida;
    if (d.corrige) return "Corrige " + d.corrige;
    if (d.orden_de) return "Orden de pago de " + d.orden_de;
    return d.acto;
  };
  return tabla(
    anuncios.map((d) => ({ ...d, descripcion: describir(d) })),
    [
      ["numero", "BOP", (v, r) => oficial(r.pdf, v)],
      ["fecha", "Publicado", dia],
      ["linea", "Línea"],
      ["descripcion", "Acto", (v, r) => (r.vigente ? v : badge(v, "neutro"))],
      ["filas", "Filas", num, "derecha"],
      ["total", "Total impreso", dinero, "derecha"],
      [
        "suma",
        "Suma legible",
        (v, r) => (r.no_legibles ? badge(dinero(v) + " · parcial", "aviso") : dinero(v)),
        "derecha",
      ],
    ],
    {
      nombre: "Anuncios del Fondo provincial",
      orden: ["fecha", -1],
      limite: 6,
      extra: [
        ["anio", "Ejercicio"],
        ["titulo", "Sumario"],
        ["vigente", "Cuenta en el reparto"],
        ["no_legibles", "Cifras sin interpretar"],
        ["pdf", "PDF"],
      ],
    },
  );
}

async function provincial() {
  const {
    bop_fondo: detalle,
    bop_anuncios: anuncios,
    estado,
  } = await varios("bop_fondo", "bop_anuncios", "estado");
  const docs = new Map(anuncios.map((a) => [a.numero, a]));
  const originales = new Map(detalle.map((r) => [r.numero + "|" + r.entidad, r]));
  const filas = detalle
    .filter((r) => r.vigente)
    .map((r) => {
      const d = docs.get(r.numero),
        antes = originales.get(d.corrige + "|" + r.entidad);
      return {
        ...r,
        codigo: r.ine ?? r.entidad,
        fecha: d.fecha,
        paginaPdf: d.pdf + "#page=" + r.pagina,
        corrige: d.corrige,
        original: antes?.importe ?? null,
        anterior: antes ? docs.get(antes.numero).pdf + "#page=" + antes.pagina : null,
      };
    });
  const nombres = new Map(filas.map((r) => [r.codigo, r.entidad]));
  const inicial = nombres.has(param("ine"));
  return div(
    "",
    h2("Aportaciones de la Diputación de Valencia"),
    leve(
      "Cada tramo figura por separado. Solo se suman los importes legibles del reparto vigente. Las aportaciones de la Generalitat se consultan aparte.",
    ),
    consulta(
      filas,
      [
        ["codigo", "Entidad local", { url: "ine", todos: "Todas", formato: (v) => nombres.get(v) }],
        ["anio", "Ejercicio", { url: "anio", valor: inicial ? "" : "ultimo" }],
        ["linea", "Línea", { url: "linea", todos: "Todas" }],
      ],
      (v, sel) => {
        const numeros = new Set(v.map((r) => r.numero));
        const faltan = v.filter((r) => !hay(r.importe));
        const relacionadas = anuncios.filter(
          (a) =>
            (!sel.anio || String(a.anio) === sel.anio) &&
            (!sel.linea || sel.linea === a.linea) &&
            (!sel.codigo || numeros.has(a.numero) || numeros.has(a.sustituida) || numeros.has(a.orden_de)),
        );
        const ine = v[0]?.ine && sel.codigo ? "&ine=" + v[0].ine : "";
        return [
          indicadores(
            [
              "Suma legible",
              dinero(suma(v, "importe")),
              faltan.length ? "Importe parcial" : "Asignaciones provinciales",
            ],
            ["Entidades", num(unicos(v, "entidad").length), num(unicos(v, "ine").length) + " municipios"],
            ["Asignaciones", num(v.length), num(numeros.size) + " anexos vigentes"],
          ),
          ...faltan.map((r) =>
            alerta(
              "Para " + r.entidad + " el ",
              oficial(r.paginaPdf, "BOP " + r.numero),
              " imprime «" + r.literal + "». Se excluye esa cifra del cálculo.",
            ),
          ),
          tabla(
            v,
            [
              [
                "entidad",
                "Entidad",
                (nombre, r) => (r.ine ? ficha(r.ine, nombre) : nombre + " · ELM"),
                "ancha",
              ],
              ["anio", "Ejercicio"],
              [
                "importe",
                "Asignación",
                (n, r) => (hay(n) ? dinero(n) : badge("Revisar · " + r.literal, "aviso")),
                "derecha",
              ],
              ["linea", "Línea"],
              ["numero", "BOP", (n, r) => oficial(r.paginaPdf, n + " · pág. " + r.pagina)],
              ...(v.some((r) => r.corrige)
                ? [
                    [
                      "original",
                      "Antes de corregir",
                      (n, r) =>
                        r.anterior ? oficial(r.anterior, dinero(n)) : r.corrige ? badge("Incorporada") : "—",
                      "derecha",
                    ],
                  ]
                : []),
            ],
            {
              nombre: "Asignaciones provinciales vigentes",
              orden: ["anio", -1],
              extra: [
                ["ine", "Código INE"],
                ["enlace", "Identificación"],
                ["fecha", "Publicación"],
                ["literal", "Texto del importe"],
                ["paginaPdf", "Anexo"],
                ["corrige", "Sustituye a"],
                ["anterior", "Documento previo"],
              ],
            },
          ),
          links(["./fondos?vista=historico" + ine, "Ver las asignaciones de la Generalitat →"]),
          h2("Anuncios, correcciones y órdenes de pago"),
          leve(
            "Los totales del boletín corresponden al anexo completo, aunque se filtre por entidad. Una orden de pago con el mismo reparto aparece vinculada a su anuncio y queda fuera de las sumas.",
          ),
          actosProvinciales(relacionadas),
        ];
      },
    ),
    nota(
      "ELM significa entidad local menor. Solo se recogen los anuncios localizados en el boletín. Un ejercicio sin reparto visible puede tener documentación pendiente de localizar.",
    ),
    fuente(estado, "bop_fondo"),
  );
}
