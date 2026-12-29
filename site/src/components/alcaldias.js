import { varios } from "./archivos.js";
import { num } from "./fmt.js";
import { mandatos, sigla } from "./legislaturas.js";
import { agrupar, desc } from "./modelo.js";
import { consulta, div, enlace, indicadores, leve, nota, oficial, panel, tabla } from "./ui.js";

const municipio = [
  "municipio",
  "Municipio",
  (v, f) => div("", enlace("./entidad?ine=" + f.ine, v), leve(f.comarca)),
  "ancha",
];
const enlaceActa = (f) => f.url + "#page=" + f.pagina;
const cifras = [
  ["censo", "Censo"],
  ["votantes", "Votantes"],
  ["blancos", "En blanco"],
  ["validos", "Válidos"],
  ["nulos", "Nulos"],
];

function compararActas(filas) {
  const actas = filas.filter((f) => f.url);
  if (!actas.length) return nota("No se ha incorporado el escrutinio de esta elección.");
  const columnas = cifras.map(([k, t]) => [
    k,
    t,
    (v, f) => div("", num(v), v !== f["gva_" + k] ? leve("GVA · " + num(f["gva_" + k])) : null),
    "derecha",
  ]);
  return panel(
    "Actas de proclamación y datos por mesa",
    indicadores(
      ["Cinco cifras iguales", num(actas.filter((f) => f.contraste === "Coinciden").length), "BOE y GVA"],
      ["Cifras distintas", num(actas.filter((f) => f.contraste === "Difieren").length), "Misma convocatoria"],
      ["Votación parcial", num(actas.filter((f) => f.anulada).length), "Otra convocatoria"],
      [
        "Electos y escala distintos",
        num(actas.filter((f) => f.revision === "Difiere").length),
        "BOE y padrón",
      ],
    ),
    nota(
      "La tabla muestra las cifras de la Junta Electoral Central. Si difieren, debajo aparece el valor de Dades Obertes. La columna de electos suma los puestos publicados en el BOE. La escala se calcula con el padrón del año anterior. La diferencia requiere examinar el acta.",
    ),
    tabla(
      actas,
      [
        municipio,
        ["contraste", "Cotejo", (v, f) => div("", v, f.diferencias ? leve(f.diferencias) : null)],
        ...columnas,
        ["electos", "Electos", num, "derecha"],
        ["escala", "Escala", num, "derecha"],
        [
          "pagina",
          "Fuentes",
          (v, f) =>
            div(
              "",
              oficial(enlaceActa(f), "BOE · " + v),
              leve(oficial(f.datos_gva, "GVA"), " · ", oficial(f.padron, "INE")),
              f.anulada ? leve(oficial(f.anulada, "Anulación")) : null,
            ),
        ],
      ],
      {
        nombre: "Contraste del escrutinio municipal",
        limite: 6,
        extra: [
          ["anio", "Elección"],
          ["ine", "INE"],
          ["url", "BOE"],
          ["datos_gva", "Datos GVA"],
          ["padron", "Padrón"],
          ["poblacion", "Habitantes"],
          ["anulada", "Votación anulada"],
          ["nota", "Observación"],
          ...cifras.map(([k, t]) => ["gva_" + k, t + " GVA"]),
        ],
      },
    ),
    ...actas
      .filter((f) => f.nota)
      .map((f) => nota(f.municipio + " · " + f.nota, " ", oficial(enlaceActa(f), "Acta"))),
  );
}

export async function alcaldias() {
  const datos = await varios("alcaldias", "escrutinio");
  const actual = mandatos(datos.alcaldias, datos.escrutinio);
  return consulta(
    actual,
    [
      [
        "anio",
        "Elección",
        {
          url: "eleccion",
          obligatorio: true,
          valor: "ultimo",
          reiniciar: ["cambio", "contraste", "revision"],
        },
      ],
      ["provincia", "Provincia", { url: "provinciaEleccion", todos: "Todas" }],
      [
        "ine",
        "Municipio",
        { url: "municipioEleccion", formato: (v, r) => r.find((f) => f.ine === v).municipio },
      ],
      ["cambio", "Familia política", { url: "cambioEleccion", omitirVacio: true }],
      ["contraste", "Cifras del escrutinio", { url: "contrasteEleccion", omitirVacio: true }],
      ["revision", "Electos y escala", { url: "puestosEleccion", omitirVacio: true }],
    ],
    (r) => {
      const anterior = r[0]?.previo;
      const resumen = agrupar(r, "familia", (filas, familia) => ({
        familia: familia || "Sin clasificar",
        n: filas.length,
        distintos: filas.filter((f) => f.cambio === "Cambia").length,
      })).sort(desc("n"));
      return [
        indicadores(
          ["Ayuntamientos", num(r.length), "Con los filtros seleccionados"],
          ...(anterior
            ? [
                [
                  "Cambian de familia",
                  num(r.filter((f) => f.cambio === "Cambia").length),
                  "Desde " + anterior,
                ],
                [
                  "Se mantienen",
                  num(r.filter((f) => f.cambio === "Se mantiene").length),
                  "Desde " + anterior,
                ],
              ]
            : []),
        ),
        r.length > 1
          ? tabla(
              resumen,
              [
                ["familia", "Familia política al inicio"],
                ["n", "Alcaldías", num, "derecha"],
                ...(anterior ? [["distintos", "Proceden de otra familia", num, "derecha"]] : []),
              ],
              { nombre: "Alcaldías por familia", buscar: false },
            )
          : null,
        tabla(
          r,
          [
            municipio,
            ["partido", "Alcaldía al inicio", (_, f) => sigla(f)],
            ...(anterior
              ? [
                  ["anterior", "Al inicio de " + anterior],
                  ["cambio", "Familia política"],
                ]
              : []),
            ["codigo_icv", "Código ICV"],
          ],
          {
            nombre: "Partido de la alcaldía al inicio del mandato",
            limite: 6,
            extra: [
              ["anio", "Elección"],
              ["ine", "Código INE"],
              ["familia", "Familia"],
              ["provincia", "Provincia"],
              ["inferido", "Sigla inferida"],
            ],
          },
        ),
        compararActas(r),
      ];
    },
  );
}
