"""Una fila por línea del modelo de Sanidad, más fichas adicionales identificadas.

Una línea puede cubrir varios centros. Un ayuntamiento puede suscribir
varios acuerdos. Se publican las diferencias sin corregir los originales.
"""

from __future__ import annotations

import json

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.convenios import identidad
from ingest import ambulatoria


def comparar(centimos, f):
    if centimos is None:
        return "Solo en el registro"
    if not f:
        return "Sin ficha vinculada"
    total = round(f["importe"] * 100)
    coincide = f["gva"] is not None and round(f["gva"] * 100) == centimos
    if total == centimos:
        return "Mismo importe total"
    if coincide and f["desglose"] == "Desglose completo":
        return "Coincide la parte GVA"
    return "Importes distintos"


def relacion(d, fichas, entidades):
    ambulatoria.comprobar(d)
    if fichas[d["ficha"]]["documento"].split("#")[0] != d["url"]:
        raise ValueError("El modelo de Sanidad no procede de la ficha indicada")
    for r in d["filas"] + d["adicionales"]:
        entidad = entidades[r["nif"]]
        f = fichas[r["id"]] if r.get("id") else {}
        if f and r["huella_ficha"] != identidad(f):
            raise ValueError("Ha cambiado la ficha vinculada al anexo de Sanidad")
        ct = r.get("centimos")
        distinto = r.get("nif_pdf", r["nif"]) != r["nif"]
        otra_fecha = bool(f.get("fin") and f["fin"] != f"{d['fin']}-12-31")
        pagina = r.get("pagina")
        yield {
            "periodo": f"{d['inicio']}–{d['fin']}",
            "fila": r.get("fila"),
            "ayuntamiento": r["ayuntamiento"],
            "centros": r["centros"],
            "nif_pdf": r.get("nif_pdf"),
            "nif": r["nif"],
            "ine": entidad["ine"],
            "nombre": entidad["nombre"],
            "tipo": "Ayuntamiento" if entidad["tipo"] == "Ajuntament" else "Entidad local menor",
            "previsto": ct / 100 if ct is not None else None,
            "pagina": pagina,
            "anexo": d["url"] + f"#page={pagina}" if pagina else None,
            "contraste": comparar(ct, f),
            "identificacion": "NIF diferente"
            if distinto
            else ("Mismo NIF" if pagina else "Fuera del anexo"),
            "vigencia": ("Fin diferente" if otra_fecha else "Mismo fin")
            if f.get("fin")
            else "Sin fecha de fin",
            **{
                k: f.get(k)
                for k in (
                    "id",
                    "numero_registro",
                    "importe",
                    "gva",
                    "externa",
                    "desglose",
                    "fecha",
                    "fin",
                    "url",
                    "nota",
                    "documento",
                    "soporte",
                )
            },
        }


def preparar(base, registro, documentos):
    ruta = base / "invens.parquet"
    censo = (
        pl.read_parquet(ruta if ruta.exists() else DATA / ruta.name)
        .filter(
            pl.col("tipo").is_in(["Ajuntament", "Entitat local menor"]), pl.col("nif").is_not_null()
        )
        .sort("anio")
        .unique("nif", keep="last")
    )
    entidades = {r["nif"]: r for r in censo.iter_rows(named=True)}
    fichas = {r["id"]: r for r in registro.iter_rows(named=True)}
    huellas = {(r["url"], r["sha256"]) for r in documentos}
    filas = []
    for path in sorted(ambulatoria.EDICIONES.glob("*.json")):
        d = json.loads(path.read_bytes())
        if (d["url"], d["sha256"]) not in huellas:
            raise ValueError("Modelo de Sanidad sin original verificado")
        filas.extend(relacion(d, fichas, entidades))
    t = pl.DataFrame(filas, infer_schema_length=None)
    unico(t.filter(pl.col("id").is_not_null()), "id")
    unico(t.filter(pl.col("fila").is_not_null()), "periodo", "fila")
    return t.sort("periodo", "fila", nulls_last=True)
