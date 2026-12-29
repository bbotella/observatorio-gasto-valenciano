import { varios } from "./archivos.js";
import { MESES, meur } from "./fmt.js";
import { agrupar, dia, dinero, suma, unicos } from "./modelo.js";
import {
  barras,
  consulta,
  div,
  enlace,
  h2,
  indicadores,
  leve,
  nota,
  oficial,
  panel,
  tabla,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";

const zona = { ES521: "Alicante", ES522: "Castellón", ES523: "Valencia", ES52: "Sin reparto provincial" };
const envio = { Sent: "Comunicación enviada", "Review requested by EC": "La Comisión solicitó una revisión" };
const ciclo = (v) => MESES[Number(v.slice(5))] + " de " + v.slice(0, 4);
const importe = (k, t) => [k, t, dinero, "derecha"];
const presupuesto = [importe("previsto", "Coste previsto"), importe("previsto_ue", "Previsión UE")];
const gasto = [importe("seleccionado", "Seleccionado"), importe("declarado", "Declarado")];
const eje = [
  ["eje", "Código"],
  ["prioridad", "Prioridad", null, "ancha"],
];
const campos = ["previsto", "previsto_ue", "seleccionado", "declarado"];

function resumen(datos, por, extras = []) {
  return agrupar(datos, por, (filas, valor) => ({
    [por]: valor,
    ...Object.fromEntries(extras.map((k) => [k, filas[0][k]])),
    ...Object.fromEntries(campos.map((k) => [k, suma(filas, k)])),
  }));
}

function desgloseTerritorial(filas, provincial) {
  const { cci, fondo, periodo, eje } = filas[0];
  const acotado = unicos(filas, "eje").length === 1;
  const disponibles = provincial.filter((d) => d.cci === cci && d.contrastado);
  const cortes = unicos(disponibles, "periodo");
  const ambito = disponibles.filter((d) => d.periodo === periodo && (!acotado || d.eje === eje));
  if (!ambito.length) {
    if (!cortes.length) return leve("No hay desglose territorial contrastado para este programa.");
    const ultimo = cortes.at(-1);
    const ruta = "./europa?" + new URLSearchParams({ vista: "programas", programa: fondo, corte: ultimo });
    return nota(
      "La tabla territorial no aporta un reparto comparable para esta selección. ",
      enlace(ruta, "Ver todo el programa en " + ciclo(ultimo) + " →"),
    );
  }
  return panel(
    "Distribución territorial · " + ciclo(periodo),
    leve(
      "El detalle de la tabla 2 cuadra al céntimo con la misma comunicación. Las operaciones identificadas solo con el código autonómico ES52 quedan sin repartir.",
    ),
    tabla(resumen(ambito, "nuts"), [["nuts", "Ámbito", (v) => zona[v]], ...gasto], {
      nombre: "Distribución territorial " + fondo + " " + periodo,
      buscar: false,
      orden: ["seleccionado", -1],
    }),
  );
}

function planVigente(filas, seleccion) {
  const { fondo, periodo, version } = seleccion;
  const plan = filas.filter((d) => d.cci === seleccion.cci);
  if (!plan.length) return vacio("No consta el plan de este programa.");
  const vigente = plan[0];
  const grupos = resumen(plan, "eje", ["prioridad"]);
  return panel(
    "Último plan publicado · " + fondo,
    leve("Programa completo · versión " + vigente.version + " · " + dia(vigente.corte)),
    vigente.version !== version &&
      nota(
        "La comunicación de " +
          ciclo(periodo) +
          " utiliza la versión " +
          version +
          ". La distribución del último plan puede haber cambiado. Para comparar, utiliza las cifras del mismo corte.",
      ),
    tabla(grupos, [...eje, ...presupuesto], {
      nombre: "Plan de " + fondo + " v" + vigente.version,
      orden: ["previsto", -1],
      buscar: false,
    }),
  );
}

export async function programas() {
  const {
    programas_ue: datos,
    programas_nuts,
    programas_plan,
    estado,
  } = await varios("programas_ue", "programas_nuts", "programas_plan", "estado");
  return div(
    "",
    h2("Ejecución de los programas regionales · 2021–2027"),
    nota(
      "Cada comunicación acumula las cifras desde el inicio del programa. Los costes incluyen la financiación europea y la nacional. Seleccionado es el coste de los proyectos elegidos. Declarado es el gasto que han comunicado. Para acreditar pagos hacen falta los registros de tesorería.",
    ),
    consulta(
      datos,
      [
        ["fondo", "Programa", { obligatorio: true, url: "programa", reiniciar: ["periodo", "eje"] }],
        ["periodo", "Corte acumulado", { obligatorio: true, url: "corte", valor: "ultimo", formato: ciclo }],
        [
          "eje",
          "Prioridad",
          {
            url: "prioridad",
            todos: "Todas",
            formato: (v, corte) => {
              return v + " · " + corte.find((r) => r.eje === v).prioridad;
            },
          },
        ],
      ],
      (filas, filtros) => {
        const r = filas[0];
        const titulo = r.fondo + " · " + r.periodo + (filtros.eje ? " · " + filtros.eje : "");
        const serie = datos.filter((d) => d.cci === r.cci && (!filtros.eje || d.eje === filtros.eje));
        const evolucion = resumen(serie, "periodo", ["version", "comunicacion", "estado"]).sort((a, b) =>
          a.periodo.localeCompare(b.periodo),
        );
        const totales = resumen(filas, "eje", ["prioridad"]);
        const grupo = "versión " + r.version + " · " + dia(r.corte);
        return [
          indicadores(
            ["Coste previsto", meur(suma(filas, "previsto")), grupo],
            ["Previsión UE", meur(suma(filas, "previsto_ue")), "Incluida en el coste previsto"],
            ["Seleccionado", meur(suma(filas, "seleccionado")), ciclo(r.periodo)],
            ["Gasto declarado", meur(suma(filas, "declarado")), ciclo(r.periodo)],
          ),
          leve(r.cci + " · " + (envio[r.estado] || r.estado) + " · " + r.comunicacion),
          r.fondo === "FEDER" &&
            enlace(
              "./europa?vista=feder&ambitoFeder=CV" + (filtros.eje ? "&ejeFeder=" + encodeURIComponent(filtros.eje) : ""),
              "Abrir las operaciones seleccionadas en el último listado de Hacienda →",
            ),
          tabla(totales, [...eje, ...presupuesto, ...gasto], {
            nombre: "Prioridades " + titulo,
            buscar: false,
            orden: ["seleccionado", -1],
          }),
          leve(
            "El presupuesto incluye la asistencia técnica a tanto alzado. La Comisión la añade en la planificación y la excluye de la ejecución. Los importes pueden bajar tras una revisión o superar lo previsto en alguna prioridad.",
          ),
          panel(
            "Gasto declarado en cada comunicación",
            barras(evolucion, "periodo", "declarado", meur),
            tabla(
              evolucion,
              [
                ["periodo", "Corte", ciclo],
                ["version", "Plan"],
                ...presupuesto,
                ...gasto,
                ["comunicacion", "Envío"],
                ["estado", "Estado", (v) => envio[v] || v],
              ],
              { nombre: "Comunicaciones de " + titulo, buscar: false, orden: ["periodo", -1] },
            ),
          ),
          desgloseTerritorial(filas, programas_nuts),
          panel(
            "Intervenciones · " + titulo,
            leve("Se conservan los códigos y los títulos de intervención en la lengua del fichero europeo."),
            tabla(
              filas,
              [
                ["intervencion", "Intervención", null, "ancha"],
                ["eje", "Prioridad"],
                ["objetivo", "Objetivo"],
                ...presupuesto,
                ...gasto,
              ],
              {
                nombre: "Intervenciones " + titulo,
                orden: ["seleccionado", -1],
                extra: [
                  ["cci", "Programa"],
                  ["periodo", "Corte"],
                  ["version", "Versión del plan"],
                  ["comunicacion", "Envío"],
                ],
              },
            ),
          ),
          planVigente(programas_plan, r),
        ];
      },
    ),
    div(
      "enlaces",
      oficial("https://cohesiondata.ec.europa.eu/d/3git-md5z", "Ejecución"),
      oficial("https://cohesiondata.ec.europa.eu/d/hgyj-gyin", "Plan"),
      oficial("https://cohesiondata.ec.europa.eu/d/7twf-r3rc", "Tabla 2"),
      enlace("./europa?vista=fse", "Operaciones FSE+ →"),
    ),
    fuente(estado, "programas_ue"),
  );
}
