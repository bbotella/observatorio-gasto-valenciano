"""Cotejar localmente una selección de convenios con los documentos originales de la BDNS.

Los textos y las páginas se revisan manualmente. El portal utiliza la selección
sin requerir los ficheros originales, que incluyen otros beneficiarios.
"""

from __future__ import annotations

import json
import re
from datetime import date

import pdfplumber

from analysis.portal.identidad import PATRON_PJ
from ingest.bdns import BASE
from ingest.convenios import DESTINO
from ingest.http import ROOT
from ingest.publicos import coincide, recibo
from ingest.sociales import filas

ORIGEN = ROOT / "data/raw/convenios_bdns"
ARCHIVO = DESTINO / "ayudas.json"


def originales(r):
    c = r["convocatoria"]
    yield f"ficha-{c}", f"{c}.json", f"{BASE}/convocatorias?vpd=GE&numConv={c}"
    yield (
        f"ayudas-{c}",
        f"concesion-{c}.json",
        f"{BASE}/concesiones/busqueda?vpd=GE&numeroConvocatoria={c}&pageSize=600&page=0",
    )
    for campo in ("documento", "adenda"):
        if campo in r:
            n = r[campo]
            yield str(n), f"bdns-{n}.pdf", f"{BASE}/convocatorias/documentos?idDocumento={n}"


def comprobar(d):
    usados = set()
    for r in d["enlaces"]:
        fecha = date.fromisoformat(r["fecha"])
        if "firma" in r:
            firma = date.fromisoformat(r["firma"])
            if (
                firma == fecha
                or firma.year != fecha.year
                or r["tipo"] != "Texto del convenio"
                or not re.fullmatch(r"S\d+", r.get("linea", ""))
                or not r.get("nota")
            ):
                raise ValueError("Se necesita el texto y la línea para justificar fechas distintas")
        if (
            not re.fullmatch(PATRON_PJ, r["nif"])
            or not re.fullmatch(r"SB\d+", r["concesion"])
            or not r["convocatoria"].isdigit()
            or not r["id_gva"].isdigit()
            or r["tipo"] not in ("Texto del convenio", "Ficha presupuestaria")
            or r["centimos"] < 100
            or r["pagina"] < 1
            or r.get("pagina_adenda", 1) < 1
            or ("adenda" in r) != ("pagina_adenda" in r)
        ):
            raise ValueError("Referencia incompleta en el cruce de convenios y ayudas")
        for k, _, url in originales(r):
            if d["documentos"][k]["url"] != url:
                raise ValueError("El enlace de BDNS no corresponde a la convocatoria revisada")
            usados.add(k)
    for campos in (("id",), ("concesion",), ("nif", "convocatoria", "id_gva")):
        if len({tuple(f[k] for k in campos) for f in d["enlaces"]}) != len(d["enlaces"]):
            raise ValueError("Se repite una ficha o concesión")
    if not usados or usados != set(d["documentos"]):
        raise ValueError("Revisar el inventario de documentos de BDNS")


def cotejar(d, origen):
    comprobar(d)
    for r in d["enlaces"]:
        c = r["convocatoria"]
        for k, archivo, url in originales(r):
            p = origen / archivo
            meta = recibo(p)
            doc = d["documentos"][k]
            if (
                not coincide(p, meta)
                or meta["url"] != url
                or meta["sha256"] != doc["sha256"]
                or meta["fecha"] != doc["fecha"]
            ):
                raise ValueError("Ha cambiado un original de la BDNS")
        ficha = json.loads((origen / f"{c}.json").read_bytes())
        if str(ficha["codigoBDNS"]) != c or ficha["organo"]["nivel2"] != "COMUNITAT VALENCIANA":
            raise ValueError("Convocatoria de otra administración")
        (concesion,) = [
            x for x in filas(origen / f"concesion-{c}.json") if x["codConcesion"] == r["concesion"]
        ]
        if (
            str(concesion["numeroConvocatoria"]) != c
            or concesion["nivel2"] != ficha["organo"]["nivel2"]
            or concesion["beneficiario"].split()[0] != r["nif"]
            or concesion["fechaConcesion"][:10] != r["fecha"]
            or round(concesion["importe"] * 100) != r["centimos"]
        ):
            raise ValueError("La concesión no corresponde al convenio")
        for campo, pagina in [("documento", "pagina"), ("adenda", "pagina_adenda")]:
            if campo not in r:
                continue
            n = r[campo]
            p = origen / f"bdns-{n}.pdf"
            (adjunto,) = [a for a in ficha["documentos"] if a["id"] == n]
            with pdfplumber.open(p) as pdf:
                if p.stat().st_size != adjunto["long"] or r[pagina] > len(pdf.pages):
                    raise ValueError("Documento o referencia de página incompleta")
                if campo == "documento" and r.get("linea"):
                    texto = pdf.pages[r[pagina] - 1].extract_text()
                    if not re.search(rf"\b{r['linea']}\b", texto):
                        raise ValueError("La página no contiene la línea de financiación")


if __name__ == "__main__":
    d = json.loads(ARCHIVO.read_bytes())
    cotejar(d, ORIGEN)
    print(len(d["enlaces"]), "convenios verificados con", len(d["documentos"]), "originales")
