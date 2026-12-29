import { comparar } from "./modelo.js";

export function mandatos(alcaldias, actas) {
  const clave = (f) => f.ine + ":" + f.anio;
  const resultados = new Map(actas.map((f) => [clave(f), f]));
  const anteriores = new Map();
  return [...alcaldias]
    .sort((a, b) => a.anio - b.anio)
    .map((f) => {
      const pre = anteriores.get(f.ine);
      anteriores.set(f.ine, f);
      const acta = resultados.get(clave(f));
      const comparable = f.familia && pre?.familia;
      return {
        ...f,
        ...acta,
        previo: pre?.anio,
        anterior: pre?.partido,
        familiaAnterior: pre?.familia,
        cambio: !comparable
          ? null
          : f.familia !== pre.familia
            ? "Cambia"
            : f.familia === "Otros/locales"
              ? "Sin identificar"
              : "Se mantiene",
        revision: acta ? (acta.electos === acta.escala ? "Coincide" : "Difiere") : null,
      };
    })
    .sort((a, b) => b.anio - a.anio || comparar(a.municipio, b.municipio));
}

export function ultimaAlcaldia(filas, ine) {
  return filas.filter((f) => f.ine === ine).sort((a, b) => b.anio - a.anio)[0];
}

export const sigla = (f) =>
  f.partido ? f.partido + (f.inferido ? " (inferido)" : "") : "Código ICV " + f.codigo_icv;

// El BOE acredita el acto. El partido y los socios se revisan aparte.
// Acotar el dibujo no modifica las fechas de mandato que constan en la tabla.
export function limiteGobierno(tramos, actos) {
  const abierto = tramos.find((r) => !r.hasta);
  if (!abierto) return null;
  return (
    actos
      .filter((r) => r.firma > abierto.desde && r.url !== abierto.fuente)
      .map((r) => r.firma)
      .sort()[0] ?? null
  );
}
