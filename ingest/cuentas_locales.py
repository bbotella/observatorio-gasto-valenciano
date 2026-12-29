"""Cuentas de la Sindicatura de Comptes e inventario estatal INVENTE.

Los libros se descubren en los índices publicados por la Sindicatura. La descarga de
Tableau Public es el libro de la visualización enlazada, con sus extractos Hyper.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import zipfile
from urllib.parse import urljoin

import httpx

from ingest.hacienda_eell import DIR3_EELL
from ingest.publicos import Descargas

SINDIC = "https://www.sindicom.gva.es/"
INVENS = SINDIC + "inventari-dens-subjectes-a-rendicio-de-comptes-invens"
CUENTAS = SINDIC + "detall-i-agregats-de-les-entitats-locals"
INVENTE = "https://www.pap.hacienda.gob.es/invente2/pagDocumentosPublicosDescarga.aspx"
API = "https://www.pap.hacienda.gob.es/Invente2/api/EntidadesSPI?ambito="


def contenido(ruta):
    """Tableau vuelve a empaquetar el libro en cada petición. Conservar ambas huellas."""
    if ruta.name != "cuentas-eell.zip":
        return {}
    with zipfile.ZipFile(ruta) as libro:
        entradas = libro.infolist()
        if (
            not entradas
            or len({i.filename for i in entradas}) != len(entradas)
            or sum(i.file_size for i in entradas) > 1024**3
        ):
            raise ValueError("Contenido inesperado en el libro de cuentas")
        firmas = []
        for i in entradas:
            with libro.open(i) as archivo:
                firmas.append((i.filename, hashlib.file_digest(archivo, "sha256").hexdigest()))
    serie = json.dumps(sorted(firmas), separators=(",", ":")).encode()
    return {"sha256_contenido": hashlib.sha256(serie).hexdigest(), "miembros": len(firmas)}


def enlaces_invens(pagina):
    """El sitio mantiene también enlaces obsoletos. Elegir la pareja del último corte."""
    candidatos = {}
    for href in pagina.xpath("//a/@href"):
        url = urljoin(INVENS, href)
        if not url.startswith(SINDIC) or not re.search("invens", url, re.I):
            continue
        m = re.search(r"/Attachment/(\d{4})/(\d{1,2})/[^/]+\.(xlsx|pdf)$", url, re.I)
        if m and not re.search(r"resolu", url, re.I):
            mes = dt.date(int(m[1]), int(m[2]), 1)
            candidatos.setdefault(mes, {}).setdefault(m[3].lower(), set()).add(url)
    if not candidatos:
        raise ValueError("No se encuentra la edición de INVENS")
    ultimos = candidatos[max(candidatos)]
    if {k: len(v) for k, v in ultimos.items()} != {"xlsx": 1, "pdf": 1}:
        raise ValueError("No hay una pareja inequívoca de libro y PDF de INVENS")
    return {k: next(iter(v)) for k, v in ultimos.items()}


def invens(d: Descargas):
    links = enlaces_invens(d.pagina(INVENS))
    return [
        d.archivo("invens.xlsx", links["xlsx"], dias=5),
        d.archivo("invens.pdf", links["pdf"], dias=5),
        d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14),
    ]


def libro(pagina):
    nombres = {
        x.split("/")[0]
        for x in pagina.xpath('//param[@name="name"]/@value')
        if re.fullmatch(r"[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+", x)
    }
    if len(nombres) != 1:
        raise ValueError("La Sindicatura ha cambiado el enlace a las cuentas locales")
    return f"https://public.tableau.com/workbooks/{nombres.pop()}.twb"


def cuentas(d: Descargas, anteriores=()):
    """Un índice inaccesible no impide comprobar el libro público ya identificado."""
    d.avisos_indice.pop(CUENTAS, None)
    try:
        pagina = d.pagina(CUENTAS)
    except (httpx.TransportError, httpx.HTTPStatusError) as error:
        if isinstance(error, httpx.HTTPStatusError) and error.response.status_code < 500:
            raise
        urls = [
            doc["url"]
            for doc in anteriores
            if doc["archivo"] == "cuentas-eell.zip"
            and re.fullmatch(
                r"https://public\.tableau\.com/workbooks/[a-zA-Z0-9_-]+\.twb", doc["url"]
            )
        ]
        if len(urls) != 1:
            raise
        (url,) = urls
        d.avisos_indice[CUENTAS] = (
            "Se ha validado el último libro enlazado. La Sindicatura no respondió al "
            "comprobar si ha cambiado el enlace."
        )
    else:
        # Si cambia el índice, no suplir una estructura desconocida con una URL anterior.
        url = libro(pagina)
    return [
        d.archivo("cuentas-eell.zip", url, dias=7),
        d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14),
    ]


def invente(d: Descargas):
    return [d.archivo(f"invente-{n}.json", API + str(n), dias=7) for n in range(3)]
