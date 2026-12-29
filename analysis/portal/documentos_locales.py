"""Edictos, estados municipales y resúmenes de Rendición de Cuentas revisados.

Esta colección documenta faltas concretas del avance de CONPREL. Cada documento
tiene enlace, ejercicio, localizador y huella. Los importes de entrada son céntimos.
"""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import polars as pl

from analysis.portal.comun import unico
from ingest.http import ROOT

BASE = ROOT / "data/semillas/cuentas_locales"
BOP = {"03": "www.dip-alicante.es", "12": "bop.dipcas.es", "46": "bop.dival.es"}
CAMPOS = (
    "inicial",
    "modificaciones",
    "definitivo",
    "compromisos",
    "obligaciones",
    "pagos",
    "pendiente",
    "remanente",
)


def _origen(d, dominios):
    u = urlsplit(d["url"])
    if (
        u.scheme != "https"
        or u.netloc not in dominios
        or not re.fullmatch(r"[a-f0-9]{64}", d["sha256"])
    ):
        raise ValueError("Documento local sin procedencia")
    if any(k not in "123456789" or len(k) != 1 for k in d.get("capitulos", {})):
        raise ValueError("Capítulo desconocido en documento local")
    return {
        "anio": d["anio"],
        "ine": d["ine"],
        "url": d["url"],
        "pagina": d.get("pagina"),
        "huella": d["sha256"],
        "consulta": d.get("consulta"),
    }


def presupuesto(d):
    r = _origen(d, {BOP[d["ine"][:2]]})
    capitulos = d.get("capitulos", {})
    if any(type(x) is not int for x in capitulos.values()):
        raise ValueError("Los créditos del boletín se expresan en céntimos")
    suma = sum(capitulos.values()) if capitulos else None
    total = d.get("total")
    control = None
    if not capitulos:
        control = "Sin cifras"
    elif total != suma:
        control = "Total discrepante"
    if control != d.get("incidencia"):
        raise ValueError("El contraste del edicto no concuerda con su ficha")
    return {
        **r,
        "fase": "Presupuesto",
        "origen": "Boletín provincial",
        "fecha": d["fecha"],
        "inicial": total / 100 if not control else None,
        "publicado": total / 100 if total is not None else None,
        "suma": suma / 100 if suma is not None else None,
        "control": control,
        "nota": d.get("nota"),
        "correccion": d.get("correccion"),
    }, [
        {
            "anio": r["anio"],
            "ine": r["ine"],
            "fase": "Presupuesto",
            "capitulo": c,
            "inicial": v / 100,
            "pagina": r["pagina"],
        }
        for c, v in capitulos.items()
    ]


def liquidacion(d):
    r = _origen(d, {"www.ibi.es", "www.rendiciondecuentas.es"})
    caps = d["capitulos"]
    if not caps or len(d["total"]) != len(CAMPOS):
        raise ValueError("Liquidación incompleta")
    if [sum(v) for v in zip(*caps.values(), strict=True)] != d["total"]:
        raise ValueError("Diferencia entre cierre y capítulos de la liquidación")
    if d["origen"] == "Rendición de Cuentas" and d["resultado_obligaciones"] != d["total"][4]:
        raise ValueError("El resultado presupuestario y las obligaciones no cuadran")
    desglose = []
    for c, valores in caps.items():
        ini, mods, final, _, obl, pago, pend, rem = valores
        if (
            any(type(n) is not int for n in valores)
            or ini + mods != final
            or obl != pago + pend
            or final - obl != rem
        ):
            raise ValueError("Las fases de la liquidación no cuadran")
        desglose.append(
            {
                "anio": r["anio"],
                "ine": r["ine"],
                "fase": "Liquidación",
                "capitulo": c,
                "pagina": d.get("paginas", {}).get(c),
                **{k: v / 100 for k, v in zip(CAMPOS, valores, strict=True)},
            }
        )
    return {
        **r,
        "fase": "Liquidación",
        "origen": d["origen"],
        "fecha": d.get("envio"),
        "nif": d.get("nif"),
        "publicado": d["total"][4] / 100,
        "suma": d["total"][4] / 100,
        **{k: v / 100 for k, v in zip(CAMPOS, d["total"], strict=True)},
    }, desglose


def tramite(d):
    """Un anuncio de exposición o un orden del día no acredita una cifra de cierre."""
    dominios = {
        "Boletín provincial": {BOP[d["ine"][:2]]},
        "Pleno municipal": {"videoactes.lalcudia.com"} if d["ine"] == "46019" else set(),
    }
    if "total" in d or "capitulos" in d or not d.get("nota") or not d.get("nif"):
        raise ValueError("Un trámite de cierre debe estar identificado y carecer de importes")
    return {
        **_origen(d, dominios.get(d["origen"], set())),
        "fase": "Trámite de cierre",
        "control": "Sin cifras",
        "fecha": d["fecha"],
        "origen": d["origen"],
        "nif": d["nif"],
        "nota": d["nota"],
    }, []


def documentos(mapa, base=BASE):
    docs, detalle = [], []
    for nombre, lector in (
        ("presupuestos", presupuesto),
        ("liquidaciones", liquidacion),
        ("tramites", tramite),
    ):
        for d in json.loads((base / (nombre + ".json")).read_bytes()):
            if d["ine"] not in mapa or ("nif" in d and d["nif"] != mapa[d["ine"]]):
                raise ValueError("Ayuntamiento del documento sin identificar")
            info, caps = lector(d)
            docs.append(info)
            detalle.extend(caps)
    return {
        "documentos_municipales": unico(
            pl.DataFrame(docs, infer_schema_length=None), "ine", "anio", "fase"
        ),
        "capitulos_municipales": unico(
            pl.DataFrame(detalle, infer_schema_length=None), "ine", "anio", "fase", "capitulo"
        ),
    }
