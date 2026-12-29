import { compradores } from "./compradores.js";
import { datos, varios } from "./archivos.js";
import { num, meur, CAPITULOS } from "./fmt.js";
import { hay, dinero, dias, periodo, dia, suma, agrupar, desc, cuota, unicos } from "./modelo.js";
import {
  div,
  el,
  h2,
  leve,
  nota,
  alerta,
  badge,
  links,
  panel,
  oficial,
  contrato,
  indicadores,
  consulta,
  tabla,
  barras,
  param,
  pestanas,
  direccion,
  cargarEn,
  receptor,
} from "./ui.js";
import { fuente } from "./estado.js";
import { diccionario, conNombres, nombreReceptor } from "./ficha.js";

const ingresos = [
  "",
  "Impuestos directos",
  "Impuestos indirectos",
  "Tasas y otros ingresos",
  "Transferencias corrientes",
  "Ingresos patrimoniales",
  "Enajenación de inversiones",
  "Transferencias de capital",
  "Activos financieros",
  "Pasivos financieros",
];
const meses =
  "Enero Febrero Marzo Abril Mayo Junio Julio Agosto Septiembre Octubre Noviembre Diciembre".split(" ");
const ejercicio = ["anio", "Ejercicio", { obligatorio: true, valor: "ultimo", reiniciar: ["mes"] }];
const mes = ["mes", "Mes", { obligatorio: true, valor: "ultimo", formato: (v) => meses[v - 1] }];
const completo = (r, k) => (r.length && r.every((v) => hay(v[k])) ? suma(r, k) : null);
const libros = (estado, codigo) =>
  new Map(estado.fuentes.find((f) => f.id === codigo)?.documentos.map((d) => [d.archivo, d.url]) ?? []);
const hoja = (mapa) => ["fila", "Libro", (v, r) => oficial(mapa.get(r.libro), "Fila " + v)];

async function ejecucion(gasto) {
  const tablaId = gasto ? "vlc_ejecucion_gastos" : "vlc_ejecucion_ingresos",
    d = await varios(tablaId, "estado");
  const titulo = gasto ? "Gasto acumulado" : "Ingresos acumulados",
    cobro = gasto ? "Pagos" : "Recaudación neta",
    reconocido = gasto ? "Obligaciones reconocidas" : "Derechos reconocidos";
  const nombre = (v) => (gasto ? (CAPITULOS[v] ?? v) : ingresos[v] ? v + " · " + ingresos[v] : v);
  return div(
    "",
    h2(titulo + " · Ajuntament de València"),
    leve(
      "Cada mes recoge el acumulado desde enero. Sumar los cortes contaría varias veces las mismas partidas.",
    ),
    consulta(d[tablaId], [ejercicio, mes], (v, s) => {
      const total = (k) => completo(v, k),
        incompletos = suma(v, "incompletos"),
        calculados = suma(v, "calculados");
      const filas = v.map((r) => ({
        ...r,
        ejecucion: r.definitivo > 0 && hay(r.reconocido) ? (100 * r.reconocido) / r.definitivo : null,
      }));
      const mensual = agrupar(
        d[tablaId].filter((r) => r.anio == s.anio && r.mes <= +s.mes),
        "mes",
        (r, m) => ({ mes: m, valor: completo(r, "efectivo") }),
      ).sort((a, b) => a.mes - b.mes);
      return [
        indicadores(
          [
            gasto ? "Crédito definitivo" : "Previsión definitiva",
            meur(total("definitivo")),
            num(suma(v, "apuntes")) + " partidas",
          ],
          [
            reconocido,
            meur(total("reconocido")),
            hay(total("reconocido"))
              ? cuota(total("reconocido"), total("definitivo")) + " de la previsión"
              : "Corte incompleto",
          ],
          [cobro, meur(total("efectivo")), periodo(v[0])],
          [gasto ? "Pendiente de pago" : "Pendiente de cobro", meur(total("pendiente"))],
        ),
        incompletos || calculados
          ? alerta(
              "El CSV contiene celdas ilegibles. " +
                num(calculados) +
                " créditos definitivos se calculan sumando el inicial y las modificaciones. Faltan otras cifras en " +
                num(incompletos) +
                " partidas. Se omiten los totales afectados.",
            )
          : null,
        panel(
          cobro + " por mes",
          barras(mensual, (r) => meses[r.mes - 1], "valor", meur),
        ),
        tabla(
          filas,
          [
            ["capitulo", "Capítulo", nombre, "ancha"],
            ["definitivo", "Definitivo", dinero, "derecha"],
            ["reconocido", reconocido, dinero, "derecha"],
            ["efectivo", cobro, dinero, "derecha"],
            ["pendiente", "Pendiente", dinero, "derecha"],
            ...(gasto ? [["comprometido", "Comprometido", dinero, "derecha"]] : []),
            ["inicial", "Inicial", dinero, "derecha"],
            ["modificaciones", "Modificaciones", dinero, "derecha"],
          ],
          {
            nombre: titulo + " " + periodo(v[0]),
            buscar: false,
            extra: [
              ["apuntes", "Partidas"],
              ["calculados", "Definitivos calculados"],
              ["incompletos", "Partidas incompletas"],
              ["anio", "Año"],
              ["mes", "Mes"],
            ],
          },
        ),
        !gasto
          ? leve(
              "El ayuntamiento publica el saldo pendiente en una columna propia. Puede diferir de la resta entre derechos y recaudación neta.",
            )
          : null,
      ];
    }),
    links(["./entidad?ine=46250", "Ficha de València →"]),
    fuente(d.estado, tablaId),
  );
}

async function plazos() {
  const { pmp, vlc_pmp, estado } = await varios("pmp", "vlc_pmp", "estado");
  const ministerio = pmp.filter((r) => r.ine === "46250"),
    a = new Map(porMes(vlc_pmp)),
    b = new Map(porMes(ministerio));
  function porMes(f) {
    return f.map((r) => [periodo(r), r]);
  }
  const datos = [...new Set([...a.keys(), ...b.keys()])]
    .sort()
    .reverse()
    .map((t) => {
      const v = a.get(t),
        m = b.get(t);
      const diferencia = hay(v?.grupo) && hay(m?.dias) ? Math.round((v.grupo - m.dias) * 100) / 100 : null;
      return {
        periodo: t,
        anio: (v ?? m).anio,
        grupo: v?.grupo,
        ayuntamiento: v?.ayuntamiento,
        dias: m?.dias,
        diferencia,
      };
    });
  return div(
    "",
    h2("Pago a proveedores · València"),
    nota(
      "El periodo medio global incluye el grupo municipal. Se compara con el dato de Hacienda. El ayuntamiento también publica por separado el plazo de la entidad principal.",
    ),
    consulta(datos, [["anio", "Ejercicio"]], (v) => {
      const ambos = v.filter((r) => hay(r.diferencia));
      return [
        indicadores(
          ["Meses comparables", num(ambos.length)],
          ["Coinciden a dos decimales", num(ambos.filter((r) => r.diferencia === 0).length)],
          ["Una sola fuente", num(v.length - ambos.length)],
        ),
        tabla(
          v,
          [
            ["periodo", "Mes"],
            ["grupo", "Grupo municipal", diasExactos, "derecha"],
            ["dias", "Hacienda", diasExactos, "derecha"],
            ["diferencia", "Diferencia", diasExactos, "derecha"],
            ["ayuntamiento", "Solo ayuntamiento", diasExactos, "derecha"],
          ],
          { nombre: "PMP València", buscar: false, limite: 12 },
        ),
      ];
    }),
    fuente(estado, "pmp", "vlc_pmp"),
  );
}
const diasExactos = (v) =>
  hay(v) ? v.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " días" : "—";

async function nominativas() {
  const d = await varios("vlc_nominativas", "nominativas_bdns", "directorio", "estado");
  const nombre = diccionario(d.directorio);
  return div(
    "",
    h2("Ayudas nominativas · València"),
    nota(
      "La partida municipal expresa una previsión. El total de BDNS reúne todas las concesiones del mismo NIF, ejercicio y administración. No acredita que se ejecutara esa partida.",
    ),
    consulta(
      d.vlc_nominativas.filter((r) => !r.baja),
      [ejercicio],
      (v, s) => {
        const cruces = conNombres(
          d.nominativas_bdns.filter((r) => r.anio == s.anio),
          nombre,
        );
        return [
          indicadores(
            [
              "Dotaciones nominativas",
              meur(suma(v, "euros")),
              num(suma(v, "apuntes")) + " líneas del presupuesto",
            ],
            ["Personas jurídicas", num(cruces.length), "Con NIF formalmente válido"],
            ["También en BDNS", num(cruces.filter((r) => r.concesiones).length), "En el mismo año"],
          ),
          tabla(
            cruces,
            [
              ["nombre", "Entidad", nombreReceptor, "ancha"],
              ["nominativas", "Previsión", dinero, "derecha"],
              ["lineas", "Líneas", num, "derecha"],
              ["concesiones", "Concesiones BDNS", (n) => (n ? num(n) : "—"), "derecha"],
              ["bdns", "Total BDNS", dinero, "derecha"],
            ],
            {
              nombre: "València · contexto en BDNS " + s.anio,
              orden: ["nominativas", -1],
              extra: [
                ["nif", "NIF"],
                ["anio", "Ejercicio"],
              ],
            },
          ),
          el("h3", "", "Asignación por partida"),
          tabla(
            conNombres(v, nombre),
            [
              ["nombre", "Entidad", nombreReceptor, "ancha"],
              ["centro", "Centro"],
              ["programa", "Programa"],
              ["economica", "Subconcepto"],
              ["euros", "Dotación", dinero, "derecha"],
            ],
            {
              nombre: "València · nominativas " + s.anio,
              extra: [
                ["nif", "NIF"],
                ["anio", "Ejercicio"],
              ],
              orden: ["euros", -1],
            },
          ),
        ];
      },
    ),
    fuente(d.estado, "vlc_nominativas", "bdns"),
  );
}

async function caja(ayuntamiento) {
  const k = ayuntamiento ? "vlc_caja_fija" : "caja_dip",
    d = await varios(k, "estado");
  const periodo = ayuntamiento ? "mes" : "trimestre",
    nombre = ayuntamiento ? "València" : "Diputación de Alicante";
  const corte = (x) => (ayuntamiento ? meses[x - 1] : "T" + x);
  const docs = libros(d.estado, k);
  return div(
    "",
    h2("Caja fija · " + nombre),
    leve(
      ayuntamiento
        ? "Pagos por fecha de operación, incluidos los ajustes negativos. Se omiten facturas y datos de terceros."
        : "Importes trimestrales por área gestora, validados contra el total de cada libro.",
    ),
    consulta(d[k], [ejercicio, [periodo, ayuntamiento ? "Mes" : "Trimestre", { formato: corte }]], (r) => {
      const centros = agrupar(r, "centro", (f, centro) => ({ centro, euros: suma(f, "euros") })).sort(
        desc("euros"),
      );
      return [
        indicadores(
          ["Importe neto", meur(suma(r, "euros")), num(unicos(r, periodo).length) + " periodos"],
          ["Áreas gestoras", num(centros.length)],
          ayuntamiento ? ["Apuntes", num(suma(r, "apuntes"))] : null,
        ),
        panel("Áreas con mayor importe", barras(centros.slice(0, 8), "centro", "euros", meur)),
        tabla(
          r,
          [
            [periodo, "Periodo", corte],
            ["centro", "Área gestora", null, "ancha"],
            ["euros", "Caja fija", dinero, "derecha"],
            ...(ayuntamiento
              ? [
                  ["apuntes", "Apuntes", num, "derecha"],
                  ["negativos", "Ajustes negativos", dinero, "derecha"],
                ]
              : [["libro", "Origen", (v) => oficial(docs.get(v), "XLSX")]]),
          ],
          { nombre: "Caja fija " + nombre, orden: ["euros", -1], extra: [["anio", "Año"]] },
        ),
      ];
    }),
    fuente(d.estado, k),
  );
}

async function perfiles(torrent) {
  const k = torrent ? "torrent" : "ligate";
  const d = await varios(k, "contraste_local", "estado");
  const indice = new Map(d.contraste_local.map((v) => [v.libro + "#" + v.fila, v]));
  const filas = d[k].map((r) => ({
    ...r,
    ...indice.get(r.libro + "#" + r.fila),
    local: r.base === "Con IVA" ? r.con_iva : r.euros,
  }));
  const mapa = libros(d.estado, k);
  const nombre = torrent ? "Torrent" : "Diputación de Alicante";
  return div(
    "",
    h2("Perfil de contratación · " + nombre),
    nota(
      "Se exige la misma referencia y canal de contratación. El órgano se identifica por NIF. Cuando PLACSP lo omite solo se acepta la pareja de código DIR3 y nombre exacto si corresponde a un único NIF observado en los anuncios. Se excluyen comparaciones con varias filas, lotes o adjudicatarios.",
    ),
    consulta(
      filas,
      [
        ...(torrent
          ? [
              [
                "perfil",
                "Perfil",
                {
                  formato: (x) => (x === "menores" ? "Menores" : "Formalizados"),
                  valor: "menores",
                  obligatorio: true,
                  reiniciar: ["anio", "trimestre"],
                },
              ],
            ]
          : []),
        ejercicio,
        ["trimestre", "Trimestre", { formato: (v) => "T" + v }],
        ["contraste", "Contraste"],
        ["identificacion", "Vínculo del órgano"],
        ...(torrent
          ? []
          : [
              ["clase", "Clase"],
              ["centro", "Centro"],
            ]),
      ],
      (v) => [
        indicadores(
          ["Filas locales", num(v.length), num(unicos(v, "referencia").length) + " referencias distintas"],
          [
            "Con referencia en PLACSP",
            num(v.filter((r) => r.filas_placsp > 0).length),
            "También con varios registros",
          ],
          [
            "Diferencia mayor de 0,05 €",
            num(v.filter((r) => r.contraste === "Distinto importe").length),
            num(v.filter((r) => hay(r.diferencia)).length) + " comparables",
          ],
          [
            "Diferencia de 1 a 5 céntimos",
            num(v.filter((r) => r.contraste === "Hasta 5 céntimos").length),
            "Posible efecto de precisión",
          ],
          torrent
            ? ["Un licitador", num(v.filter((r) => r.licitadores === 1).length), "Según el perfil municipal"]
            : null,
        ),
        tabla(
          v,
          [
            ["referencia", "Expediente", (x, r) => contrato(r.enlace, x)],
            [
              "contraste",
              "Contraste",
              (t) => badge(t, t === "Coincide" ? "" : t === "Distinto importe" ? "aviso" : "neutro"),
            ],
            ["local", "Perfil local", dinero, "derecha"],
            ["placsp", "PLACSP", dinero, "derecha"],
            ["diferencia", "Local menos PLACSP", dinero, "derecha"],
            ["base", "Base de cálculo"],
            ["identificacion", "Vínculo del órgano"],
            ...(torrent
              ? [
                  ["licitadores", "Licitadores", null, "derecha"],
                  ["ofertas", "Ofertas máximas en PLACSP", null, "derecha"],
                ]
              : [
                  ["centro", "Centro gestor", null, "ancha"],
                  ["con_iva", "Con IVA", dinero, "derecha"],
                ]),
            ["fecha", "Fecha local", dia],
            hoja(mapa),
          ],
          {
            nombre: "Perfil de " + nombre,
            limite: 10,
            orden: ["local", -1],
            extra: [
              ["anio", "Ejercicio"],
              ["trimestre", "Trimestre"],
              ["perfil", "Perfil"],
              ["filas_local", "Filas locales"],
              ["filas_placsp", "Filas PLACSP"],
              ["libro", "Archivo"],
            ],
          },
        ),
        leve(
          "Se compara con la misma base fiscal. Las diferencias pueden obedecer a redondeo, cambios del contrato o fechas de publicación distintas. Las de hasta 5 céntimos siguen visibles en la tabla y en la descarga.",
        ),
        leve(
          torrent
            ? "Las referencias compuestas se señalan para revisión. El máximo de ofertas en los resultados de PLACSP puede corresponder a un lote. No equivale necesariamente al número de licitadores de todo el contrato."
            : "El ejercicio corresponde al libro LIGATE. Alguna adjudicación puede ser de un año anterior.",
        ),
      ],
    ),
    links(["./entidad?ine=" + (torrent ? "46244" : "DIP03"), "Ficha de la administración →"]),
    fuente(d.estado, k, "placsp"),
  );
}

async function medios() {
  const d = await varios("encargos_alicante", "encargos_contraste", "estado");
  const indice = new Map(d.encargos_contraste.map((r) => [r.anio + "|" + r.referencia, r]));
  const lista = d.encargos_alicante.map((r) => {
    const f = indice.get(r.anio + "|" + r.referencia);
    return {
      ...r,
      ...f,
      vinculo:
        f?.compartido || f?.candidatos > 1
          ? "Ambiguo"
          : f?.candidatos === 1
            ? "Candidato único"
            : r.euros == null
              ? "Sin base"
              : "Sin pareja",
    };
  });
  return div(
    "",
    h2("Encargos de la Diputación de Alicante"),
    nota(
      "El libro provincial y PLACSP emplean claves diferentes. Una candidatura requiere el mismo medio propio, fecha e importe sin IVA. La relación queda pendiente de verificar con el documento firmado.",
    ),
    consulta(
      lista,
      [
        ["anio", "Ejercicio"],
        ["medio", "Medio propio"],
        ["vinculo", "Posible vínculo"],
      ],
      (r) => [
        indicadores(
          ["Encargos", num(r.length)],
          ["Candidatos únicos", num(r.filter((x) => x.vinculo === "Candidato único").length)],
          ["Sin importe legible antes de IVA", num(r.filter((x) => x.euros == null).length)],
        ),
        tabla(
          r,
          [
            [
              "referencia",
              "Referencia",
              (v, f) => div("", v, f.reutilizada ? leve("Reutilizada en otro año") : null),
            ],
            ["anio", "Libro"],
            ["medio", "Medio propio"],
            ["fecha", "Firma", dia],
            ["euros", "Antes de IVA", dinero, "derecha"],
            ["con_iva", "Con impuestos", dinero, "derecha"],
            [
              "vinculo",
              "Cruce con PLACSP",
              (v, f) => (v === "Candidato único" ? oficial(f.link, f.ref_placsp) : v),
            ],
            ["centro", "Centro gestor", null, "ancha"],
            hoja(libros(d.estado, "encargos_alicante")),
          ],
          {
            nombre: "Encargos Alicante",
            orden: ["fecha", -1],
            extra: [
              ["ref_placsp", "Referencia candidata"],
              ["link", "Enlace PLACSP"],
              ["libro", "Archivo"],
              ["prorroga", "Prórroga"],
            ],
          },
        ),
        leve(
          "Las celdas vacías, guiones y cantidades con separadores ambiguos se muestran sin cifra. Se conserva el ejercicio del libro aunque la referencia mencione otro año.",
        ),
      ],
    ),
    fuente(d.estado, "encargos_alicante", "emp"),
  );
}

async function canal(tipo) {
  const emp = tipo === "emp",
    titulo = emp ? "Encargos a medios propios" : "Consultas preliminares de mercado";
  const d = await varios(tipo, tipo + "_resumen", "estado");
  const registros = d[tipo];
  const vigentes = registros.map((r) => ({
    ...r,
    cambios: r.versiones > 1 ? "Varias versiones" : "Una versión",
  }));
  return div(
    "",
    h2(titulo + " · PLACSP"),
    emp &&
      links(
        ["./contratos#encomiendas", "Encomiendas de gestión en GVA Oberta →"],
        ["./contratos#encargos-a-medios-propios", "Archivo de encargos →"],
      ),
    nota(
      emp
        ? "El presupuesto publicado es el importe del encargo. Para conocer los pagos hay que consultar la contabilidad. El primer archivo anual disponible incluye una parte del ejercicio anterior."
        : "La consulta permite conocer cómo se preparó una compra pública. Participar en esa fase no equivale a recibir un contrato.",
    ),
    consulta(
      vigentes,
      [
        ["ambito", "Selección territorial", { valor: "Administración valenciana", obligatorio: true }],
        ["anio", "Año de publicación"],
        ["organo", "Órgano"],
        ["clase", "Tipo"],
        ["cambios", "Versiones"],
      ],
      (v, s) => [
        s.ambito === "Sede por CP"
          ? alerta("Aquí solo coincide el código postal de la sede. Puede tratarse de órganos estatales.")
          : null,
        indicadores(
          ["Publicaciones vigentes", num(v.length)],
          ["Órganos", num(unicos(v, "organo").length)],
          ["Con varias versiones", num(v.filter((x) => x.versiones > 1).length)],
          emp ? ["Presupuesto sin IVA", meur(suma(v, "euros"))] : null,
        ),
        tabla(
          v,
          [
            ["referencia", "Referencia", (x, r) => (r.link ? oficial(r.link, x) : x)],
            ["organo", "Órgano", null, "ancha"],
            ...(emp
              ? [
                  ["medio", "Medio propio", (x, r) => receptor(r.nif, x), "ancha"],
                  ["euros", "Sin IVA", dinero, "derecha"],
                  ["con_iva", "Con IVA", dinero, "derecha"],
                ]
              : []),
            ["publicado", "Publicación", dia],
            ["fecha", emp ? "Encargo" : "Prevista", dia],
            ...(!emp ? [["limite", "Límite", dia]] : []),
            ["versiones", "Versiones", num, "derecha"],
            ["actualizado", "Revisión", dia],
          ],
          {
            nombre: titulo,
            orden: ["publicado", -1],
            extra: [
              ["id", "ID de PLACSP"],
              ["organo_nif", "NIF del órgano"],
              ["link", "Fuente"],
              ["estado", "Estado de origen"],
              ["repuesto", "Republicado"],
              ...(emp ? [["nif", "NIF del medio"]] : []),
            ],
          },
        ),
      ],
    ),
    el("h3", "", "Revisiones y bajas del canal"),
    leve(
      "Todos los ámbitos. Se conserva la última versión de cada anuncio. Las bajas se asignan al año de retirada cuando se pudo identificar una publicación valenciana previa.",
    ),
    tabla(
      d[tipo + "_resumen"],
      [
        ["anio", "Año"],
        ["vigentes", "Publicados y activos", num, "derecha"],
        ["revisados", "Con revisiones", num, "derecha"],
        ["retiradas", "Bajas", num, "derecha"],
      ],
      { nombre: titulo + " · control de versiones", buscar: false, orden: ["anio", -1] },
    ),
    fuente(d.estado, tipo),
  );
}

export async function local() {
  const grupos = [
    [
      "València",
      [
        ["gastos", "Gastos", () => ejecucion(true)],
        ["ingresos", "Ingresos", () => ejecucion(false)],
        ["nominativas", "Ayudas nominativas", nominativas],
        ["pmp", "Pago a proveedores", plazos],
        ["caja-vlc", "Caja fija", () => caja(true)],
      ],
    ],
    ["Torrent", [["torrent", "Contratos", () => perfiles(true)]]],
    [
      "Diputación de Alicante",
      [
        ["alicante", "Menores", () => perfiles(false)],
        ["medios", "Medios propios", medios],
        ["caja", "Caja fija", () => caja(false)],
      ],
    ],
    [
      "Canales de PLACSP",
      [
        ["encargos", "Encargos", () => canal("emp")],
        ["consultas", "Consultas previas", () => canal("cpm")],
        ["organos", "Perfiles del contratante", compradores],
      ],
    ],
  ];
  const grupo = grupos.find(([, v]) => v.some(([k]) => k === param("vista"))) ?? grupos[0];
  const nivel = div(""),
    resultado = div("");
  const abrir = (nombre, k) => {
    const vistas = grupos.find(([n]) => n === nombre)[1];
    const cambio = (v) => {
      direccion({ vista: v });
      return cargarEn(resultado, vistas.find(([id]) => id === v)[2]);
    };
    const inicio = vistas.find(([id]) => id === k)?.[0] ?? vistas[0][0];
    nivel.replaceChildren(...(vistas.length > 1 ? [pestanas(vistas, inicio, cambio)] : []));
    return cambio(inicio);
  };
  const nav = pestanas(
    grupos.map(([t]) => t),
    grupo[0],
    (n) => abrir(n),
  );
  await abrir(grupo[0], param("vista"));
  return div("ogv local", nav, nivel, resultado);
}
