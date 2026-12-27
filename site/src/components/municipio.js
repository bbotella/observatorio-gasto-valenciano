import { datos, varios } from "./archivos.js";
import { num, meur, aniosDisponibles, tramoTexto } from "./fmt.js";
import {
  hay,
  decimal,
  euros,
  dinero,
  dias,
  hab,
  porcentaje,
  dia,
  periodo,
  desc,
  suma,
  mediana,
  ultimo,
  comparar,
  unicos,
} from "./modelo.js";
import {
  el,
  div,
  leve,
  ficha,
  h2,
  enlace,
  indicadores,
  tabla,
  nota,
  panel,
  barras,
  pestanas,
  selector,
  consulta,
  links,
  vacio,
  badge,
  oficial,
  direccion,
  param,
  cargarEn,
} from "./ui.js";
import { fuente } from "./estado.js";
import { porEjercicio } from "./geografia.js";

const trimestre = (r) => (r.trimestre === 0 ? "Liquidación " + r.anio : `T${r.trimestre} · ${r.anio}`);
const saldoTexto = (r) => (r?.estado === "negativo" ? "Negativo sin cuantía" : dinero(r?.euros));
const siNo = (v) => (v == null ? "—" : v ? "Sí" : "No");
const ultimoCorte = (filas) =>
  [...filas].sort(
    (a, b) => b.anio - a.anio || (b.mes ?? 0) - (a.mes ?? 0) || (b.trimestre || 5) - (a.trimestre || 5),
  )[0];

function evolucion(serie, medida, datos, padron) {
  const camp = medida === "deuda" ? "por_habitante" : medida === "pmp" ? "dias" : "euros";
  const filas = serie.map((r) => {
    const grupo = padron(r.anio, r.ine)?.tramo;
    const comparables = datos[medida].filter(
      (m) =>
        m.anio === r.anio &&
        m.ine !== r.ine &&
        m.mes === r.mes &&
        m.trimestre === r.trimestre &&
        grupo &&
        padron(r.anio, m.ine)?.tramo === grupo &&
        hay(m[camp]),
    );
    return {
      ...r,
      valor: r[camp],
      mediana: comparables.length >= 5 ? mediana(comparables.map((c) => c[camp])) : null,
      pares: comparables.length,
      periodo: medida === "saldo" ? trimestre(r) : periodo(r),
    };
  });
  const formato = { pmp: dias, saldo: euros, ispa: euros, deuda: hab }[medida];
  const titulo = {
    pmp: "Periodo medio de pago",
    saldo: "Cuenta 413 · saldo pendiente",
    ispa: "Retribución del cargo",
    deuda: "Deuda por habitante",
  }[medida];
  const columnas = [
    ["periodo", "Periodo"],
    ["valor", titulo, medida === "saldo" ? (_, r) => saldoTexto(r) : formato, "derecha"],
    ["mediana", "Mediana de pares", formato, "derecha"],
    ["pares", "Pares con cifra", num, "derecha"],
  ];
  if (medida === "deuda")
    columnas.push(["euros", "Deuda total", dinero, "derecha"], ["poblacion", "Población", num, "derecha"]);
  if (medida === "saldo") columnas.push(["pct_obligaciones", "Sobre obligaciones", porcentaje, "derecha"]);
  if (medida === "pmp")
    columnas.push(
      ["pagado", "Operaciones pagadas", dinero, "derecha"],
      ["pendiente", "Pendientes", dinero, "derecha"],
      ["frecuencia", "Remisión"],
    );
  if (medida === "ispa")
    columnas.push(["dedicacion", "Dedicación"], ["periodos", "Periodos con cifra", num, "derecha"]);
  const presentacion = {
    saldo:
      "El saldo es una foto al final de cada periodo. El porcentaje se calcula solo en liquidaciones con obligaciones reconocidas del mismo ejercicio.",
    pmp: "El plazo medio puede ser negativo según la metodología de Hacienda. Los municipios de remisión trimestral solo aparecen en los meses de cierre.",
    deuda:
      "La deuda se publica en miles de euros y se convierte a euros una sola vez. Si falta población anual, solo se muestra el total.",
    ispa: "Retribución bruta anual de la alcaldía. Se suman los periodos declarados en años con relevo. La dedicación puede influir en la comparación.",
  };
  const serieVisible =
    medida === "saldo" ? filas.filter((r) => r.trimestre === 0).reverse() : filas.slice(0, 10).reverse();
  return div(
    "detalle-finanzas",
    leve(presentacion[medida]),
    panel(
      titulo + (medida === "saldo" ? " · liquidaciones" : medida === "pmp" ? " · últimos cortes" : ""),
      barras(serieVisible, "periodo", "valor", formato, "mediana"),
      leve(
        "Verde para el municipio. La marca naranja indica la mediana de otros municipios del mismo tramo en el mismo corte, con al menos cinco pares. Los importes negativos se dibujan en naranja.",
      ),
    ),
    tabla(filas, columnas, { nombre: titulo, limite: 6, buscar: false, extra: [["ine", "Código INE"]] }),
  );
}

export async function situacion(ent, capitulos) {
  const padron = porEjercicio(capitulos);
  const d = await varios(
    "deuda",
    "saldo",
    "pmp",
    "ispa",
    "municipios_riesgo",
    "estado",
    "fcm",
    "historico_fcm",
    "reconstruccion",
    "dana_estado",
    "dana_proyectos",
    "compensaciones",
    "centros_salud",
    "deporte_local",
  );
  const ine = ent.codigo_ine;
  const propias = (k) => d[k].filter((r) => r.ine === ine);
  const local = {};
  for (const k of ["deuda", "saldo", "pmp", "ispa"]) {
    local[k] = propias(k).sort(
      (a, b) => b.anio - a.anio || (b.mes ?? 0) - (a.mes ?? 0) || (b.trimestre || 5) - (a.trimestre || 5),
    );
  }
  const deuda = local.deuda[0],
    saldo = local.saldo[0],
    pmp = local.pmp[0],
    ispa = local.ispa[0];
  const riesgo = ultimoCorte(propias("municipios_riesgo"));
  const detalle = div("");
  const ver = (k) => {
    detalle.replaceChildren(
      local[k].length
        ? evolucion(local[k], k, d, padron)
        : vacio("No hay registros del municipio en esta serie."),
    );
  };
  ver("deuda");
  const acuerdos = [
    ...propias("fcm"),
    ...propias("historico_fcm")
      .filter((f) => !f.bdns)
      .map((f) => ({ ...f, estado: "Solo anexo" })),
  ].sort(desc("anio"));
  const obras = propias("reconstruccion"),
    estadoDana = propias("dana_estado"),
    compensaciones = propias("compensaciones");
  const pagos = suma(compensaciones, "euros");
  const centros = propias("centros_salud");
  return div(
    "ogv finanzas",
    h2("Situación financiera", "finanzas"),
    indicadores(
      ["Deuda viva", meur(deuda?.euros), deuda ? deuda.anio + " · " + hab(deuda.por_habitante) : "Sin dato"],
      [
        "Cuenta 413",
        saldo?.estado === "negativo" ? "Negativo" : meur(saldo?.euros),
        saldo ? trimestre(saldo) : "Sin dato",
      ],
      ["Pago a proveedores", dias(pmp?.dias), pmp ? periodo(pmp) + " · " + pmp.frecuencia : "Sin dato"],
      [
        "Retribución de alcaldía",
        euros(ispa?.euros),
        ispa ? ispa.anio + " · " + ispa.dedicacion : "Sin dato",
      ],
    ),
    pestanas(
      [
        ["deuda", "Deuda viva"],
        ["saldo", "Cuenta 413"],
        ["pmp", "Pago a proveedores"],
        ["ispa", "Alcaldía"],
      ],
      "deuda",
      ver,
    ),
    detalle,
    div(
      "horizontal",
      badge(
        "Riesgo de despoblamiento · " + siNo(riesgo?.riesgo) + (riesgo ? " · " + riesgo.anio : ""),
        riesgo?.riesgo ? "aviso" : "neutro",
      ),
      centros.length ? badge(num(suma(centros, "centros")) + " centros de salud", "neutro") : null,
      propias("deporte_local").length
        ? badge(num(propias("deporte_local")[0]?.inscripciones) + " inscripciones deportivas", "neutro")
        : null,
    ),
    links(
      ["./mapa?ine=" + ine, "Ver en el mapa →"],
      ["./local?vista=organos&adm=" + ine, "Perfiles del contratante →"],
      ["./presupuestos?ine=" + ine + "#explorador-municipal", "Presupuestos por año →"],
      ["./servicios?ine=" + ine, "Coste de los servicios →"],
      ["./inversiones?ine=" + ine, "Inversiones provinciales →"],
      ["./europa?vista=territorio&ine=" + ine, "Actuaciones europeas →"],
    ),
    ine === "46250"
      ? links(
          ["./local", "Ejecución mensual municipal →"],
          ["./local?vista=nominativas", "Ayudas nominativas →"],
          ["./local?vista=pmp", "Contrastar el PMP →"],
        )
      : null,
    ine === "46244" ? links(["./local?vista=torrent", "Contrastar el perfil de Torrent con PLACSP →"]) : null,
    h2("Transferencias al municipio", "transferencias"),
    obras.length || compensaciones.length || estadoDana.length
      ? indicadores(
          estadoDana.length
            ? [
                "Concesiones estatales · DANA",
                num(estadoDana.length),
                "Incluyen la orden de obras cuando consta en la BDNS",
              ]
            : null,
          ["Reconstrucción · concesión", meur(obras[0]?.concesion), "Anexo inicial de la Orden TMD/101/2025"],
          [
            "Compensaciones tributarias",
            meur(pagos),
            num(compensaciones.length) + " resoluciones con importe",
          ],
        )
      : null,
    tabla(
      acuerdos,
      [
        ["anio", "Año"],
        [
          "linea",
          "Fondo de Cooperación",
          (x, r) => (r.bdns ? enlace("./fondos?ine=" + ine + "&bdns=" + r.bdns + "#asignacion", x) : x),
        ],
        ["anexo", "Anexo", dinero, "derecha"],
        ["registro", "BDNS", dinero, "derecha"],
        ["gva", "GVA", dinero, "derecha"],
        ["pagado", "Pagado declarado", dinero, "derecha"],
        [
          "estado",
          "Contraste",
          (s, r) =>
            badge(
              s + (r.archivo_bdns ? " · BDNS del " + dia(r.archivo_bdns) : ""),
              r.diferencia ? "aviso" : "",
            ),
        ],
        [
          "pagina",
          "Anexo",
          (v, r) => (r.pdf ? oficial(r.pdf + "#page=" + v, "Pág. " + v) : oficial(r.url, r.signatura)),
        ],
      ],
      {
        nombre: "Fondo municipal " + ent.nombre,
        limite: 5,
        buscar: false,
        extra: [
          ["municipio", "Municipio"],
          ["bdns", "Código BDNS"],
          ["dir3", "DIR3"],
          ["url", "Texto del DOGV"],
          ["pdf", "PDF del anexo"],
        ],
      },
    ),
    links(
      ["./fondos?ine=" + ine, "Seguir el Fondo de Cooperación →"],
      ["./fondos?vista=historico&ine=" + ine, "Histórico del Fondo →"],
      ...(ine.startsWith("46")
        ? [["./fondos?vista=provincial&ine=" + ine, "Aportaciones de la Diputación de Valencia →"]]
        : []),
      ["./inversiones?ine=" + ine, "Ver importes y resoluciones →"],
      ["./fondos?vista=planes&adm=" + ine, "Planes estratégicos de ayudas →"],
      ...(propias("dana_proyectos").length
        ? [["./inversiones?plan=dana&fase=proyectos&ine=" + ine, "Proyectos provinciales por la DANA →"]]
        : []),
      ...(estadoDana.length
        ? [
            ["./inversiones?plan=dana&fase=concesiones&ine=" + ine, "Consultar las concesiones del Estado →"],
            ["./inversiones?plan=dana&fase=actos&ine=" + ine, "Resoluciones y renuncias →"],
          ]
        : []),
      ...(obras.length || ent.afectado_dana
        ? [["./inversiones?plan=dana&ine=" + ine, "Consultar InfoDANA →"]]
        : []),
    ),
    fuente(d.estado, "deuda", "saldo", "pmp", "ispa", "icv", "fcm", "dogv_fcm"),
  );
}

const tramo = (t) =>
  ({
    a: "Menos de 1.000",
    b: "1.000 a 5.000",
    c: "5.001 a 20.000",
    d: "20.001 a 50.000",
    e: "Más de 50.000",
  })[t] ?? "—";
const veces = (v) => (hay(v) ? decimal(v) + " ×" : "—");
const marca = (v) => (v ? badge("Revisar", "aviso") : v === false ? "Dentro del criterio" : "Sin referencia");
const columnaMunicipio = ["nombre", "Municipio", (v, r) => ficha(r.ine, v)];
export function tablaServicios(datos, medida, nombre) {
  const fisica = medida === "unidad",
    s = fisica ? "_unidad" : "",
    campo = fisica ? "por_unidad" : "por_habitante";
  const encabezado = fisica ? "€ por " + (datos.find((d) => d.unidad)?.unidad || "unidad") : "€/hab.";
  return tabla(
    datos,
    [
      columnaMunicipio,
      ["servicio", "Servicio"],
      ["gestion", "Gestión"],
      ["tramo", "Población", tramo],
      ["coste", "Coste efectivo", dinero, "derecha"],
      ...[
        fisica ? ["unidades", "Unidades", decimal, "derecha"] : ["poblacion", "Habitantes", num, "derecha"],
      ],
      [campo, encabezado, dinero, "derecha"],
      ["mediana" + s, "Mediana", dinero, "derecha"],
      ["muestra" + s, "Grupo", num, "derecha"],
      ["veces" + s, "Veces", veces, "derecha"],
      ["destaca" + s, "Señal", marca],
    ],
    {
      nombre,
      orden: [campo, -1],
      limite: 10,
      extra: [
        ["ine", "INE"],
        ["anio", "Ejercicio"],
        ["programa", "Programa"],
        ["unidad", "Unidad"],
        ["distancia" + s, "Distancia robusta"],
      ],
    },
  );
}

function detalleServicio(serie, nombre, primero) {
  const municipios = new Map(serie.map((r) => [r.ine, r.nombre]));
  if (!municipios.size) return vacio();
  const control = div("filtros"),
    vista = div("");
  const opciones = [...municipios].sort((a, b) => comparar(a[1], b[1]));
  const inicial = municipios.has(primero) ? primero : opciones[0][0];
  const controlMun = selector("Ayuntamiento", opciones, inicial, (ine) => {
    direccion({ ine });
    pintar(ine);
  });
  control.append(controlMun);
  const pintar = (ine) => {
    const v = serie.filter((r) => r.ine === ine).sort((a, b) => a.anio - b.anio);
    const unidad = v.find((d) => d.unidad)?.unidad;
    const celdas = [panel("Coste por habitante", barras(v, "anio", "por_habitante", dinero, "mediana"))];
    if (unidad)
      celdas.push(panel("Coste por " + unidad, barras(v, "anio", "por_unidad", dinero, "mediana_unidad")));
    vista.replaceChildren(
      div(unidad ? "mitades" : "", ...celdas),
      leve(
        "La barra representa el coste del municipio. La raya naranja indica la mediana del grupo comparable cuando hay al menos 15 registros válidos.",
      ),
      tabla(
        v,
        [
          ["anio", "Año"],
          ["gestion", "Gestión"],
          ["coste", "Coste efectivo", dinero, "derecha"],
          ["por_habitante", "€/hab.", dinero, "derecha"],
          ["mediana", "Mediana €/hab.", dinero, "derecha"],
          ["veces", "Veces", veces, "derecha"],
          ...(unidad
            ? [
                ["unidades", "Unidades", decimal, "derecha"],
                ["por_unidad", "€ por " + unidad, dinero, "derecha"],
                ["mediana_unidad", "Mediana por unidad", dinero, "derecha"],
              ]
            : []),
        ],
        {
          nombre: nombre + " " + municipios.get(ine),
          orden: ["anio", -1],
          buscar: false,
          extra: [
            ["ine", "INE"],
            ["nombre", "Municipio"],
            ["programa", "Programa"],
          ],
        },
      ),
      links(["./entidad?ine=" + ine, "Ficha de " + municipios.get(ine) + " →"]),
    );
  };
  pintar(inicial);
  return div("", control, vista);
}

export async function servicios() {
  const { cesel, eell_entidades } = await varios("cesel", "eell_entidades");
  const municipios = new Map(eell_entidades.map((e) => [e.codigo_ine, e.nombre]));
  const programas = new Map(cesel.map((d) => [d.programa, d.servicio]));
  const opciones = [...programas].sort((a, b) => comparar(a[1], b[1]));
  const contenido = div(""),
    controles = div("filtros");
  const pintar = (programa) => {
    const serie = cesel
      .filter((f) => f.programa === programa)
      .map((f) => ({ ...f, nombre: municipios.get(f.ine) }));
    const unidad = serie.find((d) => d.unidad)?.unidad;
    const listado = consulta(
      serie,
      [
        ["anio", "Ejercicio", { obligatorio: true, valor: "ultimo", url: "anio" }],
        ["gestion", "Gestión"],
        ["tramo", "Habitantes", { formato: tramo }],
      ],
      (v, s) => {
        const visibles = v.filter((r) => r.gestion !== "No se presta el servicio" && r.coste > 0);
        const zona = div("");
        const tablaUnidades = (dimension) => {
          const fisica = dimension === "unidad";
          const sufijo = fisica ? "_unidad" : "";
          const validos = visibles.filter((r) => hay(r[fisica ? "por_unidad" : "por_habitante"]));
          const conMediana = validos.filter((r) => hay(r["mediana" + sufijo]));
          const senales = validos.filter((r) => r["destaca" + sufijo]);
          zona.replaceChildren(
            indicadores(
              ["Con importe positivo", num(visibles.length), "De " + num(v.length) + " municipios con fila"],
              [
                "Con denominador",
                num(validos.length),
                fisica ? "Unidad · " + unidad : "Población del ejercicio",
              ],
              ["Con grupo comparable", num(conMediana.length), "15 o más observaciones válidas"],
              ["A revisar", num(senales.length), "Con los dos criterios de distancia"],
            ),
            tablaServicios(v, dimension, programas.get(programa) + " " + s.anio),
          );
        };
        tablaUnidades(unidad ? "unidad" : "habitante");
        return [
          unidad
            ? pestanas(
                [
                  ["unidad", "Por " + unidad],
                  ["habitante", "Por habitante"],
                ],
                "unidad",
                tablaUnidades,
              )
            : null,
          zona,
        ];
      },
    );
    contenido.replaceChildren(
      listado,
      h2("Evolución de un municipio"),
      detalleServicio(serie, programas.get(programa), param("ine") ?? "46250"),
    );
  };
  const p = programas.has(param("programa")) ? param("programa") : "165";
  controles.append(
    selector("Servicio", opciones, p, (v) => {
      direccion({ programa: v, anio: null });
      pintar(v);
    }),
  );
  pintar(p);
  return div("ogv servicios", controles, contenido);
}

export async function provincial(ent) {
  const d = await varios("deuda_provincial", "pmp_provincial", "saldo_provincial", "estado");
  const provincias = { DIP03: "Alicante", DIP12: "Castellón", DIP46: "València" };
  const adm = ent.codigo_ine;
  const propias = (k) => d[k + "_provincial"].filter((f) => f.adm === adm);
  const a = ultimoCorte(propias("deuda")),
    b = ultimoCorte(propias("saldo")),
    c = ultimoCorte(propias("pmp"));
  const detalle = div("");
  const ver = (k) => {
    const f = d[k + "_provincial"],
      pmp = k === "pmp",
      saldo = k === "saldo",
      unidad = pmp ? dias : dinero;
    const series = propias(k)
      .map((r) => {
        const fila = {
          periodo: saldo ? trimestre(r) : periodo(r),
          orden: r.anio * 100 + (r.mes ?? (r.trimestre || 5)),
        };
        for (const codigo of Object.keys(provincias)) {
          const t = f.find(
            (s) => s.adm === codigo && s.anio === r.anio && s.trimestre === r.trimestre && s.mes === r.mes,
          );
          fila[codigo] = pmp ? t?.dias : t?.euros;
          if (saldo) fila["estado_" + codigo] = t?.estado;
        }
        return fila;
      })
      .sort(desc("orden"));
    const cols = [
      ["periodo", "Periodo"],
      ...[adm, ...Object.keys(provincias).filter((t) => t !== adm)].map((t) => [
        t,
        provincias[t],
        (v, r) => (r["estado_" + t] === "negativo" ? "Negativo sin cuantía" : unidad(v)),
        "derecha",
      ]),
    ];
    detalle.replaceChildren(
      panel(
        {
          deuda: "Deuda viva a 31 de diciembre",
          saldo: "Gasto pendiente de aplicar al presupuesto",
          pmp: "Periodo medio de pago a proveedores",
        }[k],
        barras(series.slice(0, 12).reverse(), "periodo", adm, pmp ? dias : meur),
        leve(
          "Se muestran los últimos cortes publicados de " +
            provincias[adm] +
            ". Las tres diputaciones se comparan en la tabla para el mismo periodo.",
        ),
      ),
      tabla(series, cols, { nombre: "Diputaciones · " + k, buscar: false, limite: 6 }),
      fuente(d.estado, k === "deuda" ? "deuda_provincial" : k),
    );
  };
  ver("deuda");
  return div(
    "ogv finanzas",
    h2("Situación financiera", "finanzas"),
    indicadores(
      ["Deuda viva", meur(a?.euros), periodo(a)],
      ["Cuenta 413", b?.estado === "negativo" ? "Negativo" : meur(b?.euros), b ? trimestre(b) : "Sin dato"],
      ["Pago a proveedores", dias(c?.dias), periodo(c)],
    ),
    pestanas(
      [
        ["deuda", "Deuda viva"],
        ["saldo", "Cuenta 413"],
        ["pmp", "Pago a proveedores"],
      ],
      "deuda",
      ver,
    ),
    detalle,
    links(
      ["./local?vista=organos&adm=" + adm, "Perfiles del contratante →"],
      ["./inversiones", "Inversiones provinciales →"],
      ...Object.entries(provincias)
        .filter(([k]) => k !== adm)
        .map(([k, t]) => ["./entidad?ine=" + k, "Diputación de " + t + " →"]),
    ),
    adm === "DIP03"
      ? links(
          ["./local?vista=alicante", "Contratos menores →"],
          ["./local?vista=medios", "Medios propios →"],
          ["./local?vista=caja", "Caja fija →"],
          ["./investigaciones#medios", "Publicidad institucional →"],
        )
      : null,
  );
}
