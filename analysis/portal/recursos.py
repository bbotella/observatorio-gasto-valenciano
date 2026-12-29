"""Resoluciones revisadas del TACRC. No se asigna el fallo a una empresa.

La decisión concierne al acto recurrido. Un fallo puede agrupar recursos o
referirse solo a un lote. No se deduce el resultado posterior del procedimiento.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from urllib.parse import urlsplit

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.operaciones import PARTES
from ingest.http import ROOT

BASE = ROOT / "data/semillas/recursos"
FALLOS = {"Desestimación", "Estimación", "Estimación parcial", "Inadmisión", "Desistimiento"}


def leer(base=BASE):
    res = []
    for p in sorted(base.glob("*.json")):
        for d in json.loads(p.read_bytes()):
            u = urlsplit(d["url"])
            if (
                u.scheme != "https"
                or u.netloc != "www.hacienda.gob.es"
                or not u.path.lower().startswith("/tacrc/resoluciones/")
                or not u.path.lower().endswith(".pdf")
                or u.query
                or u.fragment
                or not re.fullmatch(r"[a-f0-9]{64}", d["sha256"])
                or not re.fullmatch(r"\d+/\d{4}", d["resolucion"])
                or not d["expediente"]
                or not d["autoridad"]
                or not d["acto"]
                or d["fallo"] not in FALLOS
                or d["pagina"] < 1
            ):
                raise ValueError("Resolución sin identificación válida")
            anio = int(d["resolucion"][-4:])
            if dt.date.fromisoformat(d["fecha"]).year != anio and not d.get("nota"):
                raise ValueError("El año de la resolución difiere del encabezamiento")
            res.append({"anio": anio, **d})
    datos = pl.DataFrame(res, infer_schema_length=None)
    return unico(unico(datos, "resolucion"), "url")


def enlazar(datos, referencias):
    """Comprobar el trío de órgano, referencia e idEvl revisado en la edición actual.

    Los adjudicatarios y lotes pueden repetir un enlace. Si hay varias
    licitaciones para el mismo par órgano-expediente, no asignar ninguna.
    """
    clave = ["organo", "referencia"]
    revisados = datos.select(clave).drop_nulls().unique()
    ref = (
        referencias.filter(pl.col("fuente") == "PLACSP")
        .select(*clave, "enlace")
        .drop_nulls()
        .join(revisados.lazy(), on=clave, how="semi")
        .unique()
        .filter(pl.len().over(clave) == 1)
        .collect()
    )
    cruce = datos.join(ref, on=clave, how="left", validate="m:1", suffix="_actual")
    return (
        cruce.with_columns(
            pl.when(pl.col("enlace") == pl.col("enlace_actual"))
            .then(pl.col("enlace"))
            .alias("enlace")
        )
        .drop("enlace_actual")
        .sort("anio", "resolucion")
    )


def preparar(base):
    def archivo(i):
        nombre = f"referencias_{i:02d}.parquet"
        return base / nombre if (base / nombre).is_file() else DATA / nombre

    return enlazar(leer(), pl.scan_parquet([archivo(i) for i in range(PARTES)]))
