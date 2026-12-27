import { num } from "./fmt.js";
import { agrupar, dinero, suma, unicos } from "./modelo.js";
import { adjudicatario, badge, consulta, div, leve, tabla, vacio } from "./ui.js";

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
  const resultado = (datos, { anio }) =>
    tabla(
      resumenElectoral(datos),
      [
        ["nombre", "Mención en el informe", null, "ancha"],
        [
          "nifs_adjudicatario",
          "NIF en contratos",
          (nif, r) =>
            div(
              "enlaces",
              adjudicatario(nif, nif, r.registro, anio),
              r.posibles > 1 && badge(num(r.posibles) + " NIF posibles", "aviso"),
            ),
        ],
        ["formacion", "Formación", partido],
        ["proceso", "Elecciones", proceso],
        ["tipo", "Relación", clase],
        ["contratos", "Contratos con ese nombre", num, "derecha"],
        ["importe", "Importe atribuible", dinero, "derecha"],
        ["sin_importe", "Sin importe", num, "derecha"],
        ["registro", "Registro"],
        ["ejercicios", "Años con contratos", null, "ancha"],
        ["fuente", "Informe"],
      ],
      {
        nombre: "Proveedores de campañas",
        orden: ["importe", -1],
        limite: 8,
        extra: [["posibles", "NIF posibles"]],
      },
    );

  return div(
    "ogv",
    leve(
      "El ejercicio corresponde al contrato y la elección al informe. La tabla cuenta solo los contratos que coinciden por nombre. Al abrir el NIF puedes ver más contratos si el proveedor usó otras denominaciones.",
    ),
    leve(
      "«NIF posibles» cuenta las entidades con el mismo nombre normalizado en todo el histórico. Cuando hay varias, quedan fuera del análisis sectorial. Un contrato puede aparecer en varios informes y en ambos registros. Evita sumar las filas.",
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
