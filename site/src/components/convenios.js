import { num, periodoAnual } from "./fmt.js";
import { dia, dinero, suma, hay, unicos } from "./modelo.js";
import { consulta, indicadores, tabla, div, leve, nota, oficial, enlace, links } from "./ui.js";

function importeComparado(v, f) {
  if (!f.url_csv) return v;
  return div(
    "",
    v,
    leve(oficial(f.url_csv, dinero(f.importe_csv) + " · CSV")),
    f.otro_numero && leve("Otro n.º en CSV · " + f.registro_csv),
  );
}

export function registroConvenios(lista, detalle) {
  const antiguas = new Map(detalle.map((f) => [f.id, f]));
  const filas = lista.map((f) => ({ ...f, objeto: f.en_detalle ? antiguas.get(f.id)?.objeto : null }));
  const falta = filas.filter((f) => !f.en_detalle);
  const consultas = unicos(filas, "consulta");
  return div(
    "ogv",
    nota(
      "Consulta desde 1 € · " + periodoAnual(filas) + " · última lectura " + dia(consultas.at(-1)) + ". ",
      num(suma(filas, "apariciones")) +
        " resultados del registro y " +
        num(filas.length) +
        " fichas distintas. ",
      num(falta.length) + " fichas carecen de un detalle anterior coincidente. ",
      enlace("./estado#documentos", "Ver documentos y fechas →"),
    ),
    links(
      ["./subvenciones?cruceConvenio=Importes%20distintos#registro", "Comparar importes →"],
      [
        "./subvenciones?marcaConvenio=Menci%C3%B3n%20en%20el%20t%C3%ADtulo#registro",
        "Encomiendas mencionadas en el título →",
      ],
      ["./subvenciones#registro", "Ver todos →"],
    ),
    consulta(
      filas,
      [
        ["anio", "Año de firma", { url: "anioConvenio" }],
        ["en_archivo", "Comparación con datos abiertos", { url: "cruceConvenio", todos: "Todas" }],
        ["encomienda", "Encomiendas de gestión", { url: "marcaConvenio", todos: "Todas" }],
        ["desglose", "Aportaciones", { url: "repartoConvenio", todos: "Todas" }],
        ["organo", "Conselleria u organismo", { url: "organoConvenio" }],
        ["tipo", "Tipo de convenio", { url: "tipoConvenio" }],
      ],
      (r) => {
        const completos = r.filter((f) => f.desglose === "Desglose completo");
        return [
          indicadores(
            [
              "Convenios distintos",
              num(r.length),
              num(suma(r, "apariciones") - r.length) + " repeticiones en origen",
            ],
            ["Importe registrado", dinero(suma(r, "importe")), "Incluye compromisos de otras entidades"],
            [
              "Con desglose completo",
              num(completos.length),
              completos.length
                ? "Aportación GVA en esos acuerdos · " + dinero(suma(completos, "gva"))
                : "Sin un reparto verificable entre ambas partes",
            ],
          ),
          tabla(
            r,
            [
              [
                "id",
                "Ficha",
                (v, f) =>
                  div(
                    "",
                    oficial(f.url, v),
                    f.numero_registro && leve("N.º " + f.numero_registro),
                    leve(dia(f.fecha)),
                    f.apariciones > 1 && leve(num(f.apariciones) + " apariciones"),
                  ),
              ],
              ["entidad", "Entidad externa", (v) => v || "Sin indicar", "ancha"],
              ["importe", "Importe total", dinero, "derecha"],
              [
                "desglose",
                "Aportaciones",
                (v, f) =>
                  div(
                    "",
                    v,
                    hay(f.gva) && leve("GVA · " + dinero(f.gva)),
                    hay(f.externa) && leve("Externa · " + dinero(f.externa)),
                    f.origen_desglose && leve(f.origen_desglose),
                  ),
              ],
              ["organo", "Conselleria u organismo", (v) => v || "Sin indicar", "ancha"],
              ["titulo", "Convenio", null, "ancha"],
              ["en_archivo", "Datos abiertos", importeComparado],
              ["encomienda", "Encomiendas"],
              ["fin", "Fin de vigencia", dia],
            ],
            {
              nombre: "Convenios de la Generalitat",
              limite: 8,
              placeholder: "Buscar por ficha, registro, entidad, título u objeto…",
              extra: [
                ["anio", "Año"],
                ["fecha", "Fecha de firma"],
                ["numero_registro", "Número de registro"],
                ["tipo", "Tipo"],
                ["gva", "Aportación GVA"],
                ["externa", "Aportación externa"],
                ["origen_desglose", "Origen del reparto"],
                ["objeto", "Objeto si consta en detalle anterior"],
                ["apariciones", "Apariciones en el listado"],
                ["registro_csv", "Número en el CSV"],
                ["importe_csv", "Importe en el CSV"],
                ["url_csv", "CSV original"],
                ["consulta", "Fecha de consulta"],
                ["url", "Ficha GVA"],
              ],
            },
          ),
          leve(
            "El importe de cada acuerdo se cuenta una vez. El desglose completo exige cifras para ambas partes que sumen el total. Un campo vacío indica que no consta una cifra verificable. Los importes de los firmantes proceden del detalle archivado cuando coinciden la ficha, la fecha y el total.",
          ),
        ];
      },
    ),
  );
}

export function archivoConvenios(archivo, registro) {
  const actuales = new Map(registro.filter((f) => f.url_csv).map((f) => [f.anio + "|" + f.id, f]));
  const anios = new Set(registro.map((f) => f.anio));
  const filas = archivo.map((f) => {
    const ref = actuales.get(f.anio + "|" + f.codigo + "D");
    return {
      ...f,
      contraste:
        ref?.en_archivo ??
        (!anios.has(f.anio)
          ? "Año sin consulta en GVA Oberta"
          : f.importe < 1
            ? "Fuera del filtro desde 1 €"
            : "Sin coincidencia en la consulta"),
      id: ref?.id,
      registro: ref?.numero_registro,
      url_ficha: ref?.url,
      importe_registro: ref?.importe,
      distinto: ref?.otro_numero ? "Número diferente" : null,
    };
  });
  return div(
    "ogv",
    nota(
      "El archivo incluye acuerdos sin importe, modificaciones negativas y ejercicios con cobertura parcial. El buscador de GVA Oberta y los ficheros de Dades Obertes se solapan. Comparación por código de convenio y fecha de firma.",
    ),
    consulta(
      filas,
      [
        ["anio", "Ejercicio del CSV", { url: "archivoConvenio" }],
        ["contraste", "Comparación con el buscador", { url: "contrasteArchivo", todos: "Todas" }],
        ["tipo", "Tipo de convenio", { url: "tipoArchivo" }],
        ["organo", "Órgano del archivo", { url: "organoArchivo" }],
      ],
      (r) => [
        indicadores(
          ["Acuerdos en el archivo", num(r.length), periodoAnual(r)],
          ["Partes firmantes", num(suma(r, "partes")), num(suma(r, "informadas")) + " con importe indicado"],
          [
            "Con enlace al registro",
            num(r.filter((f) => f.url_ficha).length),
            "Coinciden identificador y fecha",
          ],
        ),
        tabla(
          r,
          [
            [
              "codigo",
              "Código",
              (v, f) =>
                div(
                  "",
                  oficial(f.url, "CSV · " + f.anio),
                  " · " + v,
                  f.numero_registro && leve("N.º " + f.numero_registro),
                ),
            ],
            ["organo", "Órgano", (v) => v || "Sin indicar", "ancha"],
            ["importe", "Importe del CSV", dinero, "derecha"],
            ["fecha", "Firma", dia],
            ["tipo", "Tipo"],
            ["partes", "Firmantes", (v, f) => div("", num(v), leve(num(f.informadas) + " con importe"))],
            [
              "contraste",
              "Registro de Convenios",
              (v, f) =>
                div(
                  "",
                  v,
                  f.url_ficha && leve(oficial(f.url_ficha, f.id + " · " + dinero(f.importe_registro))),
                  f.distinto && leve("Otro n.º en la ficha · " + f.registro),
                ),
            ],
          ],
          {
            nombre: "Convenios de Dades Obertes",
            limite: 6,
            placeholder: "Buscar por código, número, órgano o ficha…",
            extra: [
              ["numero_registro", "N.º CSV"],
              ["anio", "Ejercicio"],
              ["informadas", "Firmantes con importe"],
              ["externas", "Partes externas"],
              ["id", "Ficha"],
              ["registro", "N.º ficha"],
              ["importe_registro", "Importe de la ficha"],
              ["url_ficha", "URL de la ficha"],
              ["url", "CSV oficial"],
            ],
          },
        ),
        leve(
          "Los datos abiertos repiten los datos del acuerdo por cada firmante. Solo se toma una vez el importe del convenio. Cada enlace CSV abre el fichero completo del ejercicio. Los códigos de la serie histórica llevan el sufijo D en el buscador de GVA Oberta.",
        ),
      ],
    ),
  );
}
