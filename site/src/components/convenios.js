import { num, periodoAnual } from "./fmt.js";
import { dia, dinero, suma, hay, unicos } from "./modelo.js";
import {
  consulta,
  indicadores,
  tabla,
  div,
  leve,
  nota,
  oficial,
  enlace,
  links,
  ficha,
  receptor,
  convocatoria,
} from "./ui.js";

// Algunas fichas guardan bytes de Windows-1252 como controles C1.
// Solo se traducen los signos identificables. U+FFFD ha perdido su valor original.
const signos = {
  "\u0080": "€",
  "\u0091": "‘",
  "\u0092": "’",
  "\u0093": "“",
  "\u0094": "”",
  "\u0095": "•",
  "\u0096": "–",
};
const legible = (s) => (s == null ? s : s.replace(/[\u0080\u0091-\u0096]/g, (c) => signos[c]));

export function leerTextosConvenio(f) {
  const copia = { ...f };
  for (const k of ["titulo", "objeto", "entidad"]) if (k in copia) copia[k] = legible(f[k]);
  return copia;
}

function importeComparado(v, f) {
  if (!f.url_csv) return v;
  return div(
    "",
    v,
    leve(oficial(f.url_csv, dinero(f.importe_csv) + " · CSV")),
    f.otro_numero && leve("Otro n.º en CSV · " + f.registro_csv),
  );
}

function fichaRegistro(id, f) {
  return f.lectura?.startsWith("Solo listado")
    ? oficial(f.url_listado, id + " · listado")
    : oficial(f.url, id);
}

function soporte(v, f) {
  const formato = f.pagina ? f.formato + " · p. " + f.pagina : f.formato;
  return div(
    "",
    f.documento ? oficial(f.documento, v + " · " + formato) : v,
    f.bdns && leve(oficial(f.documento_bdns, "BDNS " + f.bdns + " · " + f.tipo_bdns)),
    f.nota && leve(f.nota),
  );
}

export function registroConvenios(lista, detalle, ayudas) {
  const antiguas = new Map(detalle.map((f) => [f.id, f]));
  const subsidios = new Map(ayudas.map((f) => [f.id, f]));
  const filas = lista.map((f) => {
    const a = subsidios.get(f.id);
    return {
      ...f,
      objeto: f.en_detalle ? antiguas.get(f.id)?.objeto : null,
      edicion: f.en_detalle ? "Ya constaba en el corte anterior" : "Incorporado en la consulta",
      bdns: a?.convocatoria,
      documento_bdns: a?.documento,
      tipo_bdns: a?.tipo,
    };
  });
  const ilegibles = filas.filter((f) => [f.titulo, f.objeto, f.entidad].some((s) => s?.includes("�")));
  const nuevas = filas.filter((f) => !f.en_detalle);
  const sinFicha = filas.filter((f) => f.lectura.startsWith("Solo listado"));
  const consultas = unicos(filas, "consulta");
  return div(
    "ogv convenios",
    nota(
      "Consulta desde 1 € · " + periodoAnual(filas) + " · última lectura " + dia(consultas.at(-1)) + ". ",
      num(suma(filas, "apariciones")) +
        " resultados del registro y " +
        num(filas.length) +
        " fichas distintas. ",
      num(nuevas.length) + " acuerdos se han incorporado respecto al corte anterior. ",
      ilegibles.length > 0 &&
        "El signo � señala caracteres ilegibles en origen en " + num(ilegibles.length) + " fichas. ",
      sinFicha.length > 0 && "En " + num(sinFicha.length) + " casos solo está disponible el listado. ",
      enlace("./estado#documentos", "Ver documentos y fechas →"),
    ),
    links(
      ["./subvenciones?edicionConvenio=Incorporado%20en%20la%20consulta#registro", "Acuerdos incorporados →"],
      ["#ayudas-convenios", "Pagos y documentos de la BDNS →"],
      ["#sanidad", "Centros de salud →"],
      ["#fisabio", "Convenios de Fisabio →"],
      ["./subvenciones?cruceConvenio=Importes%20distintos#registro", "Comparar importes →"],
      [
        "./subvenciones?marcaConvenio=Menci%C3%B3n%20en%20el%20t%C3%ADtulo#registro",
        "Encomiendas mencionadas en el título →",
      ],
      ["./subvenciones#registro", "Ver todos →"],
    ),
    consulta(
      filas,
      [
        ["anio", "Año de firma", { url: "anioConvenio" }],
        ["edicion", "Consulta del registro", { url: "edicionConvenio", todos: "Ambas" }],
        ["lectura", "Detalle disponible", { url: "lecturaConvenio" }],
        ["soporte", "Documento revisado", { url: "documentoConvenio" }],
        ["en_archivo", "Comparación con datos abiertos", { url: "cruceConvenio", todos: "Todas" }],
        ["encomienda", "Encomiendas de gestión", { url: "marcaConvenio", todos: "Todas" }],
        ["desglose", "Aportaciones", { url: "repartoConvenio", todos: "Todas" }],
        ["organo", "Conselleria u organismo", { url: "organoConvenio" }],
        ["tipo", "Tipo de convenio", { url: "tipoConvenio" }],
      ],
      (r) => {
        const completos = r.filter((f) => f.desglose === "Desglose completo");
        return [
          indicadores(
            [
              "Convenios distintos",
              num(r.length),
              num(suma(r, "apariciones") - r.length) + " repeticiones en origen",
            ],
            ["Importe registrado", dinero(suma(r, "importe")), "Incluye compromisos de otras entidades"],
            [
              "Con desglose completo",
              num(completos.length),
              completos.length
                ? "Parte rotulada GVA en esos acuerdos · " + dinero(suma(completos, "gva"))
                : "Sin un reparto verificable entre ambas partes",
            ],
          ),
          tabla(
            r,
            [
              [
                "id",
                "Ficha",
                (v, f) =>
                  div(
                    "",
                    fichaRegistro(v, f),
                    leve(f.lectura),
                    f.numero_registro && leve("N.º " + f.numero_registro),
                    leve(dia(f.fecha)),
                    f.apariciones > 1 && leve(num(f.apariciones) + " apariciones"),
                  ),
              ],
              ["entidad", "Entidad externa", (v) => v || "Sin indicar", "ancha"],
              ["importe", "Importe total", dinero, "derecha"],
              [
                "desglose",
                "Aportaciones",
                (v, f) =>
                  div(
                    "",
                    v,
                    hay(f.gva) && leve("GVA · " + dinero(f.gva)),
                    hay(f.externa) && leve("Externa · " + dinero(f.externa)),
                    f.origen_desglose && leve(f.origen_desglose),
                    f.transcrita && leve(dia(f.transcrita)),
                    hay(f.firmantes_gva) && leve("Firmantes GVA · " + dinero(f.firmantes_gva)),
                    hay(f.firmantes_externa) && leve("Firmantes externos · " + dinero(f.firmantes_externa)),
                  ),
              ],
              ["soporte", "Documentos y observaciones", soporte, "ancha"],
              ["organo", "Conselleria u organismo", (v) => v || "Sin indicar", "ancha"],
              ["titulo", "Convenio", null, "ancha"],
              ["en_archivo", "Datos abiertos", importeComparado],
              ["encomienda", "Encomiendas"],
              ["fin", "Fin de vigencia", dia],
            ],
            {
              nombre: "Convenios de la Generalitat",
              limite: 8,
              placeholder: "Buscar por ficha, registro, entidad, título u objeto…",
              extra: [
                ["anio", "Año"],
                ["fecha", "Fecha de firma"],
                ["numero_registro", "Número de registro"],
                ["tipo", "Tipo"],
                ["gva", "Aportación GVA"],
                ["externa", "Aportación externa"],
                ["origen_desglose", "Origen del reparto"],
                ["transcrita", "Fecha de transcripción de la ficha"],
                ["objeto", "Objeto si consta en detalle anterior"],
                ["apariciones", "Apariciones en el listado"],
                ["registro_csv", "Número en el CSV"],
                ["importe_csv", "Importe en el CSV"],
                ["url_csv", "CSV original"],
                ["consulta", "Fecha de consulta"],
                ["edicion", "Consulta del registro"],
                ["lectura", "Detalle disponible"],
                ["firmantes_gva", "GVA en la tabla de firmantes si difiere"],
                ["firmantes_externa", "Parte externa en la tabla de firmantes si difiere"],
                ["documento", "URL del documento revisado"],
                ["nota", "Observación documental"],
                ["bdns", "Convocatoria enlazada"],
                ["tipo_bdns", "Tipo de documento BDNS"],
                ["documento_bdns", "Documento BDNS"],
                ["url_listado", "Listado de origen"],
                ["url", "Ficha GVA"],
              ],
            },
          ),
          leve(
            "El importe de cada acuerdo se cuenta una vez. El desglose completo exige cifras para ambas partes que sumen el total. Un campo vacío indica que no consta una cifra verificable. El detalle archivado solo se usa si coinciden ficha, fecha e importe. Las etiquetas GVA y externa reproducen el registro. Para identificar quién financia cada gasto hay que leer el convenio. Un adjunto inaccesible en la fecha de consulta puede volver a estar disponible.",
          ),
        ];
      },
    ),
  );
}

export function archivoConvenios(archivo, registro) {
  const actuales = new Map(registro.filter((f) => f.url_csv).map((f) => [f.anio + "|" + f.id, f]));
  const anios = new Set(registro.map((f) => f.anio));
  const filas = archivo.map((f) => {
    const ref = actuales.get(f.anio + "|" + f.codigo + "D");
    return {
      ...f,
      contraste:
        ref?.en_archivo ??
        (!anios.has(f.anio)
          ? "Año sin consulta en GVA Oberta"
          : f.importe < 1
            ? "Fuera del filtro desde 1 €"
            : "Sin coincidencia en la consulta"),
      id: ref?.id,
      registro: ref?.numero_registro,
      url_ficha: ref?.url,
      importe_registro: ref?.importe,
      distinto: ref?.otro_numero ? "Número diferente" : null,
    };
  });
  return div(
    "ogv convenios",
    nota(
      "El archivo incluye acuerdos sin importe, modificaciones negativas y ejercicios con cobertura parcial. El buscador de GVA Oberta y los ficheros de Dades Obertes se solapan. Comparación por código de convenio y fecha de firma.",
    ),
    consulta(
      filas,
      [
        ["anio", "Ejercicio del CSV", { url: "archivoConvenio" }],
        ["contraste", "Comparación con el buscador", { url: "contrasteArchivo", todos: "Todas" }],
        ["tipo", "Tipo de convenio", { url: "tipoArchivo" }],
        ["organo", "Órgano del archivo", { url: "organoArchivo" }],
      ],
      (r) => [
        indicadores(
          ["Acuerdos en el archivo", num(r.length), periodoAnual(r)],
          ["Partes firmantes", num(suma(r, "partes")), num(suma(r, "informadas")) + " con importe indicado"],
          [
            "Con enlace al registro",
            num(r.filter((f) => f.url_ficha).length),
            "Coinciden identificador y fecha",
          ],
        ),
        tabla(
          r,
          [
            [
              "codigo",
              "Código",
              (v, f) =>
                div(
                  "",
                  oficial(f.url, "CSV · " + f.anio),
                  " · " + v,
                  f.numero_registro && leve("N.º " + f.numero_registro),
                ),
            ],
            ["organo", "Órgano", (v) => v || "Sin indicar", "ancha"],
            ["importe", "Importe del CSV", dinero, "derecha"],
            ["fecha", "Firma", dia],
            ["tipo", "Tipo"],
            ["partes", "Firmantes", (v, f) => div("", num(v), leve(num(f.informadas) + " con importe"))],
            [
              "contraste",
              "Registro de Convenios",
              (v, f) =>
                div(
                  "",
                  v,
                  f.url_ficha && leve(oficial(f.url_ficha, f.id + " · " + dinero(f.importe_registro))),
                  f.distinto && leve("Otro n.º en la ficha · " + f.registro),
                ),
            ],
          ],
          {
            nombre: "Convenios de Dades Obertes",
            limite: 6,
            placeholder: "Buscar por código, número, órgano o ficha…",
            extra: [
              ["numero_registro", "N.º CSV"],
              ["anio", "Ejercicio"],
              ["informadas", "Firmantes con importe"],
              ["externas", "Partes externas"],
              ["id", "Ficha"],
              ["registro", "N.º ficha"],
              ["importe_registro", "Importe de la ficha"],
              ["url_ficha", "URL de la ficha"],
              ["url", "CSV oficial"],
            ],
          },
        ),
        leve(
          "Los datos abiertos repiten los datos del acuerdo por cada firmante. Solo se toma una vez el importe del convenio. Cada enlace CSV abre el fichero completo del ejercicio. Los códigos de la serie histórica llevan el sufijo D en el buscador de GVA Oberta.",
        ),
      ],
    ),
  );
}

export function conveniosAyudas(filas) {
  const consultas = unicos(filas, "consulta");
  return div(
    "ogv convenios",
    nota(
      "Selección revisada de " +
        num(filas.length) +
        " convenios y " +
        num(unicos(filas, "convocatoria").length) +
        " convocatorias. Última consulta de la BDNS el " +
        dia(consultas.at(-1)) +
        ". Las fichas presupuestarias muestran la línea de financiación. El importe individual procede de la concesión.",
    ),
    links(
      [
        "./subvenciones?fechasAyudaConvenio=Fechas%20distintas#ayudas-convenios",
        "Firma y concesión en fechas distintas →",
      ],
      ["./subvenciones#ayudas-convenios", "Ver todos →"],
    ),
    consulta(
      filas,
      [
        ["anio", "Año de concesión", { url: "anioAyudaConvenio" }],
        ["criterio", "Firma y concesión", { url: "fechasAyudaConvenio", todos: "Todas" }],
        ["tipo", "Documento en la BDNS", { url: "textoAyudaConvenio" }],
        ["contraste", "Coincidencia con las ayudas GVA", { url: "cruceAyudaConvenio", todos: "Todas" }],
        ["entidad", "Entidad beneficiaria", { url: "entidadAyudaConvenio", todos: "Todas" }],
      ],
      (r) => [
        indicadores(
          ["Concesiones", num(r.length), num(unicos(r, "nif").length) + " entidades distintas"],
          ["Concedido", dinero(suma(r, "importe")), "Mismo importe que en el registro"],
          [
            "Pagos que constan en GVA",
            dinero(suma(r, "pagado")),
            num(r.filter((f) => f.pagado > 0).length) + " concesiones con pago positivo",
          ],
          ["Devoluciones", dinero(suma(r, "devoluciones")), "Los reintegros se muestran aparte"],
        ),
        tabla(
          r,
          [
            ["entidad", "Entidad beneficiaria", (v, f) => div("", receptor(f.nif, v), leve(f.nif)), "ancha"],
            ["id", "Convenio", (v, f) => div("", fichaRegistro(v, f), leve("Firma " + dia(f.firma)))],
            ["importe", "Concedido", dinero, "derecha"],
            [
              "pagado",
              "Pagado según GVA",
              (v, f) =>
                div(
                  "",
                  dinero(v),
                  !hay(v) && leve(f.contraste),
                  f.fichero_mes && leve("Fichero " + f.fichero_mes),
                ),
              "derecha",
            ],
            [
              "convocatoria",
              "BDNS",
              (v, f) =>
                div(
                  "",
                  convocatoria(v),
                  leve("Concesión " + dia(f.fecha)),
                  leve(oficial(f.url_concesiones, f.concesion + " · JSON")),
                ),
            ],
            [
              "tipo",
              "Documentación",
              (v, f) =>
                div(
                  "",
                  oficial(f.documento, v + " · p. " + f.pagina),
                  f.linea && leve("Línea " + f.linea),
                  f.adenda && leve(oficial(f.adenda, "Adenda")),
                  f.nota && leve(f.nota),
                ),
              "ancha",
            ],
            ["devoluciones", "Devoluciones", dinero, "derecha"],
            ["reintegros", "Reintegros", dinero, "derecha"],
            ["titulo", "Objeto", null, "ancha"],
          ],
          {
            nombre: "Convenios con concesiones contrastadas",
            limite: 6,
            placeholder: "Buscar entidad, NIF, ficha, concesión o convocatoria…",
            extra: [
              ["firma", "Fecha de firma"],
              ["fecha", "Fecha de concesión"],
              ["criterio", "Firma y concesión"],
              ["linea", "Línea cotejada en el texto"],
              ["nif", "NIF"],
              ["id_gva", "Código GVA"],
              ["fichero_mes", "Fichero de la GVA"],
              ["organo", "Organismo"],
              ["contraste", "Coincidencia con GVA"],
              ["concesion", "Concesión BDNS"],
              ["documento", "URL del documento de la BDNS"],
              ["adenda", "URL de adenda"],
              ["nota", "Observaciones"],
              ["url_concesiones", "Concesiones de la convocatoria"],
              ["url", "Convenio GVA"],
              ["url_listado", "Listado del registro"],
              ["consulta", "Fecha de consulta de BDNS"],
            ],
          },
        ),
        leve(
          "Los pagos y devoluciones figuran por separado. Un cero no permite descartar pagos posteriores. Si la ayuda de GVA deja de coincidir o hay más de una candidata, el pago queda en blanco.",
        ),
      ],
    ),
  );
}

export function asistenciaAmbulatoria(filas) {
  return div(
    "ogv convenios",
    links(
      ["./subvenciones?cotejoCentro=Importes%20distintos#sanidad", "Ver importes distintos →"],
      [
        "./subvenciones?cotejoCentro=Coincide%20la%20parte%20GVA#sanidad",
        "Ver convenios con aportación externa →",
      ],
      ["./subvenciones?nifCentro=NIF%20diferente#sanidad", "Comprobar el NIF del anexo →"],
      ["#primaria", "Apuntes de Atención Primaria →"],
      ["./subvenciones#sanidad", "Ver todos →"],
    ),
    consulta(
      filas,
      [
        ["periodo", "Vigencia del modelo", { url: "periodoCentro", obligatorio: true, valor: "ultimo" }],
        ["contraste", "Comparación de importes", { url: "cotejoCentro", todos: "Todas" }],
        ["identificacion", "NIF en el anexo y en INVENS", { url: "nifCentro" }],
        ["vigencia", "Fin de vigencia", { url: "finCentro" }],
        ["tipo", "Tipo de entidad", { url: "tipoCentro" }],
        ["nombre", "Entidad local", { url: "entidadCentro", todos: "Todas" }],
      ],
      (r) => {
        const enAnexo = r.filter((f) => hay(f.fila));
        const conFicha = r.filter((f) => f.id);
        const comparables = enAnexo.filter((f) => f.id);
        return [
          indicadores(
            [
              "Líneas del anexo",
              num(enAnexo.length),
              num(unicos(enAnexo, "nif").length) + " entidades locales",
            ],
            ["Previsión del modelo", dinero(suma(enAnexo, "previsto")), "Todo el periodo de vigencia"],
            [
              "Convenios del registro",
              num(conFicha.length),
              num(comparables.length) + " vinculados a una línea del anexo",
            ],
            [
              "Coincidencias",
              num(comparables.filter((f) => f.contraste !== "Importes distintos").length),
              "Por el total o por la parte de la Generalitat",
            ],
          ),
          tabla(
            r,
            [
              [
                "nombre",
                "Entidad local",
                (v, f) =>
                  div(
                    "",
                    ficha(f.ine, v),
                    leve(f.nif),
                    f.nif_pdf && f.nif_pdf !== f.nif && leve("NIF impreso · " + f.nif_pdf),
                  ),
              ],
              ["centros", "Centros o núcleos", (v, f) => div("", v, leve(f.contraste)), "ancha"],
              [
                "previsto",
                "Anexo de Sanidad",
                (v, f) =>
                  div(
                    "",
                    dinero(v),
                    f.anexo && leve(oficial(f.anexo, "Fila " + f.fila + " · p. " + f.pagina)),
                  ),
                "derecha",
              ],
              [
                "importe",
                "Importe del registro",
                (v, f) => div("", dinero(v), f.id && leve(oficial(f.url, "Ficha " + f.id))),
                "derecha",
              ],
              ["gva", "Parte GVA", dinero, "derecha"],
              ["externa", "Parte externa", dinero, "derecha"],
              [
                "fin",
                "Fin en el registro",
                (v, f) => div("", dia(v), f.vigencia === "Fin diferente" && leve(f.vigencia)),
              ],
              [
                "nota",
                "Observaciones",
                (v, f) =>
                  div(
                    "",
                    v || "",
                    f.documento && leve(oficial(f.documento, f.soporte)),
                    !v && !f.documento ? "—" : null,
                  ),
                "ancha",
              ],
            ],
            {
              nombre: "Convenios de asistencia sanitaria ambulatoria",
              limite: 7,
              placeholder: "Buscar municipio, centro, NIF o ficha…",
              extra: [
                ["fila", "N.º de fila"],
                ["periodo", "Periodo del modelo"],
                ["tipo", "Tipo de entidad"],
                ["ine", "Código municipal"],
                ["nif", "NIF de INVENS"],
                ["nif_pdf", "NIF impreso"],
                ["ayuntamiento", "Nombre en el anexo o ficha"],
                ["id", "Ficha del registro"],
                ["numero_registro", "Número de registro"],
                ["fecha", "Firma"],
                ["contraste", "Comparación de importes"],
                ["desglose", "Desglose en el registro"],
                ["vigencia", "Control de vigencia"],
                ["anexo", "URL del anexo"],
                ["url", "Registro"],
                ["documento", "Documento consultado"],
              ],
            },
          ),
          leve(
            "Cada línea puede reunir varios centros. Cuando el total incluye a otra entidad, se compara también la parte de la Generalitat si el desglose cuadra. Los enlaces municipales abren la ficha de cada ayuntamiento. Una línea sin ficha vinculada puede corresponder a un acuerdo pendiente de localizar.",
          ),
        ];
      },
    ),
  );
}
