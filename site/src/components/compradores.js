import { varios } from "./archivos.js";
import { num } from "./fmt.js";
import { dia, dinero, por, suma, unicos } from "./modelo.js";
import {
  div,
  el,
  h2,
  nota,
  leve,
  alerta,
  oficial,
  indicadores,
  consulta,
  tabla,
  enlace,
  ficha,
  links,
  vacio,
} from "./ui.js";
import { fuente } from "./estado.js";

export const urlPerfil = (id) => "./explorar?perfil=" + encodeURIComponent(id);
const nombrePerfil = (nombre, r) => enlace(urlPerfil(r.plataforma), nombre);
const ambito = "Dependencia valenciana";
const enlaces = (d) =>
  div(
    "",
    fuente(d, "compradores", "placsp"),
    ...(d.fuentes
      .find((f) => f.id === "compradores")
      ?.documentos.map((r) =>
        oficial(
          r.url,
          (r.archivo === "organos.xlsx" ? "Directorio de perfiles" : "Entidades locales en DIR3") +
            " · " +
            dia(r.fecha),
        ),
      ) ?? []),
  );
const reglas = () =>
  leve(
    "Se vincula el ID de plataforma indicado en el expediente. Solo si falta se admite una pareja única de DIR3 y nombre exacto. Se excluyen los NIF contradictorios. Una casilla vacía indica que no se ha podido establecer un vínculo.",
  );
export function tablaPerfiles(v, actividad = false) {
  return tabla(
    v,
    [
      ["nombre", "Perfil del contratante", nombrePerfil, "ancha"],
      ["plataforma", "ID en PLACSP"],
      ["dir3", "DIR3 del perfil"],
      ["nif", "NIF"],
      ["estado", "Estado"],
      ["medio", "Medio propio"],
      ...(actividad
        ? [
            ["expedientes", "Expedientes", num, "derecha"],
            ["por_id", "Por ID", num, "derecha"],
            ["por_dir3", "Por DIR3 y nombre", num, "derecha"],
          ]
        : []),
      ["adm", "Entidad local", (x) => ficha(x)],
      ["oficial", "DIR3 de la entidad"],
      ["nif_oficial", "NIF en DIR3"],
      ["contraste", "Contraste con DIR3"],
    ],
    {
      nombre: "Perfiles del contratante",
      orden: actividad ? ["expedientes", -1] : ["nombre", 1],
      limite: actividad ? 12 : 5,
      buscar: actividad || v.length > 8,
      placeholder: "Buscar un perfil, ID, DIR3 o NIF…",
      extra: [
        ["ambito", "Ámbito"],
        ["dependencia", "Dependencia"],
        ["perimetro", "Criterio"],
        ["corte", "Fecha del catálogo"],
        ["fila", "Fila en el libro"],
      ],
    },
  );
}

function cambios(v) {
  return tabla(
    v,
    [
      ["nombre", "Perfil", nombrePerfil, "ancha"],
      ["plataforma", "ID de plataforma"],
      ["version", "Versión", num],
      ["primera_vista", "Primera observación", dia],
      ["ultima_vista", "Última observación", dia],
      ["vigente", "En el último corte", (x) => (x ? "Sí" : "No")],
      ["estado", "Estado"],
      ["dir3", "DIR3"],
      ["nif", "NIF"],
      ["medio", "Medio propio"],
    ],
    {
      nombre: "Cambios en los perfiles",
      orden: ["primera_vista", -1],
      buscar: v.length > 10,
      extra: [
        ["dependencia", "Dependencia"],
        ["fila", "Fila del libro"],
        ["oficial", "DIR3 de la entidad"],
      ],
    },
  );
}

export async function compradores() {
  const {
    compradores: lista,
    compradores_actividad: actividad,
    compradores_historial: historia,
    estado,
    eell_entidades,
  } = await varios(
    "compradores",
    "compradores_actividad",
    "compradores_historial",
    "estado",
    "eell_entidades",
  );
  const actividadPor = por(actividad, "plataforma");
  const cambiosEn = new Set(historia.filter((d) => !d.vigente).map((d) => d.plataforma));
  const entidades = new Map(eell_entidades.map((d) => [d.codigo_ine, d.nombre]));
  for (const [k, n] of [
    ["03", "Alicante"],
    ["12", "Castellón"],
    ["46", "Valencia"],
  ])
    entidades.set("DIP" + k, "Diputación de " + n);
  const filas = lista.map((f) => {
    const a = actividadPor.get(f.plataforma) ?? [];
    return {
      ...f,
      expedientes: suma(a, "expedientes"),
      por_id: suma(a, "por_id"),
      por_dir3: suma(a, "por_dir3"),
    };
  });
  return div(
    "perfiles-placsp",
    h2("Perfiles del contratante"),
    nota(
      "Directorio de la Plataforma de Contratación a " +
        dia(lista[0].corte) +
        ". Una misma administración puede contratar desde varios perfiles. Cada enlace abre sus identificadores y la actividad anual que se le ha podido asignar.",
    ),
    consulta(
      filas,
      [
        ["perimetro", "Criterio", { obligatorio: true, valor: ambito }],
        [
          "adm",
          "Entidad local",
          { url: "adm", formato: (k) => entidades.get(k) ?? k, todos: "Todas y otros órganos" },
        ],
        ["ambito", "Ámbito"],
        ["estado", "Estado"],
        ["medio", "Medio propio"],
        ["contraste", "Contraste con DIR3"],
      ],
      (v, s) => [
        s.perimetro === ambito
          ? null
          : alerta(
              "Estos perfiles están fuera de la jerarquía valenciana del fichero. Solo se ha identificado el NIF de una entidad local valenciana.",
            ),
        indicadores(
          ["Perfiles", num(v.length)],
          ["Activos", num(v.filter((d) => d.estado === "Activo").length)],
          ["NIF distintos", num(unicos(v, "nif").length)],
          ["Con expedientes", num(v.filter((d) => d.expedientes).length)],
        ),
        reglas(),
        tablaPerfiles(v, true),
      ],
    ),
    leve(
      "El NIF de la entidad permite comparar su DIR3 con el de la unidad que contrata. Si el NIF falta o difiere, solo se enlaza la ficha de la Alcaldía o del Pleno con el DIR3 y la denominación completa de la entidad coincidentes. Se mantiene el NIF original del perfil cuando tiene formato de persona jurídica.",
    ),
    cambiosEn.size
      ? div(
          "",
          el("h3", "", "Cambios observados en el directorio completo"),
          leve("Fechas de las ediciones observadas. Una ausencia en un corte no acredita una baja legal."),
          cambios(historia.filter((d) => cambiosEn.has(d.plataforma))),
        )
      : null,
    enlaces(estado),
  );
}

export async function perfil(id) {
  const {
    compradores_historial: historia,
    compradores_actividad: actividad,
    organismos,
    estado,
  } = await varios("compradores_historial", "compradores_actividad", "organismos", "estado");
  const hitos = historia.filter((r) => r.plataforma === id).sort((a, b) => a.version - b.version);
  const r = hitos.at(-1);
  if (!r) return vacio("No consta ese identificador de perfil de la Plataforma de Contratación.");
  const v = actividad.filter((f) => f.plataforma === id);
  const distinto = suma(v, "otro_nombre");
  const actual = organismos.some((f) => f.organo === r.nombre);
  return [
    h2(r.nombre),
    leve(
      ["Perfil " + id, r.ambito, r.estado, "Medio propio · " + r.medio, r.dependencia]
        .filter(Boolean)
        .join(" · "),
    ),
    !r.vigente
      ? alerta(
          "Última observación el " +
            dia(r.ultima_vista) +
            ". Este perfil ya no figura en el último catálogo.",
        )
      : null,
    r.perimetro !== ambito
      ? alerta("El NIF es el único criterio para incluirlo en el directorio valenciano.")
      : null,
    div(
      "codigos-perfil",
      indicadores(
        ["NIF del perfil", r.nif ?? "—"],
        ["DIR3 del perfil", r.dir3 ?? "—"],
        ["DIR3 de la entidad", r.oficial ?? "—", r.contraste],
        ["Catálogo", dia(r.corte), "Fila " + r.fila],
      ),
    ),
    r.adm && r.nif_oficial !== r.nif
      ? alerta(
          "El NIF de la entidad en DIR3 es " +
            r.nif_oficial +
            ". El enlace municipal se basa en el DIR3 y la denominación. Este criterio solo sirve para navegar entre fichas.",
        )
      : null,
    links(
      ["./local?vista=organos", "Todos los perfiles →"],
      ...(r.adm ? [["./entidad?ine=" + r.adm, "Ficha de la entidad local →"]] : []),
      ...(actual
        ? [
            [
              "./explorar?organo=" + encodeURIComponent(r.nombre),
              "Contratos y ayudas bajo esta denominación →",
            ],
          ]
        : []),
    ),
    actual
      ? leve(
          "La consulta por denominación puede reunir perfiles diferentes. La actividad que sigue se limita a este ID.",
        )
      : null,
    el("h3", "", "Actividad identificada en PLACSP"),
    reglas(),
    v.length
      ? div(
          "",
          indicadores(
            ["Expedientes", num(suma(v, "expedientes"))],
            ["Con ID explícito", num(suma(v, "por_id"))],
            ["Por DIR3 y nombre", num(suma(v, "por_dir3"))],
            ["Con otra denominación", num(distinto)],
          ),
          leve(
            "Los importes son los de adjudicación sin IVA publicados para el expediente completo. Pueden incluir varios adjudicatarios. La fecha es la de referencia del expediente.",
          ),
          tabla(
            v,
            [
              ["anio", "Año"],
              ["expedientes", "Expedientes", num, "derecha"],
              ["menores", "Menores", num, "derecha"],
              ["con_importe", "Con importe", num, "derecha"],
              ["importe", "Adjudicación", dinero, "derecha"],
              ["por_id", "Por ID", num, "derecha"],
              ["por_dir3", "Por DIR3 y nombre", num, "derecha"],
              ["otro_nombre", "Con otro nombre", num, "derecha"],
              ["desde", "Desde", dia],
              ["hasta", "Hasta", dia],
            ],
            { nombre: "Actividad del perfil " + id, orden: ["anio", -1], buscar: false },
          ),
        )
      : vacio("No hay expedientes vinculados a este perfil en el corte actual."),
    el("h3", "", "Historial observado del perfil"),
    leve(
      "El historial comienza en la primera lectura del catálogo por el Observatorio. Las fechas indican cuándo se ha observado cada versión.",
    ),
    cambios(hitos),
    enlaces(estado),
  ];
}
