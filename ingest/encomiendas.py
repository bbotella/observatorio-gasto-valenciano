"""Importa las páginas guardadas del listado de encomiendas del Registro de Convenios."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

from lxml import html

from ingest.http import ROOT

BRUTOS = ROOT / "data/raw/manual/gvaoberta"
DESTINO = ROOT / "data/semillas/encomiendas.json"
REGISTRO = "https://gvaoberta.gva.es/es/convenios"
RESULTADOS = re.compile(r"Resultados de la búsqueda: del (\d+) al (\d+) de un total de (\d+)")


def texto(nodo):
    return " ".join(nodo.text_content().split())


def centimos(importe):
    if not re.fullmatch(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}", importe):
        raise ValueError("Importe no reconocido en el registro")
    return int(importe.replace(".", "").replace(",", ""))


def entrada(enlace):
    ficha = re.fullmatch(r"\?verDetalle=(\d+D?)", enlace.get("href"))
    campos = [texto(campo) for campo in enlace.getparent().xpath("./div")]
    valores = dict(c.split(": ", 1) for c in campos[1:])
    if (
        not ficha
        or len(valores) != len(campos) - 1
        or not {"Fecha de la firma", "Importe total en €"}
        <= valores.keys()
        <= {"Conselleria/Organismo", "Entidad externa", "Fecha de la firma", "Importe total en €"}
    ):
        raise ValueError("Campos no reconocidos en el Registro de Convenios")
    firma = valores["Fecha de la firma"]
    return dict(
        id=ficha[1],
        titulo=texto(enlace),
        tipo=campos[0],
        organo=valores.get("Conselleria/Organismo"),
        entidad=valores.get("Entidad externa"),
        fecha=dt.datetime.strptime(firma, "%d/%m/%Y").date().isoformat(),
        centimos=centimos(valores["Importe total en €"]),
    )


def parametros(url):
    u = urlsplit(url)
    q = parse_qs(u.query)
    if (
        u.scheme != "https"
        or u.netloc != "gvaoberta.gva.es"
        or u.path != "/es/convenios"
        or u.fragment
        or q.get("mostrarEncomiendas") != ["true"]
        or set(q)
        - {"mostrarEncomiendas", "ejercicioDesde", "ejercicioHasta", "tamanyoPagina", "pagina"}
        or any(len(v) != 1 for v in q.values())
    ):
        raise ValueError("Filtros o procedencia de las encomiendas no reconocidos")
    return int(q["ejercicioDesde"][0]), int(q["ejercicioHasta"][0])


def pagina(archivo):
    bruto = archivo.read_bytes()
    raiz = html.fromstring(bruto, parser=html.HTMLParser(encoding="UTF-8"))
    (url,) = raiz.xpath('//link[@hreflang="es-ES"]/@href')
    a, b = parametros(url)
    if not raiz.xpath('//input[contains(@name,"mostrarEncomiendas") and @checked]'):
        raise ValueError("No figura seleccionado el filtro de encomiendas")
    for campo, valor in [("ejercicioDesde", a), ("ejercicioHasta", b)]:
        if raiz.xpath(f'//select[contains(@name,"{campo}")]/option[@selected]/@value') != [
            str(valor)
        ]:
            raise ValueError("El ejercicio de la búsqueda difiere del seleccionado")
    (limites,) = RESULTADOS.findall(texto(raiz))
    primero, ultimo, total = map(int, limites)
    filas = [entrada(e) for e in raiz.xpath('//a[contains(@href,"verDetalle=")]')]
    if len(filas) != ultimo - primero + 1 or not 1 <= primero <= ultimo <= total:
        raise ValueError("Página incompleta de encomiendas")
    return dict(
        url=url,
        sha256=hashlib.sha256(bruto).hexdigest(),
        primero=primero,
        ultimo=ultimo,
        total=total,
        filas=filas,
    )


def comprobar(datos):
    consulta = dt.date.fromisoformat(datos["consulta"])
    paginas = datos["paginas"]
    a, b = parametros(paginas[0]["url"])
    total = paginas[0]["total"]
    ids = set()
    for p in paginas:
        if (
            parametros(p["url"]) != (a, b)
            or not a <= b <= consulta.year
            or p["total"] != total
            or p["primero"] != len(ids) + 1
            or p["ultimo"] != len(ids) + len(p["filas"])
        ):
            raise ValueError("Paginación o ejercicios incompatibles en las encomiendas")
        for r in p["filas"]:
            fecha = dt.date.fromisoformat(r["fecha"])
            if (
                r["id"] in ids
                or not re.fullmatch(r"\d+D?", r["id"])
                or not a <= fecha.year <= b
                or fecha > consulta
                or not isinstance(r["centimos"], int)
                or r["centimos"] < 0
                or not all(r[k] for k in ("tipo", "organo", "entidad", "titulo"))
            ):
                raise ValueError("Ficha incompleta, repetida o fuera del periodo")
            ids.add(r["id"])
    if not ids or len(ids) != total:
        raise ValueError("Faltan páginas de encomiendas")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fecha", required=True, type=dt.date.fromisoformat)
    fecha = parser.parse_args().fecha
    archivos = sorted(BRUTOS.glob("encomiendas*.html"))
    if not archivos:
        parser.error(f"Falta el listado en {BRUTOS}")
    datos = dict(
        consulta=fecha.isoformat(),
        paginas=sorted(map(pagina, archivos), key=lambda p: p["primero"]),
    )
    comprobar(datos)
    DESTINO.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{datos['paginas'][0]['total']} encomiendas en {DESTINO}")


if __name__ == "__main__":
    main()
