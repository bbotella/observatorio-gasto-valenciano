import { datos, varios } from "./archivos.js";
import { num, CAPITULOS } from "./fmt.js";
import { dia, dinero, hay } from "./modelo.js";
import {
  div,
  h2,
  leve,
  fuerte,
  consulta,
  tabla,
  indicadores,
  panel,
  oficial,
  enlace,
  ficha,
  receptor,
  nota,
  alerta,
  links,
  param,
  direccion,
  selector,
  pestanas,
  cargarEn,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";
import { compararCapitulos, fases, periodos } from "./cuentasModelo.js";

const ejercicio = ["anio", "Ejercicio", { valor: "ultimo", obligatorio: true, url: "anio" }];
const entidad = ["nombre", "Ente", (v, f) => div("", v, f.nif && leve(f.nif)), "ancha"];
const nifs = [
  ["nif", "NIF"],
  ["anio", "Ejercicio"],
];
const registro = ["registro", "Presentación", dia];
const importe = (campo, titulo) => [campo, titulo, dinero, "derecha"];
const capitulo = ["capitulo", "Capítulo", (c) => CAPITULOS[c] ?? "Sin desglose", "ancha"];
const hrefMunicipio = (ine, pre, liq) =>
  "./cuentas?" +
  new URLSearchParams({ vista: "municipio", ine, ...(pre ? { pre } : {}), ...(liq ? { liq } : {}) });
const original = (f, pagina = f.pagina) =>
  oficial(f.url + (pagina ? "#page=" + pagina : ""), f.origen + (pagina ? " · pág. " + pagina : ""));
const cuentaOficial = (v, f) =>
  oficial(
    "https://www.rendiciondecuentas.es/es/consultadeentidadesycuentas/buscarCuentas/consultarCuenta.html?ejercicio=" +
      f.anio +
      "&idEntidad=" +
      v,
    "Cuenta",
  );
const elegir = (lista, clave) => lista.find((v) => String(v) === param(clave)) ?? lista[0];
const situacion = (v, f) =>
  v ? div("", v, leve(dia(f.presentada) + (f.fecha_dudosa ? " · Fecha previa al cierre" : ""))) : null;
const aclaracion = (f) =>
  f.contraste === "Coincide"
    ? "Los capítulos cotejables coinciden con Hacienda."
    : f.contraste
      ? f.contraste + ". Revisa las dos series individuales."
      : "";
const detalleFuente = (origen, importe, perimetro) =>
  origen ? div("", fuerte(dinero(importe)), leve(origen + " · " + perimetro)) : leve("Sin dato validado");
const importePre = (v, f) => detalleFuente(f.pre, v, f.alcance_inicial);
const importeCierre = (v, f) => detalleFuente(f.liq, v, f.alcance_cierre);

export async function resumenMunicipal(ine) {
  const t = (await datos("cuentas_municipios")).filter((d) => d.ine === ine);
  if (!t.length) return null;
  const todos = await datos("cuentas_municipios");
  const p = periodos(todos, "presupuesto")[0],
    l = periodos(todos, "liquidacion")[0];
  const [f] = fases(t, p, l);
  return div(
    "ogv",
    h2("Cobertura de las cuentas"),
    indicadores(
      [
        "Presupuesto " + p,
        dinero(f.inicial),
        f.pre ? f.pre + " · " + f.alcance_inicial : "Sin dato validado",
      ],
      [
        "Obligaciones " + l,
        dinero(f.obligaciones),
        f.liq ? f.liq + " · " + f.alcance_cierre : "Sin dato validado",
      ],
      ["Cuenta general " + l, f.rendicion ?? "Sin dato", "INVENS · " + dia(f.corte)],
    ),
    (f.control || aclaracion(f)) && leve([f.control, aclaracion(f)].filter(Boolean).join(" · ")),
    links(
      [hrefMunicipio(ine, p, l), "Ver capítulos, fechas y documentos →"],
      ["./cuentas?vista=entes&ine=" + ine, "Ayuntamiento y entes adscritos →"],
    ),
  );
}

function seleccion(t, fn, municipio = false) {
  const lista = periodos(t, "presupuesto"),
    cierres = periodos(t, "liquidacion");
  let pre = elegir(lista, "pre"),
    liq = elegir(cierres, "liq");
  const nombres = [...new Map(t.map((r) => [r.ine, r.nombre]))].sort((a, b) =>
    a[1].localeCompare(b[1], "es"),
  );
  let ine = nombres.find(([k]) => k === param("ine"))?.[0] ?? nombres[0][0];
  const contenido = div("resultados");
  function pintar(cambio) {
    if (cambio) direccion({ pre, liq, ...(municipio ? { ine } : {}) });
    contenido.replaceChildren(...fn(fases(t, pre, liq), pre, liq, ine).filter(Boolean));
  }
  pintar(false);
  return div(
    "consulta",
    div(
      "filtros",
      municipio &&
        selector("Municipio", nombres, ine, (v) => {
          ine = v;
          pintar(true);
        }),
      selector("Presupuesto", lista, pre, (v) => {
        pre = Number(v);
        pintar(true);
      }),
      selector("Liquidación", cierres, liq, (v) => {
        liq = Number(v);
        pintar(true);
      }),
    ),
    contenido,
  );
}

function cobertura(t, estado) {
  return seleccion(t, (filas, pre, liq) => {
    const total = filas.length;
    const conP = filas.filter((f) => f.pre),
      conL = filas.filter((f) => f.liq);
    const ambos = filas.filter((f) => f.pre && f.liq).length;
    const resumen = (grupo, k) =>
      grupo.filter((f) => f[k] === "Hacienda").length +
      " de Hacienda · " +
      grupo.filter((f) => f[k] !== "Hacienda").length +
      " de otras series";
    const enPlazo = filas.filter((f) => f.rendicion === "En plazo").length;
    const corte = filas.find((f) => f.corte)?.corte;
    const hacienda = estado.fuentes.find((f) => f.id === "eell");
    const cotejo = hacienda?.cotejo_capitulos;
    const avance =
      hacienda?.ediciones?.filter(
        (e) =>
          e.avance &&
          ((e.tipo === "Liquidaciones" && e.anio === liq) || (e.tipo === "Presupuestos" && e.anio === pre)),
      ) ?? [];
    return [
      indicadores(
        ["Presupuesto " + pre, conP.length + " de " + total, resumen(conP, "pre")],
        ["Liquidación " + liq, conL.length + " de " + total, resumen(conL, "liq")],
        ["Con ambas fases", num(ambos), num(total - ambos) + " con algún hueco"],
        corte && ["Cuenta en plazo · " + liq, num(enPlazo), "INVENS a " + dia(corte)],
      ),
      nota(
        "Abre el nombre del municipio para comparar capítulos. Hacienda muestra el consolidado cuando está disponible. Las demás cifras corresponden al ayuntamiento. ",
        avance.map((d) => d.tipo + " " + d.anio + " en avance de " + dia(d.avance) + ". ").join(""),
        corte
          ? "La rendición se refiere al corte de INVENS. Una presentación posterior puede constar ya en otra fuente."
          : "",
        cotejo &&
          leve(
            "En el conjunto de la serie se han cotejado " +
              num(cotejo.importes) +
              " importes de gasto por capítulo con " +
              num(cotejo.ediciones) +
              (cotejo.ediciones === 1 ? " archivo de Hacienda el " : " archivos de Hacienda el ") +
              dia(cotejo.fecha) +
              ". ",
            enlace("./estado?editorDoc=CONPREL#documentos", "Ver archivos y huellas →"),
          ),
      ),
      consulta(
        filas,
        [
          ["provincia", "Provincia", { todos: "Todas", url: "provincia" }],
          ["falta", "Disponibilidad", { url: "fase" }],
          ["cotejo", "Cotejo por capítulos", { url: "cotejo" }],
          ["rendicion", "Cuenta general", { url: "rendicion", omitirVacio: true }],
          ["pre", "Fuente del presupuesto", { todos: "Todas", url: "origenPre" }],
          ["liq", "Fuente de la liquidación", { todos: "Todas", url: "origenLiq" }],
        ],
        (r) =>
          tabla(
            r,
            [
              ["nombre", "Municipio", (v, f) => enlace(hrefMunicipio(f.ine, pre, liq), v)],
              ["inicial", "Inicial " + pre, importePre, "derecha"],
              ["obligaciones", "Obligaciones " + liq, importeCierre, "derecha"],
              ["rendicion", "Rendición " + liq, situacion],
              ["contraste", "Cotejo " + liq],
            ],
            {
              nombre: "Cobertura municipal " + pre + " y " + liq,
              placeholder: "Buscar municipio o INE…",
              limite: 12,
              extra: [
                ["ine", "INE"],
                ["provincia", "Provincia"],
                ["pre", "Fuente del inicial"],
                ["alcance_inicial", "Ámbito del inicial"],
                ["liq", "Fuente de las obligaciones"],
                ["alcance_cierre", "Ámbito de las obligaciones"],
                ["control", "Control del edicto"],
                ["registro", "Presentación en el cierre"],
                ["presentada", "Fecha INVENS"],
                ["corte", "Corte INVENS"],
                ["fecha_dudosa", "Fecha previa al cierre"],
              ],
            },
          ),
      ),
      leve(
        "El crédito inicial extraído de una liquidación se identifica como tal. Puede diferir de un presupuesto aprobado. Un guion indica que falta el dato o que no procede el contraste.",
      ),
    ];
  });
}

function detalleDocumentos(filas) {
  return tabla(
    filas,
    [
      [
        "nombre",
        "Ayuntamiento",
        (v, f) =>
          enlace(
            hrefMunicipio(
              f.ine,
              f.fase === "Presupuesto" ? f.anio : null,
              f.fase !== "Presupuesto" ? f.anio : null,
            ),
            v,
          ),
      ],
      ["anio", "Año"],
      ["fase", "Fase"],
      ["fecha", "Publicación, pleno o envío", dia],
      importe("publicado", "Total publicado"),
      importe("suma", "Suma por capítulos"),
      [
        "control",
        "Control",
        (v, f) =>
          div("", v ?? "Cuadra", f.nota && leve(f.nota), f.correccion && oficial(f.correccion, "Corrección")),
        "ancha",
      ],
      ["url", "Original", (_, f) => original(f)],
    ],
    {
      nombre: "Edictos y cuentas de ayuntamientos",
      extra: [
        ["ine", "INE"],
        ["nota", "Observación"],
        ["correccion", "Corrección"],
        ["pagina", "Página"],
        ["consulta", "Fecha de consulta"],
        ["huella", "SHA-256"],
      ],
    },
  );
}

async function municipio(t) {
  const {
    hacienda_individual: h,
    liquidaciones_entidad: l,
    liquidaciones_capitulos: s,
    capitulos_municipales: b,
    documentos_municipales: docs,
    invens,
  } = await varios(
    "hacienda_individual",
    "liquidaciones_entidad",
    "liquidaciones_capitulos",
    "capitulos_municipales",
    "documentos_municipales",
    "invens",
  );
  return seleccion(
    t,
    (filas, p, a, ine) => {
      const f = filas.find((r) => r.ine === ine);
      const sel = (rs, anio = a) => rs.filter((r) => r.ine === ine && r.anio === anio);
      const pp = sel(t, p)[0],
        c = sel(t)[0],
        fichaCuenta = sel(l)[0];
      const editados = docs
        .filter((d) => d.ine === ine && d.anio === (d.fase === "Presupuesto" ? p : a))
        .map((d) => ({ ...d, nombre: f.nombre }));

      const partes = compararCapitulos(
        sel(h),
        sel(s),
        sel(b).filter((d) => d.fase === "Liquidación"),
      );
      const iniciales = compararCapitulos(
        sel(h, p),
        sel(s, p),
        sel(b, p).filter((d) => d.fase === "Presupuesto"),
      );
      const ayto = invens.find((d) => d.ine === ine && d.tipo === "Ajuntament" && d.anio === a);
      const muestraPagos = partes.some((r) => hay(r.d_obligaciones));
      const col = (datos, campo, titulo) =>
        datos.some((f) => hay(f[campo])) ? [importe(campo, titulo)] : [];
      const nav = [
        ["./entidad?ine=" + ine, "Ficha municipal →"],
        ["./cuentas?vista=entes&ine=" + ine + "&anio=" + a, "Entes adscritos →"],
      ];
      if (ayto?.nif) nav.push(["./explorar?nif=" + ayto.nif, "Contratos y ayudas →"]);
      return [
        h2(f.nombre + " · " + ine),
        indicadores(
          [
            "Inicial " + p,
            dinero(f.inicial),
            f.pre ? f.pre + " · " + f.alcance_inicial : "Sin dato validado",
          ],
          [
            "Obligaciones " + a,
            dinero(f.obligaciones),
            f.liq ? f.liq + " · " + f.alcance_cierre : "Sin dato validado",
          ],
          [
            "Rendición " + a,
            f.rendicion ?? "Sin dato",
            f.corte ? "INVENS · " + dia(f.corte) : "Ejercicio sin corte",
          ],
        ),
        links(...nav),
        (f.fecha_dudosa || c.control_cuenta || pp.control_bop || f.cotejo === "Con diferencias") &&
          alerta(
            f.fecha_dudosa ? "La fecha de INVENS es anterior al cierre. " : "",
            c.control_cuenta ? "Revisar el cierre por " + c.control_cuenta + ". " : "",
            pp.control_bop ? "Edicto de presupuesto · " + pp.control_bop + ". " : "",
            aclaracion(f),
          ),
        f.corte &&
          nota(
            "A " + dia(f.corte) + " la cuenta de " + a + " figura en INVENS como «" + f.rendicion + "». ",
            f.presentada ? "Fecha declarada " + dia(f.presentada) + ". " : "",
            f.registro ? "La liquidación consultada indica presentación el " + dia(f.registro) + ". " : "",
            fichaCuenta && cuentaOficial(fichaCuenta.id_entidad, fichaCuenta),
          ),
        editados.length > 0 && panel("Documentos del municipio", detalleDocumentos(editados)),
        h2("Ayuntamiento sin consolidar"),
        leve(
          "Las tablas siguientes comparan únicamente la entidad principal. El consolidado de Hacienda de la cabecera puede incluir dependientes. Las diferencias pueden obedecer a revisiones, fechas o criterios de registro.",
        ),
        panel(
          "Créditos iniciales · " + p,
          iniciales.some((r) => hay(r.h_inicial) || hay(r.s_inicial) || hay(r.d_inicial))
            ? tabla(
                iniciales,
                [
                  capitulo,
                  ...col(iniciales, "h_inicial", "Hacienda"),
                  ...col(iniciales, "s_inicial", "Al cierre"),
                  ...col(iniciales, "d_inicial", "Boletín"),
                ],
                { nombre: "Inicial de " + f.nombre + " · " + p, buscar: false },
              )
            : vacio("Sin desglose verificado del crédito inicial."),
        ),
        panel(
          "Liquidación · " + a,
          f.contraste && leve(aclaracion(f)),
          fichaCuenta &&
            fichaCuenta.capitulos === 0 &&
            nota(
              "Modelo básico sin desglose por capítulos. Obligaciones por " +
                dinero(fichaCuenta.obligaciones) +
                " y pagos por " +
                dinero(fichaCuenta.pagos) +
                ".",
            ),
          partes.some((r) => hay(r.h_obligaciones) || hay(r.s_obligaciones) || hay(r.d_obligaciones))
            ? tabla(
                partes,
                [
                  capitulo,
                  ...col(partes, "h_obligaciones", "Obligaciones · Hacienda"),
                  ...col(partes, "s_obligaciones", "Obligaciones · Sindicatura"),
                  ...col(partes, "d_obligaciones", "Obligaciones · documento"),
                  ...col(partes, "h_pagos", "Pagos · Hacienda"),
                  ...col(partes, "s_pagos", "Pagos · Sindicatura"),
                  ...col(partes, "d_pagos", "Pagos · documento"),
                  ...col(partes, "h_definitivo", "Definitivo · Hacienda"),
                  ...col(partes, "s_definitivo", "Definitivo · Sindicatura"),
                  ...(muestraPagos ? [importe("d_definitivo", "Definitivo · documento")] : []),
                  ["diferencias", "Diferencias"],
                ],
                { nombre: "Liquidación de " + f.nombre + " · " + a, buscar: false },
              )
            : vacio("Sin desglose comparable por capítulos."),
        ),
        panel(
          "Histórico de " + f.nombre,
          tabla(
            t.filter((r) => r.ine === ine).sort((a, b) => b.anio - a.anio),
            [
              ["anio", "Ejercicio"],
              ["presupuesto", "Fuente inicial"],
              ["liquidacion", "Fuente de cierre"],
              ["rendicion", "Rendición", situacion],
              ["contraste", "Hacienda y Sindicatura"],
              ["corte", "Corte", dia],
            ],
            {
              nombre: "Disponibilidad de " + f.nombre,
              buscar: false,
              extra: [
                ["presentada", "Presentación"],
                ["registro", "Presentación del cierre"],
                ["control_bop", "Control del edicto"],
                ["control_cuenta", "Control del cierre"],
              ],
            },
          ),
        ),
      ];
    },
    true,
  );
}

async function entes(estado, t) {
  const { invens, invente, bdgel_invens, actividad_entes } = await varios(
    "invens",
    "invente",
    "bdgel_invens",
    "actividad_entes",
  );
  const estatal = new Map(invente.map((d) => [d.nif, d])),
    local = new Map(bdgel_invens.map((d) => [d.nif, d]));
  const nombres = new Map(t.map((r) => [r.ine, r.nombre]));
  const porNombre = new Map(invens.map((d) => [d.nif, d.nombre]));
  const indice = estado.fuentes.find((f) => f.id === "invens");
  const url = (archivo) => indice.documentos.find((d) => d.archivo === archivo)?.url;
  const inv = invens.map((d) => {
    const v = estatal.get(d.nif),
      b = local.get(d.nif);
    return {
      ...d,
      inventario: v?.inventario,
      ambito_invente: v?.ambito,
      dir3: v?.dir3,
      nombre_invente: v?.nombre,
      bdgel: b?.clasificacion,
      bdgel_nombre: b?.entidad_nombre,
      bdgel_matriz: b?.entidad_nif,
      mayoritaria: b?.participacion_mayoritaria,
      cotejo:
        b && d.nif_matriz && b.entidad_nif
          ? d.nif_matriz === b.entidad_nif
            ? "Misma matriz"
            : "Otra matriz"
          : null,
      cruce: v ? "Con coincidencia" : "Sin coincidencia única",
    };
  });
  const principal = (nombre, f) => (f.ine ? ficha(f.ine, nombre) : nombre);
  const etiqueta = (v, opciones) =>
    v + " · " + (opciones.find((f) => f.nif === v)?.nombre ?? porNombre.get(v));
  return div(
    "",
    h2("Inventario de entes y rendición"),
    leve(
      "INVENS identifica a los entes sujetos a rendición, incluidas las entidades adscritas. El filtro por municipio reúne al ayuntamiento y los entes que tienen ese ayuntamiento como matriz en el ejercicio seleccionado.",
    ),
    consulta(
      inv,
      [
        ejercicio,
        ["ine", "Municipio", { formato: (v) => nombres.get(v) ?? v, url: "ine" }],
        ["ambito", "Ámbito"],
        ["adscripcion", "Adscripción"],
        ["tipo", "Tipo de entidad"],
        ["rendicion", "Rendición", { url: "rendicion" }],
        ["cruce", "Cruce con INVENTE"],
        ["nif", "Ente por NIF", { url: "nif", formato: etiqueta }],
      ],
      (r, s) => {
        const ids = new Map(r.filter((d) => d.nif).map((d) => [d.nif, d.nombre]));
        const operaciones = actividad_entes
          .filter((d) => d.anio === Number(s.anio) && ids.has(d.nif))
          .map((d) => ({ ...d, nombre: ids.get(d.nif) }));
        const entes = r.filter((d) => d.inventario || d.bdgel_matriz || d.bdgel);
        return [
          indicadores(
            ["Entes", num(r.length), "Corte del " + dia(r[0]?.corte)],
            ["En plazo", num(r.filter((d) => d.rendicion === "En plazo").length), "Según INVENS"],
            ["Fuera de plazo", num(r.filter((d) => d.rendicion === "Fuera de plazo").length)],
            [
              "Sin rendición registrada",
              num(r.filter((d) => d.rendicion === "Sin rendición registrada").length),
              "Puede haber presentaciones posteriores",
            ],
          ),
          tabla(
            r,
            [
              entidad,
              ["tipo", "Tipo"],
              ["adscripcion", "Adscripción"],
              ["matriz", "Principal", principal],
              ["rendicion", "Cuenta", situacion],
              [
                "fila",
                "INVENS",
                (v, d) =>
                  div(
                    "",
                    oficial(url("invens.xlsx"), "Fila " + v),
                    d.pagina && url("invens.pdf")
                      ? oficial(url("invens.pdf") + "#page=" + d.pagina, "PDF · " + d.pagina)
                      : null,
                  ),
              ],
            ],
            {
              nombre: "Inventario de entes " + s.anio,
              placeholder: "Buscar entidad, matriz o NIF…",
              extra: [
                ...nifs,
                ["nif_matriz", "NIF matriz"],
                ["ine", "INE municipal"],
                ["territorio", "Territorio"],
                ["alta", "Alta"],
                ["baja", "Baja"],
                ["presentada", "Presentación"],
                ["fecha_dudosa", "Fecha previa al cierre"],
                ["corte", "Corte"],
                ["pagina", "Página"],
              ],
            },
          ),
          leve(
            "Los tipos de entidad conservan las denominaciones originales. La referencia al PDF se ofrece cuando se han contrastado el NIF y el estado del ayuntamiento. Una fecha anterior al cierre se conserva señalada.",
          ),
          panel(
            "Actividad del ejercicio por fuente",
            leve(
              "El perfil de contratación identifica al comprador directamente o por código DIR3 unívoco. Se muestran por separado las adjudicaciones y las ayudas de cada fuente, que pueden solaparse. La actividad de una entidad pertenece a su propio NIF.",
            ),
            consulta(
              operaciones,
              [
                ["papel", "Papel"],
                ["fuente", "Fuente"],
              ],
              (v) =>
                tabla(
                  v,
                  [
                    ["nombre", "Ente", (n, d) => receptor(d.nif, n), "ancha"],
                    ["papel", "Papel"],
                    ["fuente", "Fuente"],
                    ["expedientes", "Registros", num, "derecha"],
                    ["con_importe", "Con importe", num, "derecha"],
                    importe("importe", "Importe"),
                    importe("pagado", "Pago GVA"),
                  ],
                  {
                    nombre: "Actividad por ente " + s.anio,
                    limite: 6,
                    extra: [...nifs, ["perfiles", "Perfiles"], ["por_dir3", "Por DIR3"]],
                  },
                ),
            ),
          ),
          panel(
            "Cruce con los inventarios estatales",
            leve(
              "La coincidencia exige un NIF único. INVENTE y la base de entidades locales de Hacienda (BDGEL) reflejan sus cortes actuales. Una matriz distinta no cambia la adscripción histórica. Consultado INVENTE el " +
                dia(invente[0]?.corte) +
                (invente[0]?.corte_invens
                  ? " para las entidades del INVENS de " + dia(invente[0].corte_invens)
                  : "") +
                ".",
            ),
            tabla(
              entes,
              [
                entidad,
                ["inventario", "INVENTE"],
                ["ambito_invente", "Ámbito"],
                ["dir3", "DIR3"],
                ["bdgel_nombre", "Principal en BDGEL"],
                ["cotejo", "Cotejo con INVENS"],
              ],
              {
                nombre: "Entes y adscripciones estatales",
                limite: 6,
                extra: [
                  ...nifs,
                  ["nombre_invente", "Nombre en INVENTE"],
                  ["nif_matriz", "Matriz INVENS"],
                  ["bdgel_matriz", "Matriz BDGEL"],
                  ["bdgel", "Clasificación BDGEL"],
                  ["mayoritaria", "Participación mayoritaria"],
                ],
              },
            ),
          ),
        ];
      },
    ),
  );
}

async function liquidaciones() {
  const { liquidaciones_entidad: l, liquidaciones_capitulos: c } = await varios(
    "liquidaciones_entidad",
    "liquidaciones_capitulos",
  );
  const filas = l.map((d) => ({ ...d, estado: d.control ? "Revisar" : "Comprobado" }));
  return div(
    "",
    h2("Liquidaciones individuales"),
    leve(
      "Cada registro corresponde a una entidad, sin consolidar dependientes. El control contrasta créditos, obligaciones, pagos, pendientes, remanentes y resultado presupuestario cuando están disponibles.",
    ),
    consulta(
      filas,
      [
        ejercicio,
        ["tipo", "Tipo de entidad"],
        ["estado", "Control"],
        ["nombre", "Entidad", { todos: "Todas" }],
      ],
      (r, s) => {
        const nifsVisibles = new Map(r.map((d) => [d.nif, d.nombre]));
        const capitulos = c
          .filter((d) => d.anio === Number(s.anio) && nifsVisibles.has(d.nif))
          .map((d) => ({ ...d, nombre: nifsVisibles.get(d.nif) }));
        const revisar = r.filter((d) => d.control).length;
        return [
          indicadores(
            ["Entidades", num(r.length), num(r.filter((d) => d.ine).length) + " ayuntamientos"],
            ["Controles superados", num(r.length - revisar)],
            ["Para revisar", num(revisar), "Excluidas de las sustituciones de datos de Hacienda"],
          ),
          tabla(
            r,
            [
              [
                "nombre",
                "Entidad",
                (v, f) => (f.ine ? enlace(hrefMunicipio(f.ine, null, f.anio), v) : v),
                "ancha",
              ],
              ["tipo", "Tipo"],
              registro,
              importe("definitivo", "Crédito final"),
              importe("obligaciones", "Obligaciones"),
              importe("pagos", "Pagos"),
              importe("pendiente", "Pendiente"),
              ["control", "Control", (v) => (v ? "Revisar " + v : "Cuadra")],
              ["id_entidad", "Origen", cuentaOficial],
            ],
            {
              nombre: "Liquidaciones sin consolidar " + s.anio,
              extra: [
                ...nifs,
                ["ine", "INE"],
                ["inicial", "Inicial"],
                ["modificaciones", "Modificaciones"],
                ["capitulos", "Número de capítulos"],
              ],
            },
          ),
          panel(
            "Detalle de la liquidación",
            leve(
              "Elige la entidad en el selector superior para acotar ambas tablas. Los modelos básicos sin desglose solo aparecen en la primera.",
            ),
            tabla(
              capitulos,
              [
                entidad,
                capitulo,
                importe("inicial", "Inicial"),
                importe("modificaciones", "Modificaciones"),
                importe("definitivo", "Definitivo"),
                importe("obligaciones", "Obligaciones"),
                importe("pagos", "Pagos"),
                importe("pendiente", "Pendiente"),
              ],
              { nombre: "Capítulos de las liquidaciones " + s.anio, extra: nifs, limite: 9 },
            ),
          ),
        ];
      },
    ),
  );
}

async function sociedades() {
  const t = (await datos("sociedades_cuentas")).map((d) => ({
    ...d,
    estado: d.cuadra_balance && d.cuadra_resultado ? "Cuadra" : "Revisar",
    tipo: d.tipo === "Epe" ? "Entidad pública empresarial" : "Sociedad mercantil",
  }));
  return div(
    "",
    h2("Sociedades y entidades públicas empresariales"),
    leve(
      "Se contrastan el balance y el resultado en las cuentas individuales. La cifra de negocios y el resultado del ejercicio son magnitudes contables distintas del gasto del ayuntamiento.",
    ),
    consulta(
      t,
      [ejercicio, ["tipo", "Tipo"], ["estado", "Control"], ["nombre", "Entidad", { todos: "Todas" }]],
      (r) => [
        indicadores(
          ["Cuentas", num(r.length)],
          ["Balance cuadrado", num(r.filter((d) => d.cuadra_balance).length)],
          ["Resultado cuadrado", num(r.filter((d) => d.cuadra_resultado).length)],
        ),
        tabla(
          r,
          [
            entidad,
            registro,
            importe("activo", "Activo"),
            importe("patrimonio", "Patrimonio neto"),
            importe("negocio", "Cifra de negocios"),
            importe("resultado", "Resultado"),
            ["estado", "Control"],
            ["id_entidad", "Origen", cuentaOficial],
          ],
          {
            nombre: "Cuentas de sociedades locales",
            extra: [
              ...nifs,
              ["tipo", "Tipo"],
              ["cuadra_balance", "Cuadra balance"],
              ["cuadra_resultado", "Cuadra resultado"],
            ],
          },
        ),
      ],
    ),
  );
}

async function documentos(t) {
  const mapa = new Map(t.map((d) => [d.ine, d.nombre]));
  const documentos = (await datos("documentos_municipales")).map((d) => ({
    ...d,
    nombre: mapa.get(d.ine),
    estado: d.control ?? "Cuadra",
  }));
  return div(
    "",
    h2("Edictos y cuentas de ayuntamientos"),
    nota(
      "Solo se utiliza el total cuando se puede comprobar por capítulos. La fase «Trámite de cierre» reúne anuncios y convocatorias sin cifras de gasto. Estos documentos no acreditan por sí solos la rendición de la cuenta.",
    ),
    consulta(
      documentos,
      [
        ["fase", "Fase"],
        ["anio", "Ejercicio"],
        ["estado", "Control"],
        ["origen", "Organismo"],
      ],
      (r) => [
        indicadores(
          ["Documentos", num(r.length)],
          ["Cuadran por capítulos", num(r.filter((d) => !d.control).length)],
          ["En revisión", num(r.filter((d) => d.control).length)],
        ),
        detalleDocumentos(r),
      ],
    ),
  );
}

export async function cuentas() {
  const { cuentas_municipios: t, estado } = await varios("cuentas_municipios", "estado");
  const actual = div("");
  const vistas = {
    cobertura: ["Cobertura", () => cobertura(t, estado)],
    municipio: ["Por municipio", () => municipio(t)],
    entes: ["Entes y actividad", () => entes(estado, t)],
    liquidaciones: ["Liquidaciones", liquidaciones],
    sociedades: ["Sociedades", sociedades],
    documentos: ["Documentos", () => documentos(t)],
  };
  const inicial = Object.hasOwn(vistas, param("vista"))
    ? param("vista")
    : param("ine")
      ? "municipio"
      : "cobertura";
  const nav = pestanas(
    Object.entries(vistas).map(([v, [nombre]]) => [v, nombre]),
    inicial,
    (k) => {
      direccion({ vista: k });
      cargarEn(actual, vistas[k][1]);
    },
  );
  await cargarEn(actual, vistas[inicial][1]);
  return div(
    "ogv",
    nav,
    actual,
    fuente(estado, "eell", "invens", "cuentas_locales", "invente", "expedientes_locales"),
  );
}
