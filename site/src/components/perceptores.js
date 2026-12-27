import { varios } from "./archivos.js";
import { fuente } from "./estado.js";
import { num, meur } from "./fmt.js";
import { dia, dinero, suma, unicos } from "./modelo.js";
import {
  consulta,
  div,
  enlace,
  fuerte,
  h2,
  indicadores,
  leve,
  nota,
  oficial,
  p,
  panel,
  receptor,
  tabla,
} from "./ui.js";

const destino = (r) =>
  "./europa?" + new URLSearchParams({ vista: "mrr", corte: r.periodo, nif: r.clave ?? r.nif });
const alcance =
  "Cada lista acumula financiación de toda España. La presencia de una entidad en el Observatorio se comprueba por NIF y no determina dónde se ejecutó el gasto. No sumes las ediciones ni añadas estos importes a los contratos o subvenciones.";
const iva = (r) => (r.sin_iva ? "Sin IVA según el libro" : "El encabezado no especifica el IVA");

function evolucion(filas) {
  return tabla(
    filas,
    [
      ["periodo", "Corte", (v, r) => enlace(destino(r), dia(v) + " →")],
      ["puesto", "Posición en España", num, "derecha"],
      ["importe", "Acumulado", dinero, "derecha"],
      ["sin_iva", "Tratamiento del IVA", (_, r) => iva(r)],
    ],
    {
      nombre: "Presencia en la lista nacional del MRR",
      buscar: false,
      orden: ["periodo", -1],
      extra: [
        ["nif", "NIF"],
        ["nombre", "Entidad"],
        ["url", "Excel oficial"],
      ],
    },
  );
}

export function historialMrr(nif, todos) {
  const filas = todos.filter((r) => r.nif === nif);
  if (!filas.length) return [];
  return [
    h2("Plan de Recuperación · Perceptor final en España"),
    nota(alcance),
    evolucion(filas),
    leve(
      "Se muestran los cortes en los que figura entre los cien mayores perceptores finales. La ausencia en una lista no indica que haya recibido cero euros.",
    ),
  ];
}

function desglose(r, detalle, todos) {
  const filas = detalle.filter((d) => d.periodo === r.periodo && d.puesto === r.puesto);
  const otros = r.nif && todos.filter((v) => v.nif === r.nif);
  return [
    panel(
      r.nombre,
      p(
        "Puesto ",
        fuerte(String(r.puesto)),
        " de la lista nacional del ",
        dia(r.periodo),
        ". Importe acumulado de ",
        fuerte(dinero(r.importe)),
        ". ",
        iva(r),
        ".",
      ),
      r.nif && p("NIF ", r.nif, r.enPortal ? [" · ", receptor(r.nif, "Ver ficha del Observatorio →")] : null),
      leve(
        "Hoja «",
        r.hoja,
        "», desde la fila ",
        num(r.fila),
        ". ",
        r.pdf
          ? "Se han comprobado el orden de los NIF, los códigos y los importes frente al PDF."
          : "El desglose se ha comprobado frente a la hoja de clasificación del libro.",
      ),
      tabla(
        filas,
        [
          ["codigo", filas.some((f) => f.codigo.includes(".")) ? "Medida" : "Componente"],
          ["importe", "Acumulado", dinero, "derecha"],
          ["detalle", "Concepto", null, "ancha"],
          ["fila", "Fila del Excel", num, "derecha"],
          ...(r.pdf ? [["pagina", "PDF", (v) => oficial(r.pdf + "#page=" + v, "Pág. " + v)]] : []),
        ],
        {
          nombre: "Desglose MRR " + r.periodo + " puesto " + r.puesto,
          limite: 10,
          orden: ["importe", -1],
          buscar: filas.length > 8,
          extra: [
            ["puesto", "Puesto"],
            ["periodo", "Corte"],
          ],
        },
      ),
    ),
    otros?.length > 1 ? panel("Apariciones en la lista nacional", evolucion(otros)) : null,
    enlace("./europa?vista=mrr&corte=" + r.periodo, "Ver la clasificación completa de este corte →"),
  ];
}

// Estos NIF de administraciones y entidades valencianas solo sirven de acceso
// directo. No se asigna el resto de la lista a ningún territorio por el nombre.
const accesos = new Set([
  "S4611001A",
  "P4625200C",
  "P0301400H",
  "P1204000B",
  "Q9650001B",
  "Q4667047G",
  "A46318416",
]);

export async function perceptores() {
  const { perceptores_mrr, perceptores_detalle, directorio, estado } = await varios(
    "perceptores_mrr",
    "perceptores_detalle",
    "directorio",
    "estado",
  );
  const locales = new Set(directorio.map((d) => d.nif));
  const todos = perceptores_mrr.map((r) => ({
    ...r,
    enPortal: !!r.nif && locales.has(r.nif),
    clave: r.nif ?? r.periodo + "-" + r.puesto,
  }));
  return div(
    "ogv",
    h2("Los 100 mayores perceptores finales de España"),
    p(
      "El Mecanismo de Recuperación y Resiliencia (MRR) identifica a la entidad beneficiaria final de la inversión. Puede ser una administración que encarga una obra. El contratista que la ejecuta puede ser distinto.",
    ),
    nota(alcance),
    consulta(
      todos,
      [
        ["periodo", "Fecha del listado", { obligatorio: true, valor: "ultimo", formato: dia, url: "corte" }],
        [
          "clave",
          "Perceptor final",
          {
            url: "nif",
            todos: "Los 100 perceptores",
            formato: (k, lista) => lista.find((f) => f.clave === k).nombre,
          },
        ],
      ],
      (v, { periodo, clave }) => {
        const r = v[0];
        const edicion = todos.filter((d) => d.periodo === periodo);
        const conFicha = edicion.filter((d) => d.enPortal);
        const ejemplos = edicion.filter((d) => accesos.has(d.nif));
        return [
          div(
            "enlaces",
            oficial(r.url, "Excel · " + dia(periodo)),
            r.pdf && oficial(r.pdf, "PDF del listado"),
          ),
          !clave &&
            indicadores(
              ["Importe de los 100", meur(suma(edicion, "importe")), iva(r)],
              ["Con ficha en el portal", num(conFicha.length), "Mismo NIF de persona jurídica"],
              [
                "Componentes",
                num(
                  unicos(
                    perceptores_detalle.filter((d) => d.periodo === periodo),
                    "componente",
                  ).length,
                ),
                "Del Plan de Recuperación",
              ],
            ),
          !clave &&
            ejemplos.length > 0 &&
            div("enlaces", ...ejemplos.map((d) => enlace(destino(d), d.nombre + " →"))),
          ...(clave
            ? desglose(r, perceptores_detalle, todos)
            : [
                leve(
                  "Abre el nombre para ver la financiación por componente o medida. Los puestos siguen el orden del libro, de mayor a menor importe.",
                ),
                tabla(
                  edicion,
                  [
                    ["nombre", "Perceptor final", (v, f) => enlace(destino(f), v + " →"), "ancha"],
                    ["puesto", "Puesto", num, "derecha"],
                    ["importe", "Acumulado", dinero, "derecha"],
                    ["nif", "NIF español", (n, f) => (f.enPortal ? receptor(n, n) : (n ?? "—"))],
                    ["enPortal", "En el directorio", (v) => (v ? "Sí" : "—")],
                  ],
                  {
                    nombre: "Perceptores finales del MRR",
                    orden: ["puesto", 1],
                    limite: 12,
                    extra: [
                      ["periodo", "Corte"],
                      ["url", "Excel"],
                      ["hoja", "Hoja"],
                      ["fila", "Fila del Excel"],
                    ],
                  },
                ),
              ]),
          leve(
            "Cuando una entidad sale de la lista se desconoce su importe en ese corte. Los identificadores internacionales quedan fuera del cruce por NIF.",
          ),
        ];
      },
    ),
    fuente(estado, "perceptores_mrr"),
  );
}
