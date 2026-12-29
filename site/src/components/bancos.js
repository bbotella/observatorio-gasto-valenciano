import { num, pct } from "./fmt.js";
import { dia, dinero } from "./modelo.js";
import { consulta, div, el, leve, nota, oficial, adjudicatario, tabla } from "./ui.js";

const cuota = (v) => (v == null ? "—" : pct.format(v));

export function financiacionBancaria(contratos, registro, partido, periodo) {
  const fuentes = new Map(registro.map((r) => [r.nif, r]));
  const filas = contratos.map((r) => {
    const entidad = fuentes.get(r.nif);
    if (!entidad || entidad.banco !== r.banco) throw new Error("Falta la identificación del banco");
    const expedientes = r.contratos_gobierno_partido + r.contratos_otros + r.sin_reparto + r.sin_gobierno;
    return { ...r, ...entidad, expedientes, desde: periodo.desde, hasta: periodo.hasta };
  });
  return div(
    "ogv",
    nota(
      `Contratos de PLACSP del ${dia(periodo.desde)} al ${dia(periodo.hasta)}. `,
      "Cada fila compara un banco y una formación. La cifra de expedientes incluye las participaciones excluidas del cálculo. Si un banco aparece varias veces, se repiten sus contratos. Las filas no se deben sumar.",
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
                  d.expedientes ? adjudicatario(d.nif, v, "PLACSP") : v,
                  el("br"),
                  leve(num(d.expedientes) + (d.expedientes === 1 ? " expediente" : " expedientes")),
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
              ["expedientes", "Expedientes en la ficha"],
              ["desde", "Inicio de la serie PLACSP"],
              ["hasta", "Fin de la serie PLACSP"],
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
          ["denominacion", "Denominación registrada", (v) => v, "ancha"],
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
