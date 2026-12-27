"""Boletín provincial de Valencia. Búsqueda pública por título en la sección Diputación."""

from __future__ import annotations

import datetime as dt
import json
import re
from urllib.parse import urlencode, urljoin, urlsplit

import httpx
from lxml import etree, html

from ingest.hacienda_eell import DIR3_EELL
from pipeline.periodos import PRIMER_ANIO

BOP = "https://bop.dival.es/bop/"
CONSULTA = '"Fons de Cooperació Municipal"'
INDICE = "bop-valencia-fondo.json"


def extraer(respuesta):
    xml = etree.fromstring(respuesta, parser=etree.XMLParser(resolve_entities=False))
    (fragmento,) = xml.xpath("//update[@id='edictos']/text()")
    pagina = html.fromstring(fragmento)
    contenido = " ".join(pagina.text_content().split())
    filas = pagina.xpath("//div[@class='contenido']")
    if (m := re.search(r"(?:Mostrant del|Mostrando del) \d+ al (\d+) de (\d+)", contenido)) and (
        int(m[2]) > len(filas)
    ):
        return None  # Hay más páginas. Dividir el periodo de consulta.
    if not filas and not re.search(r"trobat resultats|encontrado resultados", contenido):
        raise ValueError("Respuesta sin resultados ni confirmación de consulta")
    anuncios = {}
    for fila in filas:
        texto = " ".join(fila.text_content().split())
        numero = re.search(
            r"(?:registre|registro):\s*(20\d\d/\d+)Data publicació:\s*(\d\d/\d\d/20\d\d)",
            texto,
            re.I,
        )
        (sumario,) = fila.xpath(".//div[@class='sumario']")
        titulo = " ".join(sumario.text_content().split())
        if not numero or not re.search(
            r"Fo(?:ns|ndo) de Cooperaci[óo](?:n)? Municipal", titulo, re.I
        ):
            raise ValueError("Revisar el formato de los anuncios del BOP")
        fecha = dt.datetime.strptime(numero[2], "%d/%m/%Y").date()
        item = {"titulo": titulo, "fecha": fecha.isoformat()}
        # Las rectificaciones y el original pueden aparecer también como referencias cruzadas.
        if anuncios.setdefault(numero[1], item) != item:
            raise ValueError("Anuncios diferentes con la misma referencia del BOP")
    return anuncios


def buscar(d, desde, hasta):
    pagina = d.pagina(BOP)
    (formulario,) = pagina.xpath("//form[.//*[@id='buscador']]")
    accion = urljoin(BOP, formulario.get("action"))
    if not accion.startswith(BOP) or urlsplit(accion).netloc != urlsplit(BOP).netloc:
        raise ValueError("El formulario del BOP ha cambiado de origen")
    valores = {
        elemento.get("name"): elemento.get("value") or ""
        for elemento in formulario.xpath(".//input[@name][not(@type='checkbox')]|.//select[@name]")
    }
    (seccion,) = formulario.xpath(".//option[.='Diputació' or .='Diputación']")
    valores.update(
        {
            seccion.getparent().get("name"): seccion.get("value"),
            "filtroCalendarioIni_input": desde.strftime("%d/%m/%Y"),
            "filtroCalendarioFin_input": hasta.strftime("%d/%m/%Y"),
            "buscador": CONSULTA,
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": "buscarBtn",
            "javax.faces.partial.execute": "@all",
            "javax.faces.partial.render": "messages boletines3 edictos",
            "buscarBtn": "buscarBtn",
        }
    )
    respuesta = d._pedir(
        accion,
        valores,
        headers={
            "Faces-Request": "partial/ajax",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": BOP,
        },
    )
    respuesta.raise_for_status()
    anuncios = extraer(respuesta.content)
    if anuncios is not None:
        return anuncios
    if desde == hasta:
        raise ValueError("Día con resultados del BOP sin paginar")
    mitad = desde + (hasta - desde) // 2
    return buscar(d, desde, mitad) | buscar(d, mitad + dt.timedelta(days=1), hasta)


def indice(d):
    resultados = buscar(d, dt.date(PRIMER_ANIO, 1, 1), d.hoy)
    if not resultados:
        raise ValueError("Serie del Fondo provincial vacía")
    # No conservar HTML de sesión, formularios ni el identificador de estado de JSF.
    return httpx.Response(
        200,
        request=httpx.Request("GET", BOP),
        content=json.dumps(resultados, sort_keys=True, ensure_ascii=False).encode(),
    )


def nombre(numero):
    if not re.fullmatch(r"20\d\d/\d+", numero):
        raise ValueError("Identificador del BOP inesperado")
    return "bop-fondo-" + numero.replace("/", "_") + ".pdf"


def fondo(d):
    archivo = d.archivo(INDICE, BOP, dias=3, obtener=lambda: indice(d))
    rutas = [archivo, d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14)]
    for numero in sorted(json.loads(archivo.read_bytes())):
        url = BOP + "downloads?" + urlencode({"anuncioNumReg": numero, "lang": "es"})
        rutas.append(d.archivo(nombre(numero), url, dias=90))
    return rutas
