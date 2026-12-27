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


def resoluciones(path):
    datos = json.loads(path.read_bytes())
    if datos.get("totalPages", 1) > 1 or len(datos["content"]) != datos["totalElements"]:
        raise ValueError("Índice de resoluciones del DOGV incompleto")
    for r in datos["content"]:
        titulo = r["titulo"].strip().lower()
        if titulo.startswith(("resolución", "corrección")) and "asignación" in titulo:
            yield r


# Anexos anteriores a la serie mensual de GVA. La signatura identifica una
# edición concreta, el ID del documento permite verificar la copia de la BDNS.
PREVIOS = {
    "2021/3107": (
        "554997",
        543036,
        "6d3e9c2c82e6a05037418b1a1964d6b899218504b5a66fe8af9d767cd7f31560",
    ),
}


def diario(d: Descargas) -> list:
    """Incluye líneas y ejercicios no representados en el índice de ayudas."""
    from legal.dogv import API
    from pipeline.periodos import PRIMER_ANIO as primero

    url = f"{API}/dogv/search?lang=es_es&page=0&size=200&sort="
    parametros = {
        "texto": "fondo de cooperación municipal",
        "soloTitulo": True,
        "tiposDocumentosId": None,
        "fechaInicioPublicacion": f"01-01-{primero}",
        "fechaFinPublicacion": d.hoy.strftime("%d-%m-%Y"),
        "isPortalLegislativo": False,
    }
    indice = d.archivo(
        "indice-asignaciones.json", url, obtener=lambda: d.sesion.post(url, json=parametros)
    )
    rutas = [indice, d.archivo("dir3-eell.xlsx", DIR3_EELL, dias=14)]
    for fila in resoluciones(indice):
        k = int(fila["id"])
        rutas.append(
            d.archivo(f"dogv-fondo-{k}.json", f"{API}/disposicion/{k}?lang=es_es", dias=30)
        )
        if anexo := PREVIOS.get(fila["codigoInsercion"]):
            codigo, documento, _ = anexo
            rutas.append(
                d.archivo(
                    f"legado-fondo-{codigo}.pdf",
                    f"{BASE}/convocatorias/documentos?idDocumento={documento}",
                    dias=90,
                )
            )
    if len(rutas) <= 2:
        raise ValueError("El DOGV no devuelve resoluciones del fondo")
    return rutas
