"""Directorios públicos, indicadores de plazo y líneas sectoriales."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from ingest.publicos import GVA, Descargas, recursos_gva

CATALOGOS = {
    "deporte": "ed6c9204-9157-412f-a879-57a8764b1803",
    "docentes": "68eb1d94-76d3-4305-8507-e1aab7717d0e",
    "asociaciones": "04a4e507-4e3e-4f18-a72c-f8dde9df3a65",
    "laborales": "43baf381-a25d-473d-91e5-9608b2fd558c",
    "cooperativas": "54204c3a-2fec-443f-85c6-3f2c88c4c1a8",
    "incliva": "e9774070-eb03-4d58-8847-cb56ae76263e",
    "pmp_proveedores": "hac-pmp-proveedores",
    "pmp_ayudas": "eco-pmp-subvenciones",
    "cooperacion": "571a4f3d-abfa-4af4-9d4e-2bbe9892688e",
}
SALUD = (
    "https://terramapas.icv.gva.es/15_SistemaValencianoSalud?request=GetFeature"
    "&service=WFS&version=2.0.0&typename=CentrosSanitarios.CentrosSalud&outputformat=csv"
)
FEDER = "https://www.san.gva.es/documents/d/fons-feder/lista-operaciones-sanidad"
PUBLICIDAD = (
    "https://abierta.diputacionalicante.es/informacion-economica-presupuestaria-y-estadistica/"
    "coste-de-las-campanas-de-publicidad-y-promocion-institucional/"
)


def _edicion(url):
    m = re.search(r"_(20\d\d)[_-]?(\d\d)?(?:\d\d)?\.csv$", url)
    return int(m[1] + (m[2] or "00")) if m else 0


def descargar_catalogo(d: Descargas, nombre):
    pagina = d.pagina(GVA + CATALOGOS[nombre])
    recursos = recursos_gva(pagina)
    urls = [url for url in recursos if url.endswith(".csv")]
    if nombre == "incliva":
        urls = [url for url in urls if "proyectos_incliva" in url.lower()]
    if not urls:
        raise ValueError(f"No se localiza el CSV de {nombre}")
    if nombre == "pmp_proveedores":
        return [
            d.archivo(
                "proveedores-" + url.split("/resource/")[1].split("/")[0] + ".csv", url, dias=7
            )
            for url in urls
        ]

    def comprobar(path):
        if nombre == "incliva":
            with path.open(encoding="utf-8-sig") as f:
                columnas = f.readline().strip().split(";")
            if not {"Presupuesto Total", "Tipo de Proyecto", "Código del Grupo"} <= set(columnas):
                raise ValueError("El recurso de INCLIVA no contiene proyectos")

    return [d.archivo(nombre + ".csv", max(urls, key=_edicion), dias=7, validar=comprobar)]


def publicidad(d: Descargas):
    rutas = []
    for a in d.pagina(PUBLICIDAD).xpath("//a[@href]"):
        href = a.get("href")
        if urlsplit(href).hostname != "abierta.diputacionalicante.es":
            continue
        if not href.lower().endswith(".xlsx"):
            continue
        archivo = href.split("/")[-1]
        if not re.search(r"publicidad", archivo, re.I):
            continue
        if not re.search(r"desglosado|CAS|incluyendo-presidencia", archivo, re.I):
            continue
        rutas.append(d.archivo("campanas-" + archivo, href, dias=30))
    return rutas


COMPRAS = "https://www.san.gva.es/es/web/compra-centralitzada-sanitaria/"


def compras(d):
    return [
        d.archivo("san-compras.html", COMPRAS + "contractes-en-execucio"),
        d.archivo("san-pub.html", COMPRAS + "contractes-publicats"),
    ]
