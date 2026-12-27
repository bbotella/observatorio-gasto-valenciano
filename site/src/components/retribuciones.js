import { varios } from "./archivos.js";
import { fuente } from "./estado.js";
import { dinero, hay } from "./modelo.js";
import { consulta, div, leve, nota, oficial, p, tabla } from "./ui.js";

const puestos = {
  presidente: "President/a",
  vicepresidente: "Vicepresidente/a y conseller/a",
  conseller: "Vicepresidente/a y conseller/a",
  secretario_autonomico: "Secretario/a autonómico/a",
  subsecretario: "Subsecretario/a",
  director_general: "Director/a general",
};

function unir(ley, publicadas) {
  return ley.map((r) => {
    const fila = publicadas.filter((p) => p.anio === r.anio && p.puesto === puestos[r.categoria]);
    const gva = fila.length === 1 ? fila[0].retribucion_anual : null;
    const total = r.retribucion_anual_con_extras;
    return {
      ...r,
      gva,
      extras: (Math.round(total * 100) - Math.round(r.retribucion_anual * 100)) / 100,
      diferencia: hay(gva) ? (Math.round(gva * 100) - Math.round(total * 100)) / 100 : null,
    };
  });
}

export async function leyes(publicadas) {
  const { sueldos_ley, estado } = await varios("sueldos_ley", "estado");
  return div(
    "ogv",
    consulta(
      unir(sueldos_ley, publicadas),
      [["anio", "Ejercicio de la ley", { obligatorio: true, valor: "ultimo", url: "ejercicioLey" }]],
      (filas, { anio }) => {
        const base = filas.find((r) => !r.derivado);
        const derivada = filas.find((r) => r.derivado);
        const contraste = filas.filter((r) => hay(r.gva));
        return [
          p(oficial(base.url, base.fuente + " · " + base.articulo)),
          derivada &&
            nota(
              "Subsecretarías y direcciones generales no tienen tabla en esta ley. Las dos cifras se deducen de la ",
              oficial(derivada.url, "ley del ejercicio siguiente"),
              ", que mantuvo las cuantías vigentes al cierre del año anterior.",
            ),
          tabla(
            filas,
            [
              ["cargo", "Categoría", (v, r) => v + (r.derivado ? " (derivada)" : "")],
              ["retribucion_anual_con_extras", "Anual según ley", dinero, "derecha"],
              ["gva", "GVA Oberta", dinero, "derecha"],
              ["diferencia", "GVA menos ley", dinero, "derecha"],
              ["retribucion_anual", "Doce meses", dinero, "derecha"],
              ["extras", "Extras", dinero, "derecha"],
            ],
            {
              nombre: "Retribución por categoría en la ley de presupuestos",
              orden: ["retribucion_anual_con_extras", -1],
              buscar: false,
              extra: [
                ["anio", "Ejercicio"],
                ["fuente", "Fuente de la cuantía"],
                ["articulo", "Artículo"],
                ["url", "DOGV"],
                ["derivado", "Importe derivado"],
                ["pagas_extra", "N.º de pagas extra"],
                ["sueldo_base", "Sueldo base"],
                ["complemento_destino", "Destino"],
                ["complemento_especifico", "Específico"],
              ],
            },
          ),
          !contraste.length
            ? nota(
                "Para " +
                  anio +
                  " no consta una tabla de altos cargos en la copia disponible de GVA Oberta. Las celdas vacías no equivalen a cero.",
              )
            : leve(
                "GVA Oberta reúne vicepresidencias y consellerias en la misma categoría. ",
                contraste.some((r) => r.diferencia !== 0)
                  ? "Las diferencias pueden deberse a revisiones durante el ejercicio. Para conocer la causa habría que contrastarlas con los acuerdos posteriores."
                  : "Todas las cuantías comparables coinciden al céntimo.",
              ),
          leve(
            "En el CSV se incluyen los conceptos de sueldo base, destino y complemento específico cuando se detallan.",
          ),
        ];
      },
    ),
    fuente(estado, "sueldos_ley"),
  );
}
