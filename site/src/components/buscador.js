import { tablaRecursos } from "./recursos.js";
import { resultadosDana } from "./dana.js";
import { tablaPerfiles, urlPerfil, perfil } from "./compradores.js";
import { datos, porReferencia } from "./archivos.js";
import {
  normal,
  asc,
  coincidencias,
  parteRef,
  parteNif,
  dia,
  dinero,
  agrupar,
  suma,
  unicos,
} from "./modelo.js";
import {
  el,
  div,
  boton,
  leve,
  fuerte,
  ficha,
  receptor,
  tabla,
  contrato,
  urlReparto,
  convocatoria,
  param,
  enlace,
  h2,
  cargando,
  cargarEn,
  alerta,
  vacio,
  oficial,
} from "./ui.js";
import { num } from "./fmt.js";

const nombre = (d) => normal([d.nombre, d.nif, d.ine, d.plataforma, d.dir3].filter(Boolean).join(" "));
const urlBuscar = (texto) => "./explorar?q=" + encodeURIComponent(texto);
const evadir = (q) => /\b(?:[xyz][ .-]?\d|\d{2})[ .-]?\d{3}[ .-]?\d{3}[ .-]?[a-z]\b|@/i.test(q);
const etiqueta = (d) =>
  [
    d.n_placsp && "PLACSP",
    d.n_regcon && "REGCON",
    d.n_bdns && "BDNS",
    d.n_gva && "GVA",
    d.n_cordis && "CORDIS",
    d.n_feder && "FEDER 21–27",
    d.n_emp && "Medios propios",
    (d.n_ayudasestado || d.n_minimis) && "Regímenes de ayuda",
  ]
    .filter(Boolean)
    .join(" · ") || "Directorio";
const siglas = (f) => (/^DIP/.test(f.ine) ? "Diputación" : "Municipio");
const indices = {};
async function crearIndice(tipo) {
  const original = await datos(tipo);
  let filas;
  if (tipo === "eell_entidades") {
    filas = [
      ...original.map((e) => ({ nombre: e.nombre, ine: e.codigo_ine, poblacion: e.poblacion })),
      ...["03", "12", "46"].map((prov, i) => ({
        ine: "DIP" + prov,
        nombre: "Diputación de " + ["Alicante", "Castellón", "Valencia"][i],
      })),
    ];
  } else if (tipo === "organismos") {
    filas = agrupar(
      original,
      (r) => r.organo,
      (v, nombre) => ({
        nombre,
        operaciones: suma(v, "operaciones"),
        fuentes: unicos(v, "fuente").join(" · "),
      }),
    );
  } else filas = original;
  return filas.map((f) => ({ ...f, _texto: nombre(f) })).sort(asc("nombre"));
}
async function consultar(tipo, q, limite) {
  indices[tipo] ??= crearIndice(tipo).catch((error) => {
    delete indices[tipo];
    throw error;
  });
  return coincidencias(await indices[tipo], q, (d) => d._texto, limite);
}

let siguienteBuscador = 0;
export function buscadorGeneral(inicial = "") {
  const entrada = el("input");
  entrada.type = "search";
  entrada.name = "q";
  entrada.maxLength = 110;
  entrada.placeholder = matchMedia("(max-width: 500px)").matches
    ? "Municipio, empresa o NIF"
    : "Municipio, empresa, NIF o expediente";
  entrada.setAttribute("aria-label", "Buscar municipio, entidad jurídica, órgano o expediente");
  entrada.autocomplete = "off";
  entrada.value = inicial;
  const btn = boton("Buscar", null, "boton");
  btn.type = "submit";
  const lupa = el("span", "lupa");
  lupa.setAttribute("aria-hidden", "true");
  const cuadro = div("coincidencias");
  cuadro.hidden = true;
  cuadro.id = "sugerencias-" + ++siguienteBuscador;
  cuadro.setAttribute("role", "region");
  cuadro.setAttribute("aria-label", "Sugerencias de búsqueda");
  cuadro.setAttribute("aria-live", "polite");
  entrada.setAttribute("aria-controls", cuadro.id);
  const form = el("form", "caja-buscar", lupa, entrada, btn);
  form.action = "./explorar";
  form.setAttribute("role", "search");
  const conjunto = div("ogv buscador-general", form, cuadro);
  let fila = -1,
    secuencia = 0,
    espera;
  const cerrar = () => {
    cuadro.hidden = true;
    fila = -1;
    secuencia++;
  };
  const actualizar = async () => {
    const peticion = ++secuencia;
    const valor = entrada.value.trim();
    if (normal(valor).length < 2) return cerrar();
    const mostrar = (...hijos) => {
      if (peticion !== secuencia || valor !== entrada.value.trim() || document.activeElement !== entrada)
        return;
      cuadro.replaceChildren(...hijos);
      cuadro.hidden = false;
    };
    if (evadir(valor)) {
      mostrar(
        alerta("Usa el nombre o NIF de una persona jurídica. Se omiten los identificadores personales."),
      );
      return;
    }
    const link = enlace(urlBuscar(valor), "Ver todos los resultados →", "resultado-todos");
    mostrar(cargando("Buscando en el portal…"), link);
    try {
      const [locales, personas, organos, perfiles] = await Promise.all([
        consultar("eell_entidades", valor, 3),
        consultar("directorio", valor, 4),
        consultar("organismos", valor, 2),
        consultar("compradores", valor, 2),
      ]);
      const item = (url, titulo, texto) =>
        enlace(url, div("", fuerte(titulo), leve(texto)), "resultado-breve");
      const filas = [
        ...locales.map((d) => item("./entidad?ine=" + d.ine, d.nombre, siglas(d))),
        ...personas.map((d) => item("./explorar?nif=" + d.nif, d.nombre, d.nif + " · " + etiqueta(d))),
        ...organos.map((d) =>
          item("./explorar?organo=" + encodeURIComponent(d.nombre), d.nombre, "Órgano · " + d.fuentes),
        ),
      ];
      if (parteRef(valor) != null && parteNif(valor.toUpperCase()) == null)
        filas.unshift(item(urlBuscar(valor), valor, "Consultar referencia exacta"));
      const sugeridos = perfiles.map((d) =>
        item(urlPerfil(d.plataforma), d.nombre, "Perfil " + d.plataforma + (d.dir3 ? " · " + d.dir3 : "")),
      );
      const codigo = perfiles.some((d) => [d.plataforma, d.dir3].includes(valor.toUpperCase()));
      filas.splice(codigo ? 0 : 4, 0, ...sugeridos);
      mostrar(...filas.slice(0, 6), link);
    } catch {
      mostrar(link);
    }
  };
  entrada.oninput = () => {
    cerrar();
    clearTimeout(espera);
    espera = setTimeout(actualizar, 160);
  };
  entrada.onfocus = (evento) => {
    if (!inicial && !conjunto.contains(evento.relatedTarget)) actualizar();
  };
  conjunto.onfocusout = (ev) => {
    if (!conjunto.contains(ev.relatedTarget))
      setTimeout(() => {
        if (!conjunto.contains(document.activeElement)) cerrar();
      }, 100);
  };
  const opciones = () => [...cuadro.querySelectorAll("a")];
  conjunto.onkeydown = (e) => {
    if (e.key === "Escape") {
      if (!cuadro.hidden) e.preventDefault();
      entrada.focus();
      cerrar();
      clearTimeout(espera);
      return;
    }
    if (cuadro.hidden || !["ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    fila = Math.min(opciones().length - 1, Math.max(-1, fila + (e.key === "ArrowUp" ? -1 : 1)));
    if (fila < 0) entrada.focus();
    else opciones()[fila]?.focus();
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    const q = entrada.value.trim();
    if (q.length >= 2 && !evadir(q)) location.assign(urlBuscar(q));
    else {
      entrada.focus();
      actualizar();
    }
  };
  return conjunto;
}

function referencias(filas, repartos) {
  const tipo = (d) =>
    ({
      CORDIS: "Contribución neta",
      FEDER: "Coste subvencionable",
      "FEDER 21–27": d.clase === "Varias comunidades" ? "Coste de todas las comunidades" : "Coste total",
      "FSE+": "Coste total",
      "Consulta previa": "Sin importe",
      Encargo: "Presupuesto sin IVA",
      "Ayuda de Estado": "Ayuda equivalente",
      "De minimis": "Ayuda equivalente",
      BDNS: d.clase === "Convocatoria" ? "Presupuesto convocatoria" : "Concesión",
    })[d.fuente] ?? "Adjudicación sin IVA";
  const vistasUE = { FEDER: "cohesion", "FEDER 21–27": "feder", "FSE+": "fse", CORDIS: "cordis" };
  const enlaceRef = (v, r) =>
    vistasUE[r.fuente]
      ? enlace("./europa?vista=" + vistasUE[r.fuente] + "&codigo=" + encodeURIComponent(v), v)
      : ["Consulta previa", "Encargo"].includes(r.fuente)
        ? r.enlace
          ? oficial(r.enlace, v)
          : v
        : ["Ayuda de Estado", "De minimis"].includes(r.fuente)
          ? enlace(
              "./fondos?vista=regimenes&nif=" +
                r.nif +
                "&tipo=" +
                (r.fuente === "De minimis" ? "minimis" : "ayudasestado"),
              v,
            )
          : r.fuente === "BDNS"
            ? div(
                "",
                r.clase === "Convocatoria" ? null : v,
                convocatoria(r.clase === "Convocatoria" ? v : r.clase),
              )
            : contrato(r.enlace, v);
  return [
    h2("Expedientes y convocatorias"),
    leve(
      "Coincidencia exacta al omitir espacios y signos. Una referencia puede repetirse en varios órganos. Las cantidades de fuentes distintas pueden corresponder a la misma operación.",
    ),
    tabla(
      filas.map((f) => ({ ...f, tipo: tipo(f) })),
      [
        [
          "referencia",
          "Referencia",
          (v, r) => {
            const lote = r.fuente === "REGCON" && repartos.get(r.clase);
            const origen = enlaceRef(v, r);
            if (!lote) return origen;
            return div(
              "",
              origen,
              leve(enlace(urlReparto(lote.registro, lote.anio), "Ver reparto · " + lote.registro + " →")),
            );
          },
        ],
        ["fuente", "Registro"],
        ["tipo", "Medida"],
        ["clase", "Estado o código"],
        ["organo", "Órgano o proyecto", null, "ancha"],
        ["fecha", "Fecha", dia, "derecha"],
        ["importe", "Euros", dinero, "derecha"],
        ["nif", "Receptor", (v) => receptor(v)],
      ],
      {
        nombre: "Referencias exactas",
        mensaje: "No figura una referencia exacta en los índices publicados.",
        buscar: false,
      },
    ),
  ];
}

export async function resultados(q) {
  if (q.length < 2) return vacio("Escribe al menos dos caracteres.");
  if (evadir(q))
    return alerta("El buscador se limita a entidades jurídicas y registros públicos sin datos personales.");
  const codigoDana = normal(q).replaceAll(" ", "").toUpperCase();
  const [mun, pj, org, ref, conv, perfiles, dana, reparto, decisiones, caja, programas] = await Promise.all([
    consultar("eell_entidades", q),
    consultar("directorio", q),
    consultar("organismos", q),
    parteRef(q) != null && parteNif(q.toUpperCase()) == null ? porReferencia(q) : [],
    /^\d+$/.test(q)
      ? datos("convocatorias_gva").then((f) => f.filter((d) => d.codigo === q || d.bdns === q))
      : [],
    consultar("compradores", q),
    /^(?:SB\d+|\d{6,}|P\d{7}[A-Z0-9])$/.test(codigoDana)
      ? datos("dana_estado").then((f) => f.filter((d) => [d.registro, d.bdns, d.nif].includes(codigoDana)))
      : [],
    /^\d{4}-\d+$/.test(q)
      ? datos("regcon_repartos").then((filas) => filas.find((d) => d.registro === q))
      : null,
    datos("recursos").then((filas) =>
      filas.filter((f) =>
        [f.referencia, f.expediente, f.recurso, f.resolucion].some((v) => v && normal(v) === normal(q)),
      ),
    ),
    datos("caja_expedientes").then((filas) =>
      filas.filter((f) => [f.registro_id, f.expediente, f.nif].some((v) => normal(v) === normal(q))),
    ),
    datos("programa_contraste").then((filas) =>
      filas.filter((f) => [f.nif, f.concesion, f.bdns, f.linea].includes(q.toUpperCase())),
    ),
  ]);
  const r = [h2("Resultados para «" + q + "»")];
  if (decisiones.length)
    r.push(
      el("h3", "", "Recursos de contratación"),
      tablaRecursos(decisiones, true),
      enlace("./contratos#recursos", "Ver alcance de la selección →"),
    );
  if (caja.length)
    r.push(
      el("h3", "", "Apuntes de caja fija con referencia"),
      ...agrupar(caja, "registro_id", (a, id) =>
        enlace(
          "./tesoreria?vista=expedientes&inscripcion=" + encodeURIComponent(id),
          id + " · " + num(a.length) + " apuntes por " + dinero(suma(a, "importe")) + " →",
        ),
      ),
    );
  if (programas.length) {
    const porNif = unicos(programas, "nif"),
      bloques = unicos(programas, "bloque");
    const filtro = new URLSearchParams({ vista: "ayudas" });
    if (porNif.length === 1) filtro.set("nif", porNif[0]);
    if (bloques.length === 1) filtro.set("bloque", bloques[0]);
    r.push(
      el("h3", "", "Servicios sociales"),
      enlace("./sociales?" + filtro, "Consultar contratos programa, concesiones y pagos →"),
    );
  }
  if (reparto)
    r.push(
      el("h3", "", "Inscripción de REGCON · " + reparto.registro),
      div("", reparto.organo, leve(dia(reparto.fecha) + " · " + dinero(reparto.total) + " sin IVA")),
      enlace(urlReparto(reparto.registro, reparto.anio), "Ver reparto · " + reparto.reparto + " →"),
    );
  const verPerfiles = () => r.push(el("h3", "", "Perfiles del contratante"), tablaPerfiles(perfiles));
  const codigo = perfiles.some((d) => [d.plataforma, d.dir3].includes(q.toUpperCase()));
  if (codigo) verPerfiles();
  if (conv.length)
    r.push(
      h2("Convocatorias en GVA Oberta"),
      leve(
        "Se incluyen todas las concesiones publicadas de la convocatoria, también las de personas físicas, solo de forma agregada.",
      ),
      tabla(
        conv,
        [
          ["codigo", "Código GVA"],
          ["bdns", "BDNS", (v) => convocatoria(v)],
          ["organo", "Concedente", null, "ancha"],
          ["finalidad", "Finalidad"],
          ["concesiones", "Concesiones", num, "derecha"],
          ["concedido", "Concedido", dinero, "derecha"],
          ["pagado", "Pago declarado", dinero, "derecha"],
          ["primera", "Desde", dia, "derecha"],
          ["ultima", "Hasta", dia, "derecha"],
        ],
        { nombre: "Convocatoria " + q, buscar: false },
      ),
    );
  if (dana.length) r.push(...resultadosDana(dana));
  if (ref.length) {
    const lotes = ref.some((r) => r.fuente === "REGCON") ? await datos("regcon_repartos") : [];
    r.push(...referencias(ref, new Map(lotes.map((d) => [d.registro, d]))));
  }
  if (mun.length)
    r.push(
      el("h3", "", "Ayuntamientos y diputaciones"),
      tabla(
        mun,
        [
          ["nombre", "Nombre", (v, d) => ficha(d.ine, v)],
          ["ine", "Código"],
          ["poblacion", "Habitantes", num, "derecha"],
        ],
        { nombre: "Administraciones", buscar: false, limite: 5 },
      ),
    );
  if (pj.length)
    r.push(
      el("h3", "", "Empresas, asociaciones y otras entidades"),
      tabla(
        pj,
        [
          ["nombre", "Persona jurídica", (v, d) => receptor(d.nif, v), "ancha"],
          ["nif", "NIF"],
          ["desde", "Desde"],
          ["hasta", "Hasta"],
          ["n_placsp", "PLACSP", num, "derecha"],
          ["n_regcon", "REGCON", num, "derecha"],
          ["n_gva", "GVA", num, "derecha"],
          ["n_bdns", "BDNS", num, "derecha"],
          ["n_emp", "Medios propios", num, "derecha"],
          ["n_ayudasestado", "Ayudas de Estado", num, "derecha"],
          ["n_minimis", "De minimis", num, "derecha"],
          ["n_cordis", "CORDIS", num, "derecha"],
        ],
        { nombre: "Personas jurídicas", buscar: pj.length > 10 },
      ),
      leve(
        "Las columnas muestran el número de registros identificados por fuente. Pulsa en el nombre para consultar los importes.",
      ),
    );
  if (perfiles.length && !codigo) verPerfiles();
  if (org.length)
    r.push(
      el("h3", "", "Órganos que contratan o conceden ayudas"),
      tabla(
        org,
        [
          ["nombre", "Organismo", (v) => enlace("./explorar?organo=" + encodeURIComponent(v), v), "ancha"],
          ["fuentes", "Registros"],
        ],
        { nombre: "Órganos", buscar: org.length > 10, limite: 6 },
      ),
    );
  if (r.length === 1)
    r.push(
      vacio("Sin coincidencias. Prueba con menos palabras o con la referencia completa del expediente."),
    );
  return r;
}

export function explorador(fichaJuridica, fichaOrgano) {
  const id = param("perfil"),
    nif = param("nif")?.trim().toUpperCase(),
    organ = param("organo"),
    q = (param("q") || "").trim().slice(0, 110);
  const contenido = div("resultados-busqueda"),
    raiz = div("ogv", buscadorGeneral(q || nif || organ || id || ""), contenido);
  if (nif && parteNif(nif) != null) cargarEn(contenido, () => fichaJuridica(nif));
  else if (id) cargarEn(contenido, () => perfil(id));
  else if (organ) cargarEn(contenido, () => fichaOrgano(organ));
  else if (q) cargarEn(contenido, () => resultados(q));
  else if (nif) contenido.append(vacio("No se reconoce ese NIF como persona jurídica."));
  else contenido.append(ejemplos());
  return raiz;
}

export function ejemplos() {
  const ejemplos = [
    ["Paterna", "./entidad?ine=46190"],
    ["Universitat de València", "./explorar?nif=Q4618001D"],
    ["Fondo municipal", "./fondos"],
  ];
  return div("ogv ejemplos", el("span", "", "Por ejemplo"), ...ejemplos.map(([t, url]) => enlace(url, t)));
}
