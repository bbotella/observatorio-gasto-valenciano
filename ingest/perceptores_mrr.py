"""Índice semestral de perceptores finales del Plan de Recuperación."""

import datetime as dt
import re
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlsplit

from ingest.publicos import Descargas

INDICE = "https://planderecuperacion.gob.es/ejecucion/lista-de-100-mayores-perceptores"


def ediciones(pagina):
    """La fecha impresa en el índice puede diferir del nombre del fichero."""
    fechas = {}
    for a in pagina.xpath("//a[@href]"):
        url = urljoin(INDICE, a.get("href")).replace(" ", "%20")
        partes = urlsplit(url)
        es_pdf = partes.path.lower().endswith(".pdf") and "pdf" in a.text_content().lower()
        if not es_pdf and not partes.path.lower().endswith((".xlsx", ".xls")):
            continue
        if partes.scheme != "https" or partes.netloc not in {
            "planderecuperacion.gob.es",
            "edicion.planderecuperacion.gob.es",
        }:
            raise ValueError("Enlace de perceptores fuera del portal del Plan")
        texto = a.xpath("ancestor::*[self::p or self::li][1]")
        cortes = re.findall(r"\b\d{1,2}/\d{1,2}/\d{4}\b", texto[0].text_content() if texto else "")
        if len(cortes) != 1:
            raise ValueError("Fecha de publicación ambigua en el índice del Plan")
        fecha = dt.datetime.strptime(cortes[0], "%d/%m/%Y").date()
        # El enlace del editor y el público comparten la ruta de descarga.
        if es_pdf and partes.netloc.startswith("edicion."):
            url = partes._replace(netloc="planderecuperacion.gob.es").geturl()
        if fechas.setdefault((fecha, es_pdf), url) != url:
            raise ValueError("Dos ficheros distintos para el mismo listado MRR")
    if any((fecha, False) not in fechas for fecha, _ in fechas):
        raise ValueError("PDF de perceptores sin libro de cálculo")
    if not fechas or len(set(fechas.values())) != len(fechas):
        raise ValueError("El índice de perceptores MRR está vacío o repite un fichero")
    return dict(sorted(fechas.items()))


def descargar(d: Descargas):
    return [
        d.archivo(
            f"mrr-100-{fecha}{PurePosixPath(urlsplit(url).path).suffix.lower()}", url, dias=14
        )
        for (fecha, _), url in ediciones(d.pagina(INDICE)).items()
    ]
