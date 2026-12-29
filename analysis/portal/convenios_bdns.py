"""Vínculos revisados con concesiones. Nunca asignar un pago por importe o título solo."""

from __future__ import annotations

import json
from collections import defaultdict

import polars as pl

from analysis.portal.comun import DATA, unico
from analysis.portal.convenios import identidad
from analysis.portal.operaciones import PARTES
from ingest import convenios_bdns as entrada


def clave(r):
    return r["nif"], r["convocatoria"], r["id_gva"]


def contraste(d, registro, gva):
    entrada.comprobar(d)
    docs = d["documentos"]
    fichas = {r["id"]: r for r in registro.iter_rows(named=True)}
    grupos = defaultdict(list)
    for x in gva.iter_rows(named=True):
        grupos[clave(x)].append(x)
    filas = []
    for r in d["enlaces"]:
        f = fichas[r["id"]]
        c = r["convocatoria"]
        if (
            identidad(f) != r["huella_ficha"]
            or f["fecha"] != r.get("firma", r["fecha"])
            or round(f["importe"] * 100) != r["centimos"]
        ):
            raise ValueError("Ha cambiado el convenio cotejado con BDNS")
        candidatos = grupos[clave(r)]
        pago = {}
        if len(candidatos) != 1:
            estado = "Varias filas en GVA" if candidatos else "Sin fila en GVA"
        elif (
            candidatos[0]["fecha"] != r["fecha"]
            or candidatos[0]["importe"] is None
            or round(candidatos[0]["importe"] * 100) != r["centimos"]
        ):
            estado = "Revisar fecha o importe"
        else:
            estado = "Coinciden fecha e importe"
            pago = candidatos[0]
        adenda = None
        if "adenda" in r:
            adenda = docs[str(r["adenda"])]["url"] + f"#page={r['pagina_adenda']}"
        filas.append(
            {
                **{
                    k: r[k]
                    for k in (
                        "id",
                        "nif",
                        "fecha",
                        "convocatoria",
                        "concesion",
                        "id_gva",
                        "tipo",
                        "pagina",
                    )
                },
                **{
                    k: f[k]
                    for k in (
                        "organo",
                        "entidad",
                        "titulo",
                        "url",
                        "url_listado",
                        "lectura",
                    )
                },
                **{k: pago.get(k) for k in ("pagado", "reintegros", "devoluciones", "fichero_mes")},
                "anio": int(r["fecha"][:4]),
                "firma": f["fecha"],
                "criterio": "Fechas distintas" if "firma" in r else "Misma fecha",
                "linea": r.get("linea"),
                "importe": r["centimos"] / 100,
                "contraste": estado,
                "consulta": docs[f"ayudas-{c}"]["fecha"],
                "documento": docs[str(r["documento"])]["url"] + f"#page={r['pagina']}",
                "url_concesiones": docs[f"ayudas-{c}"]["url"],
                "adenda": adenda,
                "nota": r.get("nota"),
            }
        )
    return unico(pl.DataFrame(filas, infer_schema_length=None), "concesion").sort(
        "fecha", "id", descending=True
    )


def preparar(base, registro):
    d = json.loads(entrada.ARCHIVO.read_bytes())
    referencias = sorted({r["convocatoria"] for r in d["enlaces"]})
    paths = [base / f"ficha_{i:02d}.parquet" for i in range(PARTES)]
    gva = (
        pl.scan_parquet([p if p.exists() else DATA / p.name for p in paths])
        .filter(pl.col("fuente") == "GVA", pl.col("referencia").is_in(referencias))
        .select(
            "nif",
            "fecha",
            "importe",
            "pagado",
            "reintegros",
            "devoluciones",
            "fichero_mes",
            convocatoria="referencia",
            id_gva="identificador",
        )
        .collect()
    )
    return contraste(d, registro, gva), list(d["documentos"].values())
