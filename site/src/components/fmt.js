// Formateadores comunes (números en castellano).
const g = {useGrouping: "always"};
export const nf = new Intl.NumberFormat("es-ES", g);
export const nf1 = new Intl.NumberFormat("es-ES", {...g, maximumFractionDigits: 1});
export const pct = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 0});
export const pct1 = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 1});
export const eur = new Intl.NumberFormat("es-ES", {...g, style: "currency", currency: "EUR", maximumFractionDigits: 0});

/** Importe legible: 15.400 M€ · 34,5 M€ · 120.000 € (M€ = millones de euros). */
export function meur(d) {
  if (d == null || Number.isNaN(d)) return "—";
  const a = Math.abs(d);
  if (a >= 1e8) return `${nf.format(Math.round(d / 1e6))} M€`;
  if (a >= 1e6) return `${nf1.format(d / 1e6)} M€`;
  return `${nf.format(Math.round(d))} €`;
}

/** Eje de importes: 500.000 € · 2 M€ · 1.500 M€ */
export function ejeEur(d) {
  const a = Math.abs(d);
  if (a >= 1e6) return `${nf1.format(d / 1e6)} M€`;
  return `${nf.format(Math.round(d))} €`;
}

export const MESES = {1: "enero", 2: "febrero", 3: "marzo", 4: "abril", 5: "mayo", 6: "junio", 7: "julio", 8: "agosto", 9: "septiembre", 10: "octubre", 11: "noviembre", 12: "diciembre"};

/** Proporción con dos decimales como mucho: 0,45 → "+45 %" */
export const pctSigno = (d) => (d == null || Number.isNaN(d) ? "—" : `${d > 0 ? "+" : ""}${pct.format(d)}`);

/** Eje en millones de euros */
export const ejeM = (d) => `${nf.format(d / 1e6)}`;
export const ejeMM = (d) => `${nf1.format(d / 1e9)}`;

export const fecha = (d) => (d == null ? "—" : new Date(d).toLocaleDateString("es-ES"));
export const num = (d) => (d == null ? "—" : nf.format(Number(d)));
export const pctOrDash = (d) => (d == null || Number.isNaN(d) ? "—" : pct.format(d));

/** Ejercicios presentes, del más reciente al más antiguo, sin rellenar huecos. */
export function aniosDisponibles(datos, campo = "anio") {
  const anios = new Set(datos.map((d) => Number(d[campo])).filter((a) => Number.isInteger(a) && a > 0));
  return [...anios].sort((a, b) => b - a);
}

/** Muestra por separado los tramos que no son consecutivos. */
export function periodoAnual(datos, campo = "anio") {
  const tramos = [];
  for (const anio of aniosDisponibles(datos, campo).reverse()) {
    const previo = tramos.at(-1);
    if (previo && previo[1] + 1 === anio) previo[1] = anio;
    else tramos.push([anio, anio]);
  }
  return tramos.map(([a, b]) => a === b ? String(a) : `${a}–${b}`).join(", ") || "sin datos";
}

export const enlace = (url, texto = "Ficha ↗") =>
  url ? Object.assign(document.createElement("a"), {href: url, target: "_blank", rel: "noopener", textContent: texto}) : "—";

export const CAPITULOS = {
  "1": "1 · Personal",
  "2": "2 · Bienes corrientes y servicios",
  "3": "3 · Gastos financieros",
  "4": "4 · Transferencias corrientes",
  "5": "5 · Fondo de contingencia",
  "6": "6 · Inversiones reales",
  "7": "7 · Transferencias de capital",
  "8": "8 · Activos financieros",
  "9": "9 · Pasivos financieros"
};

/** Convierte valores BigInt de Arrow/Parquet en números para usarlos en Plot y d3. */
export function filas(tabla) {
  return Array.from(tabla, (d) => {
    const j = typeof d.toJSON === "function" ? d.toJSON() : d;
    const o = {};
    for (const k of Object.keys(j)) o[k] = typeof j[k] === "bigint" ? Number(j[k]) : j[k];
    return o;
  });
}

/** Nombres cortos y legibles de los indicadores (el nombre largo está en indicadores.parquet). */
export const ETIQUETA_IND = {
  oferta_unica: "Una sola oferta", menor_cerca_umbral: "Menor justo bajo el umbral", menor_cerca_umbral_acompanado: "Menor bajo el umbral, acompañado", menor_cerca_umbral_reparto: "Menor bajo el umbral, reparto entre empresas", criterios_subjetivos: "Criterios de juicio de valor mayoritarios", criterios_subjetivos_depurado: "Juicio de valor mayoritario (depurado)",
  fraccionamiento: "Posible fraccionamiento", negociado_sin_publicidad: "Negociado sin publicidad",
  plazo_corto: "Plazo de ofertas corto", emergencia: "Emergencia",
  adjudicacion_sobre_presupuesto: "Adjudicado sobre el presupuesto", oferta_sin_baja: "Varias ofertas, sin rebaja",
  menor_supera_umbral: "Menor por encima del umbral", modificacion_excesiva: "Modificados > 50 %",
  prorroga_excesiva: "Prórrogas más allá de 5 años",
  directa_no_nominativa: "Subvención directa no nominativa",
  beneficiario_recurrente_directa: "Beneficiario recurrente (directas)",
  publicacion_tardia: "Comunicación tardía a la BDNS",
  beneficiario_tambien_contratista: "Beneficiario también contratista",
  beneficiario_contratista_otro_organismo: "Beneficiario contratista de otro organismo (≥ 500.000 €)",
  oferta_unica_sda: "Una sola oferta en un sistema dinámico",
  oferta_sin_baja_ofertas_encima: "Sin rebaja y las demás ofertas por encima",
  oferta_sin_baja_unica_admitida: "Única oferta admitida, al presupuesto",
  emergencia_impropia: "Emergencia para un servicio ordinario",
  emergencia_dana_tardia: "Emergencia DANA tardía (> 6 meses)",
  plazo_corto_un_dia: "Plazo de ofertas un día corto",
  menor_igual_umbral: "Menor justo en el umbral",
  fraccionamiento_concentrado: "Fraccionamiento concentrado",
  empresa_reciente: "Empresa de menos de un año",
  empresa_reciente_sin_concurrencia: "Empresa nueva sin concurrencia (≥ 15.000 €)",
  empresa_reciente_subvencion: "Empresa beneficiaria de menos de un año",
  entidad_reciente_subvencion: "Entidad beneficiaria recién inscrita",
  linea_directa_recurrente: "Línea de concesión directa repetida",
  fraccionamiento_vinculadas: "Fraccionamiento entre empresas vinculadas",
  crecimiento_atipico_cap2: "Subida atípica del gasto corriente (cap. 2)",
  crecimiento_atipico_cap4: "Subida atípica de las transferencias corrientes (cap. 4)",
  crecimiento_atipico_cap6: "Subida atípica de las inversiones (cap. 6)",
  gasto_cap2_per_capita_extremo: "Gasto corriente por habitante muy alto (cap. 2)",
  modificaciones_credito_elevadas: "Modificaciones de crédito muy elevadas"
};

/** Valor de una alerta presupuestaria: euros por habitante o variación en %. */
export const valorPresupuesto = (indicador, v) =>
  v == null ? "—" : /per_capita/.test(indicador) ? `${nf.format(Math.round(v))} €/hab.` : pctSigno(v);

/** Corrige en pantalla los «. » que deberían ser comas en algunas descripciones de origen. */
export const limpiaDescripcion = (s) => (s ?? "").replace(/(\w\w)\. (?=[a-záéíóúñ])/g, "$1, ");

/** Tramo de población legible: «e >50.000» → «más de 50.000 habitantes». */
export const tramoTexto = (t) => {
  const s = (t ?? "").replace(/^[a-e] /, "");
  if (!s) return "—";
  if (s.startsWith("<")) return `menos de ${s.slice(1)} habitantes`;
  if (s.startsWith(">")) return `más de ${s.slice(1)} habitantes`;
  return `de ${s.replace("-", " a ")} habitantes`;
};
