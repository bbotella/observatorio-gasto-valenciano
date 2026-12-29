"""Separar el resultado de las urnas de la alcaldía al constituirse la corporación."""

from __future__ import annotations

import json
import re

import polars as pl

from analysis.portal.comun import unico
from ingest import electoral
from ingest.http import ROOT

ACTAS = ROOT / "data/semillas/electoral"
CAMPOS = ("censo", "votantes", "blancos", "validos", "nulos")


def corporaciones(ruta, municipios):
    t = electoral.leer_partido_gobernante(ruta.read_bytes()).filter(
        pl.col("legislatura") >= min(electoral.LEGISLATURAS_CON_RESULTADOS)
    )
    t = t.rename({"cod_ine": "ine", "legislatura": "anio"}).with_columns(
        pl.col("codigo_icv").replace("", None)
    )
    # No presentar un campo nuevo aún vacío como una nueva corporación completa.
    t = t.filter(pl.col("codigo_icv").is_not_null().any().over("anio"))
    if not t.height or t["codigo_icv"].null_count() or set(t["ine"]) != set(municipios):
        raise ValueError("Revisar el censo municipal o la cobertura de las alcaldías")
    if t.height != t["anio"].n_unique() * len(municipios):
        raise ValueError("Se necesita una alcaldía por municipio y elección")
    conocida = pl.col("codigo_icv").is_in(list(electoral.CODIGOS_PARTIDO_ICV))
    return (
        unico(t, "ine", "anio")
        .select(
            "ine",
            "anio",
            "municipio",
            "comarca",
            "provincia",
            "codigo_icv",
            partido=pl.when(conocida).then(pl.col("partido_gobernante")),
            familia=pl.when(conocida).then(pl.col("familia_gobernante")),
            inferido=pl.col("codigo_icv") == "1156",
        )
        .sort("ine", "anio")
    )


def escrutinio(r, docs):
    anio, ine, acta = r["anio"], r["ine"], r["acta"]
    normal = f"{anio}-{ine[:2]}"
    parcial = "pagina_anulada" in r
    if (
        acta != (f"{anio}-par" if parcial else normal)
        or not re.fullmatch(r"(?:03|12|46)\d{3}", ine)
        or r["pagina"] <= 0
        or (parcial and (r["pagina_anulada"] <= 0 or not r.get("nota")))
        or any(type(v) is not int or v < 0 for v in [*r["boe"], *r["gva"]])
        or not r["concejales"]
        or any(type(v) is not int or v <= 0 for v in r["concejales"])
    ):
        raise ValueError("Identificación o cifras del escrutinio no válidas")
    censo, votantes, candidaturas, blancos, validos, nulos = r["boe"]
    boe = [censo, votantes, blancos, validos, nulos]
    gva = r["gva"]
    diferencias = [k for k, a, b in zip(CAMPOS, boe, gva, strict=True) if a != b]
    if (votantes != validos + nulos or blancos > validos or votantes > censo) and not r.get("nota"):
        raise ValueError("Revisar totales del BOE")
    if gva[1] != gva[3] + gva[4] or gva[2] > gva[3] or gva[1] > gva[0]:
        raise ValueError("Revisar totales de Dades Obertes")
    return {
        "anio": anio,
        "ine": ine,
        "denominacion": r["municipio"],
        "pagina": r["pagina"],
        "url": docs[acta]["url"],
        "anulada": docs[normal]["url"] + f"#page={r['pagina_anulada']}" if parcial else None,
        "datos_gva": docs[f"gva-{anio}"]["url"],
        "padron": docs[f"ine-{ine[:2]}"]["url"],
        "poblacion": r["poblacion"],
        "escala": electoral.concejales_por_poblacion(r["poblacion"]),
        "electos": sum(r["concejales"]),
        **dict(zip(CAMPOS, boe, strict=True)),
        **{"gva_" + k: v for k, v in zip(CAMPOS, gva, strict=True)},
        "candidaturas": candidaturas,
        "contraste": "Votación parcial" if parcial else "Difieren" if diferencias else "Coinciden",
        "diferencias": ", ".join(diferencias) or None,
        "nota": r.get("nota"),
    }


def actas(municipios, carpeta=ACTAS):
    filas, documentos = [], {}
    for ruta in sorted(carpeta.glob("*.json")):
        d = json.loads(ruta.read_bytes())
        for documento in d["documentos"].values():
            url = documento["url"]
            if documentos.setdefault(url, documento) != documento:
                raise ValueError("Dos versiones del mismo documento electoral")
        filas.extend(escrutinio(r, d["documentos"]) for r in d["filas"])
    tabla = unico(pl.DataFrame(filas, infer_schema_length=None), "anio", "ine")
    if set(tabla["ine"]) != set(municipios) or tabla.height != tabla["anio"].n_unique() * len(
        municipios
    ):
        raise ValueError("Faltan resultados de la Junta Electoral por municipio")
    return tabla.sort("anio", "ine"), list(documentos.values())
