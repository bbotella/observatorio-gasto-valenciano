import { datos } from "./archivos.js";
import { num } from "./fmt.js";
import { agrupar, desc, dia, dinero, hay, suma, unicos } from "./modelo.js";
import { div, leve, consulta, tabla, indicadores, nota, oficial, alerta, panel } from "./ui.js";

const valor = (k, nombre) => [k, nombre, dinero, "derecha"];
const cuenta = (k, nombre) => [k, nombre, num, "derecha"];
const campos = [
  "registros",
  "repetidas",
  "recibidos",
  "entregados",
  "con_coste",
  "coste",
  "alojamiento",
  "transporte",
  "manutencion",
  "otros",
  "discordantes",
  "marca_actividades",
  "marca_viajes",
  "marca_obsequios",
];
export async function adac() {
  const filas = await datos("adac");
  const ultima = unicos(filas, "consulta").at(-1);
  const conEntidad = filas.map((f) => ({
    ...f,
    entidad: f.entidad ?? (f.url.includes("/buscador") ? "Sin identificar" : null),
  }));
  return div(
    "ogv",
    nota(
      "Descarga manual del " +
        dia(ultima) +
        ". Los calendarios de dos legislaturas pueden solaparse en el año del relevo. Se conserva cada registro de la exportación, incluidas las filas idénticas. Los formatos y las unidades no son uniformes.",
    ),
    consulta(
      conEntidad,
      [
        [
          "tema",
          "Serie",
          {
            url: "actividad",
            obligatorio: true,
            valor: "viajes",
            formato: (v) => ({ agenda: "Agenda", viajes: "Viajes", obsequios: "Obsequios" })[v],
            reiniciar: ["entidad"],
          },
        ],
        [
          "legislatura",
          "Legislatura",
          { obligatorio: true, valor: "ultimo", url: "legislatura", reiniciar: ["entidad"] },
        ],
        ["anio", "Año de actividad", { url: "anioActividad" }],
        ["entidad", "Órgano o departamento", { omitirVacio: true, url: "departamento" }],
      ],
      (r, s) => {
        const viajes = s.tema === "viajes",
          agenda = s.tema === "agenda";
        const documento = r[0];
        if (!documento) return leve("Sin registros.");
        const detalle = agrupar(r, "anio", (v, anio) => ({
          anio,
          ...Object.fromEntries(campos.map((k) => [k, suma(v, k)])),
          desde: unicos(v, "desde")[0],
          hasta: unicos(v, "hasta").at(-1),
        })).sort(desc("anio"));
        const n = suma(r, "registros"),
          importe = suma(r, "coste"),
          recibidos = suma(r, "recibidos");
        const recuentos = [cuenta("registros", documento.unidad)];
        const marcas = agenda && hay(suma(r, "marca_viajes"));
        if (marcas)
          recuentos.push(
            cuenta("marca_actividades", "Actividad · S"),
            cuenta("marca_viajes", "Viaje · S"),
            cuenta("marca_obsequios", "Obsequio · S"),
          );
        if (hay(recibidos))
          recuentos.push(cuenta("recibidos", "Recibidos"), cuenta("entregados", "Entregados"));
        if (hay(importe))
          recuentos.push(cuenta("con_coste", "Con importe"), valor("coste", "Coste declarado"));
        const costes = [
          ["alojamiento", "Alojamiento"],
          ["manutencion", "Manutención"],
          ["transporte", "Transporte"],
          ["otros", "Otros"],
        ]
          .filter(([k]) => hay(suma(r, k)))
          .map(([k, t]) => valor(k, t));
        const control = suma(r, "discordantes");
        return [
          indicadores(
            [documento.unidad, num(n), "Legislatura " + s.legislatura],
            agenda
              ? ["Filas idénticas adicionales", num(suma(r, "repetidas")), "Incluidas en el recuento"]
              : viajes
                ? [
                    "Coste declarado",
                    hay(importe) ? dinero(importe) : "Sin importe",
                    hay(importe)
                      ? num(n - suma(r, "con_coste")) + " líneas sin importe"
                      : "No consta en el CSV",
                  ]
                : [
                    "Obsequios recibidos",
                    num(recibidos),
                    hay(recibidos)
                      ? num(suma(r, "entregados")) + " entregados"
                      : "Sin clasificación por sentido",
                  ],
            ["Último registro", dia(detalle[0].hasta), "En la selección actual"],
          ),
          agenda &&
            nota(
              "Cada fila corresponde a una declaración por fecha de inicio. Un mismo acto puede figurar en varias agendas. ",
              marcas
                ? "Las columnas con S cuentan marcas de la agenda. Un acto puede tener varias marcas. Los registros de viajes y obsequios se consultan por separado."
                : "La hoja histórica carece de campos específicos para el departamento y las marcas de actividad, viaje u obsequio.",
            ),
          viajes &&
            !hay(importe) &&
            nota(
              "El CSV del buscador indica la actividad y el órgano, sin una columna de importe. El coste queda sin determinar.",
            ),
          documento.unidad === "Líneas de gasto" &&
            nota(
              "Una misma salida puede generar varias líneas de transporte, alojamiento y manutención. Las líneas sin cifra quedan fuera de la suma.",
            ),
          hay(control) &&
            control > 0 &&
            alerta(
              "En " +
                num(control) +
                " filas el desglose no coincide con el total. La suma usa el total declarado en cada fila. Los componentes se conservan para comparar.",
            ),
          tabla(
            detalle,
            [
              ["anio", "Año"],
              ...recuentos,
              ...costes,
              cuenta("repetidas", "Filas idénticas adicionales"),
              ["desde", "Primera fecha", dia],
              ["hasta", "Última fecha", dia],
            ],
            {
              nombre: "Actividad anual de " + s.tema + " · " + s.legislatura,
              buscar: false,
              extra: [["discordantes", "Totales discordantes"]],
            },
          ),
          documento.entidad &&
            panel(
              "Detalle por departamento",
              tabla(
                [...r].sort(desc("registros")),
                [["entidad", "Departamento", null, "ancha"], ["anio", "Año"], ...recuentos],
                {
                  nombre: "Actividad por departamento · " + s.tema,
                  extra: [
                    ["legislatura", "Legislatura"],
                    ["desde", "Desde"],
                    ["hasta", "Hasta"],
                    ["url", "Origen"],
                  ],
                  limite: 6,
                },
              ),
            ),
          oficial(
            documento.url,
            documento.url.includes("/buscador")
              ? "Abrir buscador de GVA Oberta"
              : "Hoja histórica de GVA Oberta",
          ),
          leve(
            "Solo se publican agregados. " +
              (s.tema === "obsequios" ? "La fuente no valora económicamente los obsequios." : ""),
          ),
        ];
      },
    ),
  );
}
