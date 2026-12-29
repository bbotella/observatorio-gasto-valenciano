import { num } from "./fmt.js";
import { dia, signo, agrupar, desc, dinero } from "./modelo.js";
import {
  div,
  el,
  leve,
  fuerte,
  badge,
  indicadores,
  oficial,
  tabla,
  alerta,
  enlace,
  consulta,
  panel,
  barras,
} from "./ui.js";

export const DESTINOS = {
  presidencia: "cargos#presidencia",
  alcaldias: "cargos#alcaldias",
  escrutinio: "cargos#alcaldias",
  fisabio: "subvenciones#fisabio",
  invens: "cuentas?vista=entes",
  invente: "cuentas?vista=entes",
  expedientes_locales: "cuentas?vista=documentos",
  cuentas_locales: "cuentas?vista=liquidaciones",
  programas_sociales: "sociales?vista=ayudas",
  contratos_programa: "sociales",
  convenios_registro: "subvenciones#registro",
  convenios_ayudas: "subvenciones#ayudas-convenios",
  convenios_abiertos: "subvenciones#archivo-convenios",
  encomiendas: "contratos#encomiendas",
  tacrc: "contratos#recursos",
  adac: "cargos#viajes",
  publicidad_gva: "medios#publicidad-institucional",
  dotaciones_CORTS: "partidos#grupos-parlamentarios-de-les-corts",
  dotaciones_03014: "partidos?institucion=03014#dotaciones-a-grupos-municipales-y-provinciales",
  dotaciones_46250: "partidos?institucion=46250#dotaciones-a-grupos-municipales-y-provinciales",
  dotaciones_DIP03: "partidos?institucion=DIP03#dotaciones-a-grupos-municipales-y-provinciales",
  cohesion: "europa",
  programas_ue: "europa?vista=programas",
  perceptores_mrr: "europa?vista=mrr",
  fse_mas: "europa?vista=fse",
  feder_operaciones: "europa?vista=feder",
  ue_territorio: "europa?vista=territorio",
  cordis: "europa?vista=cordis",
  deuda_provincial: "entidad?ine=DIP46",
  torrent: "local?vista=torrent",
  ligate: "local?vista=alicante",
  encargos_alicante: "local?vista=medios",
  caja_dip: "local?vista=caja",
  vlc_caja_fija: "local?vista=caja-vlc",
  infodana: "inversiones?plan=dana",
  compras_sanidad: "investigaciones#sanidad",
  planes_ayudas: "fondos?vista=planes",
  ayudasestado: "fondos?vista=regimenes",
  minimis: "fondos?vista=regimenes&tipo=minimis",
  compradores: "local?vista=organos",
  emp: "local?vista=encargos",
  cpm: "local?vista=consultas",
  vlc_pmp: "local?vista=pmp",
  vlc_ejecucion_gastos: "local",
  vlc_ejecucion_ingresos: "local?vista=ingresos",
  vlc_nominativas: "local?vista=nominativas",
  placsp: "contratos?fuente=placsp",
  regcon: "contratos?fuente=gva",
  ted: "contratos#anuncios-en-el-diario-oficial-de-la-ue-ted",
  gva_oberta: "subvenciones#generalitat-concedido-frente-a-pagado-gva-oberta",
  bdns: "subvenciones",
  borme: "contraste?vista=altas",
  sindicatura: "contraste",
  regia: "cargos#grupos-de-interes-regia",
  eell: "presupuestos#explorador-municipal",
  presupuesto_gva: "presupuestos#generalitat-valenciana",
  articulos: "normativa",
  saldo: "mapa?medida=saldo",
  deuda: "mapa?medida=deuda",
  pmp: "mapa?medida=pmp",
  ispa: "mapa?medida=ispa",
  sueldos_ley: "cargos#retribuciones",
  cesel: "servicios",
  icv: "mapa?medida=riesgo",
  compensaciones: "inversiones?plan=dana&fase=obras",
  reconstruccion: "inversiones?plan=dana&fase=obras",
  dana_estado: "inversiones?plan=dana&fase=concesiones",
  pla_obert: "inversiones",
  impulsa: "inversiones?plan=impulsa",
  planifica: "inversiones?plan=planifica",
  planifica_actos: "inversiones?plan=planifica&vistaPlan=bdns",
  registro_bancos: "partidos#bancos",
  fcm: "fondos",
  bop_fondo: "fondos?vista=provincial",
  dogv_fcm: "fondos?vista=historico",
  campanas: "investigaciones#medios",
  campanas_alc: "investigaciones#medios",
  centros_salud: "investigaciones#sanidad",
  sanidad_feder: "investigaciones#sanidad",
  incliva: "investigaciones#sanidad",
  deporte: "investigaciones#deporte",
  docentes: "investigaciones#educacion",
  cooperativas: "investigaciones#social",
  laborales: "investigaciones#social",
  asociaciones: "investigaciones#social",
  cooperacion: "investigaciones#social",
  plazos_gva: "tesoreria#plazos",
  caja: "tesoreria?serie=Caja+fija",
  movimientos: "tesoreria",
  indices: "explorar",
};
const ESTADOS = {
  ok: "Disponible",
  "sin consultar": "Sin consulta en este ciclo",
  parcial: "Actualización parcial",
  conservada: "Copia anterior",
};
const actividad = (s) => badge(ESTADOS[s] || s, s === "ok" ? "" : s === "sin consultar" ? "neutro" : "aviso");
const boletinReciente = (f) => f.boletines?.find((b) => String(b.ejercicio) === f.hasta);
function comprobacion(f) {
  const indice = f.cotejo_indice;
  if (f.verificacion_contenido) {
    const libro = f.documentos.find((d) => d.sha256_contenido);
    return (
      " · Coinciden los " + num(libro.miembros) +
      " archivos internos del libro y la hoja DIR3 al descargarlos de nuevo el " +
      dia(f.verificacion_contenido) + ". Tableau puede cambiar el empaquetado del ZIP."
    );
  }
  if (indice && f.id === "articulos")
    return (
      " · Los " +
      num(indice.articulos) +
      " artículos de " +
      num(indice.normas) +
      " normas coinciden con el índice reproducido el " +
      dia(indice.fecha)
    );
  if (indice && f.id === "borme")
    return (
      " · Último sumario con actos valencianos del " +
      dia(indice.ultimo) +
      ". Se revisaron los sumarios hasta el " +
      dia(indice.consultado_hasta) +
      ". Esta comprobación solo cubre la fecha del último boletín."
    );
  if (f.verificacion_externa) {
    const n = f.documentos.length;
    return (
      " · " +
      (n === 1
        ? "Un documento idéntico al descargarlo de nuevo"
        : num(n) + " documentos idénticos al volver a descargarlos") +
      " el " +
      dia(f.verificacion_externa)
    );
  }
  const b = boletinReciente(f);
  return b ? " · Cifras de " + b.ejercicio + " cotejadas el " + dia(b.fecha) + " con el " + b.boletin : "";
}

const explorar = (nombre, d) => (DESTINOS[d.id] ? enlace("./" + DESTINOS[d.id], nombre) : nombre);
const periodo = (d) =>
  [dia(d.desde), dia(d.hasta)]
    .filter((t) => t !== "—")
    .filter((t, i, v) => v.indexOf(t) === i)
    .join(" – ") || "Sin serie anual";
const procede = (url, r) =>
  r.id === "indices" ? enlace("./explorar", r.organismo) : oficial(url, r.organismo);
export function resumenEstado(estado) {
  const fuentes = estado.fuentes.filter((f) => f.id !== "indices");
  const incidencias = fuentes.filter((f) => ["parcial", "conservada"].includes(f.estado));
  const apartados = fuentes.filter((f) => f.estado === "sin consultar");
  const avisos = (estado.avisos ?? []).map(
    (k) =>
      ({
        borme: "BORME",
        sindicatura: "Sindicatura de Comptes",
        legal: "Normativa BOE o DOGV",
        bdgel: "Inventario de entes locales",
        dotaciones: "Dotaciones a grupos políticos",
        registros: "Registros",
        electoral: "Datos electorales",
      })[k] || k.replace("analysis.", "").replaceAll("_", " "),
  );
  return div(
    "ogv",
    indicadores(
      ["Última ejecución", dia(estado.fecha), "Actualización de la web"],
      ["Grupos de datos", num(fuentes.length), "Un grupo puede reunir varios documentos"],
      ["Con incidencias", num(incidencias.length), "Conservan datos verificados previamente"],
      ["Sin consulta en este ciclo", num(apartados.length), "Fuentes con otra frecuencia de revisión"],
    ),
    incidencias.length
      ? alerta(
          fuerte("Conviene comprobar el corte de estas fuentes."),
          el(
            "ul",
            "",
            incidencias.map((f) =>
              el("li", "", explorar(f.nombre, f), " · ", f.aviso || ESTADOS[f.estado], comprobacion(f)),
            ),
          ),
        )
      : null,
    avisos.length ? leve("Tareas con incidencias en la última ejecución · " + avisos.join(", ")) : null,
  );
}
export function cortesGrupos(estado, parlamentarios) {
  const fuentes = estado.fuentes
    .filter((f) => f.id.startsWith("dotaciones_") && (f.id === "dotaciones_CORTS") === parlamentarios)
    .map((f) => ({
      ...f,
      magnitud:
        f.id === "dotaciones_CORTS" ? "Presupuesto" : f.id === "dotaciones_DIP03" ? "Abonado" : "Asignado",
      lectura:
        f.estado === "conservada"
          ? boletinReciente(f)
            ? "Cotejo manual · " + dia(boletinReciente(f).fecha)
            : f.verificacion_externa
              ? "Cotejo adicional · " + dia(f.verificacion_externa)
              : "Copia anterior"
          : dia(f.verificado),
    }));
  return div(
    "ogv",
    tabla(
      fuentes,
      [
        ["organismo", "Institución", (s, r) => oficial(r.url, s), "ancha"],
        ["hasta", "Ejercicio"],
        ["magnitud", "Concepto"],
        ["importe_ultimo", "Total del ejercicio", dinero, "derecha"],
        ["lectura", "Comprobación"],
        [
          "fuentes_ultimo",
          "Documentos",
          (urls) =>
            div(
              "enlaces",
              ...urls.map((url, i) => oficial(url, urls.length > 1 ? "Origen " + (i + 1) : "Origen")),
            ),
        ],
      ],
      { nombre: parlamentarios ? "Último presupuesto de grupos" : "Últimas dotaciones locales" },
    ),
    fuentes.some((s) => s.estado === "conservada")
      ? leve(
          "Se mantiene la última versión de las series cuya actualización no se pudo comprobar. ",
          enlace("./estado", "Ver estado"),
        )
      : null,
  );
}

export function listado(estado) {
  const filas = estado.fuentes.map((f) => ({
    ...f,
    cobertura: periodo(f) + (f.manual ? " · Descarga manual" : ""),
    verificacion:
      f.cotejo_capitulos?.fecha ??
      f.cotejo_indice?.fecha ??
      f.verificacion_externa ??
      f.verificacion_contenido ??
      boletinReciente(f)?.fecha,
    cantidad: f.apuntes ?? f.filas,
    unidad: f.apuntes
      ? "apuntes"
      : f.id === "eell"
        ? "entidades"
        : f.id === "articulos"
          ? "artículos"
          : f.id === "indices"
            ? "NIF"
            : "filas",
  }));
  return consulta(
    filas,
    [
      ["estado", "Situación", { formato: (t) => ESTADOS[t], todos: "Todas" }],
      ["organismo", "Publica"],
    ],
    (f) =>
      tabla(
        f,
        [
          ["nombre", "Serie", explorar, "ancha"],
          ["estado", "Estado", actividad],
          ["cobertura", "Cobertura"],
          ["cantidad", "Volumen", (v, r) => (v == null ? "—" : num(v) + " " + r.unidad), "derecha"],
          ["verificado", "Última consulta", dia, "derecha"],
          [
            "verificacion",
            "Verificación adicional",
            (v, r) =>
              r.cotejo_capitulos
                ? div(
                    "",
                    dia(v),
                    leve(
                      enlace(
                        "./estado?editorDoc=CONPREL#documentos",
                        num(r.cotejo_capitulos.ediciones) +
                          (r.cotejo_capitulos.ediciones === 1 ? " edición" : " ediciones"),
                      ),
                    ),
                  )
                : dia(v),
            "derecha",
          ],
          ["url", "Organismo", procede],
        ],
        {
          nombre: "Cobertura por serie",
          limite: 12,
          placeholder: "Buscar una fuente…",
          extra: [
            ["organismo", "Publica"],
            ["unidad", "Unidad"],
            ["aviso", "Incidencia"],
          ],
        },
      ),
  );
}
export function cambiosPorRevision(estado) {
  const dic = new Map(estado.fuentes.map((s) => [s.id, s]));
  const total = new Map();
  for (const h of estado.historial) total.set(h.fecha, (total.get(h.fecha) ?? 0) + 1);
  const pendientes = new Map(total);
  return estado.historial.flatMap((h, i) => {
    const n = pendientes.get(h.fecha);
    pendientes.set(h.fecha, n - 1);
    const fechaVisible =
      dia(h.fecha) + (total.get(h.fecha) > 1 ? " · " + n + " de " + total.get(h.fecha) : "");
    return h.cambios.map((c) => ({
      ...c,
      anio: Number(h.fecha.slice(0, 4)),
      revision: i + 1,
      fecha: h.fecha,
      fechaVisible,
      nombre: dic.get(c.id)?.nombre ?? c.id,
      cambio:
        c.tipo === "alta"
          ? "Nueva serie"
          : c.tipo === "estado"
            ? ESTADOS[c.estado]
            : c.delta
              ? "Cambio de volumen"
              : "Revisión de la fuente",
    }));
  });
}
export function ultimosCambios(estado) {
  const filas = cambiosPorRevision(estado);
  const etiqueta = new Map(filas.map((f) => [f.revision, f.fechaVisible]));
  const formato = (n) => etiqueta.get(n) + (n === 1 ? " · Última con cambios" : "");
  const campos = [];
  if (new Set(filas.map((f) => f.anio)).size > 1)
    campos.push(["anio", "Año de actualización", { url: "anioRevision", reiniciar: ["revision"] }]);
  if (etiqueta.size > 1) campos.push(["revision", "Revisión", { formato, todos: "Todas" }]);
  campos.push(["cambio", "Tipo de cambio"]);
  return div(
    "ogv",
    consulta(filas, campos, (vista) =>
      tabla(
        vista,
        [
          ["fecha", "Ejecución", (_, r) => r.fechaVisible, "derecha"],
          ["nombre", "Serie", explorar],
          ["cambio", "Cambio"],
          ["delta", "Variación neta", (v) => (v ? signo(v) : "—"), "derecha"],
          ["desde", "Corte anterior", dia],
          ["hasta", "Nuevo corte", dia],
        ],
        {
          nombre: "Novedades de los datos",
          limite: 8,
          placeholder: "Filtrar novedades…",
          mensaje: "Todavía no hay dos lecturas para comparar.",
          extra: [["fechaVisible", "Revisión del día"]],
        },
      ),
    ),
    leve(
      "La variación es la diferencia en filas o apuntes entre dos ejecuciones. Una fuente puede corregir registros antiguos. Se conservan las últimas 36 revisiones con cambios. Si hay varias del mismo día, se numeran de la más antigua a la más reciente.",
    ),
  );
}

export function documentos(estado) {
  const filas = estado.fuentes.flatMap((f) =>
    (f.documentos ?? []).map((d) => ({
      ...d,
      nombre: f.nombre,
      editor: f.organismo,
      contraste: d.solo_contraste ? "Contraste de capítulos municipales" : null,
      consulta:
        d.archivo === "indice-asignaciones.json"
          ? "Búsqueda en DOGV"
          : d.archivo === "bop-valencia-fondo.json"
            ? "Búsqueda en BOP"
            : null,
      acceso: d.archivo === "indice-asignaciones.json" ? f.url : d.url,
    })),
  );
  return consulta(
    filas,
    [
      ["editor", "Organismo", { url: "editorDoc", reiniciar: ["nombre"] }],
      ["nombre", "Serie", { todos: "Todas", url: "serieDoc" }],
    ],
    (r) =>
      tabla(
        r,
        [
          ["nombre", "Serie"],
          [
            "archivo",
            "Documento",
            (v, r) => div("", oficial(r.acceso, r.consulta ?? v), r.contraste && leve(r.contraste)),
            "ancha",
          ],
          ["fecha", "Descarga", dia, "derecha"],
          ["sha256", "SHA-256", (v) => Object.assign(el("code", "", v.slice(0, 14) + "…"), { title: v })],
        ],
        {
          nombre: "Documentos de origen y huellas",
          extra: [
            ["url", "Enlace"],
            ["contraste", "Comprobación independiente"],
            ["sha256_contenido", "SHA-256 del contenido del libro"],
            ["miembros", "Archivos internos"],
          ],
          limite: 8,
        },
      ),
  );
}
export function calidad(filas) {
  const grupos = agrupar(filas, "tipo", (v, tipo) => ({ tipo, n: v.length })).sort(desc("n"));
  return div(
    "ogv",
    panel("Casos a comprobar por tipo", barras(grupos, "tipo", "n", num)),
    consulta(filas, [["tipo", "Tipo de control"]], (r) =>
      tabla(
        r,
        [
          ["fecha", "Fecha", dia, "derecha"],
          ["tipo", "Tipo"],
          ["detalle", "Detalle", null, "ancha"],
          ["organo", "Órgano"],
          ["link", "Origen", (u) => oficial(u)],
        ],
        { nombre: "Control de calidad PLACSP", limite: 6 },
      ),
    ),
  );
}
export function fuente(estado, ...ids) {
  const grupos = estado.fuentes.filter((f) => ids.includes(f.id));
  const avisos = grupos.filter((f) => f.estado === "conservada" || f.estado === "parcial");
  return div(
    "ogv antecedentes",
    avisos.length
      ? alerta(
          "Copia anterior o consulta parcial · " + avisos.map((f) => f.nombre + comprobacion(f)).join(". "),
        )
      : null,
    div(
      "enlaces",
      ...grupos.map((f) => oficial(f.url, f.nombre)),
      enlace("./estado#documentos", "Verificación y archivos →"),
    ),
  );
}

export function derivados(estado) {
  const base = "https://raw.githubusercontent.com/bbotella/observatorio-gasto-valenciano/main/site/src/data/";
  const archivos = estado.fuentes.flatMap((f) =>
    Object.entries(f.tablas ?? {}).map(([nombre, d]) => ({
      id: f.id,
      serie: f.nombre,
      organismo: f.organismo,
      tabla: nombre,
      filas: d.filas,
      cobertura: periodo(d),
      url: base + encodeURIComponent(nombre) + ".parquet",
    })),
  );
  return consulta(
    archivos,
    [
      ["organismo", "Organismo"],
      ["serie", "Serie", { todos: "Todas" }],
    ],
    (r) =>
      tabla(
        r,
        [
          ["tabla", "Parquet", (v, d) => oficial(d.url, v), "ancha"],
          ["serie", "Serie", explorar],
          ["filas", "Filas", num, "derecha"],
          ["cobertura", "Cobertura"],
        ],
        {
          nombre: "Tablas procesadas por fuente",
          orden: ["tabla", 1],
          limite: 6,
          extra: [
            ["url", "Fichero Parquet"],
            ["organismo", "Organismo"],
          ],
        },
      ),
  );
}
