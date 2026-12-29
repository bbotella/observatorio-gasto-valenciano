"""Índices públicos de convenios suscritos por Fisabio. Se leen solo los libros anuales."""

from __future__ import annotations

import re
from urllib.parse import urljoin

INDICE = "https://fisabio.san.gva.es/es/fisabio/fisabio-abierta-portal-de-transparencia/cifras/convenios/"
ORIGEN = "https://fisabio.san.gva.es/media/upload/"
INICIO = 2019  # Primer ejercicio con un listado único de convenios.


def enlaces(pagina):
    por_anio = {}
    for a in pagina.xpath("//a[@href]"):
        titulo = " ".join(a.text_content().split())
        m = re.search(r"\bconvenios suscritos en (20\d\d)\b", titulo, re.I)
        if not m or (anio := int(m[1])) < INICIO:
            continue
        url = urljoin(INDICE, a.get("href"))
        if (
            not url.startswith(ORIGEN)
            or not re.fullmatch(r"[^?#]+\.xlsx?", url, re.I)
            or por_anio.setdefault(anio, url) != url
        ):
            raise ValueError("Enlace de Fisabio inesperado o ambiguo")
    if not por_anio or set(por_anio) != set(range(INICIO, max(por_anio) + 1)):
        raise ValueError("Falta algún ejercicio del archivo de Fisabio")
    return por_anio


def descargar(d):
    # La URL y la extensión pueden cambiar con cada publicación del mismo año.
    # Se utiliza un único nombre local por ejercicio, incluso al pasar de XLS a XLSX.
    return [
        d.archivo(f"fisabio-{anio}.libro", url, dias=1 if anio >= d.hoy.year - 1 else 30)
        for anio, url in sorted(enlaces(d.pagina(INDICE)).items())
    ]
