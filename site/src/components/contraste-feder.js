// Solo se coteja un cierre mensual del programa autonómico con su comunicación.
export function contrasteFeder(operaciones, envios) {
  const propias = operaciones.filter((f) => f.ambito === "CV");
  const corte = propias[0]?.corte;
  if (!corte || propias.some((f) => f.corte !== corte)) return null;
  const periodo = corte.slice(0, 7);
  const [anio, mes] = periodo.split("-").map(Number);
  if (new Date(Date.UTC(anio, mes, 0)).toISOString().slice(0, 10) !== corte) return null;
  const europeos = envios.filter((f) => f.fondo === "FEDER" && f.periodo === periodo);
  if (!europeos.length || new Set(europeos.map((x) => x.comunicacion)).size !== 1) return null;
  const filas = new Map();
  for (const [datos, campo] of [
    [propias, "coste"],
    [europeos, "seleccionado"],
  ]) {
    for (const fila of datos) {
      if (!Number.isFinite(fila[campo])) return null;
      const { eje, objetivo } = fila;
      const clave = eje + " · " + objetivo;
      const grupo = filas.get(clave) ?? { eje, objetivo, n: 0, coste: 0, seleccionado: 0 };
      grupo[campo] += Math.round(fila[campo] * 100);
      if (campo === "coste") {
        grupo.n++;
        grupo.finalidad = fila.finalidad;
      }
      filas.set(clave, grupo);
    }
  }
  const grupos = Array.from(filas.values()).filter((r) => r.n > 0 || r.seleccionado !== 0);
  const objetivo = grupos.map((r) => ({
    ...r,
    coste: r.coste / 100,
    seleccionado: r.seleccionado / 100,
    diferencia: (r.coste - r.seleccionado) / 100,
  }));
  const total = (k) => grupos.reduce((v, r) => v + r[k], 0);
  return {
    periodo,
    coste: total("coste") / 100,
    seleccionado: total("seleccionado") / 100,
    diferencia: (total("coste") - total("seleccionado")) / 100,
    filas: objetivo,
  };
}
