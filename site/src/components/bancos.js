import { num, pct } from "./fmt.js";
import { dinero } from "./modelo.js";
import { consulta, div, el, leve, nota, oficial, adjudicatario, tabla } from "./ui.js";

const cuota = (v) => (v == null ? "—" : pct.format(v));

export function financiacionBancaria(contratos, registro, partido) {
  const fuentes = new Map(registro.map((r) => [r.nif, r]));
  const filas = contratos.map((r) => {
    const entidad = fuentes.get(r.nif);
    if (!entidad || entidad.banco !== r.banco) throw new Error("Falta la identificación del banco");
    return { ...r, ...entidad };
  });
  return div(
    "ogv",
    nota(
      "Una fila compara un banco y una formación. Si el mismo banco aparece en varias filas, se repiten sus contratos. Las filas no se deben sumar.",
    ),
    consulta(
      filas,
      [
        ["banco", "Banco", { url: "banco", reiniciar: ["partido_acreedor"] }],
        ["partido_acreedor", "Formación", { url: "formacionBanco", formato: partido, todos: "Todas" }],
      ],
      (r) =>
        tabla(
          r,
          [
            [
              "banco",
              "Banco",
              (v, d) =>
                div(
                  "",
                  adjudicatario(d.nif, v, "PLACSP"),
                  el("br"),
                  oficial(d.url, d.nif + " · pág. " + d.pagina),
                ),
            ],
            ["partido_acreedor", "Formación", partido],
            ["importe_gobierno_partido", "Con sus gobiernos", dinero, "derecha"],
            ["importe_otros", "Con otros gobiernos", dinero, "derecha"],
            ["cuota_gobierno_partido", "Cuota del banco", cuota, "derecha"],
            ["cuota_referencia", "Referencia", cuota, "derecha"],
            ["contratos_gobierno_partido", "Contratos con sus gobiernos", num, "derecha"],
            ["contratos_otros", "Con otros gobiernos (n.º)", num, "derecha"],
            ["sin_reparto", "Sin reparto (n.º)", num, "derecha"],
            ["sin_gobierno", "Sin gobierno identificado (n.º)", num, "derecha"],
            ["deuda_max", "Deuda máxima", dinero, "derecha"],
          ],
          {
            nombre: "Contratos con entidades financieras",
            placeholder: "Banco, formación o NIF…",
            extra: [
              ["denominacion", "Denominación registral"],
              ["nif", "NIF"],
              ["registro", "Código Banco de España"],
              ["edicion", "Edición"],
              ["pagina", "Página"],
              ["url", "Registro del Banco de España"],
            ],
          },
        ),
    ),
    leve(
      "Las dos columnas de exclusiones cuentan participaciones en contratos. Primero se apartan las que carecen de un importe individual verificable. Después se apartan las que carecen de un gobierno identificado. La deuda máxima es la mayor cuantía recogida en las cuentas examinadas.",
    ),
    el(
      "details",
      "",
      el("summary", "", "Identificación de las " + num(registro.length) + " entidades de crédito"),
      tabla(
        registro,
        [
          ["denominacion", "Denominación registrada", (v, d) => adjudicatario(d.nif, v, "PLACSP"), "ancha"],
          ["nif", "NIF"],
          ["registro", "Código"],
          ["edicion", "Edición"],
          ["pagina", "Documento", (p, d) => oficial(d.url, "Pág. " + p)],
        ],
        {
          nombre: "Registro de entidades de crédito",
          extra: [
            ["banco", "Banco"],
            ["url", "Documento del Banco de España"],
          ],
        },
      ),
    ),
  );
}
