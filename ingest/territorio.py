"""Perfiles de Torrent y la Diputación de Alicante y catálogo del Ayuntamiento de València."""

from __future__ import annotations

import re
from urllib.parse import unquote, urljoin, urlsplit

from ingest.publicos import Descargas
from pipeline.periodos import PRIMER_ANIO

TORRENT = "https://torrent.es/perfil-del-contratante/datos/"
DIP = "https://abierta.diputacionalicante.es/informacion-economica-presupuestaria-y-estadistica/"
ALICANTE = DIP + "contratacion/"
ENCARGOS = DIP + "encomiendas-de-gestion/"
CAJA = DIP + "gastos-caja-fija/"
PUBLICIDAD = "https://www.alicante.es/es/contenidos/coste-campanas-publicidad-y-promocion"
VALENCIA = "https://opendata.vlci.valencia.es/dataset/"
VALENCIANOS = {
    "ejecucion-gastos": "0874772f-62d0-4e1d-b42f-133089ec1733",
    "ejecucion-ingresos": "b95f3146-31dc-4d40-b9d5-1273786517e1",
    "nominativas": "904f9107-0d66-43ab-b247-f99c06a30f3f",
    "caja-fija": "cfdc29c3-51ad-4336-b013-90574d97cede",
    "pmp": "931a02d3-876b-468f-a62f-11a7dea39063",
}


def recursos(pagina, base, formato):
    emitidos = set()
    for a in pagina.xpath("//a[@href]"):
        u = urljoin(base, a.get("href"))
        ruta = urlsplit(u)
        if ruta.scheme != "https" or (ruta.hostname or "").removeprefix("www.") != urlsplit(
            base
        ).hostname.removeprefix("www."):
            continue
        if not ruta.path.lower().endswith(formato):
            continue
        t = " ".join(a.text_content().split())
        if (u, t) not in emitidos:
            emitidos.add((u, t))
            yield u, unquote(ruta.path.split("/")[-1]), t


def recursos_torrent(pagina):
    enlaces = {}
    for u, n, t in recursos(pagina, TORRENT, ".xlsx"):
        if m := re.fullmatch(r"Contratos formalizados en (20\d\d)", t, re.I):
            anio = int(m[1])
            prefijo = f"torrent-formalizados-{anio}"
        elif m := re.search(r"^([1-4])\S* +TRIMESTRE\b", t, re.I):
            a = re.search(r"20\d\d", n)
            if not a:
                raise ValueError("Periodo de contrato menor sin identificar")
            anio = int(a[0])
            # El perfil también repite un enlace de otro trimestre. Mandan el
            # nombre del fichero y el contenido del libro, nunca el año del directorio.
            if (tri := re.search(r"([1-4])(?:o)?[- _]?(?:trim|T\b)", n, re.I)) and tri[1] != m[1]:
                continue
            prefijo = f"torrent-menores-{anio}-{m[1]}"
        else:
            continue
        if anio >= PRIMER_ANIO:
            if prefijo in enlaces and u != enlaces[prefijo]:
                raise ValueError("Publicaciones duplicadas en Torrent")
            enlaces[prefijo] = u
    return enlaces


def torrent(d: Descargas):
    return [
        d.archivo(k + ".xlsx", u, dias=14) for k, u in recursos_torrent(d.pagina(TORRENT)).items()
    ]


def liga(pagina):
    enlaces, anuales = {}, set()
    for u, n, t in recursos(pagina, ALICANTE, ".xlsx"):
        if not re.match("Contratos menores ", t, re.I) or "LIGATE" not in t.upper():
            continue
        if not (a := re.search(r"20\d\d", t)) or int(a[0]) < PRIMER_ANIO:
            continue
        anio = int(a[0])
        if "ejercicio" in t.lower() or "31 de diciembre" in t.lower() and "julio" not in n.lower():
            anuales.add(anio)
            periodo = "anual"
        else:
            periodo = re.sub("[^0-9a-z]+", "-", n.lower().split(".")[0])
        enlaces[anio, periodo] = u
    return {
        f"ligate-{a}-{p}": u for (a, p), u in enlaces.items() if p == "anual" or a not in anuales
    }


def ligate(d):
    return [d.archivo(k + ".xlsx", u, dias=14) for k, u in liga(d.pagina(ALICANTE)).items()]


def encargos(d):
    rutas = []
    for u, n, _ in recursos(d.pagina(ENCARGOS), ENCARGOS, ".xlsx"):
        if (m := re.search(r"encarg\w*[-_]prop\w*.*?(20\d\d)", n, re.I)) and int(
            m[1]
        ) >= PRIMER_ANIO:
            rutas.append(d.archivo(f"medio-propio-{m[1]}.xlsx", u, dias=14))
    return rutas


def caja(d):
    rutas = []
    for u, n, t in recursos(d.pagina(CAJA), CAJA, ".xlsx"):
        # Los enlaces vacíos al pie de la tabla son duplicados rotos del editor.
        if not t:
            continue
        if (m := re.search(r"caja[-_]fija[-_]([1-4])(?:T|(?:er)?-Trim-)(20\d\d)", n, re.I)) and int(
            m[2]
        ) >= PRIMER_ANIO:
            rutas.append(d.archivo(f"caja-dip-{m[2]}-{m[1]}.xlsx", u, dias=14))
    return rutas


def valencia(d, nombre):
    indice = VALENCIA + VALENCIANOS[nombre]
    urls = {u for u, n, t in recursos(d.pagina(indice), indice, ".csv") if "/download/" in u}
    if len(urls) != 1:
        raise ValueError("El catálogo municipal ha cambiado la publicación de " + nombre)
    return d.archivo("valencia-" + nombre + ".csv", urls.pop(), dias=3)


def publicidad_alicante(d: Descargas):
    """El título del enlace contiene el trimestre incluso en los nombres como «32024»."""
    enlaces = {}
    for pagina, _, titulo in recursos(d.pagina(PUBLICIDAD), PUBLICIDAD, ""):
        if not (m := re.fullmatch(r"Campañas publicidad institucional año (20\d\d)", titulo, re.I)):
            continue
        anio = int(m[1])
        if anio < PRIMER_ANIO:
            continue
        for url, _, nombre in recursos(d.pagina(pagina), PUBLICIDAD, (".ods", ".xlsx", ".xls")):
            n = re.search(r"([1-4])\S* +trimestre +(20\d\d)", nombre, re.I)
            if not n or int(n[2]) != anio or not urlsplit(url).path.lower().endswith(".ods"):
                raise ValueError("Revisar el trimestre o formato de publicidad municipal")
            k = f"campana-alc-{anio}-{n[1]}.ods"
            if enlaces.setdefault(k, url) != url or url in (
                v for t, v in enlaces.items() if t != k
            ):
                raise ValueError("Dos referencias para un trimestre de publicidad municipal")
    return [d.archivo(k, u, dias=14) for k, u in sorted(enlaces.items())]
