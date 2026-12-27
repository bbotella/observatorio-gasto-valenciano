import { dia, dinero, hay, suma, unicos, agrupar } from "./modelo.js";
import { consulta, el, indicadores, leve, nota, oficial, tabla, vacio } from "./ui.js";

const previsto = (id) => (id === "CORTS" ? "Presupuesto" : id === "DIP03" ? "Abonado" : "Asignado");
const euros = (campo, titulo) => [campo, titulo, dinero, "derecha"];

function detalle(filas, partido) {
  const { administracion: id, nombre_administracion: nombre, anio, periodo } = filas[0];
  const hayDato = (k) => filas.some((d) => hay(d[k]));
  const total = suma(filas, "importe");
  const periodoVisible = periodo === "anual" ? "Año completo" : periodo;
  const documentos = unicos(filas, "url");
  const magnitud = previsto(id);
  const representantes = id === "CORTS" ? "Diputados" : id === "DIP03" ? "Cargos" : "Concejales";
  const cifra = (campo, titulo) => hayDato(campo) && euros(campo, titulo);
  return [
    indicadores(
      [magnitud + " · " + anio, dinero(total), periodoVisible],
      ["Grupos con dotación", filas.filter((d) => hay(d.importe)).length, nombre],
      ...documentos.map((url, i) => [
        "Documento" + (documentos.length > 1 ? " " + (i + 1) : ""),
        oficial(url, id === "CORTS" ? "Boletín" : id === "DIP03" ? "Hoja de cálculo" : "Informe"),
        periodoVisible,
      ]),
    ),
    tabla(
      filas,
      [
        ["partido", "Grupo", partido],
        euros("importe", magnitud),
        hayDato("representantes") && ["representantes", representantes, undefined, "derecha"],
        cifra("por_cargo", id === "CORTS" ? "Por diputado" : "Por cargo"),
        cifra("fija", "Parte fija"),
        cifra("variable", "Por representación"),
        cifra("personal", "Personal"),
        cifra("solicitado", "Solicitado"),
        cifra("justificado", "Justificado"),
        cifra("reintegrado", "Reintegrado"),
      ].filter(Boolean),
      {
        nombre: `${magnitud} · ${nombre} · ${anio} · ${periodoVisible}`,
        extra: [
          ["anio", "Ejercicio"],
          ["periodo", "Periodo"],
          ["nombre_administracion", "Institución"],
          ["url", "Documento"],
        ],
        buscar: false,
        orden: ["importe", -1],
      },
    ),
  ];
}

function lecturaBoletin(b) {
  const extra = b.extraordinaria;
  return nota(
    "Contraste documental del " + dia(b.fecha) + " · ",
    oficial(b.url + "#page=" + b.primera, b.boletin + " de " + dia(b.publicado) + ", pp. " + b.paginas),
    ". Las previsiones de funcionamiento suman " +
      dinero(Object.values(b.funcionamiento).reduce((a, v) => a + v, 0)) +
      ". ",
    extra && [
      "El ",
      oficial(b.url + "#page=" + b.segunda, "apartado de subvenciones extraordinarias"),
      " reserva otros " +
        dinero(extra.euros) +
        " al " +
        extra.grupo +
        " para " +
        extra.concepto +
        ". Esa ayuda queda fuera del reparto ordinario.",
    ],
  );
}

/** No mezclar denominadores entre mandatos o entre instituciones. */
export function reparto(anuales, tramos, corts, partido, boletines = []) {
  const serie = tramos
    .filter((d) => (d.administracion === "CORTS") === corts)
    .map((d) => ({ ...d, anio: d.ejercicio }));
  if (!serie.length) return vacio("Sin dotaciones desglosadas.");
  const nombres = new Map(serie.map((d) => [d.administracion, d.nombre_administracion]));
  const campos = [];
  if (!corts)
    campos.push([
      "administracion",
      "Institución",
      {
        obligatorio: true,
        formato: (id) => nombres.get(id),
        url: "institucion",
        reiniciar: ["anio"],
      },
    ]);
  campos.push([
    "anio",
    corts ? "Ejercicio de Les Corts" : "Ejercicio local",
    {
      obligatorio: true,
      valor: "ultimo",
      url: corts ? "ejercicioCorts" : "ejercicioLocal",
    },
  ]);
  return consulta(serie, campos, (seleccion) => {
    const { administracion: id, nombre_administracion: nombre } = seleccion[0];
    const periodos = agrupar(seleccion, "periodo", (filas) => detalle(filas, partido));
    const anios = anuales.filter((d) => d.administracion === id);
    const cobertura = new Map(
      agrupar(
        serie.filter((d) => d.administracion === id),
        "anio",
        (filas, a) => [a, unicos(filas, "periodo").join(" · ")],
      ),
    );
    return [
      periodos.length > 1 &&
        nota("Este ejercicio tiene varios periodos. Cada tabla usa la composición de su mandato."),
      id === "46250" &&
        seleccion.some((d) => hay(d.justificado) || hay(d.reintegrado)) &&
        leve(
          "Las justificaciones y los reintegros se muestran en el informe que los recoge. Pueden corresponder a asignaciones anteriores.",
        ),
      id === "DIP03" && leve("El abono ya descuenta los reintegros de las cantidades solicitadas."),
      ...boletines.filter((b) => b.ejercicio === seleccion[0].anio).map(lecturaBoletin),
      ...periodos.flat(),
      el(
        "details",
        "",
        el("summary", "", "Ver todos los ejercicios de " + nombre),
        tabla(
          anios.map((d) => ({ ...d, periodo: cobertura.get(d.ejercicio) })),
          [
            ["ejercicio", "Año"],
            ["partido", "Grupo", partido],
            euros("importe", previsto(id)),
            ["periodo", "Periodos incluidos", null, "ancha"],
          ],
          { nombre: "Histórico de grupos · " + nombre, orden: ["ejercicio", -1] },
        ),
      ),
    ];
  });
}
