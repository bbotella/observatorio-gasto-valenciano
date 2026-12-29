// Referencias literales para que Framework publique los ficheros con su hash.
// Cada lectura es diferida. La portada no descarga el histórico de expedientes.
import { FileAttachment } from "observablehq:stdlib";
import { leerParquet } from "./parquet.js";
import { filas } from "./fmt.js";
import { parteNif, parteRef, referencia } from "./modelo.js";

const fuentes = {
  alcaldias: () => leerParquet(FileAttachment("../data/alcaldias.parquet")).then(filas),
  escrutinio: () => leerParquet(FileAttachment("../data/escrutinio.parquet")).then(filas),
  adac: () => leerParquet(FileAttachment("../data/adac.parquet")).then(filas),
  encomiendas: () => leerParquet(FileAttachment("../data/encomiendas.parquet")).then(filas),
  recursos: () => leerParquet(FileAttachment("../data/recursos.parquet")).then(filas),
  caja_expedientes: () => leerParquet(FileAttachment("../data/caja_expedientes.parquet")).then(filas),
  invens: () => leerParquet(FileAttachment("../data/invens.parquet")).then(filas),
  invente: () => leerParquet(FileAttachment("../data/invente.parquet")).then(filas),
  bdgel_invens: () => leerParquet(FileAttachment("../data/bdgel_invens.parquet")).then(filas),
  actividad_entes: () => leerParquet(FileAttachment("../data/actividad_entes.parquet")).then(filas),
  liquidaciones_entidad: () =>
    leerParquet(FileAttachment("../data/liquidaciones_entidad.parquet")).then(filas),
  liquidaciones_capitulos: () =>
    leerParquet(FileAttachment("../data/liquidaciones_capitulos.parquet")).then(filas),
  sociedades_cuentas: () => leerParquet(FileAttachment("../data/sociedades_cuentas.parquet")).then(filas),
  cuentas_municipios: () => leerParquet(FileAttachment("../data/cuentas_municipios.parquet")).then(filas),
  documentos_municipales: () =>
    leerParquet(FileAttachment("../data/documentos_municipales.parquet")).then(filas),
  capitulos_municipales: () =>
    leerParquet(FileAttachment("../data/capitulos_municipales.parquet")).then(filas),
  hacienda_individual: () => leerParquet(FileAttachment("../data/hacienda_individual.parquet")).then(filas),
  programa_anual: () => leerParquet(FileAttachment("../data/programa_anual.parquet")).then(filas),
  programa_documentos: () => leerParquet(FileAttachment("../data/programa_documentos.parquet")).then(filas),
  programa_contraste: () => leerParquet(FileAttachment("../data/programa_contraste.parquet")).then(filas),
  programas_sociales: () => leerParquet(FileAttachment("../data/programas_sociales.parquet")).then(filas),
  sueldos_ley: () => leerParquet(FileAttachment("../data/sueldos_ley.parquet")).then(filas),
  bop_fondo: () => leerParquet(FileAttachment("../data/bop_fondo.parquet")).then(filas),
  bop_anuncios: () => leerParquet(FileAttachment("../data/bop_anuncios.parquet")).then(filas),
  ediciones_fcm: () => leerParquet(FileAttachment("../data/ediciones_fcm.parquet")).then(filas),
  historico_fcm: () => leerParquet(FileAttachment("../data/historico_fcm.parquet")).then(filas),
  compradores: () => leerParquet(FileAttachment("../data/compradores.parquet")).then(filas),
  compradores_actividad: () =>
    leerParquet(FileAttachment("../data/compradores_actividad.parquet")).then(filas),
  compradores_historial: () =>
    leerParquet(FileAttachment("../data/compradores_historial.parquet")).then(filas),
  transferencias_aa: () => leerParquet(FileAttachment("../data/transferencias_aa.parquet")).then(filas),
  revisiones_fcm: () => leerParquet(FileAttachment("../data/revisiones_fcm.parquet")).then(filas),
  seguimiento_fcm: () => leerParquet(FileAttachment("../data/seguimiento_fcm.parquet")).then(filas),
  campanas_alc_contraste: () =>
    leerParquet(FileAttachment("../data/campanas_alc_contraste.parquet")).then(filas),
  acciones_alc: () => leerParquet(FileAttachment("../data/acciones_alc.parquet")).then(filas),
  modelo_contratos_auc: () => leerParquet(FileAttachment("../data/modelo_contratos_auc.parquet")).then(filas),
  modelo_contratos_etiquetas: () =>
    leerParquet(FileAttachment("../data/modelo_contratos_etiquetas.parquet")).then(filas),
  perceptores_mrr: () => leerParquet(FileAttachment("../data/perceptores_mrr.parquet")).then(filas),
  perceptores_detalle: () => leerParquet(FileAttachment("../data/perceptores_detalle.parquet")).then(filas),
  programas_ue: () => leerParquet(FileAttachment("../data/programas_ue.parquet")).then(filas),
  programas_plan: () => leerParquet(FileAttachment("../data/programas_plan.parquet")).then(filas),
  programas_nuts: () => leerParquet(FileAttachment("../data/programas_nuts.parquet")).then(filas),
  cohesion: () => leerParquet(FileAttachment("../data/cohesion.parquet")).then(filas),
  fse_mas: () => leerParquet(FileAttachment("../data/fse_mas.parquet")).then(filas),
  feder_operaciones: () => leerParquet(FileAttachment("../data/feder_operaciones.parquet")).then(filas),
  feder_beneficiarios: () => leerParquet(FileAttachment("../data/feder_beneficiarios.parquet")).then(filas),
  feder_indicadores: () => leerParquet(FileAttachment("../data/feder_indicadores.parquet")).then(filas),
  ue_territorio: () => leerParquet(FileAttachment("../data/ue_territorio.parquet")).then(filas),
  cordis: () => leerParquet(FileAttachment("../data/cordis.parquet")).then(filas),
  cohesion_resumen: () => leerParquet(FileAttachment("../data/cohesion_resumen.parquet")).then(filas),
  dana_estado: () => leerParquet(FileAttachment("../data/dana_estado.parquet")).then(filas),
  dana_proyectos: () => leerParquet(FileAttachment("../data/dana_proyectos.parquet")).then(filas),
  dana_anexos: () => leerParquet(FileAttachment("../data/dana_anexos.parquet")).then(filas),
  infodana: () => leerParquet(FileAttachment("../data/infodana.parquet")).then(filas),
  compras_sanidad: () => leerParquet(FileAttachment("../data/compras_sanidad.parquet")).then(filas),
  compras_contraste: () => leerParquet(FileAttachment("../data/compras_contraste.parquet")).then(filas),
  planes_ayudas: () => leerParquet(FileAttachment("../data/planes_ayudas.parquet")).then(filas),
  planes_documentos: () => leerParquet(FileAttachment("../data/planes_documentos.parquet")).then(filas),
  ayudasestado: () => leerParquet(FileAttachment("../data/ayudasestado.parquet")).then(filas),
  ayudasestado_resumen: () => leerParquet(FileAttachment("../data/ayudasestado_resumen.parquet")).then(filas),
  minimis: () => leerParquet(FileAttachment("../data/minimis.parquet")).then(filas),
  minimis_resumen: () => leerParquet(FileAttachment("../data/minimis_resumen.parquet")).then(filas),
  regimen_contraste: () => leerParquet(FileAttachment("../data/regimen_contraste.parquet")).then(filas),
  torrent: () => leerParquet(FileAttachment("../data/torrent.parquet")).then(filas),
  ligate: () => leerParquet(FileAttachment("../data/ligate.parquet")).then(filas),
  encargos_alicante: () => leerParquet(FileAttachment("../data/encargos_alicante.parquet")).then(filas),
  caja_dip: () => leerParquet(FileAttachment("../data/caja_dip.parquet")).then(filas),
  vlc_ejecucion_gastos: () => leerParquet(FileAttachment("../data/vlc_ejecucion_gastos.parquet")).then(filas),
  vlc_ejecucion_ingresos: () =>
    leerParquet(FileAttachment("../data/vlc_ejecucion_ingresos.parquet")).then(filas),
  vlc_caja_fija: () => leerParquet(FileAttachment("../data/vlc_caja_fija.parquet")).then(filas),
  vlc_nominativas: () => leerParquet(FileAttachment("../data/vlc_nominativas.parquet")).then(filas),
  vlc_pmp: () => leerParquet(FileAttachment("../data/vlc_pmp.parquet")).then(filas),
  deuda_provincial: () => leerParquet(FileAttachment("../data/deuda_provincial.parquet")).then(filas),
  pmp_provincial: () => leerParquet(FileAttachment("../data/pmp_provincial.parquet")).then(filas),
  saldo_provincial: () => leerParquet(FileAttachment("../data/saldo_provincial.parquet")).then(filas),
  contraste_local: () => leerParquet(FileAttachment("../data/contraste_local.parquet")).then(filas),
  nominativas_bdns: () => leerParquet(FileAttachment("../data/nominativas_bdns.parquet")).then(filas),
  encargos_contraste: () => leerParquet(FileAttachment("../data/encargos_contraste.parquet")).then(filas),
  emp: () => leerParquet(FileAttachment("../data/emp.parquet")).then(filas),
  cpm: () => leerParquet(FileAttachment("../data/cpm.parquet")).then(filas),
  emp_resumen: () => leerParquet(FileAttachment("../data/emp_resumen.parquet")).then(filas),
  cpm_resumen: () => leerParquet(FileAttachment("../data/cpm_resumen.parquet")).then(filas),
  resumen: () => FileAttachment("../data/resumen.json").json(),
  estado: () => FileAttachment("../data/estado.json").json(),
  convocatorias_gva: () => leerParquet(FileAttachment("../data/convocatorias_gva.parquet")).then(filas),
  alternancia: () => leerParquet(FileAttachment("../data/alternancia.parquet")).then(filas),
  asociaciones_vinculos: () =>
    leerParquet(FileAttachment("../data/asociaciones_vinculos.parquet")).then(filas),
  caja_centros: () => leerParquet(FileAttachment("../data/caja_centros.parquet")).then(filas),
  caja_concentracion: () => leerParquet(FileAttachment("../data/caja_concentracion.parquet")).then(filas),
  caja_entidades: () => leerParquet(FileAttachment("../data/caja_entidades.parquet")).then(filas),
  caja_mes: () => leerParquet(FileAttachment("../data/caja_mes.parquet")).then(filas),
  caja_repeticiones: () => leerParquet(FileAttachment("../data/caja_repeticiones.parquet")).then(filas),
  calidad_datos: () => leerParquet(FileAttachment("../data/calidad_datos.parquet")).then(filas),
  campanas_alicante: () => leerParquet(FileAttachment("../data/campanas_alicante.parquet")).then(filas),
  campanas_contraste: () => leerParquet(FileAttachment("../data/campanas_contraste.parquet")).then(filas),
  centros_salud: () => leerParquet(FileAttachment("../data/centros_salud.parquet")).then(filas),
  cesel: () => leerParquet(FileAttachment("../data/cesel.parquet")).then(filas),
  compensaciones: () => leerParquet(FileAttachment("../data/compensaciones.parquet")).then(filas),
  control_interno: () => leerParquet(FileAttachment("../data/control_interno.parquet")).then(filas),
  cooperacion: () => leerParquet(FileAttachment("../data/cooperacion.parquet")).then(filas),
  cooperativas: () => leerParquet(FileAttachment("../data/cooperativas.parquet")).then(filas),
  dana_beneficiarios: () => leerParquet(FileAttachment("../data/dana_beneficiarios.parquet")).then(filas),
  dana_contratistas: () => leerParquet(FileAttachment("../data/dana_contratistas.parquet")).then(filas),
  dana_contratos_resumen: () =>
    leerParquet(FileAttachment("../data/dana_contratos_resumen.parquet")).then(filas),
  dependencia: () => leerParquet(FileAttachment("../data/dependencia.parquet")).then(filas),
  deporte_local: () => leerParquet(FileAttachment("../data/deporte_local.parquet")).then(filas),
  deporte_registro: () => leerParquet(FileAttachment("../data/deporte_registro.parquet")).then(filas),
  deuda: () => leerParquet(FileAttachment("../data/deuda.parquet")).then(filas),
  directorio: () => leerParquet(FileAttachment("../data/directorio.parquet")).then(filas),
  docentes_oferta: () => leerParquet(FileAttachment("../data/docentes_oferta.parquet")).then(filas),
  docentes_titulares: () => leerParquet(FileAttachment("../data/docentes_titulares.parquet")).then(filas),
  eell_capitulos: () => leerParquet(FileAttachment("../data/eell_capitulos.parquet")).then(filas),
  eell_entidades: () => leerParquet(FileAttachment("../data/eell_entidades.parquet")).then(filas),
  efecto_cambio_gobierno: () =>
    leerParquet(FileAttachment("../data/efecto_cambio_gobierno.parquet")).then(filas),
  efecto_cambio_gobierno_eventos: () =>
    leerParquet(FileAttachment("../data/efecto_cambio_gobierno_eventos.parquet")).then(filas),
  ejecucion_pagos: () => leerParquet(FileAttachment("../data/ejecucion_pagos.parquet")).then(filas),
  entidad_contratos_anual: () =>
    leerParquet(FileAttachment("../data/entidad_contratos_anual.parquet")).then(filas),
  fcm: () => leerParquet(FileAttachment("../data/fcm.parquet")).then(filas),
  financiacion_convocatorias: () =>
    leerParquet(FileAttachment("../data/financiacion_convocatorias.parquet")).then(filas),
  fraccionamiento_vinculadas: () =>
    leerParquet(FileAttachment("../data/fraccionamiento_vinculadas.parquet")).then(filas),
  gobierno_municipal: () => leerParquet(FileAttachment("../data/gobierno_municipal.parquet")).then(filas),
  impulsa: () => leerParquet(FileAttachment("../data/impulsa.parquet")).then(filas),
  incliva: () => leerParquet(FileAttachment("../data/incliva.parquet")).then(filas),
  ispa: () => leerParquet(FileAttachment("../data/ispa.parquet")).then(filas),
  laborales: () => leerParquet(FileAttachment("../data/laborales.parquet")).then(filas),
  medios_contratos: () => leerParquet(FileAttachment("../data/medios_contratos.parquet")).then(filas),
  medios_receptores: () => leerParquet(FileAttachment("../data/medios_receptores.parquet")).then(filas),
  movimientos_centros: () => leerParquet(FileAttachment("../data/movimientos_centros.parquet")).then(filas),
  movimientos_concentracion: () =>
    leerParquet(FileAttachment("../data/movimientos_concentracion.parquet")).then(filas),
  movimientos_entidades: () =>
    leerParquet(FileAttachment("../data/movimientos_entidades.parquet")).then(filas),
  movimientos_mes: () => leerParquet(FileAttachment("../data/movimientos_mes.parquet")).then(filas),
  municipios_mapa: () => leerParquet(FileAttachment("../data/municipios_mapa.parquet")).then(filas),
  municipios_riesgo: () => leerParquet(FileAttachment("../data/municipios_riesgo.parquet")).then(filas),
  organismos: () => leerParquet(FileAttachment("../data/organismos.parquet")).then(filas),
  partidos_grupos_nif_partido: () =>
    leerParquet(FileAttachment("../data/partidos_grupos_nif_partido.parquet")).then(filas),
  partidos_instrumentales_comunicacion: () =>
    leerParquet(FileAttachment("../data/partidos_instrumentales_comunicacion.parquet")).then(filas),
  partidos_proveedores_cambio_gobierno: () =>
    leerParquet(FileAttachment("../data/partidos_proveedores_cambio_gobierno.parquet")).then(filas),
  partidos_proveedores_contratistas: () =>
    leerParquet(FileAttachment("../data/partidos_proveedores_contratistas.parquet")).then(filas),
  pi_medios: () => leerParquet(FileAttachment("../data/pi_medios.parquet")).then(filas),
  pla_obert: () => leerParquet(FileAttachment("../data/pla_obert.parquet")).then(filas),
  planifica: () => leerParquet(FileAttachment("../data/planifica.parquet")).then(filas),
  planifica_ampliacion: () => leerParquet(FileAttachment("../data/planifica_ampliacion.parquet")).then(filas),
  planifica_contraste: () => leerParquet(FileAttachment("../data/planifica_contraste.parquet")).then(filas),
  planifica_reajustes: () => leerParquet(FileAttachment("../data/planifica_reajustes.parquet")).then(filas),
  plazos_gva: () => leerParquet(FileAttachment("../data/plazos_gva.parquet")).then(filas),
  pmp: () => leerParquet(FileAttachment("../data/pmp.parquet")).then(filas),
  reconstruccion: () => leerParquet(FileAttachment("../data/reconstruccion.parquet")).then(filas),
  regcon_repartos: () => leerParquet(FileAttachment("../data/regcon_repartos.parquet")).then(filas),
  regcon_participantes: () => leerParquet(FileAttachment("../data/regcon_participantes.parquet")).then(filas),
  regcon_placsp_resumen: () =>
    leerParquet(FileAttachment("../data/regcon_placsp_resumen.parquet")).then(filas),
  saldo: () => leerParquet(FileAttachment("../data/saldo.parquet")).then(filas),
  sanidad_feder: () => leerParquet(FileAttachment("../data/sanidad_feder.parquet")).then(filas),
  sara_ted_resumen: () => leerParquet(FileAttachment("../data/sara_ted_resumen.parquet")).then(filas),
  sectores: () => leerParquet(FileAttachment("../data/sectores.parquet")).then(filas),
  sectores_pagos: () => leerParquet(FileAttachment("../data/sectores_pagos.parquet")).then(filas),
  sectores_terceros: () => leerParquet(FileAttachment("../data/sectores_terceros.parquet")).then(filas),
  subv_dana: () => leerParquet(FileAttachment("../data/subv_dana.parquet")).then(filas),
  validacion_contratos_muestra: () =>
    leerParquet(FileAttachment("../data/validacion_contratos_muestra.parquet")).then(filas),
  validacion_contratos_indicadores: () =>
    leerParquet(FileAttachment("../data/validacion_contratos_indicadores.parquet")).then(filas),
  validacion_prediccion: () =>
    leerParquet(FileAttachment("../data/validacion_prediccion.parquet")).then(filas),
};
const mem = new Map();
export function datos(k) {
  if (!Object.hasOwn(fuentes, k)) throw new Error("Conjunto no definido " + k);
  if (!mem.has(k))
    mem.set(
      k,
      fuentes[k]().catch((error) => {
        mem.delete(k);
        throw error;
      }),
    );
  return mem.get(k);
}
export function varios(...claves) {
  return Promise.all(claves.map(datos)).then((v) => Object.fromEntries(claves.map((k, i) => [k, v[i]])));
}
const fichas = [
  () => leerParquet(FileAttachment("../data/ficha_00.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_01.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_02.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_03.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_04.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_05.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_06.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_07.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_08.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_09.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_10.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_11.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_12.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_13.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_14.parquet")),
  () => leerParquet(FileAttachment("../data/ficha_15.parquet")),
];
const referencias = [
  () => leerParquet(FileAttachment("../data/referencias_00.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_01.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_02.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_03.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_04.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_05.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_06.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_07.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_08.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_09.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_10.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_11.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_12.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_13.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_14.parquet")),
  () => leerParquet(FileAttachment("../data/referencias_15.parquet")),
];
async function leer(cargar, campo, predicado) {
  if (!cargar) return [];
  const t = await cargar();
  const claves = t.getChild(campo);
  const coincidencias = [];
  for (let i = 0; i < claves.length; i++) if (predicado(claves.get(i))) coincidencias.push(t.get(i));
  return filas(coincidencias);
}
export const porNif = (nif) => leer(fichas[parteNif(nif)], "nif", (x) => x === nif);
export const porReferencia = (ref) => {
  const clave = referencia(ref);
  return clave
    ? leer(referencias[parteRef(ref)], "referencia", (x) => referencia(x) === clave)
    : Promise.resolve([]);
};

// Para las fichas, extraer solo las filas del NIF antes de materializar objetos en JS.
const detalle = {
  sectores: () => leerParquet(FileAttachment("../data/sectores.parquet")),
  caja_entidades: () => leerParquet(FileAttachment("../data/caja_entidades.parquet")),
  movimientos_entidades: () => leerParquet(FileAttachment("../data/movimientos_entidades.parquet")),
  dependencia: () => leerParquet(FileAttachment("../data/dependencia.parquet")),
};
export const porEntidad = (tabla, nif) => leer(detalle[tabla], "nif", (x) => x === nif);
