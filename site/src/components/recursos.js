import { datos } from "./archivos.js";
import { num } from "./fmt.js";
import { dia, unicos } from "./modelo.js";
import { div, leve, consulta, tabla, indicadores, oficial, contrato, enlace, nota } from "./ui.js";

export function tablaRecursos(r, compacta = false) {
  return tabla(
    r,
    [
      [
        "resolucion",
        "Resolución",
        (v, f) =>
          div(
            "",
            oficial(f.url + "#page=" + f.pagina, v + " · pág. " + f.pagina),
            leve("Recurso " + f.recurso),
            f.nota && leve(f.nota),
          ),
        "ancha",
      ],
      ["autoridad", "Administración o entidad", null, "ancha"],
      [
        "expediente",
        "Expediente",
        (v, f) => div("", v, f.enlace && leve(contrato(f.enlace, "PLACSP · " + f.referencia))),
      ],
      ["acto", "Acto recurrido"],
      ["fallo", "Decisión"],
      ["fecha", "Fecha de portada", dia],
    ],
    {
      nombre: "Recursos especiales de contratación",
      buscar: !compacta,
      limite: compacta ? 3 : 8,
      placeholder: "Buscar expediente, resolución, órgano o recurso…",
      extra: [
        ["anio", "Año de resolución"],
        ["recurso", "Recurso"],
        ["val", "Referencia autonómica"],
        ["pagina", "Página del fallo"],
        ["nota", "Observaciones"],
        ["organo", "Órgano PLACSP"],
        ["referencia", "Referencia PLACSP"],
        ["enlace", "idEvl"],
        ["url", "PDF"],
        ["consulta", "Fecha de consulta"],
        ["sha256", "SHA-256"],
      ],
    },
  );
}

export async function recursos() {
  const filas = (await datos("recursos")).sort(
    (a, b) => b.anio - a.anio || parseInt(b.resolucion) - parseInt(a.resolucion),
  );
  return div(
    "ogv",
    nota(
      "Selección de " +
        num(filas.length) +
        " resoluciones del Tribunal Administrativo Central de Recursos Contractuales. El índice público no se ha podido obtener completo. No se pueden calcular tasas de recurso por órgano. ",
      enlace("./estado#documentos", "Ver documentos y huellas →"),
    ),
    consulta(
      filas,
      [
        ["anio", "Año de resolución", { url: "anioRecurso" }],
        ["autoridad", "Administración o entidad", { url: "autoridad", todos: "Todas" }],
        ["fallo", "Decisión", { url: "fallo", todos: "Todas" }],
        ["acto", "Acto recurrido"],
      ],
      (r) => [
        indicadores(
          ["Resoluciones", num(r.length), "El año procede del número de resolución"],
          [
            "Expedientes con enlace",
            num(unicos(r, "enlace").length),
            "Órgano, referencia e identificador verificados",
          ],
          [
            "Actos con observaciones",
            num(r.filter((f) => f.nota).length),
            "Discrepancias en la fecha o numeración",
          ],
        ),
        tablaRecursos(r),
        leve(
          "Una resolución puede agrupar recursos o afectar solo a un lote. El fallo se refiere al acto impugnado. La selección no refleja posibles actuaciones posteriores ni clasifica al adjudicatario.",
        ),
      ],
    ),
  );
}
