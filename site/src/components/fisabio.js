import { num, periodoAnual } from "./fmt.js";
import { dia, dinero, hay, suma } from "./modelo.js";
import { consulta, div, indicadores, leve, links, nota, oficial, tabla } from "./ui.js";

const clave = (f) => f.anio + "/" + f.fila;
const archivoSinFicha = "Coincide solo con el CSV";

export function cotejar(libros, enlaces, actuales, anteriores) {
  const porFila = new Map(enlaces.map((f) => [clave(f), f]));
  const fichas = new Map(actuales.map((f) => [f.id, f]));
  const historico = new Map(anteriores.map((f) => [f.convenio_id, f]));
  return libros
    .map((fila) => {
      const cruce = porFila.get(clave(fila));
      const reg = fichas.get(cruce.id);
      const csv = historico.get(cruce.id_csv);
      const fuentes = reg
        ? csv
          ? "Registro y CSV"
          : "Registro"
        : cruce.archivo === "Mismo importe" && fila.importe > 0
          ? archivoSinFicha
          : csv
            ? "Otras filas con CSV"
            : "Sin enlace";
      return {
        ...fila,
        ...cruce,
        fuentes,
        cuantia: !hay(fila.importe) ? "Sin cifra" : fila.importe === 0 ? "Cero" : "Positiva",
        importe_gva: reg?.importe,
        url_gva: reg?.url,
        entidad: reg?.entidad,
        documento: reg?.documento,
        formato: reg?.formato,
        soporte: reg?.soporte,
        nota: [reg?.nota, cruce.nota_archivo].filter(Boolean).join(" ") || null,
        importe_csv: csv?.importe,
        codigo: csv?.codigo,
        url_csv: csv?.url,
      };
    })
    .sort((a, b) => b.anio - a.anio || a.fila - b.fila);
}

export function conveniosFisabio(libros, enlaces, actuales, anteriores) {
  const filas = cotejar(libros, enlaces, actuales, anteriores);
  return div(
    "ogv convenios",
    nota(
      "Una fila por entrada del libro, incluso cuando una inscripción se repite. ",
      "El importe de la fundación puede ser solo una parte del convenio. Las obligaciones no acreditan un pago.",
    ),
    links(
      ["./subvenciones?contrasteFisabio=Importes%20distintos#fisabio", "Revisar las diferencias con GVA →"],
      [
        "./subvenciones?fuentesFisabio=" + encodeURIComponent(archivoSinFicha) + "#fisabio",
        "Coincidencias positivas solo con el archivo →",
      ],
      ["./subvenciones?archivoFisabio=Importes%20distintos#fisabio", "Diferencias con el CSV histórico →"],
      ["#registro", "Buscar en el registro →"],
      ["./subvenciones#fisabio", "Todos los libros →"],
    ),
    consulta(
      filas,
      [
        ["anio", "Año del libro", { url: "libroFisabio" }],
        ["contraste", "Registro desde 1 €", { url: "contrasteFisabio" }],
        ["archivo", "CSV histórico", { url: "archivoFisabio" }],
        ["fuentes", "Enlace documental", { url: "fuentesFisabio" }],
        ["cuantia", "Obligación económica", { url: "obligacionFisabio", todos: "Todas" }],
        ["acceso", "Texto del acuerdo", { url: "textoFisabio" }],
      ],
      (r) => {
        const iguales = r.filter((f) => f.contraste === "Mismo importe");
        const antiguo = r.filter((f) => f.fuentes === archivoSinFicha);
        return [
          indicadores(
            ["Filas de Fisabio", num(r.length), periodoAnual(r)],
            [
              "Mismo importe en GVA",
              num(iguales.length),
              iguales.length
                ? dinero(suma(iguales, "importe")) + " en estas coincidencias"
                : "Sin coincidencias al céntimo",
            ],
            [
              "Coinciden solo con el CSV",
              num(antiguo.length),
              antiguo.length
                ? dinero(suma(antiguo, "importe")) + " fuera del total del registro"
                : "Solo se cuentan las cuantías positivas",
            ],
          ),
          tabla(
            r,
            [
              [
                "registro",
                "Inscripción",
                (v, f) =>
                  div(
                    "",
                    v,
                    leve(oficial(f.url, "Libro " + f.anio + " · fila " + f.fila)),
                    leve(f.fecha ? dia(f.fecha) : "Fecha sin validar · " + f.fecha_incompleta),
                    leve(f.acceso),
                  ),
              ],
              ["importe", "Fisabio", (v) => (hay(v) ? dinero(v) : "Sin cifra"), "derecha"],
              [
                "contraste",
                "Registro",
                (v, f) =>
                  div(
                    "",
                    v,
                    f.id && leve(oficial(f.url_gva, "Ficha " + f.id + " · " + dinero(f.importe_gva))),
                    f.entidad && leve(f.entidad),
                  ),
                "ancha",
              ],
              [
                "archivo",
                "Archivo histórico",
                (v, f) =>
                  div(
                    "",
                    v,
                    f.codigo && leve(oficial(f.url_csv, "CSV " + f.codigo + " · " + dinero(f.importe_csv))),
                  ),
              ],
              [
                "nota",
                "Contraste con el texto",
                (v, f) =>
                  div(
                    "",
                    f.documento && oficial(f.documento, f.soporte + " · " + f.formato),
                    v ? leve(v) : "Sin nota adicional",
                  ),
                "ancha",
              ],
            ],
            {
              nombre: "Convenios de investigación sanitaria",
              limite: 8,
              placeholder: "Buscar por inscripción, ficha o entidad enlazada…",
              extra: [
                ["anio", "Año del libro"],
                ["fila", "Fila del libro"],
                ["fecha", "Fecha de firma"],
                ["fecha_incompleta", "Fecha sin validar"],
                ["acceso", "Disponibilidad indicada"],
                ["url", "Libro"],
                ["id", "Ficha GVA"],
                ["importe_gva", "Importe del registro"],
                ["entidad", "Entidad en GVA"],
                ["url_gva", "Enlace al registro"],
                ["codigo", "Código CSV"],
                ["importe_csv", "Importe histórico"],
                ["url_csv", "CSV original"],
                ["documento", "Texto revisado"],
                ["huella_adjunto", "SHA-256 del adjunto revisado para el CSV"],
              ],
            },
          ),
        ];
      },
    ),
  );
}
