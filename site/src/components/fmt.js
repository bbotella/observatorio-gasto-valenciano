// Formateadores comunes (números en castellano).
const g = {useGrouping: "always"};
export const nf = new Intl.NumberFormat("es-ES", g);
export const nf1 = new Intl.NumberFormat("es-ES", {...g, maximumFractionDigits: 1});
export const pct = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 0});
export const pct1 = new Intl.NumberFormat("es-ES", {style: "percent", maximumFractionDigits: 1});
export const eur = new Intl.NumberFormat("es-ES", {...g, style: "currency", currency: "EUR", maximumFractionDigits: 0});

/** Importe abreviado: 1,2 mM€ · 34,5 M€ · 120 k€ */
export function meur(d) {
  if (d == null || Number.isNaN(d)) return "—";
  const a = Math.abs(d);
  if (a >= 1e9) return `${nf1.format(d / 1e9)} mM€`;
  if (a >= 1e6) return `${nf1.format(d / 1e6)} M€`;
  if (a >= 1e3) return `${nf.format(Math.round(d / 1e3))} k€`;
  return `${nf.format(Math.round(d))} €`;
}

/** Eje en millones de euros */
export const ejeM = (d) => `${nf.format(d / 1e6)}`;
export const ejeMM = (d) => `${nf1.format(d / 1e9)}`;

export const fecha = (d) => (d == null ? "—" : new Date(d).toLocaleDateString("es-ES"));
export const num = (d) => (d == null ? "—" : nf.format(Number(d)));
export const pctOrDash = (d) => (d == null || Number.isNaN(d) ? "—" : pct.format(d));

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
