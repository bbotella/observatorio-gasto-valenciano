import { num, meur } from "./fmt.js";
import { varios } from "./archivos.js";
import { dia, suma, dinero, hay, porcentaje, agrupar, unicos, desc } from "./modelo.js";
import {
  enlace,
  oficial,
  links,
  div,
  h2,
  leve,
  tabla,
  nota,
  indicadores,
  consulta,
  badge,
  ficha,
  receptor,
  param,
  direccion,
  cargarEn,
  pestanas,
  barras,
  panel,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";
import { programas } from "./programas.js";
import { operacionesFeder } from "./feder.js";
import { perceptores } from "./perceptores.js";

const zona = { ES521: "Alicante", ES522: "Castellón", ES523: "Valencia", ES52: "Comunitat Valenciana" };
const programa = { HORIZON: "Horizonte Europa", H2020: "Horizonte 2020" };
const tipos = {
  PRC: "Empresa privada",
  PUB: "Organismo público",
  HES: "Enseñanza superior",
  REC: "Centro de investigación",
  OTH: "Otra entidad",
};
const roles = {
  coordinator: "Coordinador",
  participant: "Participante",
  thirdParty: "Tercero vinculado",
  partner: "Socio",
  associatedPartner: "Socio asociado",
};
const fases = { SIGNED: "Firmado", CLOSED: "Cerrado", TERMINATED: "Finalizado anticipadamente" };
const programaCci = { "2014ES16RFOP013": "FEDER", "2014ES05SFOP020": "FSE" };
const etiqueta = (d) => (v) => d[v] ?? v ?? "—";
const tasa = (v) => (hay(v) ? porcentaje(v * 100) : "—");
const enlaceDoc = (estado, k, patron, texto) => {
  const href = estado.fuentes
    .find((f) => f.id === k)
    ?.documentos?.find((r) => r.archivo.includes(patron))?.url;
  return href ? oficial(href, texto) : null;
};

function acotar(datos, clave, campo, vista) {
  const busqueda = param(clave)?.trim().toUpperCase();
  if (!busqueda) return { filas: datos };
  const filas = datos.filter((f) => String(f[campo] ?? "").toUpperCase() === busqueda);
  return {
    filas,
    aviso: nota("Consulta de " + busqueda + ". ", enlace("./europa?vista=" + vista, "Quitar el filtro →")),
  };
}

async function operacion() {
  const { cohesion, cohesion_resumen, estado, eell_entidades, sanidad_feder } = await varios(
    "cohesion",
    "cohesion_resumen",
    "estado",
    "eell_entidades",
    "sanidad_feder",
  );
  const municipios = new Map(eell_entidades.map((d) => [d.codigo_ine, d.nombre]));
  const filas = cohesion.map((d) => ({
    ...d,
    programa: programaCci[d.cci],
    local: d.ine ? municipios.get(d.ine) : "Varios o sin detalle municipal",
  }));
  const filtro = acotar(filas, "codigo", "codigo", "cohesion");
  const mapa = new Map(filas.filter((r) => r.codigo).map((r) => [r.codigo, r]));
  const sanidad = sanidad_feder.map((r) => {
    const codigo = r.operacion.split(" ")[0],
      s = mapa.get(codigo);
    return {
      codigo,
      conselleria: r.subvencionable,
      hacienda: s?.coste,
      fila: s?.fila,
      situacion: !s
        ? "Sin fila en Hacienda"
        : Math.abs(s.coste - r.subvencionable) < 0.005
          ? "Coincide"
          : "Distinto coste",
    };
  });
  const doc = div(
    "enlaces",
    enlaceDoc(estado, "cohesion", "feder14", "Hacienda · FEDER"),
    enlaceDoc(estado, "cohesion", "fse14", "Trabajo · FSE"),
    oficial("https://cohesiondata.ec.europa.eu/d/557j-pmg8", "Kohesio · Comisión Europea"),
  );
  const resumen = cohesion_resumen.map((s) => ({
    ...s,
    programa: programaCci[s.cci],
    edicion: filas.find((r) => r.cci === s.cci)?.edicion,
  }));
  return div(
    "ogv",
    h2("Operaciones de cohesión · 2014–2020"),
    leve(
      "El programa puede incluir actuaciones que acaban después de su periodo nominal. Algunas afectan a varios municipios y otras se localizan en uno solo.",
    ),
    filtro.aviso,
    filtro.filas.length
      ? consulta(
          filtro.filas,
          [
            ["programa", "Programa", { obligatorio: true, valor: "FEDER", url: "fondo" }],
            ["ine", "Municipio", { url: "ine", formato: (v) => municipios.get(v) ?? v }],
            ["anio", "Inicio"],
            ["contraste", "Cotejo con Kohesio"],
            ["intervencion", "Intervención"],
          ],
          (v, s) => {
            const distintos = v.filter((r) => r.contraste === "Distinto coste");
            return [
              indicadores(
                ["Operaciones", num(v.length)],
                ["Coste subvencionable", meur(suma(v, "coste")), "Lista española"],
                ["Cruces únicos", num(v.filter((d) => d.kohesio).length)],
                ["Distinto coste", num(distintos.length), "Con cifra en ambas fuentes"],
              ),
              leve(
                "Se busca el mismo programa, título normalizado, categoría y fechas de inicio y fin. Solo se comparan importes si hay una única fila a cada lado. Una revisión o un corte diferente pueden explicar el resultado.",
              ),
              tabla(
                v,
                [
                  ...(s.programa === "FEDER"
                    ? [["codigo", "Código", (c) => enlace("./europa?vista=cohesion&codigo=" + c, c), "ancha"]]
                    : []),
                  ["fila", "Fila de la hoja"],
                  ["local", "Municipio", (v, r) => ficha(r.ine, v), "ancha"],
                  ["coste", "Coste español", dinero, "derecha"],
                  ["tasa", "Cofinanciación", tasa, "derecha"],
                  [
                    "contraste",
                    "Kohesio",
                    (s) => badge(s, s === "Distinto coste" ? "aviso" : s === "Coincide" ? "" : "neutro"),
                  ],
                  ["coste_ue", "Coste en Kohesio", dinero, "derecha"],
                  ["diferencia", "España − Kohesio", dinero, "derecha"],
                  [
                    "kohesio",
                    "Referencia UE",
                    (v) =>
                      v
                        ? oficial(
                            "https://cohesiondata.ec.europa.eu/resource/557j-pmg8.csv?$where=" +
                              encodeURIComponent(
                                "operation_unique_identifier.url='https://linkedopendata.eu/entity/" +
                                  v +
                                  "'",
                              ),
                            v + " · CSV",
                          )
                        : "—",
                  ],
                  ["inicio", "Inicio", dia],
                  ["fin", "Fin", dia],
                  ["intervencion", "Intervención", null, "ancha"],
                ],
                {
                  nombre: "Programa regional " + s.programa,
                  orden: ["coste", -1],
                  extra: [
                    ["cci", "Programa CCI"],
                    ["ine", "Código INE"],
                    ["edicion", "Mes de la lista"],
                    ["nacional", "Filas españolas para la clave"],
                    ["europeas", "Filas europeas para la clave"],
                  ],
                },
              ),
              s.programa === "FSE"
                ? leve(
                    "La hoja del FSE no da un código individual ni municipio. Usa su fila para encontrar la actuación en el original.",
                  )
                : null,
            ];
          },
        )
      : vacio("No hay operaciones con la referencia indicada."),
    doc,
    links(["./mapa?medida=feder", "Ver el coste FEDER en el mapa →"]),
    h2("Cobertura de las listas completas"),
    tabla(
      resumen,
      [
        ["programa", "Fondo"],
        ["cci", "Programa"],
        ["edicion", "Edición española"],
        ["lista", "España", num, "derecha"],
        ["kohesio", "UE", num, "derecha"],
        ["unicos", "Cruces únicos", num, "derecha"],
        ["iguales", "Mismo importe", num, "derecha"],
      ],
      { nombre: "Cobertura por programa", buscar: false },
    ),
    h2("Comprobación de las operaciones sanitarias"),
    leve(
      "Cruce directo con el código de operación del listado FEDER de la Conselleria de Sanidad. Los dos listados pueden tener fechas de publicación diferentes.",
    ),
    tabla(
      sanidad,
      [
        ["codigo", "Operación", null, "ancha"],
        ["situacion", "Contraste", (s) => badge(s, s === "Coincide" ? "" : "aviso")],
        ["conselleria", "Sanidad", dinero, "derecha"],
        ["hacienda", "Hacienda", dinero, "derecha"],
        ["fila", "Fila de Hacienda"],
      ],
      { nombre: "Cruce FEDER de Sanidad", orden: ["situacion", -1], limite: 5 },
    ),
    links(["./investigaciones#sanidad", "Consultar el listado de Sanidad →"]),
    fuente(estado, "cohesion", "sanidad_feder"),
  );
}

async function seleccionadas() {
  const { fse_mas, estado } = await varios("fse_mas", "estado");
  const filtro = acotar(fse_mas, "codigo", "codigo", "fse");
  return div(
    "ogv",
    h2("Fondo Social Europeo Plus · 2021–2027"),
    leve(
      "Lista de operaciones seleccionadas del programa de la Comunitat Valenciana. Edición de " +
        fse_mas[0].edicion +
        ". El ejercicio es el de inicio de la operación.",
    ),
    filtro.aviso,
    filtro.filas.length
      ? consulta(
          filtro.filas,
          [
            ["anio", "Inicio"],
            ["organismo", "Beneficiario"],
            ["objetivo", "Objetivo específico"],
          ],
          (v) => [
            indicadores(
              ["Operaciones", num(v.length)],
              ["Coste total", meur(suma(v, "coste"))],
              ["Objetivos", num(unicos(v, "objetivo").length)],
            ),
            tabla(
              v,
              [
                ["codigo", "Código"],
                ["operacion", "Operación", null, "ancha"],
                ["coste", "Coste total", dinero, "derecha"],
                ["tasa", "Cofinanciación", tasa, "derecha"],
                ["organismo", "Beneficiario", null, "ancha"],
                ["inicio", "Inicio", dia],
                ["fin", "Fin previsto", dia],
                ["objetivo", "Objetivo"],
                ["campo", "Intervención"],
                ["fila", "Fila"],
              ],
              { nombre: "FSE Plus", orden: ["coste", -1] },
            ),
          ],
        )
      : vacio(),
    div("enlaces", enlaceDoc(estado, "fse_mas", "fse21", "Hoja original de Trabajo")),
    fuente(estado, "fse_mas"),
  );
}

async function territorio() {
  const { ue_territorio, eell_entidades, estado } = await varios("ue_territorio", "eell_entidades", "estado");
  const municipios = new Map(eell_entidades.map((d) => [d.codigo_ine, d.nombre]));
  const filas = ue_territorio.map((r) => ({
    ...r,
    municipio: municipios.get(r.ine),
    discrepan: r.otro_municipio + r.fuera,
    situacion: r.otro_municipio + r.fuera ? "Con puntos fuera" : "Dentro del municipio",
  }));
  if (param("ine") && !filas.some((r) => r.ine === param("ine")))
    return div(
      "ogv",
      vacio(
        "No hay ubicaciones en " +
          (municipios.get(param("ine")) || "el municipio solicitado") +
          " en esta capa del ICV.",
      ),
      links(["./europa?vista=territorio", "Ver todos los municipios →"]),
      fuente(estado, "ue_territorio"),
    );
  return div(
    "ogv",
    h2("Actuaciones en el territorio · 2014–2020"),
    links(["./mapa?medida=ue", "Abrir el mapa de ubicaciones →"]),
    leve(
      "El Institut Cartogràfic Valencià sitúa actuaciones FEDER y FSE sobre el mapa. Una operación puede aparecer en varios puntos. Se cuentan ubicaciones conforme al nombre y la provincia publicados.",
    ),
    consulta(
      filas,
      [
        ["ine", "Municipio", { url: "ine", formato: (v) => municipios.get(v) }],
        ["fondo", "Fondo", { url: "fondo" }],
        ["situacion", "Comprobación de la ubicación"],
        ["eje", "Eje"],
      ],
      (v) => {
        const totales = agrupar(v, "municipio", (g, municipio) => ({
          municipio,
          n: suma(g, "apuntes"),
        })).sort(desc("n"));
        return [
          indicadores(
            ["Ubicaciones", num(suma(v, "apuntes"))],
            ["Municipios", num(totales.length)],
            ["En otro municipio", num(suma(v, "otro_municipio"))],
            ["Fuera de los límites", num(suma(v, "fuera")), "Sin municipio valenciano"],
          ),
          nota(
            "Se contrasta cada punto con los límites municipales oficiales completos. Una actuación compartida puede estar georreferenciada fuera del término que figura en la ficha. Para evitar duplicar costes, este recuento excluye importes.",
          ),
          totales.length > 1
            ? panel("Municipios con más ubicaciones", barras(totales.slice(0, 8), "municipio", "n", num))
            : null,
          tabla(
            v,
            [
              ["municipio", "Municipio", (v, r) => ficha(r.ine, v), "ancha"],
              ["fondo", "Fondo"],
              ["apuntes", "Ubicaciones", num, "derecha"],
              ["eje", "Eje", null, "ancha"],
              ["titulos", "Títulos distintos", num, "derecha"],
              ["otro_municipio", "En otro término", num, "derecha"],
              ["fuera", "Fuera de la CV", num, "derecha"],
            ],
            { nombre: "Localización de actuaciones", orden: ["apuntes", -1], extra: [["ine", "Código INE"]] },
          ),
        ];
      },
    ),
    fuente(estado, "ue_territorio"),
  );
}

const proyecto = (v, r) => oficial("https://cordis.europa.eu/project/id/" + r.proyecto + "/es", v);
export function socios(filas, limite = 10) {
  return tabla(
    filas,
    [
      ["acronimo", "Proyecto", proyecto],
      ["nombre", "Entidad", (v, r) => (r.nif ? receptor(r.nif, v) : "Sin NIF verificable"), "ancha"],
      ["neta", "Aportación neta", dinero, "derecha"],
      ["papel", "Papel", etiqueta(roles)],
      ["programa", "Programa", etiqueta(programa)],
      ["firma", "Firma", dia],
      ["proyecto", "ID del proyecto", proyecto],
      ["nuts", "Sede", etiqueta(zona)],
      ["actividad", "Tipo de entidad", etiqueta(tipos)],
      ["inicio", "Inicio", dia],
      ["fin", "Fin", dia],
      ["estado", "Estado", etiqueta(fases)],
      ["salida", "Fin de participación", (v) => (v ? "Sí" : "No")],
    ],
    {
      nombre: "Participaciones CORDIS",
      orden: ["neta", -1],
      limite,
      extra: [
        ["nif", "NIF"],
        ["socio", "Identificador CORDIS"],
        ["orden", "Orden en el consorcio"],
        ["revision", "Revisión"],
      ],
    },
  );
}
async function investigacion() {
  const { cordis, estado } = await varios("cordis", "estado");
  const filtro = param("codigo")
    ? acotar(cordis, "codigo", "proyecto", "cordis")
    : acotar(cordis, "nif", "nif", "cordis");
  return div(
    "ogv",
    h2("Investigación · socios valencianos"),
    leve(
      "CORDIS identifica la sede de los participantes en proyectos europeos. Se incluyen entidades de la región ES52, con independencia de dónde se ejecute el proyecto.",
    ),
    filtro.aviso,
    filtro.filas.length
      ? consulta(
          filtro.filas,
          [
            ["programa", "Programa", { formato: etiqueta(programa) }],
            ["anio", "Año de firma"],
            ["nuts", "Sede", { formato: etiqueta(zona) }],
            ["papel", "Papel", { formato: etiqueta(roles) }],
            ["actividad", "Tipo de entidad", { formato: etiqueta(tipos) }],
            ["estado", "Estado", { formato: etiqueta(fases) }],
          ],
          (v) => {
            const sin = v.filter((f) => !f.nif).length;
            const entidades = agrupar(
              v.filter((f) => f.nif),
              "nif",
              (g, nif) => ({ nif, nombre: g[0].nombre, neto: suma(g, "neta") }),
            ).sort(desc("neto"));
            return [
              indicadores(
                ["Proyectos", num(unicos(v, "proyecto").length)],
                ["Participaciones", num(v.length), num(sin) + " sin NIF publicable"],
                ["Entidades con NIF", num(entidades.length)],
                ["Aportación neta UE", meur(suma(v, "neta")), "Solo la parte de los socios valencianos"],
              ),
              nota(
                "La contribución neta descuenta los fondos que el socio transfiere a terceros vinculados. Es financiación del proyecto y puede revisarse. Una entidad puede desempeñar varios papeles en el mismo consorcio. La firma solo se muestra si está publicada.",
              ),
              entidades.length > 1
                ? panel(
                    "Entidades identificadas con mayor aportación neta",
                    barras(entidades.slice(0, 8), "nombre", "neto", meur),
                  )
                : null,
              socios(v),
            ];
          },
        )
      : vacio(),
    fuente(estado, "cordis"),
  );
}

export async function europa() {
  const vistas = {
    cohesion: ["FEDER y FSE · 2014–2020", operacion],
    programas: ["Ejecución · 2021–2027", programas],
    feder: ["Operaciones FEDER · 2021–2027", operacionesFeder],
    fse: ["Operaciones FSE+", seleccionadas],
    territorio: ["Actuaciones por municipio", territorio],
    cordis: ["Investigación · CORDIS", investigacion],
    mrr: ["Plan de Recuperación · España", perceptores],
  };
  const inicial = Object.hasOwn(vistas, param("vista")) ? param("vista") : "cohesion";
  const destino = div("");
  const nav = pestanas(
    Object.entries(vistas).map(([k, [t]]) => [k, t]),
    inicial,
    (k) => {
      direccion({
        vista: k,
        codigo: null,
        nif: null,
        fondo: null,
        programa: null,
        corte: null,
        prioridad: null,
        ambitoFeder: null,
        ejeFeder: null,
        objFeder: null,
        zonaFeder: null,
        anioFeder: null,
        tasaFeder: null,
      });
      cargarEn(destino, vistas[k][1]);
    },
  );
  await cargarEn(destino, vistas[inicial][1]);
  return div("ogv", nav, destino);
}
