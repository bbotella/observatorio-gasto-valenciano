// Funciones puras. Los ejercicios y periodos provienen siempre de las filas visibles.
import { nf, nf1, num, aniosDisponibles } from "./fmt.js";

export const normal = (s) =>
  String(s ?? "")
    .normalize("NFD")
    .replace(/\p{M}+/gu, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
export const comparar = new Intl.Collator("es", { numeric: true, sensitivity: "base" }).compare;
export const unicos = (datos, k) =>
  [...new Set(datos.map((d) => d[k]).filter((d) => d != null && d !== ""))].sort(comparar);
export const hay = (n) => typeof n === "number" && Number.isFinite(n);
export const suma = (filas, campo) => {
  let total = null;
  for (const f of filas) if (hay(f[campo])) total = (total ?? 0) + f[campo];
  return total == null ? null : Math.round(total * 100) / 100;
};
export const razon = (n, d) => (hay(n) && d > 0 ? n / d : null);
export const media = (filas, k) => razon(suma(filas, k), filas.filter((f) => hay(f[k])).length);
export const mediana = (numeros) => {
  const a = numeros.filter(hay).sort((a, b) => a - b);
  const i = Math.floor(a.length / 2);
  return a.length ? (a.length % 2 ? a[i] : (a[i - 1] + a[i]) / 2) : null;
};
export const por = (filas, clave) => {
  const mapa = new Map();
  for (const d of filas) {
    const k = typeof clave === "function" ? clave(d) : d[clave];
    if (!mapa.has(k)) mapa.set(k, []);
    mapa.get(k).push(d);
  }
  return mapa;
};
// Asignar trazos distintos cuando falta un ejercicio para no interpolar el hueco.
export function tramosAnuales(filas, clave) {
  let tramo = 0;
  const resultado = [];
  for (const serie of por(filas, clave).values()) {
    let anterior;
    for (const fila of serie.sort((a, b) => a.anio - b.anio)) {
      if (anterior === undefined || fila.anio !== anterior + 1) tramo++;
      resultado.push({ ...fila, tramo });
      anterior = fila.anio;
    }
  }
  return resultado;
}

export const agrupar = (filas, clave, fn) => Array.from(por(filas, clave), ([k, v]) => fn(v, k));
export const decimal = (n) => (hay(n) ? nf1.format(n) : "—");
const moneda = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR", useGrouping: "always" });
export const dinero = (n) => (hay(n) ? moneda.format(n) : "—");
export const euros = (n) => (hay(n) ? nf.format(Math.round(n)) + " €" : "—");
export const hab = (n) => (hay(n) ? decimal(n) + " €/hab." : "—");
export const dias = (n) => (hay(n) ? decimal(n) + " días" : "—");
export const porcentaje = (n) => (hay(n) ? decimal(n) + " %" : "—");
export const cuota = (n, d) => {
  const r = razon(n, d);
  return r == null ? "—" : porcentaje(100 * r);
};
export const signo = (n) => (hay(n) ? (n > 0 ? "+" : "") + num(n) : "—");
export const periodo = (r) => (r?.anio ? r.anio + (r.mes ? "-" + String(r.mes).padStart(2, "0") : "") : "—");
export const dia = (v) => {
  if (v == null || v === "") return "—";
  const s = typeof v === "number" ? new Date(v).toISOString().slice(0, 10) : String(v);
  return /^(\d{4})-(\d\d)-(\d\d)/.test(s) ? s.slice(0, 10).split("-").reverse().join("/") : s;
};
export const ultimo = (filas, k = "anio") => aniosDisponibles(filas, k)[0];
export const desc = (k) => (a, b) => (b[k] ?? -Infinity) - (a[k] ?? -Infinity);
export const asc = (k) => (a, b) => comparar(a[k] ?? "", b[k] ?? "");
export const parteNif = (nif) =>
  /^[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$/.test(nif) ? Number(nif.slice(1, 8)) % 16 : null;
export const parteRef = (ref) => {
  const digitos = String(ref).replace(/\D/g, "").slice(-6);
  return digitos ? Number(digitos) % 16 : null;
};
export const referencia = (ref) => normal(ref).replaceAll(" ", "");
export function coincidencias(filas, consulta, texto, limite = Infinity) {
  const q = normal(consulta);
  if (!q) return [];
  const partes = q.split(" ");
  const exactas = [],
    inicios = [],
    otras = [];
  for (const f of filas) {
    const nombre = texto(f);
    if (!nombre) continue;
    if (f.nif?.toLowerCase() === q || f.ine === q || nombre === q) exactas.push(f);
    else if (nombre.startsWith(q)) inicios.push(f);
    else if (partes.every((t) => nombre.includes(t))) otras.push(f);
  }
  return [...exactas, ...inicios, ...otras].slice(0, limite);
}

export function cortes(valores) {
  const serie = valores.filter(hay).sort((a, b) => a - b);
  if (!serie.length) return [];
  const positivos = serie.filter((v) => v > 0);
  const sinDeuda = serie[0] === 0 && positivos.length < 0.85 * serie.length;
  const base = sinDeuda ? positivos : serie;
  const divisiones = sinDeuda ? 4 : 5;
  const resultado = sinDeuda && positivos.length ? [0] : [];
  for (let i = 1; i < divisiones && base.length; i++) {
    const c = base[Math.ceil((i * base.length) / divisiones) - 1];
    if (c !== resultado.at(-1) && c < base.at(-1)) resultado.push(c);
  }
  return resultado;
}

export const intervalo = (valor, umbrales) => (hay(valor) ? umbrales.filter((u) => valor > u).length : -1);
export const valorCsv = (v) => {
  if (v == null) return "";
  if (typeof v === "number") return String(v).replace(".", ",");
  let s = String(v);
  if (/^[\s\u0000-\u001f]*[=+\-@]/.test(s)) s = "'" + s;
  return '"' + s.replaceAll('"', '""') + '"';
};
export function csv(filas, columnas) {
  const fila = (r) => r.map(valorCsv).join(";");
  return (
    "\uFEFF" +
    [fila(columnas.map((c) => c[1])), ...filas.map((r) => fila(columnas.map((c) => r[c[0]])))].join("\r\n")
  );
}
