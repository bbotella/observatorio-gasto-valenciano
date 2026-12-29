import { num, periodoAnual } from "./fmt.js";
import { dia, dinero, hay, por, suma, unicos } from "./modelo.js";
import { consulta, div, enlace, ficha, indicadores, leve, links, nota, oficial, tabla } from "./ui.js";

const coincide = "Igual a la referencia";
const otra = "Otra cuantía";
const sinCalculo = "Sin referencia única";

export function contrastarPrimaria(lineas, apuntes) {
  // Se elige el conjunto de líneas antes de cualquier filtro del lector.
  // Nunca se elige un centro a partir del importe de un movimiento.
  const referencias = por(
    lineas.map((f) => {
      const [inicio, fin] = f.periodo.split("–").map(Number);
      return { ...f, inicio, ultimo: fin };
    }),
    "nif",
  );
  const filas = [];
  for (const p of apuntes) {
    const opciones = referencias.get(p.nif)?.filter((r) => r.inicio <= p.anio && p.anio <= r.ultimo);
    if (!opciones?.length) continue;
    const [f] = opciones;
    let motivo = null;
    const trimestres = 4 * (f.ultimo - f.inicio + 1);
    const total = Math.round(f.previsto * 100);
    if (opciones.length !== 1) motivo = "Varias líneas o centros para la entidad";
    else if (!f.fila || !f.id || !f.anexo || !hay(f.previsto)) motivo = "Falta el anexo o la ficha";
    else if (f.identificacion !== "Mismo NIF") motivo = "NIF del anexo diferente";
    else if (f.vigencia !== "Mismo fin") motivo = "Fin de vigencia diferente o sin verificar";
    else if (total % trimestres !== 0) motivo = "La división requiere redondeo";
    const centimos = motivo ? null : total / trimestres;
    filas.push({
      ...p,
      nombre: f.nombre,
      ine: f.ine,
      periodo: opciones.length === 1 ? f.periodo : null,
      unitario: p.centimos / 100,
      resultado: motivo ? sinCalculo : centimos === p.centimos ? coincide : otra,
      motivo,
      referencia: motivo ? null : centimos / 100,
      previsto: motivo ? null : f.previsto,
      trimestres: motivo ? null : trimestres,
      anexo: motivo ? null : f.anexo,
      pagina: motivo ? null : f.pagina,
      contraste: motivo ? null : f.contraste,
    });
  }
  return filas.sort((a, b) => b.fecha.localeCompare(a.fecha) || a.nombre.localeCompare(b.nombre, "es"));
}

export function apuntesPrimaria(lineas, apuntes) {
  const filas = contrastarPrimaria(lineas, apuntes);
  return div(
    "ogv convenios",
    nota(
      "La Tesorería publica el nombre de la entidad y la cuantía, sin el identificador del convenio. ",
      "Los importes iguales son una pista para consultar el expediente. ",
      "Varias anotaciones pueden registrarse el mismo día.",
    ),
    links(
      ["./subvenciones?localPrimaria=Quatretondeta#primaria", "Quatretondeta →"],
      ["./subvenciones?localPrimaria=Gandia#primaria", "Gandia →"],
      ["./subvenciones?localPrimaria=Mutxamel#primaria", "Mutxamel y sus centros →"],
      ["./subvenciones#primaria", "Todas las entidades →"],
      ["./tesoreria?vista=expedientes", "Cómo se vincula un pago →"],
    ),
    consulta(
      filas,
      [
        ["anio", "Ejercicio del apunte", { url: "anioPrimaria" }],
        ["resultado", "Cuantía por apunte", { url: "cuotaPrimaria", todos: "Todas" }],
        ["nombre", "Entidad local", { url: "localPrimaria", todos: "Todas" }],
      ],
      (r) => {
        const iguales = r.filter((f) => f.resultado === coincide);
        return [
          indicadores(
            ["Apuntes positivos", num(suma(r, "apuntes") ?? 0), periodoAnual(r)],
            ["Entidades locales", num(unicos(r, "nif").length), "Nombre unívoco en el directorio"],
            [
              "Apuntes de igual cuantía",
              num(suma(iguales, "apuntes") ?? 0),
              num(unicos(iguales, "nif").length) + " entidades con alguna coincidencia",
            ],
          ),
          tabla(
            r,
            [
              ["nombre", "Entidad local", (v, f) => div("", ficha(f.ine, v), leve(f.nif))],
              [
                "fecha",
                "Movimiento",
                (v, f) =>
                  div(
                    "",
                    dia(v),
                    leve(num(f.apuntes) + (f.apuntes === 1 ? " apunte" : " apuntes")),
                    leve(oficial(f.url, "Fichero " + f.anio + " · " + f.mes)),
                  ),
              ],
              ["unitario", "Por apunte", dinero, "derecha"],
              [
                "resultado",
                "Comparación",
                (v, f) =>
                  div(
                    "",
                    v,
                    f.anexo &&
                      leve(
                        oficial(
                          f.anexo,
                          "Referencia de " +
                            dinero(f.referencia) +
                            " · " +
                            dinero(f.previsto) +
                            " ÷ " +
                            f.trimestres,
                        ),
                      ),
                    f.motivo && leve(f.motivo),
                    f.contraste === "Importes distintos" && leve("El registro difiere del modelo"),
                    leve(
                      enlace(
                        "./subvenciones?entidadCentro=" + encodeURIComponent(f.nombre) + "#sanidad",
                        "Ver entidad en el anexo →",
                      ),
                    ),
                  ),
                "ancha",
              ],
            ],
            {
              nombre: "Movimientos locales de Atención Primaria",
              limite: 8,
              extra: [
                ["apuntes", "Número de apuntes"],
                ["referencia", "Referencia trimestral"],
                ["anio", "Ejercicio"],
                ["mes", "Mes"],
                ["nif", "NIF de la entidad por denominación"],
                ["ine", "Código INE"],
                ["periodo", "Vigencia del modelo"],
                ["motivo", "Motivo si no se compara"],
                ["previsto", "Importe del modelo"],
                ["trimestres", "Trimestres del modelo"],
                ["contraste", "Registro y modelo"],
                ["anexo", "Anexo de Sanidad"],
                ["url", "Fichero de Tesorería"],
              ],
            },
          ),
        ];
      },
    ),
  );
}
