import { num } from "./fmt.js";
import { agrupar, dinero, suma, unicos } from "./modelo.js";
import { badge, consulta, div, leve, receptor, tabla, vacio } from "./ui.js";

const clase = (v) => ({ proveedor: "Proveedor", entidad_financiera: "Banco o entidad financiera" })[v] ?? v;

export function resumenElectoral(filas) {
  const clave = (r) =>
    JSON.stringify([r.fuente, r.proceso, r.formacion, r.tipo, r.nombre, r.registro, r.nifs_adjudicatario]);
  return agrupar(filas, clave, (grupo) => {
    const anios = unicos(grupo, "anio");
    return {
      ...grupo[0],
      contratos: suma(grupo, "contratos"),
      importe: suma(grupo, "importe"),
      sin_importe: suma(grupo, "sin_importe"),
      ejercicios: anios.join(", "),
    };
  });
}

export function proveedoresElectorales(filas, proceso = String, partido = String) {
  if (!filas.length) return vacio("Sin coincidencias en el corte publicado.");
  const desglosado = filas.every((r) => r.registro && r.anio);
  const enlazar = (s, r) =>
    s
      ? div(
          "enlaces",
          ...s.split(/,\s*/).map((n) => receptor(n, n)),
          r.posibles > 1 && badge(num(r.posibles) + " NIF posibles", "aviso"),
        )
      : "—";
  const resultado = (datos) =>
    tabla(
      desglosado ? resumenElectoral(datos) : datos,
      [
        ["nombre", "Mención en el informe", null, "ancha"],
        ["nifs_adjudicatario", "NIF en contratos", enlazar],
        ["formacion", "Formación", partido],
        ["proceso", "Elecciones", proceso],
        ["tipo", "Relación", clase],
        ["contratos", "Contratos", num, "derecha"],
        ["importe", "Importe atribuible", dinero, "derecha"],
        ...(desglosado
          ? [
              ["sin_importe", "Sin importe", num, "derecha"],
              ["registro", "Registro"],
              ["ejercicios", "Años con contratos", null, "ancha"],
            ]
          : [
              ["desde", "Desde"],
              ["hasta", "Hasta"],
            ]),
        ["fuente", "Informe"],
      ],
      {
        nombre: "Proveedores de campañas",
        orden: ["importe", -1],
        limite: 8,
        extra: desglosado ? [["posibles", "NIF posibles"]] : [],
      },
    );
  if (!desglosado)
    return div(
      "ogv",
      leve("Serie histórica de PLACSP pendiente del desglose anual por registro."),
      resultado(filas),
    );
  return div(
    "ogv",
    leve(
      "El ejercicio corresponde al contrato. La elección identifica el informe. Un contrato puede aparecer en varios informes y en ambos registros. Evita sumar las filas.",
    ),
    leve(
      "«NIF posibles» cuenta las entidades con el mismo nombre normalizado en todo el histórico de ambos registros. Cuando hay varias, se muestran por separado y quedan fuera del análisis sectorial. Solo se suma la parte del contrato que puede atribuirse al NIF.",
    ),
    consulta(
      filas,
      [
        [
          "registro",
          "Registro de contratación",
          { obligatorio: true, valor: "PLACSP", url: "registroCampana" },
        ],
        ["anio", "Ejercicio del contrato", { url: "ejercicioCampana" }],
        ["proceso", "Elecciones del informe", { formato: proceso, url: "comicios" }],
      ],
      resultado,
    ),
  );
}
