"""Convocatorias, concesiones y anexos del Fondo de Cooperación Municipal."""

from __future__ import annotations

import json
from urllib.parse import urlencode

from ingest.bdns import BASE
from ingest.gva_subvenciones import PRIMER_ANIO
from ingest.hacienda_eell import DIR3_EELL
from ingest.publicos import Descargas

FONDO = (
    BASE
    + "/convocatorias/busqueda?"
    + urlencode(
        {"vpd": "GE", "page": 0, "pageSize": 300, "descripcion": "Fondo de Cooperación Municipal"}
    )
)
OBRAS = "https://www.boe.es/eli/es/o/2025/01/31/tmd101"
PLA = "https://plaobert.dival.es/wp-json/plaobert/v1/projects-min"


def convocatorias(path):
    respuesta = json.loads(path.read_bytes())
    if not respuesta["last"] or len(respuesta["content"]) != respuesta["totalElements"]:
        raise ValueError("El índice de convocatorias del fondo está incompleto")
    for r in respuesta["content"]:
        if r["nivel2"] == "COMUNITAT VALENCIANA" and int(r["fechaRecepcion"][:4]) >= PRIMER_ANIO:
            yield r


def fondo(d: Descargas) -> list:
    indice = d.archivo("consulta-fondo.json", FONDO)
    rutas = [indice, d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14)]
    for r in convocatorias(indice):
        cod = r["numeroConvocatoria"]
        dias = 2 if int(r["fechaRecepcion"][:4]) >= d.hoy.year - 1 else 28
        ficha = d.archivo(
            f"conv-{cod}.json", f"{BASE}/convocatorias?vpd=GE&numConv={cod}", dias=dias
        )
        rutas.append(ficha)
        docs = json.loads(ficha.read_bytes())["documentos"]
        anexos = [doc for doc in docs if "castellano" in doc["descripcion"].lower()]
        if anexos:
            pdf = max(anexos, key=lambda a: a["datMod"])
            rutas.append(
                d.archivo(
                    f"fcm-{cod}.pdf",
                    f"{BASE}/convocatorias/documentos?idDocumento={pdf['id']}",
                    dias=90,
                )
            )
        rutas.append(
            d.archivo(
                f"fcm-{cod}.json",
                f"{BASE}/concesiones/busqueda?vpd=GE&numeroConvocatoria={cod}&pageSize=600&page=0",
                dias=dias,
            )
        )
    if len(rutas) <= 2:
        raise ValueError("El índice no devuelve convocatorias de la Comunitat")
    return rutas


INFODANA = "https://infodanarecuperacion.es/visor/"
CAPA = "https://infodanarecuperacion.es/arcgis/rest/services/ifDANA/dana_view/FeatureServer/0"


def infodana(d):
    parametros = {
        "where": "1=1",
        "outFields": "*",
        "returnGeometry": "false",
        "orderByFields": "objectid",
        "f": "json",
    }
    return [
        d.archivo("infodana-total.json", CAPA + "/query?where=1%3D1&returnCountOnly=true&f=json"),
        d.archivo("infodana-municipios.json", CAPA + "/query?" + urlencode(parametros)),
    ]
