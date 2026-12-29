import { tablaPerfiles } from "./compradores.js";
import { resultadosDana } from "./dana.js";
import { socios } from "./europa.js";
import { historialMrr } from "./perceptores.js";
import { datos, porEntidad, porNif } from "./archivos.js";
import { num, meur, CAPITULOS } from "./fmt.js";
import { dia, dinero, suma, porcentaje, unicos, agrupar, desc, periodo, hay } from "./modelo.js";
import {
  badge,
  consulta,
  tabla,
  enlace,
  indicadores,
  div,
  el,
  h2,
  nota,
  leve,
  oficial,
  contrato,
  urlReparto,
  convocatoria,
  receptor,
  ficha,
  links,
  barras,
  panel,
  vacio,
  cargarEn,
} from "./ui.js";

const REGISTROS = {
  PLACSP: ["Contratos · PLACSP", "Adjudicación sin IVA", "https://contrataciondelestado.es/"],
  REGCON: ["Contratos · REGCON", "Adjudicación sin IVA", "https://gvaoberta.gva.es/es/contratos"],
  BDNS: [
    "Subvenciones · BDNS",
    "Importe concedido",
    "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones",
  ],
  GVA: ["Ayudas · GVA Oberta", "Importe concedido", "https://gvaoberta.gva.es/es/subvenciones"],
};
const nombreRegistro = (origen) => REGISTROS[origen]?.[0] ?? origen;
const referenciaOrgano = (nombre) =>
  nombre ? enlace("./explorar?organo=" + encodeURIComponent(nombre), nombre) : "—";
export function diccionario(entidades) {
  const indice = new Map(entidades.map((r) => [r.nif, r.nombre]));
  return (nif) => indice.get(nif) ?? nif;
}
export function nombreReceptor(nombre, r) {
  return r.nif ? div("", receptor(r.nif, nombre), nombre !== r.nif ? leve(r.nif) : null) : "—";
}
export const conNombres = (filas, nombre) => filas.map((f) => ({ ...f, nombre: nombre(f.nif) }));
const oficialOperacion = (ref, f) => {
  const contratoPJ = ["PLACSP", "REGCON"].includes(f.fuente);
  const c = contratoPJ ? contrato(f.enlace, ref || f.identificador) : convocatoria(ref);
  const ver = f.fuente === "REGCON" && f.filas_registro > 1;
  return div(
    "",
    c,
    ver
      ? leve(enlace(urlReparto(f.identificador, f.anio), "Ver reparto · " + f.identificador + " →"))
      : f.identificador !== ref
        ? leve(f.identificador)
        : null,
  );
};
const cruces = (valor, r) =>
  r.mismo_enlace
    ? badge(num(r.mismo_enlace) + " · enlace común")
    : r.misma_convocatoria
      ? div(
          "",
          badge(num(r.misma_convocatoria) + " · misma convocatoria", "neutro"),
          leve(dinero(r.importe_otra_fuente) + " en " + (r.fuente === "GVA" ? "BDNS" : "GVA")),
        )
      : "—";
const porAnio = (filas, campo) =>
  agrupar(filas, "anio", (v, anio) => ({ anio, total: suma(v, campo) })).sort((a, b) => a.anio - b.anio);
const dineroPJ = (v, r) => {
  const importe = v == null ? badge("Sin reparto", "neutro") : dinero(v);
  return r.fuente === "REGCON" && r.filas_registro > 1 ? div("", importe, leve(r.reparto)) : importe;
};
const claveEntidad = (v) => /^(\d{5}|DIP(03|12|46))$/.test(v);

const nombreAmbito = (k) =>
  ({ autonomica: "Autonómica", local: "Entidades locales", estatal_en_cv: "Estatal en la CV" })[k] ?? k;

function clasificacion(fuente, anio, ambito) {
  const filtro = new URLSearchParams({ fuente: fuente === "REGCON" ? "gva" : "placsp" });
  if (anio) filtro.set("anio", anio);
  if (fuente === "PLACSP" && ambito) filtro.set("ambito", ambito);
  const alcance = ["Ver clasificación", fuente, anio || "Todos los años"];
  if (fuente === "PLACSP") alcance.push(ambito ? nombreAmbito(ambito) : "Todas las administraciones");
  return enlace("./contratos?" + filtro + "#principales-adjudicatarios", alcance.join(" · ") + " →");
}

function listaOperaciones(filas) {
  return consulta(
    filas,
    [
      ["fuente", "Registro", { obligatorio: true, formato: nombreRegistro, url: "fuente" }],
      ["ambito", "Administración", { url: "ambito", formato: nombreAmbito, omitirVacio: true }],
      ["anio", "Ejercicio", { url: "anio" }],
      ["organo", "Órgano"],
      ["clase", "Procedimiento o tipo"],
    ],
    (v, { fuente, anio, ambito }) => {
      if (!v.length) return vacio();
      const ayuda = fuente === "BDNS" || fuente === "GVA",
        gva = fuente === "GVA";
      const [titulo, importe, url] = REGISTROS[fuente];
      const total = suma(v, "importe");
      const sinCuantia = v.filter((d) => !hay(d.importe)).length;
      const confirmados = v.filter((d) => d.mismo_enlace).length;
      return [
        indicadores(
          ["Registros", num(v.length), titulo],
          [
            importe,
            meur(total),
            sinCuantia ? num(sinCuantia) + " sin importe atribuible" : "En la selección",
          ],
          gva
            ? ["Pagado declarado", meur(suma(v, "pagado")), "GVA Oberta"]
            : ["Órganos", num(unicos(v, "organo").length), "Denominaciones distintas"],
          ayuda
            ? ["Convocatorias", num(unicos(v, "referencia").length), "Códigos BDNS distintos"]
            : ["Con enlace compartido", num(confirmados), "Mismo NIF y enlace PLACSP"],
        ),
        unicos(v, "anio").length > 1
          ? panel(
              "Evolución anual · " + importe.toLowerCase(),
              barras(porAnio(v, "importe"), "anio", "total", meur),
            )
          : null,
        tabla(
          v,
          [
            ["fecha", "Fecha", dia, "derecha"],
            ["referencia", ayuda ? "Convocatoria" : "Expediente", oficialOperacion],
            ["organo", "Órgano", referenciaOrgano, "ancha"],
            ["importe", ayuda ? "Concedido" : "Sin IVA", dineroPJ, "derecha"],
            ...(gva
              ? [
                  ["pagado", "Pagado", dinero, "derecha"],
                  ["reintegros", "Reintegros", dinero, "derecha"],
                  ["devoluciones", "Devoluciones", dinero, "derecha"],
                ]
              : []),
            ["clase", "Procedimiento o tipo"],
            ["categoria", ayuda ? "Finalidad" : "Categoría"],
            ...(gva
              ? [
                  ["linea", "Línea"],
                  ["programa", "Programa"],
                ]
              : []),
            ...(ayuda
              ? []
              : [
                  ...(v.some((f) => f.ambito) ? [["ambito", "Administración", nombreAmbito]] : []),
                  ["ofertas", "Ofertas", num, "derecha"],
                  ["cpv", "División CPV"],
                ]),
            ["vinculos", "En el otro registro", cruces],
            ["marcas", "Contexto"],
          ],
          {
            nombre: titulo + " " + v[0].nif,
            limite: 9,
            orden: ["fecha", -1],
            extra: [
              ["nif", "NIF"],
              ["identificador", "Identificador"],
              ...(fuente === "REGCON"
                ? [
                    ["reparto", "Criterio de atribución"],
                    ["filas_proveedor", "Filas del proveedor"],
                    ["filas_registro", "Filas de la inscripción"],
                  ]
                : []),
              ["enlace", "idEvl"],
              ["fichero_mes", "Fichero GVA"],
              ["importe_otra_fuente", "Total en la otra fuente por convocatoria y NIF"],
            ],
          },
        ),
        leve(
          ayuda
            ? "El cruce comprende todas las concesiones del mismo NIF y código BDNS, incluso de otros años. La cantidad del otro registro se repite por fila y no se suma."
            : "Los importes sin reparto corresponden a adjudicaciones sin una cuantía individual verificable. Un enlace común identifica el expediente y puede comprender varios lotes.",
        ),
        div(
          "enlaces",
          !ayuda && clasificacion(fuente, anio, ambito),
          oficial(url, titulo),
          enlace("./fondos", "Cómo se siguen las operaciones →"),
        ),
      ];
    },
  );
}

function detallePagos(mov, caja, nif) {
  const filas = [...mov, ...caja].map((d) => ({ ...d, periodo: periodo(d) }));
  if (!filas.length)
    return vacio(
      "No hay pagos que puedan vincularse por nombre único. La fuente puede omitir el tercero o usar otra denominación.",
    );
  return consulta(
    filas,
    [
      ["serie", "Registro de pagos", { obligatorio: true }],
      ["anio", "Año"],
      ["organo", "Sección"],
      ["capitulo", "Capítulo", { formato: (v) => CAPITULOS[v] || v }],
    ],
    (v) => [
      indicadores(
        ["Pago neto", meur(suma(v, "euros")), "Ajustes incluidos"],
        ["Apuntes", num(suma(v, "apuntes")), "Un apunte no equivale a una factura"],
        ["Meses con apuntes", num(unicos(v, "periodo").length)],
      ),
      tabla(
        v,
        [
          ["periodo", "Mes"],
          ["organo", "Sección", null, "ancha"],
          ["capitulo", "Capítulo", (c) => CAPITULOS[c] || c],
          ["apuntes", "Apuntes", num, "derecha"],
          ["euros", "Pago neto", dinero, "derecha"],
          ["desde", "Primer registro de factura", dia],
          ["hasta", "Último registro", dia],
        ],
        {
          nombre: "Pagos por nombre " + nif,
          orden: ["periodo", -1],
          extra: [
            ["nif", "NIF asociado por nombre"],
            ["seccion", "Código de sección"],
          ],
        },
      ),
      links(["./tesoreria", "Examinar los pagos →"]),
    ],
  );
}

function porRegistro(hechos) {
  return div(
    "ogv balances",
    ...Object.entries(REGISTROS).map(([k, [nombre, etiqueta]]) => {
      const f = hechos.filter((d) => d.fuente === k);
      return div(
        "balance",
        div("detalle", nombre),
        div("cantidad", meur(suma(f, "importe"))),
        leve(f.length ? num(f.length) + " registros · " + etiqueta : "Sin registros identificados"),
        k === "GVA" && f.length ? leve("Pagado declarado · " + meur(suma(f, "pagado"))) : null,
      );
    }),
  );
}

export async function fichaJuridica(nif) {
  const [directorio, operaciones, programas, anticipos] = await Promise.all([
    datos("directorio"),
    porNif(nif),
    datos("programa_documentos"),
    datos("caja_expedientes"),
  ]);
  const programa = programas.some((d) => d.nif === nif);
  const conAnticipos = anticipos.some((d) => d.nif === nif);
  const entidad = directorio.find((f) => f.nif === nif);
  if (!entidad) return vacio("No se ha encontrado este NIF en el directorio de personas jurídicas.");
  const hechos = operaciones.map((r) => ({
    ...r,
    anio: Number(r.fecha.slice(0, 4)),
    vinculos: r.mismo_enlace ?? r.misma_convocatoria,
    marcas: [
      r.dana && "DANA",
      r.emergencia && "Emergencia",
      r.europeo && "UE",
      r.prtr && "PRTR / MRR",
      r.menor && "Menor",
      r.regimen,
    ]
      .filter(Boolean)
      .join(" · "),
  }));
  const contexto = div("bloque"),
    pagos = div(""),
    riesgo = div("");
  const otros = div(""),
    estado = div(""),
    perceptores = div(""),
    cordis = div("");
  cargarEn(perceptores, async () => historialMrr(nif, await datos("perceptores_mrr")));
  if (nif.startsWith("P"))
    cargarEn(estado, async () => {
      const ayudas = (await datos("dana_estado")).filter((r) => r.nif === nif);
      return ayudas.length ? resultadosDana(ayudas) : [];
    });
  if (entidad.n_cordis)
    cargarEn(cordis, async () => {
      const filas = (await datos("cordis")).filter((r) => r.nif === nif);
      return [
        h2("Investigación financiada por la Unión Europea"),
        indicadores(
          ["Aportación neta", meur(suma(filas, "neta")), "Solo la parte atribuida al socio"],
          ["Proyectos", num(unicos(filas, "proyecto").length)],
          ["Participaciones", num(filas.length)],
        ),
        socios(filas, 6),
        links(["./europa?vista=cordis&nif=" + nif, "Examinar las participaciones →"]),
      ];
    });
  if (entidad.n_emp)
    cargarEn(otros, async () => {
      const registros = (await datos("emp")).filter((r) => r.nif === nif);
      return [
        h2("Encargos como medio propio"),
        leve(
          "Se muestra el presupuesto publicado en el canal de encargos. Se mantiene separado de las adjudicaciones y de los pagos.",
        ),
        tabla(
          registros,
          [
            ["referencia", "Expediente", (x, r) => (r.link ? oficial(r.link, x) : x)],
            ["organo", "Órgano", null, "ancha"],
            ["fecha", "Fecha", dia],
            ["euros", "Sin IVA", dinero, "derecha"],
          ],
          {
            nombre: "Encargos " + nif,
            orden: ["fecha", -1],
            extra: [
              ["nif", "NIF"],
              ["link", "PLACSP"],
            ],
            limite: 6,
          },
        ),
      ];
    });
  const ayudasExtra = [
    ["ayudasestado", "Ayudas de Estado"],
    ["minimis", "De minimis"],
  ].filter(([k]) => entidad["n_" + k] > 0);
  cargarEn(contexto, async () => {
    const etiquetas = await porEntidad("sectores", nif);
    if (!etiquetas.length) return [];
    const grupos = agrupar(etiquetas, "sector", (v, sector) => ({
      sector,
      via: v[0].via,
      alta: v.find((f) => f.alta)?.alta,
    }));
    return [
      div(
        "horizontal",
        ...grupos.map((d) =>
          badge(
            d.sector + " · " + d.via + (d.alta ? " · alta " + dia(d.alta) : ""),
            d.via === "Nombre" ? "aviso" : "neutro",
          ),
        ),
      ),
      grupos.some((d) => d.via === "Nombre")
        ? leve(
            "Los vínculos por nombre son indicios de identidad. Contrasta la denominación en el registro antes de atribuir una operación.",
          )
        : null,
    ];
  });
  cargarEn(pagos, async () =>
    detallePagos(
      ...(await Promise.all([porEntidad("movimientos_entidades", nif), porEntidad("caja_entidades", nif)])),
      nif,
    ),
  );
  cargarEn(riesgo, async () => {
    const filas = await porEntidad("dependencia", nif);
    if (!filas.length) return [];
    return [
      h2("Peso del principal órgano"),
      leve(
        "Solo años y fuentes con cinco o más registros positivos. La cuota compara con los ingresos observados en esa fuente, sin estimar el porcentaje de la facturación de la entidad.",
      ),
      tabla(
        filas,
        [
          ["anio", "Año"],
          ["fuente", "Registro"],
          ["principal", "Principal órgano", referenciaOrgano, "ancha"],
          ["operaciones", "Registros", num, "derecha"],
          ["euros", "Importe", dinero, "derecha"],
          ["peso", "Cuota del primero", porcentaje, "derecha"],
          ["hhi", "IHH", num, "derecha"],
        ],
        { nombre: "Concentración " + nif, orden: ["anio", -1], limite: 6, buscar: false },
      ),
    ];
  });
  return [
    div(
      "bloque",
      div("categoria", "Persona jurídica · " + nif),
      h2(entidad.nombre),
      leve("Denominación principal en el directorio. La ficha agrupa las variantes por NIF."),
      contexto,
      programa &&
        links(
          ["./sociales?nif=" + nif, "Financiación de servicios sociales →"],
          ["./sociales?vista=ayudas&nif=" + nif, "Concesiones y pagos del contrato programa →"],
        ),
      conAnticipos &&
        links(["./tesoreria?vista=expedientes&proveedor=" + nif, "Caja fija con referencia a contrato →"]),
      entidad.n_feder > 0 &&
        links(["./europa?vista=feder&nif=" + nif, "Participaciones en operaciones FEDER 2021–2027 · " + num(entidad.n_feder) + " →"]),
    ),
    h2("Histórico completo por registro"),
    porRegistro(hechos),
    nota(
      "Los registros pueden solaparse. PLACSP y REGCON documentan contratos. BDNS y GVA Oberta describen ayudas. El importe pagado es una fase de la operación. Evita sumar las cuatro columnas.",
    ),
    h2("Contratos y ayudas"),
    hechos.length > 0 &&
      leve("Los filtros se aplican al detalle. El histórico superior conserva todos los ejercicios."),
    hechos.length
      ? listaOperaciones(hechos)
      : vacio("Sin operaciones identificadas en los cuatro registros principales."),
    ayudasExtra.length
      ? div(
          "",
          el("h3", "", "Regímenes de ayuda"),
          leve(
            "Estas vistas de la BDNS pueden incluir las mismas concesiones de la tabla anterior y tener distinta cobertura temporal.",
          ),
          links(
            ...ayudasExtra.map(([k, t]) => [
              "./fondos?vista=regimenes&nif=" + encodeURIComponent(nif) + "&tipo=" + k,
              t + " · " + num(entidad["n_" + k]) + " →",
            ]),
          ),
        )
      : null,
    estado,
    otros,
    cordis,
    perceptores,
    h2("Pagos de la Generalitat vinculados por nombre"),
    leve(
      "En esta fuente no se facilita el NIF del tercero. Solo se usan coincidencias exactas de nombre normalizado con una persona jurídica única y sin endoso. Por sí solas no identifican un contrato o una factura concretos.",
    ),
    pagos,
    riesgo,
    links(
      ["./investigaciones", "Consultar estudios por sector →"],
      ["./estado", "Cobertura de las fuentes →"],
    ),
  ];
}

export async function fichaOrgano(organo) {
  const [organismos, directorio, cat] = await Promise.all([
    datos("organismos"),
    datos("directorio"),
    datos("compradores"),
  ]);
  const perfiles = cat.filter((d) => d.nombre === organo);
  const nombre = diccionario(directorio);
  const filas = conNombres(
    organismos.filter((d) => d.organo === organo),
    nombre,
  );
  if (!filas.length) return vacio("No aparece el órgano solicitado.");
  const administraciones = unicos(filas, "adm").filter(claveEntidad);
  return [
    h2(organo),
    div(
      "enlaces",
      administraciones.map((c) => ficha(c, "Ficha de la administración " + c + " →")),
    ),
    perfiles.length
      ? div("", el("h3", "", "Perfiles con esta denominación en PLACSP"), tablaPerfiles(perfiles))
      : null,
    nota(
      "El resumen incluye operaciones atribuidas a personas jurídicas por NIF. Cada fuente tiene su propio perímetro y una denominación puede corresponder a varios órganos.",
    ),
    consulta(
      filas,
      [
        ["fuente", "Registro", { formato: nombreRegistro, obligatorio: true }],
        ["adm", "Administración"],
      ],
      (v, s) => [
        indicadores(
          ["Importe atribuible", meur(suma(v, "euros")), REGISTROS[s.fuente][1]],
          ["Registros", num(suma(v, "operaciones"))],
          ["Sin cuantía individual", num(suma(v, "sin_importe"))],
        ),
        panel("Evolución anual", barras(porAnio(v, "euros"), "anio", "total", meur)),
        tabla(
          v,
          [
            ["anio", "Ejercicio"],
            ["adm", "Administración", (c) => (claveEntidad(c) ? ficha(c, c) : c)],
            ["operaciones", "Operaciones", num, "derecha"],
            ["euros", "Importe", dinero, "derecha"],
            ["receptores", "Entidades", num, "derecha"],
            ["nombre", "Principal receptor", nombreReceptor, "ancha"],
            ["primero", "Importe del primero", dinero, "derecha"],
          ],
          {
            nombre: "Operaciones del órgano",
            orden: ["anio", -1],
            buscar: false,
            extra: [
              ["organo", "Órgano"],
              ["nif", "NIF primero"],
              ["fuente", "Registro"],
            ],
          },
        ),
      ],
    ),
  ];
}
