import { num } from "./fmt.js";
import { cortes, intervalo, hay, suma, razon, agrupar, euros, hab, dias, decimal } from "./modelo.js";

export const PROVINCIAS = { "03": "Alicante", 12: "Castellón", 46: "Valencia" };
export const PALETA = ["#d9ece2", "#a4d5c1", "#5aaf98", "#237e6b", "#0a4944"];
export const SIN_DATO = "#e1e2d9";
export const MEDIDAS = {
  gasto: [
    "Gasto liquidado por habitante",
    "eell_capitulos",
    hab,
    "Obligaciones reconocidas del ayuntamiento en la liquidación anual, divididas por la población del mismo ejercicio.",
    "eell",
  ],
  presupuesto: [
    "Presupuesto inicial por habitante",
    "eell_capitulos",
    hab,
    "Presupuesto de gastos previsto al inicio del ejercicio por cada habitante.",
    "eell",
  ],
  deuda: [
    "Deuda viva por habitante",
    "deuda",
    hab,
    "Deuda financiera a fin de año dividida por la población de ese ejercicio. Los municipios sin población anual comparable quedan en gris.",
    "deuda",
  ],
  saldo: [
    "Gastos pendientes · cuenta 413",
    "saldo",
    euros,
    "Saldo de operaciones devengadas pendientes de aplicar al presupuesto. Un saldo negativo sin cuantía publicada se muestra sin cifra.",
    "saldo",
  ],
  pmp: [
    "Periodo medio de pago",
    "pmp",
    dias,
    "Días según lo publicado por Hacienda. Muchas entidades solo comunican el dato al final de cada trimestre.",
    "pmp",
  ],
  ispa: [
    "Retribución bruta de la alcaldía",
    "ispa",
    euros,
    "Importe anual declarado por el cargo. Si hubo relevo se suman los periodos declarados, sin identificar a las personas.",
    "ispa",
  ],
  contratacion: [
    "Contratación publicada",
    "entidad_contratos_anual",
    euros,
    "Importe adjudicado sin IVA de los contratos publicados en PLACSP por los órganos asociados al municipio.",
    "placsp",
  ],
  fcm: [
    "Fondo de Cooperación Municipal",
    "historico_fcm",
    euros,
    "Asignaciones con anexo municipal extraído y provincia verificada. Las líneas se consultan por separado. Una resolución con solo dotación global queda fuera del mapa.",
    "dogv_fcm",
  ],
  dana_estado: [
    "DANA · concesiones del Estado",
    "dana_estado",
    euros,
    "Concesiones por ejercicio y línea de ayuda a ayuntamientos identificados por NIF. Se excluyen las diputaciones y las atribuciones dudosas. No mide cobros ni el total invertido por territorio.",
    "dana_estado",
  ],
  infodana: [
    "InfoDANA · inversión territorial",
    "infodana",
    euros,
    "Total territorial del visor estatal. Incluye indemnizaciones y actuaciones en curso. La Diputación y los importes sin municipio se excluyen del mapa.",
    "infodana",
  ],
  feder: [
    "FEDER · coste subvencionable",
    "cohesion",
    euros,
    "Coste subvencionable de las operaciones del programa 2014–2020 localizadas por Hacienda en un único municipio. Se excluyen actuaciones supramunicipales. La localización no implica que el beneficiario sea el ayuntamiento.",
    "cohesion",
  ],
  ue: [
    "Fondos europeos · ubicaciones",
    "ue_territorio",
    num,
    "Ubicaciones publicadas por el ICV para los programas 2014–2020, según el municipio de la ficha. Una misma operación puede estar en varios puntos. Consulta los contrastes geográficos en la tabla de actuaciones.",
    "ue_territorio",
  ],
  riesgo: [
    "Riesgo de despoblamiento",
    "municipios_riesgo",
    (v) => (v == null ? "—" : v ? "En riesgo" : "Sin marca de riesgo"),
    "Clasificación territorial del Institut Cartogràfic Valencià. El mapa de beneficiarios del fondo usa un criterio diferente.",
    "icv",
  ],
  reconstruccion: [
    "Reconstrucción municipal · DANA",
    "reconstruccion",
    euros,
    "Asignación del anexo inicial de la Orden TMD/101/2025. No mide la obra ejecutada. Los municipios sin asignación en el anexo aparecen en gris.",
    "reconstruccion",
  ],
};

export function serieMunicipal(medida, datos) {
  switch (medida) {
    case "presupuesto":
    case "gasto": {
      const campo = medida === "presupuesto" ? "inicial" : "reconocido";
      return agrupar(
        datos,
        (r) => r.codigo_ine + "-" + r.anio,
        (v) => ({
          ine: v[0].codigo_ine,
          anio: v[0].anio,
          valor: razon(suma(v, campo), v[0].poblacion),
        }),
      ).filter((r) => hay(r.valor));
    }
    case "deuda":
      return datos.map((r) => ({ ...r, valor: r.por_habitante }));
    case "contratacion":
      return agrupar(
        datos,
        (r) => r.administracion + "-" + r.anio,
        (v) => ({
          ine: v[0].administracion,
          anio: v[0].anio,
          valor: suma(v, "importe"),
        }),
      );
    case "riesgo":
      return datos.map((r) => ({ ...r, valor: r.riesgo == null ? null : Number(r.riesgo) }));
    case "ue":
      return agrupar(
        datos,
        (r) => r.ine + "-" + r.fondo,
        (v) => ({ ine: v[0].ine, fondo: v[0].fondo, valor: suma(v, "apuntes") }),
      );
    case "feder":
      return agrupar(
        datos.filter((r) => r.ine && r.cci === "2014ES16RFOP013"),
        "ine",
        (v, ine) => ({ ine, valor: suma(v, "coste") }),
      );
    case "reconstruccion":
      return datos.map((r) => ({ ...r, valor: r.concesion }));
    case "dana_estado":
      return agrupar(
        datos.filter((r) => r.ine && !r.discrepancia),
        (r) => [r.ine, r.linea, r.anio].join("|"),
        (v) => ({
          ine: v[0].ine,
          anio: v[0].anio,
          linea: v[0].linea,
          valor: suma(v, "importe"),
        }),
      );
    case "infodana":
      return datos
        .filter((r) => !r.adm.startsWith("DIP"))
        .map((r) => ({ ...r, ine: r.adm, valor: r.inversion }));
    case "pmp":
      return datos.map((r) => ({ ...r, valor: r.dias }));
    case "fcm":
      return datos.filter((r) => r.ine).map((r) => ({ ...r, valor: r.anexo }));
    default:
      return datos.map((r) => ({ ...r, valor: r.euros }));
  }
}
export function cartografia(geometrias, entidades) {
  const geo = new Map(geometrias.map((g) => [g.ine, g]));
  return entidades.map((e) => ({ ...e, ...geo.get(e.codigo_ine), ine: e.codigo_ine }));
}
export function pintarValores(municipios, datos) {
  const mapa = new Map(datos.map((d) => [d.ine, d.valor]));
  return municipios.map((m) => ({ ...m, valor: mapa.get(m.ine) ?? null }));
}
export function escala(municipios, medida) {
  const valores = municipios.map((m) => m.valor).filter(hay);
  const limites = cortes(valores);
  const colores = Array.from(
    { length: limites.length + 1 },
    (_, i) => PALETA[limites.length ? Math.round((4 * i) / limites.length) : 3],
  );
  const tono = (v) => (hay(v) ? colores[intervalo(v, limites)] : SIN_DATO);
  function texto(i) {
    if (medida === "riesgo") return MEDIDAS.riesgo[2](limites[i] ?? Math.max(...valores));
    if (!limites.length) return "Con cifra";
    const numero = medida === "pmp" ? decimal : (n) => decimal(Math.round(n * 10) / 10);
    if (i === 0) return limites[0] === 0 ? "0" : "≤ " + numero(limites[0]);
    if (i === limites.length) return "> " + numero(limites.at(-1));
    return "> " + numero(limites[i - 1]) + " – " + numero(limites[i]);
  }
  const leyenda = valores.length ? colores.map((c, i) => [c, texto(i)]) : [];
  return { tono, leyenda: [...leyenda, [SIN_DATO, "Sin cifra"]] };
}

/** Población del mismo ejercicio, nunca la última conocida si falta el municipio. */
export function porEjercicio(capitulos) {
  const indice = new Map();
  for (const { codigo_ine, anio, poblacion, tramo } of capitulos) {
    if (!indice.has(anio)) indice.set(anio, new Map());
    indice.get(anio).set(codigo_ine, { poblacion, tramo });
  }
  return (anio, ine) => indice.get(anio)?.get(ine);
}
