"""Convocatorias oficiales de financiación local de los servicios sociales."""

from __future__ import annotations

import json
from urllib.parse import urlencode

from ingest.bdns import BASE
from ingest.contratos_programa import BLOQUES
from ingest.publicos import Descargas

PORTAL = "https://gvaoberta.gva.es/es/contractes-programa"


def filas(path):
    d = json.loads(path.read_bytes())
    if not d["last"] or d["totalElements"] != len(d["content"]):
        raise ValueError("Respuesta paginada o incompleta de la BDNS")
    return d["content"]


def convocatorias(path):
    linea = path.stem.split("-")[-1]
    result = []
    for f in filas(path):
        if (
            f["nivel2"] == "COMUNITAT VALENCIANA"
            and f["descripcion"].split()[0] == linea
            and "atención" in f["descripcion"].lower()
        ):
            result.append(str(f["numeroConvocatoria"]))
    if not result:
        raise ValueError("Sin convocatoria valenciana para la línea")
    return sorted(result)


def descargar(d: Descargas):
    rutas = []
    for linea in BLOQUES.values():
        indice = d.archivo(
            f"social-{linea}.json",
            BASE
            + "/convocatorias/busqueda?"
            + urlencode({"vpd": "GE", "page": 0, "pageSize": 500, "descripcion": linea}),
            dias=7,
        )
        rutas.append(indice)
        for cod in convocatorias(indice):
            rutas.append(
                d.archivo(
                    f"social-ficha-{cod}.json", f"{BASE}/convocatorias?vpd=GE&numConv={cod}", dias=7
                )
            )
            rutas.append(
                d.archivo(
                    f"social-conc-{cod}.json",
                    f"{BASE}/concesiones/busqueda?vpd=GE&numeroConvocatoria={cod}&pageSize=600&page=0",
                    dias=3,
                )
            )
    return rutas
