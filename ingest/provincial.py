"""Anexos publicados por las diputaciones. Conservamos el documento y su edición."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from ingest.publicos import Descargas

DIPCAS = "https://www.dipcas.es/es/subvenciones.html?sc=3"
DIPAL = "https://abierta.diputacionalicante.es/informacion-de-relevancia-juridica/planes-anuales-y-plurianuales/"
MEDIOS = "https://abierta.diputacionalicante.es/"


def impulsa(d: Descargas) -> list:
    resultados = []
    for a in d.pagina(DIPCAS).xpath("//a[@href]"):
        nombre = " ".join(a.text_content().upper().split())
        if not (m := re.search(r"IMPULSA (20\d\d)-(20\d\d)", nombre)):
            continue
        if not re.fullmatch(r"\?f=\d+", a.get("href")):
            continue
        ficha = d.pagina(urljoin(DIPCAS, a.get("href")))
        for enlace in ficha.xpath("//a[@href]"):
            href = enlace.get("href")
            if (
                enlace.text_content().strip() == "Bases"
                and urlsplit(href).hostname == "bop.dipcas.es"
            ):
                resultados.append(d.archivo(f"impulsa-{m[1]}-{m[2]}.pdf", href, dias=30))
    return resultados


def planifica(d: Descargas) -> list:
    # El BOP de aprobación definitiva y el anuncio previo no son dos asignaciones.
    resultados = []
    for a in d.pagina(DIPAL).xpath("//a[@href]"):
        nombre = " ".join(a.text_content().split())
        href = a.get("href")
        if urlsplit(href).hostname != "abierta.diputacionalicante.es":
            continue
        if not re.search("Planifica", nombre, re.I) or "reajuste" not in nombre.lower():
            continue
        if not (m := re.search(r"RP-(\d+)-", href)):
            continue
        resultados.append(d.archivo(f"planifica-{m[1]}.pdf", href, dias=90))
    return resultados
