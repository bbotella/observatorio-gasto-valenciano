"""Catálogo de series públicas. Cada grupo se valida y se renueva de forma independiente."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlencode

from analysis.portal import (
    alcaldias,
    campanas,
    canales,
    cartografia,
    compradores,
    compras,
    convenios,
    cuentas,
    dana_estado,
    europa,
    feder,
    finanzas,
    fisabio,
    fondo_provincial,
    fondos,
    inventarios,
    perceptores_mrr,
    perfiles,
    planes,
    presidencia,
    programas,
    regimenes,
    registros,
    resoluciones,
    retribuciones,
    servicios,
    sociales,
    tesoreria,
    valencia,
)
from analysis.portal.comun import DATA
from ingest import (
    altos_cargos,
    bop_valencia,
    electoral,
    gva_oberta,
    municipal,
    provincial,
    sectores,
    territorio,
)
from ingest import canales as feeds
from ingest import cuentas_locales as censos
from ingest import dana_estado as age
from ingest import europa as eu
from ingest import fisabio as fundacion
from ingest import fondos as ayudas
from ingest import perceptores_mrr as mrr
from ingest import presidencia as boe
from ingest import regimenes as snpsap
from ingest import sociales as financiacion_social
from ingest import tesoreria as pagos
from ingest.publicos import GVA, Descargas, coincide, recibo


@dataclass(frozen=True)
class Fuente:
    id: str
    nombre: str
    organismo: str
    url: str
    patrones: str
    descargar: Callable
    transformar: Callable

    def archivos(self, d: Descargas, local=False):
        if local:
            rutas = sorted(
                p for patron in self.patrones.split() for p in d.base.glob(patron) if recibo(p)
            )
            if any(not coincide(p, recibo(p)) for p in rutas):
                raise ValueError(f"No coincide la huella de un fichero de {self.id}")
        else:
            rutas = self.descargar(d)
        if not rutas or len(set(rutas)) != len(rutas):
            raise ValueError(f"Faltan archivos o están repetidos en {self.id}")
        return rutas

    def procesar(self, rutas):
        res = self.transformar(rutas)
        return res if isinstance(res, dict) else {self.id: res}


def catalogo(mun, pob, nombres, con=None, *, base=DATA, previo=None):
    def local(codigo, titulo, patrones, fn):
        return Fuente(
            codigo,
            titulo,
            "Hacienda",
            municipal.INDICES[codigo],
            patrones,
            lambda d: municipal.libros(d, codigo),
            fn,
        )

    def gva(codigo, titulo, fn):
        return Fuente(
            codigo,
            titulo,
            "Generalitat",
            GVA + sectores.CATALOGOS[codigo],
            f"{codigo}.csv",
            lambda d: sectores.descargar_catalogo(d, codigo),
            lambda r: fn(r[0]),
        )

    def serie(codigo, titulo, patron):
        caja = codigo == "caja"
        slug = "tes-caja-fija-" if caja else "tes-mov-cont-nostd-"
        return Fuente(
            codigo,
            titulo,
            "Generalitat",
            GVA + "?q=" + slug,
            patron,
            lambda d: pagos.serie(d, codigo),
            lambda r: tesoreria.tesoreria(r, nombres, caja, con),
        )

    def vlc(codigo, titulo, transformar):
        return Fuente(
            "vlc_" + codigo.replace("-", "_"),
            titulo,
            "Ajuntament de València",
            territorio.VALENCIA + territorio.VALENCIANOS[codigo],
            "valencia-" + codigo + ".csv",
            lambda d: [territorio.valencia(d, codigo)],
            lambda r: transformar(r[0]),
        )

    def canal(codigo, titulo):
        return Fuente(
            codigo.lower(),
            titulo,
            "PLACSP",
            feeds.base(codigo) + ".atom",
            codigo + "_*.zip",
            lambda d: feeds.descargas(d, codigo),
            lambda r: canales.preparar(r, codigo),
        )

    def regimen(vista):
        return Fuente(
            vista,
            snpsap.REGIMENES[vista],
            "BDNS",
            snpsap.API + "/" + vista + "/busqueda?vpd=GE&page=0&pageSize=10",
            "org-pes-?.json reg-" + vista + "-*.json",
            lambda d: snpsap.regimen(d, vista),
            lambda r: regimenes.concesiones(r, vista),
        )

    return [
        Fuente(
            "convenios_abiertos",
            "Convenios y partes firmantes · archivo de datos abiertos",
            "Dades Obertes",
            gva_oberta.INDICE_CONVENIOS,
            "gob-convenios-????.csv",
            gva_oberta.archivos_convenios,
            convenios.abiertos,
        ),
        Fuente(
            "fisabio",
            "Convenios de investigación sanitaria · obligaciones económicas",
            "Fundación Fisabio",
            fundacion.INDICE,
            "fisabio-????.libro",
            fundacion.descargar,
            fisabio.libros,
        ),
        Fuente(
            "presidencia",
            "Presidencia de la Generalitat · nombramientos y ceses",
            "Boletín Oficial del Estado",
            "https://www.boe.es/diario_boe/",
            boe.PATRON,
            boe.archivos,
            presidencia.decretos,
        ),
        Fuente(
            "alcaldias",
            "Partido de la alcaldía al inicio de cada legislatura",
            "Institut Cartogràfic Valencià · Argos",
            GVA + "mapa-electoral-municipal-de-la-comunitat-valenciana-"
            "partidos-gobernantes-al-inicio-legislatura",
            "alcaldias-icv.csv",
            lambda d: [
                d.archivo(
                    "alcaldias-icv.csv",
                    electoral.WFS_GOBERNANTE + "?" + urlencode(electoral.PARAMETROS_GOBERNANTE),
                    dias=14,
                )
            ],
            lambda rutas: alcaldias.corporaciones(rutas[0], mun),
        ),
        Fuente(
            "programas_sociales",
            "Contratos programa de servicios sociales · concesiones",
            "BDNS · Generalitat Valenciana",
            financiacion_social.PORTAL,
            "social-T*.json social-conc-*.json social-ficha-*.json",
            financiacion_social.descargar,
            sociales.bdns,
        ),
        Fuente(
            "invens",
            "Entes valencianos y rendición de cuentas · INVENS",
            "Sindicatura de Comptes",
            censos.INVENS,
            "invens.xlsx invens.pdf dir3-eell.xlsx",
            censos.invens,
            lambda rutas: inventarios.invens(rutas, mun),
        ),
        Fuente(
            "invente",
            "Inventario estatal de entes públicos · coincidencias con INVENS",
            "Intervención General de la Administración del Estado",
            censos.INVENTE,
            "invente-?.json",
            censos.invente,
            lambda rutas: inventarios.invente(rutas, base / "invens.parquet"),
        ),
        Fuente(
            "cuentas_locales",
            "Liquidaciones por entidad y cuentas de sociedades",
            "Sindicatura de Comptes",
            censos.CUENTAS,
            "cuentas-eell.zip dir3-eell.xlsx",
            lambda d: censos.cuentas(
                d, (previo or {}).get("cuentas_locales", {}).get("documentos", ())
            ),
            lambda rutas: cuentas.cuentas(rutas, mun),
        ),
        local(
            "saldo",
            "Gastos pendientes · cuenta 413",
            "cuenta413.xlsx",
            lambda r: {
                "saldo": finanzas.saldo(r[0], mun, pob),
                "saldo_provincial": finanzas.saldos(r[0], mun, True),
            },
        ),
        local(
            "deuda",
            "Deuda viva",
            "deuda-????.xlsx deuda-????.xls",
            lambda r: finanzas.deuda(r, mun, pob),
        ),
        local(
            "deuda_provincial",
            "Deuda viva de las diputaciones",
            "deuda_provincial-????.xlsx deuda_provincial-????.xls",
            finanzas.deuda_provincial,
        ),
        Fuente(
            "pmp",
            "Pago a proveedores locales",
            "Hacienda",
            municipal.INDICES["pmp"],
            "pmp-????-??.xlsx",
            municipal.pmp,
            lambda r: finanzas.plazos(r, mun),
        ),
        Fuente(
            "ispa",
            "Retribución de alcaldías",
            "Función Pública",
            municipal.INDICES["ispa"],
            "ispa-*-????.xlsx ispa-*-????.xls",
            municipal.ispa,
            lambda r: finanzas.alcaldias(r, mun),
        ),
        Fuente(
            "sueldos_ley",
            "Altos cargos en las leyes de presupuestos",
            "DOGV",
            "https://dogv.gva.es/es/",
            "ley-retribuciones-*.json",
            altos_cargos.descargar_leyes,
            retribuciones.leyes,
        ),
        Fuente(
            "cesel",
            "Coste efectivo de los servicios locales",
            "Hacienda",
            municipal.INDICES["cesel"],
            "cesel-????.xlsx",
            municipal.cesel,
            lambda r: servicios.servicios(r, mun, pob),
        ),
        Fuente(
            "icv",
            "Geometrías y riesgo de despoblamiento",
            "ICV",
            municipal.INDICES["icv"] + "?service=WFS&version=2.0.0&request=GetCapabilities",
            "icv-beneficiarios.csv icv-despoblamiento.csv",
            municipal.icv,
            lambda r: cartografia.icv(r, mun),
        ),
        local(
            "compensaciones",
            "Compensación de tributos locales · DANA",
            "compensaciones-????.xlsx",
            lambda r: finanzas.compensaciones(r, mun),
        ),
        Fuente(
            "reconstruccion",
            "Reconstrucción municipal · anexo TMD/101",
            "BOE",
            ayudas.OBRAS,
            "reconstruccion.html",
            lambda d: [d.archivo("reconstruccion.html", ayudas.OBRAS, dias=30)],
            lambda r: planes.obras_dana(r[0], mun),
        ),
        Fuente(
            "dana_estado",
            "DANA · concesiones estatales, resoluciones y renuncias",
            "BDNS, ministerios y BOE",
            age.INDICE,
            "dana-age-indice.json dana-age-[0-9]*.json "
            "dana-age-obras.json dana-age-obras.pdf dir3-eell.xlsx dana-boe-2025-21715.pdf "
            + " ".join(f"dana-age-res-{k}.pdf" for k in age.DOCUMENTOS if k != "813044")
            + " "
            + " ".join(f"dana-boe-{k}.html" for k in age.DISPOSICIONES.values()),
            age.descargar,
            lambda r: dana_estado.preparar(r, mun),
        ),
        Fuente(
            "pla_obert",
            "Pla Obert",
            "Diputació de València",
            "https://plaobert.dival.es/",
            "pla-obert.json",
            lambda d: [d.archivo("pla-obert.json", ayudas.PLA)],
            lambda r: planes.pla_obert(r[0], mun),
        ),
        Fuente(
            "impulsa",
            "Plan Impulsa",
            "Diputación de Castellón",
            provincial.DIPCAS,
            "impulsa-????-????.pdf",
            provincial.impulsa,
            lambda r: planes.impulsa(r, mun),
        ),
        Fuente(
            "planifica",
            "Plan Planifica",
            "Diputación de Alicante",
            provincial.DIPAL,
            "planifica-[0-9]*.pdf",
            provincial.planifica,
            lambda r: planes.planifica(r, mun),
        ),
        Fuente(
            "fcm",
            "Fondo de Cooperación Municipal",
            "BDNS · GVA",
            ayudas.FONDO,
            "consulta-fondo.json dir3-eell.xlsx conv-*.json fcm-*.pdf fcm-*.json",
            ayudas.fondo,
            lambda r: fondos.fondo(r[0].parent, mun),
        ),
        Fuente(
            "bop_fondo",
            "Aportaciones al Fondo de Cooperación Municipal",
            "Diputación de Valencia",
            bop_valencia.BOP,
            "bop-valencia-fondo.json bop-fondo-*_*.pdf dir3-eell.xlsx",
            bop_valencia.fondo,
            lambda r: fondo_provincial.fondo(r[0].parent, mun),
        ),
        Fuente(
            "dogv_fcm",
            "Asignaciones del Fondo de Cooperación",
            "DOGV · BDNS",
            "https://dogv.gva.es/es/",
            "indice-asignaciones.json dogv-fondo-*.json legado-fondo-*.pdf dir3-eell.xlsx",
            ayudas.diario,
            lambda r: resoluciones.diario(r[0].parent, mun),
        ),
        Fuente(
            "campanas",
            "Publicidad institucional",
            "Diputación de Alicante",
            sectores.PUBLICIDAD,
            "campanas-[A-Z]*.xlsx",
            sectores.publicidad,
            campanas.campanas,
        ),
        Fuente(
            "campanas_alc",
            "Campañas de comunicación institucional",
            "Ayuntamiento de Alicante",
            territorio.PUBLICIDAD,
            "campana-alc-*.ods",
            territorio.publicidad_alicante,
            campanas.ayuntamiento,
        ),
        Fuente(
            "centros_salud",
            "Centros de salud",
            "ICV",
            sectores.SALUD,
            "gva-centros-salud.csv",
            lambda d: [d.archivo("gva-centros-salud.csv", sectores.SALUD, dias=7)],
            lambda r: registros.salud(r[0], mun),
        ),
        Fuente(
            "sanidad_feder",
            "Operaciones FEDER de Sanidad",
            "Generalitat",
            sectores.FEDER,
            "sanidad-feder.xlsx",
            lambda d: [d.archivo("sanidad-feder.xlsx", sectores.FEDER, dias=7)],
            lambda r: registros.feder(r[0]),
        ),
        gva("incliva", "Proyectos de investigación de INCLIVA", registros.investigacion),
        gva("deporte", "Registro de entidades deportivas", lambda p: registros.deporte(p, mun)),
        gva("docentes", "Centros docentes y titulares", registros.educacion),
        gva("cooperativas", "Registro de cooperativas", registros.economia_social),
        gva("laborales", "Sociedades laborales", registros.economia_social),
        gva("asociaciones", "Asociaciones activas", lambda p: registros.asociaciones(p, nombres)),
        gva(
            "cooperacion",
            "Cooperación y acción humanitaria",
            lambda p: registros.cooperacion(p, nombres),
        ),
        Fuente(
            "plazos_gva",
            "Pago a proveedores y de ayudas",
            "Generalitat",
            GVA + sectores.CATALOGOS["pmp_proveedores"],
            "proveedores-*.csv pmp_ayudas.csv",
            lambda d: (
                sectores.descargar_catalogo(d, "pmp_proveedores")
                + sectores.descargar_catalogo(d, "pmp_ayudas")
            ),
            registros.plazos,
        ),
        serie("caja", "Caja fija", "caja-????.csv"),
        serie(
            "movimientos", "Movimientos de gasto", "movimientos-????-??.zip movimientos-????-??.csv"
        ),
        Fuente(
            "torrent",
            "Menores y formalizados",
            "Ajuntament de Torrent",
            territorio.TORRENT,
            "torrent-formalizados-????.xlsx torrent-menores-????-?.xlsx",
            territorio.torrent,
            perfiles.torrent,
        ),
        Fuente(
            "ligate",
            "Contratos menores · LIGATE",
            "Diputación de Alicante",
            territorio.ALICANTE,
            "ligate-????-*.xlsx",
            territorio.ligate,
            perfiles.ligate,
        ),
        Fuente(
            "encargos_alicante",
            "Encargos a medios propios",
            "Diputación de Alicante",
            territorio.ENCARGOS,
            "medio-propio-????.xlsx",
            territorio.encargos,
            perfiles.encargos,
        ),
        Fuente(
            "caja_dip",
            "Caja fija por áreas",
            "Diputación de Alicante",
            territorio.CAJA,
            "caja-dip-????-?.xlsx",
            territorio.caja,
            perfiles.caja,
        ),
        vlc("ejecucion-gastos", "Ejecución mensual de gastos", valencia.ejecucion),
        vlc(
            "ejecucion-ingresos",
            "Ejecución mensual de ingresos",
            lambda p: valencia.ejecucion(p, False),
        ),
        vlc("caja-fija", "Caja fija por centro", valencia.caja),
        vlc("nominativas", "Subvenciones nominativas", valencia.nominativas),
        vlc("pmp", "Periodo medio de pago", valencia.plazos),
        canal("EMP", "Encargos a medios propios"),
        canal("CPM", "Consultas preliminares de mercado"),
        Fuente(
            "compradores",
            "Perfiles de contratación",
            "PLACSP",
            feeds.FICHA,
            "organos.xlsx dir3-eell.xlsx",
            feeds.perfiles,
            compradores.catalogo,
        ),
        Fuente(
            "planes_ayudas",
            "Planes estratégicos de subvenciones",
            "BDNS",
            snpsap.API + "/planesestrategicos/busqueda?page=0&pageSize=10",
            "agrupa-?.json indice-pes-*.json plan-pes-*.json",
            snpsap.planes,
            lambda r: regimenes.planes(r, mun),
        ),
        regimen("ayudasestado"),
        regimen("minimis"),
        Fuente(
            "infodana",
            "InfoDANA · inversión por entidad",
            "Política Territorial",
            ayudas.INFODANA,
            "infodana-municipios.json infodana-total.json",
            ayudas.infodana,
            lambda r: planes.infodana(r, mun),
        ),
        Fuente(
            "compras_sanidad",
            "Compra centralizada sanitaria",
            "Conselleria de Sanidad",
            sectores.COMPRAS + "contractes-en-execucio",
            "san-compras.html san-pub.html",
            sectores.compras,
            compras.sanitarias,
        ),
        Fuente(
            "cohesion",
            "FEDER y FSE · contraste con Kohesio",
            "Hacienda, Trabajo y Comisión Europea",
            eu.KOHESIO,
            "europa-feder14.xlsx europa-fse14.xlsx europa-kohesio.csv europa-control.csv",
            eu.cohesion,
            lambda r: europa.cohesion(r, mun),
        ),
        Fuente(
            "perceptores_mrr",
            "Plan de Recuperación · 100 mayores perceptores finales de España",
            "Gobierno de España",
            mrr.INDICE,
            "mrr-100-*.xlsx mrr-100-*.xls mrr-100-*.pdf",
            mrr.descargar,
            perceptores_mrr.perceptores,
        ),
        Fuente(
            "programas_ue",
            "FEDER y FSE+ · presupuesto, selección y gasto declarado",
            "Comisión Europea",
            eu.EJECUCION,
            "cohesion-ue-*.json",
            eu.programas,
            programas.programas,
        ),
        Fuente(
            "feder_operaciones",
            "FEDER 2021–2027 · operaciones seleccionadas y beneficiarios",
            "Hacienda",
            eu.INDICE_FEDER,
            "europa-feder21.xlsx",
            lambda d: [d.archivo("europa-feder21.xlsx", eu.FEDER21, dias=7)],
            lambda r: feder.operaciones(r[0]),
        ),
        Fuente(
            "fse_mas",
            "Programa regional FSE+ · operaciones seleccionadas",
            "Trabajo",
            "https://www.mites.gob.es/UAFSE/es/FSE21_27/listado_operaciones/index.htm",
            "europa-fse21.xlsx",
            lambda d: [d.archivo("europa-fse21.xlsx", eu.FSE21, dias=14)],
            lambda r: europa.fse_mas(r[0]),
        ),
        Fuente(
            "ue_territorio",
            "FEDER y FSE · localización de actuaciones",
            "ICV",
            eu.ICV,
            "ue-icv.csv ue-icv.xml icv-despoblamiento.csv",
            eu.capa,
            lambda r: europa.ubicaciones(r, mun),
        ),
        Fuente(
            "cordis",
            "Participaciones en Horizonte 2020 y Horizonte Europa",
            "CORDIS · Comisión Europea",
            eu.CORDIS,
            "cordis-*.zip",
            eu.cordis,
            europa.cordis,
        ),
    ]
