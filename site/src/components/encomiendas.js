import { datos } from "./archivos.js";
import { num } from "./fmt.js";
import { dia, dinero, suma, hay } from "./modelo.js";
import { div, leve, nota, consulta, tabla, indicadores, oficial, enlace } from "./ui.js";

export async function encomiendas() {
  const filas = await datos("encomiendas");
  return div(
    "ogv",
    nota(
      "El Registro de Convenios de GVA Oberta devolvió " +
        num(filas.length) +
        " fichas al seleccionar «Encomiendas de gestión» el " +
        dia(filas[0].consulta) +
        ". Cada importe corresponde al acuerdo completo. Consulta la ficha para identificar quién aporta los fondos y durante qué años. ",
      enlace("./estado#documentos", "Ver descarga y huella →"),
    ),
    nota(
      enlace(
        "./subvenciones?marcaConvenio=Menci%C3%B3n%20en%20el%20t%C3%ADtulo#registro",
        "Consultar otros acuerdos que mencionan una encomienda en el título →",
      ),
      " El filtro oficial puede omitirlos.",
    ),
    consulta(
      filas,
      [
        ["anio", "Año de firma", { url: "anioEncomienda" }],
        ["organo", "Conselleria u organismo", { url: "organoEncomienda" }],
        ["contraste", "Comparación por identificador", { url: "cruceEncomienda" }],
        ["entidad", "Entidad externa", { todos: "Todas", url: "entidadEncomienda" }],
      ],
      (r) => {
        const comunes = r.filter((f) => hay(f.importe_convenio));
        return [
          indicadores(
            [
              "Encomiendas",
              num(r.length),
              num(r.filter((f) => f.importe === 0).length) + " con importe de cero euros",
            ],
            ["Importe registrado", dinero(suma(r, "importe")), "Puede incluir compromisos plurianuales"],
            [
              "También en convenios",
              num(comunes.length),
              "De las fichas visibles en el buscador de convenios",
            ],
          ),
          tabla(
            r,
            [
              [
                "id",
                "Ficha",
                (v, f) => div("", oficial(f.url, v), f.numero_registro && leve("N.º " + f.numero_registro)),
              ],
              ["fecha", "Firma", dia],
              ["entidad", "Entidad externa", null, "ancha"],
              ["importe", "Importe total", dinero, "derecha"],
              [
                "contraste",
                "Comparación",
                (v, f) =>
                  div(
                    "",
                    v,
                    hay(f.importe_convenio) &&
                      f.contraste.startsWith("Revisar") &&
                      leve(dia(f.fecha_firma) + " · " + dinero(f.importe_convenio)),
                  ),
                "ancha",
              ],
              ["organo", "Conselleria u organismo", null, "ancha"],
              ["titulo", "Título", null, "ancha"],
              ["tipo", "Tipo de convenio"],
            ],
            {
              nombre: "Encomiendas de gestión",
              placeholder: "Buscar por ficha, organismo, título o entidad…",
              limite: 8,
              extra: [
                ["numero_registro", "Número de registro"],
                ["fecha_firma", "Firma en convenios"],
                ["importe_convenio", "Importe en convenios"],
                ["consulta", "Fecha de consulta"],
                ["url", "Ficha GVA"],
              ],
            },
          ),
          leve(
            "El ",
            enlace("./subvenciones#convenios-de-la-generalitat", "buscador de convenios"),
            " recoge las fichas del intervalo consultado desde 1 €. Un acuerdo puede figurar en las dos tablas. No sumes sus importes ni los cuentes como pagos.",
          ),
        ];
      },
    ),
  );
}
