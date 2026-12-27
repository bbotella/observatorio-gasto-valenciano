// REGCON conserva el total en cada fila. Mostrarlo una sola vez por inscripción.
import { varios } from "./archivos.js";
import { num, meur } from "./fmt.js";
import { dia, dinero, hay, por, suma } from "./modelo.js";
import {
  adjudicatario,
  alerta,
  badge,
  consulta,
  direccion,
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
  param,
  tabla,
  urlReparto,
  vacio,
} from "./ui.js";

const explicaciones = {
  Único:
    "Todas las filas identifican al mismo adjudicatario. Se cuenta una vez el importe de adjudicación, aunque los importes de los lotes sean distintos.",
  "Por lotes":
    "Las filas distinguen los lotes. La suma sin IVA coincide al céntimo con la adjudicación y en cada lote coinciden el total y el importe definitivo.",
  "Por adjudicatario":
    "El registro indica cero lotes y contiene una fila por adjudicatario. Las cuantías sin IVA suman la adjudicación y cada total coincide con su importe definitivo.",
  "Falta importe": "La fuente no informa del importe de adjudicación sin IVA.",
  "Falta identificación": "Falta el identificador de al menos un adjudicatario.",
  "Faltan lotes": "Se indican más lotes que filas disponibles.",
  "Suma distinta":
    "Las cuantías sin IVA de las filas no suman el importe adjudicado. Pueden corresponder a la licitación.",
  "Importes finales distintos o incompletos":
    "En alguna fila no se puede comprobar que el importe total del lote coincide con el definitivo y que la base es válida.",
  "Sin cuantía positiva": "El registro no aporta una cuantía positiva que se pueda distribuir.",
  "Desglose ambiguo":
    "Los conceptos o el número de filas impiden identificar el importe de cada adjudicatario.",
};
const asignable = (r) => ["Único", "Por lotes", "Por adjudicatario"].includes(r.reparto);
const etiqueta = (v, r) => badge(v, asignable(r) ? "" : "neutro");
function desglose(valor) {
  return valor
    ? valor
        .split("|")
        .map((v) => dinero(Number(v)))
        .join(" + ")
    : "—";
}

function detalle(r, empresas, anio) {
  const conjunto = r.fuente === "eco-contratos-dana" ? r.fuente : "eco-gvo-contratos-" + r.inscripcion;
  const diferencia =
    hay(r.total) && hay(r.suma_lotes)
      ? (Math.round(r.suma_lotes * 100) - Math.round(r.total * 100)) / 100
      : null;
  const visibles = empresas.length;
  const coincide = asignable(r);
  return panel(
    "Inscripción " + r.registro,
    leve([r.organo, dia(r.fecha), "Ejercicio " + r.anio].join(" · ")),
    r.inscripcion !== r.anio &&
      p(
        "La fecha de referencia corresponde a ",
        fuerte(String(r.anio)),
        ". La inscripción se publicó en el fichero de ",
        fuerte(String(r.inscripcion)),
        ".",
      ),
    p(
      "Adjudicación sin IVA de ",
      fuerte(dinero(r.total)),
      " en ",
      num(r.filas),
      " filas. El registro declara ",
      num(r.lotes),
      " lotes.",
    ),
    coincide
      ? nota(etiqueta(r.reparto, r), " ", explicaciones[r.reparto])
      : alerta(
          fuerte("Sin reparto · " + r.reparto + ". "),
          explicaciones[r.reparto],
          " El total cuenta en la contratación del órgano. Las fichas de proveedor muestran la participación sin asignarle euros.",
        ),
    r.reparto === "Suma distinta" && diferencia != null
      ? p(
          "Las cuantías disponibles por fila suman ",
          fuerte(dinero(r.suma_lotes)),
          ". La diferencia respecto a la adjudicación es de ",
          fuerte(dinero(diferencia)),
          ".",
        )
      : null,
    r.fechas > 1 &&
      p(
        "Las filas tienen ",
        num(r.fechas),
        " fechas de adjudicación. Para agrupar el contrato por año usamos la primera.",
      ),
    tabla(
      empresas,
      [
        ["proveedor", "Adjudicatario", (v, f) => adjudicatario(f.nif, v, "REGCON", r.anio), "ancha"],
        [
          "importe",
          "Atribuido sin IVA",
          (v) => (hay(v) ? dinero(v) : badge("Sin reparto", "neutro")),
          "derecha",
        ],
        ["nif", "NIF"],
        ["filas", "Filas", num, "derecha"],
        ...(empresas.some((f) => f.desglose) ? [["desglose", "Detalle por fila sin IVA", desglose]] : []),
      ],
      {
        nombre: "Adjudicatarios de " + r.registro,
        limite: 15,
        buscar: visibles > 7,
        extra: [["registro", "Inscripción"]],
        orden: ["importe", -1],
        mensaje: "No hay adjudicatarios con identificación jurídica publicable.",
      },
    ),
    (visibles < r.nifs || r.sin_nif > 0) &&
      leve(
        "Solo se muestran personas jurídicas identificadas. Hay ",
        num(r.sin_nif),
        " filas sin NIF y ",
        num(r.nifs - visibles),
        " identificadores que no se publican.",
      ),
    div(
      "enlaces",
      oficial(
        "https://dadesobertes.gva.es/es/dataset/" + conjunto,
        conjunto === "eco-contratos-dana" ? "Registro DANA" : "Registro de " + r.inscripcion,
      ),
      enlace(urlReparto(null, anio), "Volver a la lista de inscripciones →"),
    ),
  );
}

function listado(filas, personas, anio) {
  if (!filas.length) return vacio("No hay inscripciones con varias filas para este ejercicio.");
  const registros = filas.map((r) => ({
    ...r,
    proveedores: (personas.get(r.registro) ?? []).map((p) => [p.nif, p.proveedor].join(" ")).join(" · "),
  }));
  const asignados = registros.filter(asignable);
  const sinReparto = registros.filter((r) => !asignable(r));
  return div(
    "",
    p(
      "Cada inscripción aparece una vez. Abre su número para consultar las empresas, las cuantías comprobadas y las diferencias con el total.",
    ),
    indicadores(
      ["Con varias filas", num(filas.length), anio ? "Ejercicio " + anio : "Todos los ejercicios"],
      ["Con importe atribuible", num(asignados.length), "Un único NIF o desglose comprobado"],
      [
        "Sin reparto",
        num(sinReparto.length),
        sinReparto.length
          ? meur(suma(sinReparto, "total")) + " en adjudicaciones sin distribuir"
          : "Todas tienen importe atribuible",
      ],
    ),
    consulta(registros, [["reparto", "Criterio de atribución", { url: "criterio" }]], (v, { reparto }) => [
      explicaciones[reparto] && nota(explicaciones[reparto]),
      tabla(
        v,
        [
          ["registro", "Inscripción", (k, r) => enlace(urlReparto(k, r.anio), k + " →")],
          ["reparto", "Atribución", etiqueta],
          ["total", "Adjudicado sin IVA", dinero, "derecha"],
          ["fecha", "Fecha", dia, "derecha"],
          ["organo", "Órgano", null, "ancha"],
          ["filas", "Filas", num, "derecha"],
          ["nifs", "NIF distintos", num, "derecha"],
        ],
        {
          nombre: "Inscripciones de REGCON con varias filas",
          limite: 8,
          orden: ["total", -1],
          placeholder: "Inscripción, órgano, proveedor o NIF…",
          extra: [
            ["lotes", "Lotes declarados"],
            ["sin_nif", "Filas sin NIF"],
            ["proveedores", "Personas jurídicas"],
          ],
        },
      ),
    ]),
  );
}

export async function repartosRegcon(fuente, anio, codigo) {
  if (fuente !== "gva") {
    if (param("registro") || param("criterio")) direccion({ registro: null, criterio: null });
    return;
  }
  const { regcon_repartos: registros, regcon_participantes } = await varios(
    "regcon_repartos",
    "regcon_participantes",
  );
  const personas = por(regcon_participantes, "registro");
  const filas = registros.filter((d) => anio == null || d.anio === anio);
  const buscada = codigo && filas.find((r) => r.registro === codigo);
  const criterio = param("criterio");
  let aviso;
  if (codigo && param("registro") !== (buscada ? codigo : null))
    direccion({ registro: buscada ? codigo : null });
  if (codigo && !buscada) {
    const otra = registros.find((r) => r.registro === codigo);
    aviso = otra
      ? nota(
          "La inscripción " + codigo + " corresponde a otro ejercicio. ",
          enlace(urlReparto(codigo, otra.anio), "Consultar el reparto de " + otra.anio + " →"),
        )
      : nota(
          "No se ha encontrado esa inscripción entre las que tienen varias filas. ",
          enlace("./explorar", "Buscar el expediente →"),
        );
  }
  if (criterio && !filas.some((r) => r.reparto === criterio)) direccion({ criterio: null });
  return div(
    "ogv",
    h2("Reparto de REGCON"),
    aviso,
    buscada ? detalle(buscada, personas.get(codigo) ?? [], anio) : listado(filas, personas, anio),
    leve(
      "Se utiliza el ejercicio de la primera adjudicación válida. En su defecto, se usa la fecha de formalización o el año de inscripción. Los importes se expresan sin IVA.",
    ),
  );
}

// El navegador resuelve el ancla antes de que los gráficos y las tablas
// anteriores tengan altura. Recolocar una vez, sin saltar al cambiar de filtro.
let ubicada = false;
export function ubicarConsulta() {
  const id = location.hash.slice(1);
  if (ubicada || !["reparto-regcon", "principales-adjudicatarios"].includes(id)) return;
  ubicada = true;
  requestAnimationFrame(() => {
    const destino = document.getElementById(id);
    if (destino && location.hash === "#" + id) destino.scrollIntoView({ block: "start" });
  });
}
