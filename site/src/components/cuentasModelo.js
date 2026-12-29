import { aniosDisponibles } from "./fmt.js";
import { asc, hay } from "./modelo.js";

export function vigente(anios, actual = new Date().getFullYear()) {
  if (!anios.length) return null;
  const disponibles = anios.filter((a) => a <= actual);
  return disponibles.length ? Math.max(...disponibles) : Math.min(...anios);
}

export const periodos = (filas, fase) => aniosDisponibles(filas.filter((d) => d[fase] != null));

export function fases(filas, presupuesto, liquidacion) {
  const propias = new Map(filas.filter((d) => d.anio === liquidacion).map((d) => [d.ine, d]));
  return filas
    .filter((d) => d.anio === presupuesto)
    .map((p) => {
      const f = propias.get(p.ine);
      const pre = p.presupuesto,
        liq = f?.liquidacion;
      const falta =
        !pre && !liq
          ? "Faltan ambas"
          : !pre
            ? "Falta presupuesto"
            : !liq
              ? "Falta liquidación"
              : "Ambas disponibles";
      return {
        ine: p.ine,
        nombre: p.nombre,
        provincia: { "03": "Alicante", 12: "Castellón", 46: "Valencia" }[p.ine.slice(0, 2)],
        pre,
        liq,
        presupuesto,
        liquidacion,
        falta,
        control: p.control_bop,
        inicial: p.consolidado_inicial ?? p.ayto_inicial ?? p.aprobado ?? p.credito_cierre,
        obligaciones: f?.consolidado_obligaciones ?? f?.ayto_obligaciones ?? f?.obligaciones_cuenta,
        alcance_inicial: pre === "Hacienda" ? "Consolidado" : pre ? "Ayuntamiento" : null,
        alcance_cierre: liq === "Hacienda" ? "Consolidado" : liq ? "Ayuntamiento" : null,
        registro: f?.registro,
        rendicion: f?.rendicion,
        fecha_dudosa: f?.fecha_dudosa,
        presentada: f?.presentada,
        corte: f?.corte,
        contraste: f?.contraste,
        cotejo: f?.contraste
          ? f.contraste === "Coincide"
            ? "Coinciden"
            : "Con diferencias"
          : "Sin contraste",
      };
    })
    .sort(asc("nombre"));
}

export function compararCapitulos(hacienda, cuenta, documentos) {
  const columnas = new Map();
  for (const [prefijo, filas] of [
    ["h", hacienda],
    ["s", cuenta],
    ["d", documentos],
  ]) {
    for (const f of filas) {
      const k = f.capitulo;
      if (!columnas.has(k)) columnas.set(k, { capitulo: k });
      const t = columnas.get(k);
      for (const campo of ["inicial", "definitivo", "obligaciones", "pagos"]) {
        if (hay(f[campo])) t[prefijo + "_" + campo] = f[campo];
      }
    }
  }
  return [...columnas.values()]
    .map((t) => {
      const diff = ["definitivo", "obligaciones", "pagos"].filter(
        (k) =>
          hay(t["h_" + k]) &&
          hay(t["s_" + k]) &&
          Math.round(t["h_" + k] * 100) !== Math.round(t["s_" + k] * 100),
      );
      return { ...t, diferencias: diff.join(", ") || null };
    })
    .sort(asc("capitulo"));
}

export function rastroPorContrato(filas) {
  const lista = new Map();
  for (const f of filas) {
    if (!lista.has(f.registro_id)) lista.set(f.registro_id, { ...f, apuntes: 0, importe: 0 });
    const t = lista.get(f.registro_id);
    t.apuntes++;
    t.importe = (Math.round(t.importe * 100) + Math.round(f.importe * 100)) / 100;
  }
  return [...lista.values()];
}
