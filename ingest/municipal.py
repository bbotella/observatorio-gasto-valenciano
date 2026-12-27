"""Series locales publicadas por Hacienda, Función Pública e ICV.

Se recorren los índices del editor, incluidas las opciones de sus formularios.
Un ejercicio nuevo no exige cambiar ni la configuración ni el código.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from lxml import etree

from ingest.publicos import Descargas, enlaces
from pipeline.periodos import PRIMER_ANIO

HACIENDA = "https://www.hacienda.gob.es/es-ES/CDI/Paginas/"
LOCAL = HACIENDA + "SistemasFinanciacionDeuda/InformacionEELLs/"
TELE = "https://serviciostelematicosext.hacienda.gob.es/sgcief/"
INDICES = {
    "saldo": HACIENDA + "InformacionPresupuestaria/InformacionCCLLs/Saldo-cuenta-413.aspx",
    "deuda": LOCAL + "DeudaViva.aspx",
    "deuda_provincial": LOCAL + "DeudaViva.aspx",
    "compensaciones": LOCAL + "SubvencionesCompensacionesEL.aspx",
    "cesel": TELE + "Cesel/Consulta/mapa/ConsultaMapa.aspx",
    "pmp": TELE + "pmp_net/aspx/consulta/consulta.aspx?tipopublicacion=2",
    "ispa": "https://digital.gob.es/funcion-publica/dgfp/espacio-ispa/estadisticas",
    "icv": "https://terramapas.icv.gva.es/17_RiesgoDespoblamiento",
}
MESES = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()


def libros(d: Descargas, nombre: str) -> list:
    base = INDICES[nombre]
    patron = {
        "saldo": r"413.*\.xlsx$",
        "deuda_provincial": r"deuda[-_]viva[-_]dipycab.*\.xlsx?$",
        "deuda": r"deuda[-_]viva[-_]ayuntam.*\.xlsx?$",
        "compensaciones": r"compensac.*tributos.locales.*\.xlsx$",
    }[nombre]
    urls = enlaces(d.pagina(base), base, patron)
    if nombre == "saldo":
        if not urls:
            raise ValueError("No figura el libro de la cuenta 413")
        url = max(urls, key=lambda u: re.findall(r"20\d{6}", u))
        return [d.archivo("cuenta413.xlsx", url, dias=7)]
    resultado = []
    for url in urls:
        if m := re.search(r"/(20\d\d)/", url):
            anio = int(m[1])
            # La pestaña de compensaciones por la DANA de octubre de 2024 comienza en 2025.
            if anio < (2025 if nombre == "compensaciones" else PRIMER_ANIO):
                continue
            dias = 14 if anio >= d.hoy.year - 1 else 180
            resultado.append(d.archivo(f"{nombre}-{anio}.{url.split('.')[-1]}", url, dias=dias))
    return resultado


def _formulario(pagina) -> dict:
    return {i.get("name"): i.get("value", "") for i in pagina.xpath('//input[@type="hidden"]')}


def _ejercicios(pagina, campo):
    select = pagina.xpath(f'//select[contains(@name,"{campo}")]')[0]
    return select.get("name"), {
        int(elem.text.strip()): elem.get("value")
        for elem in select.xpath("./option")
        if elem.text
        and re.fullmatch(r"20\d\d", elem.text.strip())
        and int(elem.text) >= PRIMER_ANIO
    }


def cesel(d: Descargas) -> list:
    url = INDICES["cesel"]
    pag = d.pagina(url)
    select, opciones = _ejercicios(pag, "ddlEntrega")
    resultado = []
    for anio, valor in sorted(opciones.items(), reverse=True):
        prefijo = select.removesuffix("ddlEntrega")
        datos = _formulario(pag) | {
            select: valor,
            prefijo + "hddIdEntrega": valor,
            prefijo + "hddAccionDescargarExcel": "True",
            prefijo + "hddCodComunidad": "17",
        }

        def descargar(form=datos, ejercicio=anio):
            respuesta = d._pedir(url, form)
            respuesta.raise_for_status()
            m = re.search(r"window\.open\('(/SGCIEF/CESEL/[\w/]+\.ashx)'", respuesta.text, re.I)
            if not m:
                raise ValueError("CESEL no ha anunciado su descarga")
            r = d._pedir(urljoin(url, m[1]))
            if f"CESEL_{ejercicio}_17." not in r.headers.get("content-disposition", ""):
                raise ValueError("No corresponde a la comunidad y el año de CESEL solicitados")
            return r

        resultado.append(
            d.archivo(
                f"cesel-{anio}.xlsx",
                url,
                obtener=descargar,
                dias=14 if anio == max(opciones) else 180,
            )
        )
    return resultado


def pmp(d: Descargas) -> list:
    base = INDICES["pmp"]
    pag = d.pagina(base)
    select, opciones = _ejercicios(pag, "lista_ejercicios")
    boton = pag.xpath('//input[contains(@name,"boton_consultar")]')[0]
    marcado = pag.xpath('//select[contains(@name,"lista_ejercicios")]/option[@selected]/@value')
    inicial = marcado[0] if marcado else opciones.get(max(opciones))
    resultado = []
    for anio, valor in sorted(opciones.items(), reverse=True):
        params = _formulario(pag) | {select: valor, boton.get("name"): boton.get("value")}
        if anio > d.hoy.year:
            continue
        p = pag if valor == inicial else d.pagina(base, params)
        for url in enlaces(p, base, r"descarga\.aspx.*fichero=fichero[12]$"):
            q = parse_qs(urlsplit(url).query)
            if int(q["ejercicio"][0]) != anio:
                raise ValueError("PMP ha devuelto otro ejercicio")
            mes = MESES.index(q["periodo"][0].lower()) + 1
            if (anio, mes) > (d.hoy.year, d.hoy.month):
                continue
            dias = 7 if anio >= d.hoy.year - 1 else 120
            resultado.append(d.archivo(f"pmp-{anio}-{mes:02}.xlsx", url, dias=dias))
    return resultado


def ispa(d: Descargas) -> list:
    base = INDICES["ispa"]
    paginas = enlaces(d.pagina(base), base, r"informac_estad_20\d\d/?$")
    resultado = []
    for url in sorted(paginas, reverse=True):
        anio = int(url.rstrip("/")[-4:])
        if anio < PRIMER_ANIO:
            continue
        pag = d.pagina(url)
        for clave, patron in (("alcaldias", "alcaldes"), ("ausentes", "sin.remitir")):
            links = enlaces(pag, url, patron + r".*\.xlsx?(?:\?.*)?$")
            if links:
                ext = urlsplit(links[0]).path.split(".")[-1].lower()
                resultado.append(d.archivo(f"ispa-{clave}-{anio}.{ext}", links[0], dias=90))
    return resultado


def capas(datos: bytes) -> dict[str, list[str]]:
    raiz = etree.fromstring(datos, parser=etree.XMLParser(resolve_entities=False, no_network=True))
    nombres = [
        n.split(":")[-1]
        for n in raiz.xpath("//*[local-name()='FeatureType']/*[local-name()='Name']/text()")
    ]
    return {
        capa: sorted(n for n in nombres if re.fullmatch(capa + r"\.20\d\d", n))
        for capa in ("Beneficiarios", "Despoblamiento")
    }


def icv(d: Descargas) -> list:
    base = INDICES["icv"]
    xml = d.archivo("icv-capas.xml", base + "?service=WFS&version=2.0.0&request=GetCapabilities")
    resultado = []
    for capa, nombres in capas(xml.read_bytes()).items():
        if not nombres:
            raise ValueError("El WFS no anuncia " + capa)
        parametros = {
            "request": "GetFeature",
            "service": "WFS",
            "version": "2.0.0",
            "typename": ",".join(nombres),
            "outputformat": "csv",
        }
        resultado.append(
            d.archivo("icv-" + capa.lower() + ".csv", base + "?" + urlencode(parametros), dias=14)
        )
    return resultado
