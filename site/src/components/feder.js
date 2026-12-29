import { num, nf } from "./fmt.js";
import { datos, varios } from "./archivos.js";
import { dia, suma, por, unicos, dinero, porcentaje, hay } from "./modelo.js";
import {
  cargarEn,
  consulta,
  div,
  enlace,
  h2,
  indicadores,
  leve,
  links,
  nota,
  oficial,
  panel,
  param,
  receptor,
  tabla,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";
import { contrasteFeder } from "./contraste-feder.js";

const ambitos = {
  CV: "Programa de la Comunitat Valenciana",
  PE: "Programa estatal · solo en la Comunitat",
  Compartido: "Programa estatal · varias comunidades",
};
const ruta = (valores) => "./europa?" + new URLSearchParams({ vista: "feder", ...valores });
const cantidad = (clave, titulo) => [clave, titulo, dinero, "derecha"];
const tasa = (v) => (hay(v) ? porcentaje(v * 100) : "—");

function cotejo(r) {
  if (!r) return leve("No hay una comunicación europea del mismo cierre mensual para el contraste.");
  const distintos = r.filas.filter((f) => f.diferencia !== 0);
  return panel(
    "Contraste del programa valenciano completo · " + r.periodo,
    nota(
      "El listado de Hacienda recoge " +
        dinero(r.coste) +
        " y la Comisión Europea, " +
        dinero(r.seleccionado) +
        " de coste seleccionado. ",
      r.diferencia === 0 ? "Los totales coinciden. " : "Diferencia de " + dinero(r.diferencia) + ". ",
      distintos.length > 0 && "Hay diferencias en " + num(distintos.length) + " objetivos. ",
      enlace("./europa?vista=programas&programa=FEDER&corte=" + r.periodo, "Ver el gasto declarado →"),
    ),
    tabla(
      r.filas,
      [
        ["eje", "Prioridad", (v) => enlace(ruta({ ambitoFeder: "CV", ejeFeder: v }), v)],
        ["objetivo", "Objetivo", (v, f) => div("", v, leve(f.finalidad)), "ancha"],
        ["n", "Operaciones", num, "derecha"],
        cantidad("coste", "Hacienda"),
        cantidad("seleccionado", "Comisión Europea"),
        cantidad("diferencia", "Diferencia"),
      ],
      {
        nombre: "Operaciones regionales y comunicación europea por objetivo",
        buscar: false,
        orden: ["coste", -1],
      },
    ),
  );
}

function fuentesDetalle(f) {
  const contenedor = div("");
  cargarEn(contenedor, async () => {
    const filas = (await datos("feder_indicadores")).filter((d) => d.codigo === f.codigo);
    const numero = (v) => (hay(v) ? nf.format(v) : "—");
    return panel(
      "Cómo se obtiene el coste de " + f.codigo,
      nota(
        "Se suman los tramos de cada indicador por beneficiario y se exige que den el mismo coste. El coste total se cuenta una sola vez. Las previsiones y los logros se expresan en las unidades de cada indicador. La tasa reproduce el valor de cada fila, incluso si supera el 100 %.",
      ),
      f.beneficiarios > 1 &&
        tabla(
          f.partes,
          [
            ["nombre", "Beneficiario", (v, d) => receptor(d.nif, v), "ancha"],
            ["nif", "NIF"],
            cantidad("importe", "Parte del coste"),
          ],
          { nombre: "Coste por beneficiario de " + f.codigo, buscar: false, extra: [["codigo", "Operación"]] },
        ),
      tabla(
        filas,
        [
          ["fila", "Fila del Excel"],
          ["indicador", "Indicador", (v, d) => div("", v || "Sin indicador", leve(d.descripcion)), "ancha"],
          ["nif", "Beneficiario", (v) => receptor(v)],
          cantidad("coste_fila", "Coste en la fila"),
          ["tasa_fila", "Tasa publicada", tasa, "derecha"],
          ["prevision", "Previsión", numero, "derecha"],
          ["logro", "Logro", numero, "derecha"],
          ["unidad", "Unidad"],
        ],
        {
          nombre: "Filas originales de " + f.codigo,
          buscar: false,
          limite: 12,
          extra: [
            ["codigo", "Código de operación"],
            ["descripcion", "Nombre del indicador"],
          ],
        },
      ),
      leve(
        "Las filas sin indicador se recogen una vez. Un logro de cero en el fichero no permite deducir si ha habido pagos.",
      ),
    );
  });
  return contenedor;
}

function aportaciones(partes) {
  if (!partes.length) return "Sin identificación pública";
  return div(
    "",
    ...partes.map((f) =>
      div("", receptor(f.nif, f.nombre), leve(f.nif + (partes.length > 1 ? " · " + dinero(f.importe) : ""))),
    ),
  );
}

function resultados(filas, nif, comparacion) {
  const compartido = filas[0].ambito === "Compartido";
  const partes = filas.flatMap((f) => f.partes).filter((d) => !nif || d.nif === nif);
  const registros = suma(filas, "filas");
  const coste = suma(filas, "coste");
  const omitidas = filas.filter((f) => f.revision !== "Tasa única").length;
  return [
    indicadores(
      ["Operaciones", num(filas.length), num(registros) + " filas en el Excel"],
      [
        compartido ? "Coste en todas las regiones" : "Coste total",
        dinero(coste),
        "Cada operación se cuenta una vez",
      ],
      nif
        ? ["Parte del beneficiario", dinero(suma(partes, "importe")), nif]
        : ["Personas jurídicas", num(unicos(partes, "nif").length), "NIF distintos identificados"],
    ),
    compartido &&
      nota(
        "Estas operaciones abarcan varias comunidades. Hacienda publica el coste conjunto. Se desconoce cuánto corresponde a la Comunitat Valenciana.",
      ),
    leve(
      "El coste incluye financiación nacional y europea. No acredita pagos. El año es el de inicio de la operación. Los nombres y NIF se muestran solo para personas jurídicas.",
    ),
    tabla(
      filas,
      [
        [
          "codigo",
          "Operación",
          (v, f) =>
            div(
              "",
              enlace(ruta({ codigo: v }), v),
              leve(f.eje + " · " + f.objetivo),
              leve(num(f.filas) + " filas · " + num(f.indicadores) + " indicadores"),
            ),
        ],
        ["titulo", "Proyecto", (v, f) => div("", v || "Identidad omitida", leve(f.finalidad)), "ancha"],
        cantidad("coste", compartido ? "Coste conjunto" : "Coste total"),
        ["entidades", "Beneficiario y NIF", (_v, f) => aportaciones(f.partes), "ancha"],
        ["zona", "Localización", (v, f) => div("", v, leve(f.localizacion)), "ancha"],
        ["tasa", "Cofinanciación UE", (v, f) => (hay(v) ? tasa(v) : f.revision), "derecha"],
        ["inicio", "Inicio", dia],
        ["fin", "Fin previsto", dia],
        ["organismo", "Organismo intermedio", null, "ancha"],
      ],
      {
        nombre: "Operaciones FEDER 2021–2027",
        limite: 8,
        orden: ["coste", -1],
        placeholder: "Buscar código, proyecto, entidad o NIF…",
        extra: [
          ["ambito", "Ámbito"],
          ["programa", "Programa"],
          ["corte", "Fecha límite de firma"],
          ["eje", "Código de prioridad"],
          ["prioridad", "Prioridad"],
          ["objetivo", "Objetivo"],
          ["finalidad", "Denominación del objetivo"],
          ["intervencion", "Ámbito de intervención"],
          ["localizacion", "Localización original"],
          ["regiones", "NUTS2"],
          ["nifs", "NIF de personas jurídicas"],
          ["revision", "Control de tasa"],
          ["filas", "Filas de origen"],
          ["primera_fila", "Primera fila del Excel"],
          ["indicadores", "Indicadores distintos"],
        ],
      },
    ),
    leve(
      "Abre el código de operación para comprobar las filas del Excel. " +
        (omitidas
          ? "Se omite la tasa resumen cuando falta, varía o queda fuera del intervalo del 0 al 100 %. Operaciones afectadas en esta selección · " + num(omitidas) + "."
          : ""),
    ),
    filas.length === 1 && fuentesDetalle(filas[0]),
    comparacion && cotejo(comparacion),
  ];
}

export async function operacionesFeder() {
  const {
    feder_operaciones: todas,
    feder_beneficiarios: beneficiarios,
    programas_ue,
    estado,
  } = await varios("feder_operaciones", "feder_beneficiarios", "programas_ue", "estado");
  const codigo = param("codigo")?.trim().toUpperCase();
  const nif = param("nif")?.trim().toUpperCase();
  const mapa = por(beneficiarios, "codigo");
  const filas = todas
    .filter((f) => !codigo || f.codigo === codigo)
    .map((f) => {
      const partes = mapa.get(f.codigo) ?? [];
      return {
        ...f,
        partes,
        entidades: partes.map((d) => d.nombre).join(" · "),
        nifs: partes.map((d) => d.nif).join(" · "),
      };
    })
    .filter((f) => !nif || f.partes.some((d) => d.nif === nif));
  const ficha = estado.fuentes.find((f) => f.id === "feder_operaciones");
  const comparacion = contrasteFeder(todas, programas_ue);
  const disponibles = unicos(filas, "ambito");
  const inicio = disponibles.includes("CV") ? "CV" : disponibles.includes("PE") ? "PE" : "Compartido";
  return div(
    "",
    h2("Operaciones FEDER · 2021–2027"),
    nota(
      "Hacienda incluye las operaciones con documento de condiciones de ayuda firmado hasta el " +
        dia(todas[0].corte) +
        ". ",
      oficial(ficha.documentos[0].url, "Excel original de Hacienda"),
    ),
    (codigo || nif) &&
      nota(
        "Consulta de " + (codigo || nif) + ". ",
        disponibles.length > 1 && "Esta entidad figura en varios ámbitos. Puedes verlos por separado en el selector de programa. ",
        enlace(ruta({}), "Quitar la selección →"),
      ),
    links(
      ["./europa?vista=feder&ambitoFeder=CV&ejeFeder=P2E", "Reconstrucción · RESTORE →"],
      ["./europa?vista=programas&programa=FEDER", "Ver ejecución regional →"],
      [ruta({}), "Ver todas las operaciones del programa valenciano →"],
    ),
    !filas.length
      ? vacio()
      : consulta(
          filas,
          [
            [
              "ambito",
              "Ámbito del programa",
              {
                url: "ambitoFeder",
                obligatorio: true,
                valor: inicio,
                formato: (v, rs) => ambitos[v] + " (" + num(rs.filter((d) => d.ambito === v).length) + ")",
                reiniciar: ["eje", "objetivo", "zona", "anio_inicio", "revision"],
              },
            ],
            [
              "eje",
              "Prioridad",
              {
                url: "ejeFeder",
                todos: "Todas",
                formato: (v, rs) => v + " · " + rs.find((d) => d.eje === v).prioridad,
                reiniciar: ["objetivo"],
              },
            ],
            [
              "objetivo",
              "Objetivo específico",
              { url: "objFeder", formato: (v, rs) => v + " · " + rs.find((d) => d.objetivo === v).finalidad },
            ],
            ["zona", "Localización", { url: "zonaFeder", todos: "Todas" }],
            ["anio_inicio", "Año de inicio", { url: "anioFeder", omitirVacio: true }],
            ["revision", "Tasa publicada", { url: "tasaFeder", todos: "Todas" }],
          ],
          (r) => resultados(r, nif, !nif && !codigo && r[0]?.ambito === "CV" ? comparacion : null),
        ),
    fuente(estado, "feder_operaciones"),
  );
}
