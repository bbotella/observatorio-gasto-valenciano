import { num, meur, pct1, ETIQUETA_IND, periodoAnual } from "./fmt.js";
import { varios } from "./archivos.js";
import {
  decimal,
  dinero,
  suma,
  porcentaje,
  unicos,
  razon,
  cuota,
  agrupar,
  asc,
  dia,
  hay,
  mediana,
} from "./modelo.js";
import {
  div,
  el,
  h2,
  leve,
  consulta,
  tabla,
  ficha,
  indicadores,
  nota,
  enlace,
  links,
  badge,
  param,
  pestanas,
  cargarEn,
  alerta,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";
import { diccionario, nombreReceptor, conNombres } from "./ficha.js";

const etiqueta = (k) => ETIQUETA_IND[k] ?? k;
const receptorCol = ["nombre", "Entidad", nombreReceptor, "ancha"];
const anio = ["anio", "Ejercicio", { obligatorio: true, valor: "ultimo" }];
const registro = ["fuente", "Registro", { obligatorio: true, valor: "PLACSP" }];
const dec = (n, d = 3) => (hay(n) ? n.toFixed(d).replace(".", ",") : "—");
const pValor = (v) => (!hay(v) ? "—" : v < 0.0001 ? "< 0,0001" : dec(v, 4));
const pp = (v) => (hay(v) ? (v > 0 ? "+" : "") + decimal(v) + " pp" : "—");
const intervalo = (a, b) => (hay(a) && hay(b) ? pct1.format(a) + " – " + pct1.format(b) : "—");
const MODELOS = {
  solo_tamano: "Solo tamaño",
  tamano_e_indicadores: "Tamaño y alertas",
  solo_indicadores: "Solo alertas",
  incidencia_año_anterior: "Incidencia del año anterior",
};
const MEDIDAS = {
  ofp: "Omisión de fiscalización previa",
  aco: "Acuerdos contrarios a reparos",
  oferta_unica: "Licitaciones con una oferta",
  negociado: "Negociado sin publicidad",
  peso_menores: "Peso del importe en menores",
  fraccionamiento: "Menores con señal de fraccionamiento",
};
const CAMBIOS = {
  a_pp: "El PP gana la alcaldía",
  desde_pp: "El PP pierde la alcaldía",
  otro_cambio: "Otro cambio",
  dana_post: "Afectado por la DANA desde 2024",
};
const medida = (k) => MEDIDAS[k] ?? k;
const cambio = (k) => CAMBIOS[k.replace(/^post_/, "")] ?? k;
const medidaCampo = ["resultado", "Variable", { formato: medida }];

function confianza(filas) {
  const graf = div("intervalos");
  const escala = div(
    "intervalo graduacion",
    leve("Alerta"),
    div("", ..."0 25 50 75 100".split(" ").map((t) => leve(t + " %"))),
    leve("Con alerta"),
  );
  graf.append(escala);
  for (const f of filas) {
    const eje = div("eje");
    const tramo = div("rango");
    const punto = div("punto"),
      ref = div("referencia");
    tramo.style.left = f.inferior * 100 + "%";
    tramo.style.width = (f.superior - f.inferior) * 100 + "%";
    punto.style.left = f.incidencia_con_alerta * 100 + "%";
    ref.style.left = f.incidencia_sin_alerta * 100 + "%";
    eje.append(tramo, punto, ref);
    const linea = div(
      "intervalo",
      el("span", "", etiqueta(f.indicador)),
      eje,
      el("strong", "", pct1.format(f.incidencia_con_alerta)),
    );
    linea.title = `Con alerta · ${intervalo(f.inferior, f.superior)}. Sin alerta · ${pct1.format(f.incidencia_sin_alerta)}`;
    linea.setAttribute("aria-label", etiqueta(f.indicador) + ". " + linea.title);
    graf.append(linea);
  }
  return graf;
}

function archivoFiscal(filas, estado) {
  const informes = estado.fuentes.find((f) => f.id === "sindicatura");
  const acceso = (n, r) => (n ? enlace(r.url + "#page=" + n, "Pág. " + n + " ↗") : null);
  const datos = filas.map((f) => ({
    ...f,
    anio: f.ejercicio,
    enlace: f.cruce,
    incidencia: f.con_incidencia ? "Con incidencia asignada" : "Sin incidencia asignada",
    enlaceCodigo: f.pagina_codigo ? "Identificado en el documento" : "Referencia de la tabla o el texto",
  }));
  return div(
    "",
    h2("Abrir los informes de fiscalización"),
    leve(
      (informes?.informes ? "Se han revisado " + num(informes.informes) + " informes. " : "") +
        "La tabla incluye los que permiten extraer registros individuales. Los enlaces abren la página del PDF original. Un contrato sin párrafo de incidencia asignado puede haber recibido observaciones que no se han podido vincular.",
    ),
    consulta(
      datos,
      [
        ["anio", "Ejercicio"],
        ["informe", "Informe"],
        ["fiscalizado", "Entidad fiscalizada"],
        ["enlace", "Cruce con PLACSP"],
        ["incidencia", "Observación", { todos: "Todas" }],
      ],
      (r) => [
        indicadores(
          ["Registros", num(r.length)],
          ["Informes", num(unicos(r, "url").length)],
          ["Con expediente", num(r.filter((f) => f.expediente).length)],
          ["Emparejados", num(r.filter((f) => f.emparejado).length)],
        ),
        tabla(
          r,
          [
            ["informe", "Informe", null, "ancha"],
            ["num", "N.º"],
            [
              "expediente",
              "Expediente",
              (v, r) =>
                v
                  ? div(
                      "",
                      enlace("./explorar?q=" + encodeURIComponent(v), v),
                      r.pagina_codigo ? acceso(r.pagina_codigo, r) : null,
                    )
                  : null,
            ],
            ["pagina_tabla", "Muestra", acceso],
            ["enlace", "Cruce"],
            ["fiscalizado", "Entidad fiscalizada", null, "ancha"],
            ["organo", "Órgano en PLACSP", (v, r) => (r.link ? enlace(r.link, v + " ↗") : v), "ancha"],
            ["referencias", "Candidatos", num, "derecha"],
            ["organos", "Órganos distintos", num, "derecha"],
            ["coinciden", "Del mismo órgano", num, "derecha"],
            ["categorias", "Incidencia asignada", (v) => v?.replaceAll("_", " "), "ancha"],
            ["pagina", "Documento", acceso],
          ],
          {
            nombre: "Contratos en los informes de la Sindicatura",
            orden: ["ejercicio", -1],
            limite: 6,
            extra: [
              ["ejercicio", "Ejercicio"],
              ["url", "Documento original"],
              ["link", "Ficha PLACSP"],
              ["pagina_codigo", "Página de la referencia"],
              ["en_muestra", "En cuadro de muestra"],
              ["incidencia", "Clasificación"],
            ],
          },
        ),
      ],
    ),
    leve(
      "Si la tabla muestra solo un número de orden, buscamos la relación explícita entre ese número y el expediente dentro del mismo PDF. En esos casos, el enlace bajo el expediente lleva a la página que lo identifica. Las alegaciones sirven para identificar la referencia y quedan fuera de la clasificación de incidencias.",
    ),
  );
}

export function evaluarPesos(ajustes, etiquetas) {
  const n = ajustes[0];
  const nombres = {
    puntuacion: "Puntuación publicada",
    logit_l2: "Logística con regularización L2",
    logit_no_negativo: "Logística con coeficientes no negativos",
  };
  return div(
    "ogv",
    leve(
      "Se contrastan " +
        num(n.n_contratos) +
        " contratos de " +
        num(n.n_informes) +
        " informes. El área bajo la curva ROC (AUC) mide con qué frecuencia la puntuación coloca un contrato con incidencia por encima de uno sin ella. Un valor de 0,5 equivale al azar.",
    ),
    tabla(
      etiquetas,
      [
        [
          "etiqueta",
          "Incidencia",
          (v) => (v === "alguna_incidencia" ? "Cualquiera" : "De las categorías objetivo"),
          "ancha",
        ],
        ["positivos", "Casos", num, "derecha"],
        ["n", "Muestra", num, "derecha"],
        ["auc", "AUC", (v) => dec(v), "derecha"],
        ["ic95_inf", "Intervalo del 95 %", (v, r) => dec(v) + " – " + dec(r.ic95_sup), "derecha"],
      ],
      { nombre: "AUC por tipo de incidencia", extra: [["ic95_sup", "Extremo superior"]], buscar: false },
    ),
    leve(
      "Las categorías objetivo son fraccionamiento, procedimiento inadecuado, emergencia injustificada y concurrencia. El intervalo se calcula remuestreando informes completos.",
    ),
    el("h3", "", "¿Mejoran los pesos al ajustarlos a la muestra?"),
    tabla(
      ajustes,
      [
        ["modelo", "Modelo", (k) => nombres[k], "ancha"],
        ["auc_fuera_de_muestra", "AUC fuera de muestra", (v) => dec(v), "derecha"],
        ["dif_vs_puntuacion", "Diferencia", (v) => dec(v), "derecha"],
        ["dif_p2_5", "Percentil 2,5", (v) => dec(v), "derecha"],
        ["dif_p97_5", "Percentil 97,5", (v) => dec(v), "derecha"],
      ],
      { nombre: "Modelos de contratación", buscar: false },
    ),
    leve(
      "Se separan los informes en cinco grupos y se repite el cálculo 20 veces. El AUC se mide dentro de cada grupo de prueba. Los percentiles indican cuánto cambia la diferencia al variar la partición. Los pesos públicos siguen basados en las revisiones manuales.",
    ),
  );
}

async function validacion() {
  const {
    validacion_contratos_indicadores: casos,
    validacion_prediccion: modelos,
    validacion_contratos_muestra: muestra,
    estado,
    modelo_contratos_auc,
    modelo_contratos_etiquetas,
  } = await varios(
    "validacion_contratos_indicadores",
    "validacion_prediccion",
    "validacion_contratos_muestra",
    "estado",
    "modelo_contratos_auc",
    "modelo_contratos_etiquetas",
  );
  const filas = casos
    .map((f) => ({
      ...f,
      nombre: etiqueta(f.indicador),
      diferencia: 100 * (f.incidencia_con_alerta - f.incidencia_sin_alerta),
    }))
    .sort((a, b) => a.p_fisher - b.p_fisher);
  const primer = filas[0];
  const n = muestra.filter((r) => r.emparejado).length;
  const significativas = filas.filter((f) => hay(f.q_bh) && f.q_bh < 0.05);
  const conContraste = filas.filter((f) => hay(f.q_bh));
  const principales = filas
    .filter((f) => hay(f.inferior))
    .sort((a, b) => b.n_con_alerta - a.n_con_alerta)
    .slice(0, 8);
  return div(
    "",
    h2("¿Qué alertas coinciden con incidencias documentadas?"),
    leve(
      "Se exige que el expediente de un cuadro de la Sindicatura y el de PLACSP coincidan por código normalizado, ejercicio próximo y órgano comprobado. Se excluyen los cruces ambiguos y repetidos. La etiqueta de contraste indica si se localizó algún párrafo de incidencia para ese contrato, aunque trate de otra cuestión.",
    ),
    indicadores(
      ["Contratos emparejados", num(n)],
      ["Indicadores contrastados", num(filas.length)],
      [
        "Con q inferior a 0,05",
        conContraste.length ? num(significativas.length) : "—",
        "Tras ajustar por pruebas múltiples",
      ],
    ),
    primer
      ? nota(
          "En esta muestra la menor p de Fisher corresponde a «" +
            primer.nombre +
            "». Entre los " +
            num(primer.n_con_alerta) +
            " contratos con esta alerta, el " +
            pct1.format(primer.incidencia_con_alerta) +
            " tiene alguna incidencia. En el resto, el " +
            pct1.format(primer.incidencia_sin_alerta) +
            ". La p ajustada es " +
            pValor(primer.q_bh) +
            ".",
        )
      : null,
    el("h3", "", "Proporción con incidencias"),
    leve(
      "Se muestran las alertas más frecuentes. El punto verde identifica los contratos con alerta y la banda su intervalo de Wilson al 95 %. La marca naranja indica la proporción entre los contratos sin esa alerta.",
    ),
    confianza(principales),
    tabla(
      filas,
      [
        ["nombre", "Alerta", null, "ancha"],
        ["n_con_alerta", "Con alerta", num, "derecha"],
        ["incidencia_con_alerta", "Incidencia con alerta", (v) => pct1.format(v), "derecha"],
        ["inferior", "Intervalo 95 %", (v, r) => intervalo(v, r.superior), "derecha"],
        ["n_sin_alerta", "Sin alerta", num, "derecha"],
        ["incidencia_sin_alerta", "Incidencia sin alerta", (v) => pct1.format(v), "derecha"],
        ["diferencia", "Diferencia", pp, "derecha"],
        ["p_fisher", "p de Fisher", pValor, "derecha"],
        ["q_bh", "p ajustada", pValor, "derecha"],
        ["odds_ratio", "Razón de ventajas", (v) => (v === Infinity ? "∞" : dec(v, 2)), "derecha"],
      ],
      {
        nombre: "Indicadores frente a la Sindicatura",
        limite: 10,
        extra: [
          ["indicador", "Código"],
          ["superior", "Extremo superior"],
        ],
      },
    ),
    alerta(
      "La Sindicatura selecciona qué expedientes fiscaliza. Los intervalos muestran incertidumbre dentro de esa muestra y no corrigen el sesgo de selección. La prueba exacta de Fisher es bilateral. El ajuste de Benjamini y Hochberg se aplica conjuntamente a los indicadores de esta tabla. El umbral del 5 % es orientativo.",
    ),
    el("h3", "", "Exactitud de la puntuación de contratos"),
    evaluarPesos(modelo_contratos_auc, modelo_contratos_etiquetas),
    h2("De la referencia al órgano correcto"),
    nota(
      "Se localizan " +
        num(muestra.filter((d) => d.referencias > 0).length) +
        " referencias por código y ejercicio. En " +
        num(muestra.filter((d) => d.organos > 1).length) +
        " casos aparecen varios órganos. Tras cotejar la entidad fiscalizada y eliminar duplicados, quedan " +
        num(n) +
        " contratos para el contraste. La puntuación y las alertas no intervienen en el emparejamiento.",
    ),
    tabla(
      agrupar(muestra, "cruce", (v, cruce) => ({ cruce, n: v.length, informes: unicos(v, "url").length })),
      [
        ["cruce", "Resultado", null, "ancha"],
        ["n", "Registros", num, "derecha"],
        ["informes", "Informes", num, "derecha"],
      ],
      { nombre: "Control de identidad de los contratos fiscalizados", orden: ["n", -1], buscar: false },
    ),
    archivoFiscal(muestra, estado),
    h2("¿Mejora la predicción al añadir las alertas?"),
    leve(
      "Los modelos se entrenan con 2021 y 2022 y se comprueban desde 2023" +
        (modelos[0]?.hasta ? " hasta " + modelos[0].hasta : "") +
        ". Cada observación corresponde a un ayuntamiento en un ejercicio. El área bajo la curva ROC (AUC) mide la capacidad de ordenar casos. El valor 0,5 equivale al azar y 1 a una separación perfecta.",
    ),
    tabla(
      modelos,
      [
        ["etiqueta", "Incidencia", medida, "ancha"],
        ["modelo", "Modelo", (k) => MODELOS[k] ?? k],
        ["auc_prueba", "AUC", (v) => dec(v), "derecha"],
        ["n_entrenamiento", "Entrenamiento", num, "derecha"],
        ["n_prueba", "Prueba", num, "derecha"],
        ["tasa_prueba", "Incidencia en prueba", (v) => pct1.format(v), "derecha"],
      ],
      { nombre: "Predicción fuera de muestra", buscar: false, limite: 10 },
    ),
    links(
      ["./metodologia", "Categorías concretas, validación y pesos →"],
      ["./indicadores", "Revisar contratos señalados →"],
    ),
    fuente(estado, "placsp", "sindicatura"),
  );
}

async function dependencia() {
  const { dependencia, directorio, estado } = await varios("dependencia", "directorio", "estado");
  const filas = conNombres(dependencia, diccionario(directorio)).map((f) => ({
    ...f,
    tramo:
      f.organos === 1
        ? "Un solo órgano"
        : f.peso >= 90
          ? "Al menos un 90 % en el primero"
          : "Menos del 90 % en el primero",
  }));
  return div(
    "",
    h2("Concentración en un solo organismo"),
    nota(
      "Se mide qué parte del importe público observado en un registro y un año corresponde al principal órgano contratante o concedente. Se exigen cinco operaciones de importe positivo con órgano identificado. Para medir la dependencia del negocio haría falta conocer también la facturación privada y la recibida fuera de este ámbito.",
    ),
    consulta(
      filas,
      [registro, anio, ["tramo", "Distribución", { todos: "Todas" }], ["principal", "Órgano principal"]],
      (r) => [
        indicadores(
          ["Entidades", num(r.length)],
          ["Un solo órgano", num(r.filter((f) => f.organos === 1).length)],
          ["Mediana del primer órgano", porcentaje(mediana(r.map((f) => f.peso)))],
          ["Mediana IHH", num(mediana(r.map((f) => f.hhi)))],
        ),
        tabla(
          r,
          [
            receptorCol,
            ["peso", "Cuota del primero", porcentaje, "derecha"],
            [
              "principal",
              "Órgano principal",
              (t) => enlace("./explorar?organo=" + encodeURIComponent(t), t),
              "ancha",
            ],
            ["importe_principal", "Del primero", dinero, "derecha"],
            ["euros", "En el registro", dinero, "derecha"],
            ["operaciones", "Operaciones", num, "derecha"],
            ["organos", "Órganos", num, "derecha"],
            ["hhi", "IHH", num, "derecha"],
          ],
          {
            nombre: "Concentración por receptor",
            orden: ["importe_principal", -1],
            extra: [
              ["nif", "NIF"],
              ["anio", "Año"],
              ["fuente", "Registro"],
            ],
            placeholder: "Filtrar por NIF, entidad u órgano…",
          },
        ),
      ],
    ),
    leve(
      "El índice de Herfindahl-Hirschman (IHH) suma los cuadrados de las cuotas expresadas en porcentaje. Alcanza 10.000 cuando hay un solo órgano. Las reorganizaciones y los cambios de nombre pueden alterar el recuento.",
    ),
    links(["./tesoreria?vista=concentracion", "Quién concentra los pagos de cada sección →"]),
    fuente(estado, "regcon", "placsp", "bdns", "gva_oberta"),
  );
}

async function altas() {
  const { sectores, directorio, estado } = await varios("sectores", "directorio", "estado");
  const filas = conNombres(
    sectores.filter((f) => ["Alta mercantil", "Asociaciones", "Deporte"].includes(f.sector) && f.alta),
    diccionario(directorio),
  );
  if (!filas.length) return vacio("No hay inscripciones enlazadas en el corte actual.");
  const observaciones = filas.map((f) => ({
    ...f,
    tramo: f.recientes
      ? "Con actividad inicial"
      : f.anteriores
        ? "Solo anteriores o tardías"
        : "Solo posteriores al primer año",
  }));
  return div(
    "",
    h2("Actividad al poco tiempo de la inscripción"),
    leve(
      "Entre la fecha de inscripción y los 365 días siguientes, ambos incluidos. En sociedades se contrasta el nombre normalizado con una sola hoja del BORME y un solo NIF. El registro deportivo proporciona NIF. En asociaciones se exige una coincidencia unívoca por nombre.",
    ),
    consulta(
      observaciones,
      [
        ["sector", "Registro de alta", { obligatorio: true, valor: "Alta mercantil" }],
        registro,
        anio,
        ["tramo", "Actividad", { valor: "Con actividad inicial", todos: "Toda" }],
      ],
      (r) => [
        indicadores(
          ["Entidades", num(r.length)],
          ["Operaciones en el primer año", num(suma(r, "recientes"))],
          ["Importe inicial conocido", meur(suma(r, "importe_reciente"))],
          ["Operaciones anteriores", num(suma(r, "anteriores"))],
        ),
        tabla(
          r,
          [
            receptorCol,
            ["alta", "Alta", dia],
            ["primera", "Primera del ejercicio", dia],
            ["recientes", "En 365 días", num, "derecha"],
            ["importe_reciente", "Importe inicial", dinero, "derecha"],
            ["operaciones", "Total del año", num, "derecha"],
            ["euros", "Importe del año", dinero, "derecha"],
            ["anteriores", "Antes del alta", num, "derecha"],
            ["via", "Vínculo"],
          ],
          {
            nombre: "Actividad inicial por entidad",
            orden: ["importe_reciente", -1],
            extra: [
              ["nif", "NIF"],
              ["fuente", "Registro"],
              ["anio", "Año"],
              ["sector", "Registro de alta"],
            ],
          },
        ),
      ],
    ),
    alerta(
      "Una operación previa al alta puede indicar que el nombre corresponde a otra sociedad o que la publicación es posterior al inicio de su actividad. En asociaciones y clubes la inscripción administrativa puede ser muy posterior a su constitución.",
    ),
    fuente(estado, "borme", "deporte", "asociaciones"),
  );
}

async function gobierno() {
  const {
    alternancia,
    eell_entidades,
    efecto_cambio_gobierno: efectos,
    efecto_cambio_gobierno_eventos: eventos,
    estado,
  } = await varios(
    "alternancia",
    "eell_entidades",
    "efecto_cambio_gobierno",
    "efecto_cambio_gobierno_eventos",
    "estado",
  );
  const municipios = new Map(eell_entidades.map((f) => [f.codigo_ine, f.nombre]));
  function pareja(v, ine) {
    const pre = v.find((f) => !f.posterior),
      post = v.find((f) => f.posterior);
    const con = razon(pre.una_oferta, pre.con_ofertas),
      despues = razon(post.una_oferta, post.con_ofertas);
    const cuotaAntes = razon(pre.euros_menores, pre.euros),
      cuotaDespues = razon(post.euros_menores, post.euros);
    return {
      ine,
      municipio: municipios.get(ine) ?? ine,
      cambio: pre.familia_2019 === post.familia_2023 ? "Misma familia" : "Cambia la familia",
      antes: pre.partido_2019,
      despues: post.partido_2023,
      importe_pre: pre.euros,
      importe_post: post.euros,
      menores_pre: cuotaAntes,
      menores_post: cuotaDespues,
      delta: 100 * (cuotaDespues - cuotaAntes),
      denominador_pre: pre.con_ofertas,
      denominador_post: post.con_ofertas,
      una_pre: con,
      una_post: despues,
      variacion: hay(con) && hay(despues) ? 100 * (despues - con) : null,
    };
  }
  const pares = agrupar(alternancia, "ine", pareja);
  const tasa = (v) => (hay(v) ? pct1.format(v) : "—");
  const coeficientes = [
    ["coef", "Estimación", (v) => pp(100 * v), "derecha"],
    [
      "ee",
      "IC 95 % aprox.",
      (v, r) => pp(100 * (r.coef - 1.96 * v)) + " a " + pp(100 * (r.coef + 1.96 * v)),
      "derecha",
    ],
    ["p_valor", "p sin ajustar", pValor, "derecha"],
  ];
  return div(
    "",
    h2("Contratación antes y después de las municipales de 2023"),
    nota(
      "Comparamos dos periodos de 24 meses completos, de junio de 2021 a mayo de 2023 y de julio de 2023 a junio de 2025. Se excluye el mes de constitución. Solo se incluyen municipios con alcaldía identificada en ambas legislaturas y adjudicaciones de importe positivo en ambos periodos.",
    ),
    consulta(
      pares,
      [
        ["cambio", "Familia política", { todos: "Todas" }],
        ["antes", "Alcaldía en 2019", { todos: "Todas" }],
        ["despues", "Alcaldía en 2023", { todos: "Todas" }],
      ],
      (r) => [
        indicadores(
          ["Municipios", num(r.length)],
          ["Importe anterior", meur(suma(r, "importe_pre"))],
          ["Importe posterior", meur(suma(r, "importe_post"))],
          ["Cambio mediano en menores", pp(mediana(r.map((f) => f.delta))), "Mismo peso para cada municipio"],
        ),
        tabla(
          r,
          [
            ["municipio", "Municipio", (v, r) => ficha(r.ine, v)],
            ["antes", "2019"],
            ["despues", "2023"],
            ["menores_pre", "Menores antes", tasa, "derecha"],
            ["menores_post", "Menores después", tasa, "derecha"],
            ["delta", "Cambio en menores", pp, "derecha"],
            ["una_pre", "Una oferta antes", tasa, "derecha"],
            ["una_post", "Una oferta después", tasa, "derecha"],
            ["variacion", "Cambio en oferta única", pp, "derecha"],
            ["denominador_pre", "Con ofertas antes", num, "derecha"],
            ["denominador_post", "Con ofertas después", num, "derecha"],
            ["importe_pre", "€ antes", dinero, "derecha"],
            ["importe_post", "€ después", dinero, "derecha"],
          ],
          {
            nombre: "Comparación municipal en periodos iguales",
            orden: ["importe_post", -1],
            extra: [
              ["ine", "Código INE"],
              ["cambio", "Cambio de familia"],
            ],
            limite: 7,
          },
        ),
      ],
    ),
    leve(
      "Menores es la proporción del importe adjudicado en contratos menores. Una oferta mide la proporción entre procedimientos distintos de los menores que publican alguna oferta. Los cambios se expresan en puntos porcentuales (pp). Las familias agrupan formaciones, entre ellas distintas listas locales. Se observa la alcaldía al inicio de cada legislatura.",
    ),
    h2("Diferencias respecto a municipios sin cambio de partido"),
    leve(
      "Modelo anual con efectos fijos de municipio y de año por tramo de población. Se controla la afección por la DANA desde 2024. Los errores estándar se agrupan por municipio. Los cambios de partido se comparan con los municipios que lo mantienen. La fila DANA muestra un término de ajuste independiente.",
    ),
    consulta(
      efectos,
      [
        [
          "fuente",
          "Datos",
          { obligatorio: true, formato: (t) => (t === "placsp" ? "PLACSP" : "Sindicatura") },
        ],
        [
          "especificacion",
          "Periodo posterior",
          {
            obligatorio: true,
            valor: "sin_2023",
            formato: (t) => (t === "sin_2023" ? "Desde 2024, sin año mixto" : "Desde 2023"),
          },
        ],
        medidaCampo,
      ],
      (r) =>
        tabla(
          r,
          [
            ["resultado", "Variable", medida, "ancha"],
            ["termino", "Cambio", cambio, "ancha"],
            ...coeficientes,
            ["n_obs", "Observaciones", num, "derecha"],
            ["n_ayuntamientos", "Municipios", num, "derecha"],
          ],
          {
            nombre: "Diferencias en diferencias",
            buscar: false,
            limite: 16,
            extra: [
              ["fuente", "Datos"],
              ["especificacion", "Periodo"],
            ],
          },
        ),
    ),
    el("h3", "", "Evolución anual respecto a 2022"),
    consulta(
      eventos,
      [
        ["resultado", "Variable", { obligatorio: true, formato: medida }],
        ["grupo", "Cambio", { obligatorio: true, formato: cambio }],
      ],
      (v) =>
        tabla(v, [["ejercicio", "Ejercicio"], ...coeficientes], {
          nombre: "Estudio por ejercicio",
          orden: ["ejercicio", 1],
          buscar: false,
          extra: [
            ["grupo", "Cambio"],
            ["resultado", "Variable"],
          ],
        }),
    ),
    alerta(
      "Las diferencias previas, las obligaciones de publicación y los cambios de cobertura afectan a la interpretación. Los intervalos son aproximaciones normales y las pruebas anuales son exploratorias. Estos resultados no identifican un efecto causal de un partido.",
    ),
    links(
      ["./comparacion", "Comparación de etapas de la Generalitat →"],
      ["./partidos", "Financiación, proveedores y grupos →"],
    ),
    fuente(estado, "placsp", "sindicatura"),
  );
}

async function fraccionamiento() {
  const { fraccionamiento_vinculadas: grupos, estado } = await varios("fraccionamiento_vinculadas", "estado");
  return div(
    "",
    h2("Contratos menores con empresas vinculadas"),
    leve(
      "Se agrupan contratos menores del mismo órgano y tipo entre empresas conectadas por administradores comunes. El máximo acumulado corresponde a una ventana de doce meses. La lista muestra las empresas del grupo que contratan con el órgano, aunque alguna no intervenga en la ventana de máximo importe.",
    ),
    consulta(
      grupos,
      [
        ["fuente", "Registro", { obligatorio: true, formato: (s) => s.toUpperCase() }],
        ["tipo_contrato", "Tipo"],
        ["organo_nombre", "Órgano"],
      ],
      (v) => [
        indicadores(
          ["Grupos y órganos", num(v.length)],
          ["Grupos distintos", num(unicos(v, "grupo_id").length)],
          ["Contratos marcados", num(suma(v, "contratos"))],
        ),
        tabla(
          v,
          [
            ["organo_nombre", "Órgano", null, "ancha"],
            ["empresas", "Empresas del grupo", null, "ancha"],
            ["tipo_contrato", "Tipo"],
            ["max_acumulado_12m", "Máximo en 12 meses", dinero, "derecha"],
            ["umbral", "Umbral de referencia", dinero, "derecha"],
            ["contratos", "Contratos", num, "derecha"],
            ["desde", "Desde", dia],
            ["hasta", "Hasta", dia],
          ],
          {
            nombre: "Menores entre vinculadas",
            orden: ["max_acumulado_12m", -1],
            extra: [
              ["fuente", "Registro"],
              ["grupo_id", "Grupo"],
            ],
            limite: 7,
          },
        ),
      ],
    ),
    alerta(
      "Para evaluar una posible división de un mismo objeto hay que revisar la necesidad que se cubre, los pliegos y la planificación. La suma de importes y el vínculo societario son criterios de selección.",
    ),
    h2("Otras señales para contrastar"),
    links(
      ["./tesoreria?vista=repetidos", "Pagos pequeños agrupados en caja fija →"],
      ["./servicios", "Costes unitarios frente a municipios similares →"],
      ["./fondos", "Diferencias entre anexos, BDNS y Generalitat →"],
      ["./indicadores", "Alertas por expediente →"],
    ),
    fuente(estado, "placsp", "regcon", "borme"),
  );
}

async function registros() {
  const {
    regcon_placsp_resumen: regcon,
    sara_ted_resumen: sara,
    estado,
  } = await varios("regcon_placsp_resumen", "sara_ted_resumen", "estado");
  return div(
    "",
    h2("Diferencias entre registros de contratación"),
    nota(
      "La cobertura y los identificadores varían entre registros. Si no se localiza el expediente en la segunda fuente, conviene comprobar sus códigos, las fechas de publicación y las excepciones aplicables.",
    ),
    el("h3", "", "Registro de la Generalitat y plataforma estatal"),
    consulta(
      regcon,
      [
        ["anio", "Año"],
        ["procedimiento", "Procedimiento"],
      ],
      (r) => [
        indicadores(
          ["Contratos revisados", num(suma(r, "contratos"))],
          [
            "Sin correspondencia",
            num(suma(r, "sin_placsp")),
            cuota(suma(r, "sin_placsp"), suma(r, "contratos")) + " del conjunto seleccionado",
          ],
          ["Adjudicatario distinto", num(suma(r, "adjudicatario_distinto"))],
        ),
        tabla(
          r,
          [
            ["anio", "Año"],
            ["procedimiento", "Procedimiento"],
            ["contratos", "Contratos", num, "derecha"],
            ["sin_placsp", "Sin PLACSP", num, "derecha"],
            ["pct_sin_placsp", "Proporción", porcentaje, "derecha"],
            ["importe_sin_placsp", "Importe sin cruce", dinero, "derecha"],
            ["adjudicatario_distinto", "Adjudicatario distinto", num, "derecha"],
          ],
          { nombre: "REGCON y PLACSP", orden: ["anio", -1] },
        ),
      ],
    ),
    el("h3", "", "Contratación armonizada y diario europeo TED"),
    leve(
      "Ejercicios revisados · " +
        periodoAnual(sara) +
        ". El importe mostrado es el valor estimado de los contratos que no se han vinculado con un anuncio europeo.",
    ),
    consulta(
      sara,
      [
        ["anio", "Año"],
        ["administracion", "Administración", { todos: "Todas" }],
      ],
      (r) =>
        tabla(
          r,
          [
            ["anio", "Año"],
            ["administracion", "Administración"],
            ["sara", "Sujetos a regulación armonizada", num, "derecha"],
            ["sin_ted", "Sin TED", num, "derecha"],
            ["pct_sin_ted", "Proporción", porcentaje, "derecha"],
            ["valor_sin_ted", "Valor estimado", dinero, "derecha"],
          ],
          { nombre: "Contratos armonizados y TED", orden: ["anio", -1] },
        ),
    ),
    links(
      ["./contratos", "Revisar expedientes y condiciones del cruce →"],
      ["./estado", "Otros controles de publicación →"],
    ),
    fuente(estado, "placsp", "regcon", "ted"),
  );
}

export async function contraste() {
  const vistas = {
    validacion: ["Validación", validacion],
    registros: ["Entre registros", registros],
    dependencia: ["Concentración", dependencia],
    altas: ["Altas recientes", altas],
    menores: ["Contratos menores", fraccionamiento],
    gobierno: ["Cambio de gobierno", gobierno],
  };
  const inicial = Object.hasOwn(vistas, param("vista")) ? param("vista") : "validacion";
  const zona = div("");
  const nav = pestanas(
    Object.entries(vistas).map(([k, [t]]) => [k, t]),
    inicial,
    (k) => {
      const url = new URL(location.href);
      url.searchParams.set("vista", k);
      history.replaceState(null, "", url);
      cargarEn(zona, vistas[k][1]);
    },
  );
  await cargarEn(zona, vistas[inicial][1]);
  return div("ogv contraste", nav, zona);
}
