"""Planifica de Alicante. Las obras y las concesiones se comparan solo por entidad."""

from __future__ import annotations

from collections import defaultdict

import polars as pl

from analysis.portal import control
from analysis.portal.comun import DATA, unico
from analysis.portal.operaciones import PARTES
from ingest.http import ROOT

ARCHIVO = ROOT / "data" / "semillas" / "planifica.json"


def documento(d, numero):
    (enlace,) = [f["url"] for f in d["documentos"] if f.get("documento") == numero]
    return enlace


def ampliacion(d, municipios):
    a = d["ampliacion"]
    for k in ("total", "diputacion"):
        if sum(r[k] for r in a["obras"]) != a[k]:
            raise ValueError(f"No cuadra el importe de la ampliación de Planifica · {k}")
    filas = []
    for r in a["obras"]:
        if not 0 < r["diputacion"] <= r["total"] or r["pagina"] < 1:
            raise ValueError("Revisar el desglose de la ampliación de Planifica")
        filas.append(
            {
                **r,
                "periodo": d["periodo"],
                "entidad": municipios[r["ine"]],
                "total": r["total"] / 100,
                "diputacion": r["diputacion"] / 100,
                "otros": (r["total"] - r["diputacion"]) / 100,
                "fecha": a["fecha"],
                "url": documento(d, a["documento"]),
            }
        )
    return unico(pl.DataFrame(filas), "periodo", "obra").sort("obra")


def vinculos(invens):
    """No elegir a ciegas entre NIF de ejercicios distintos."""
    aytos = invens.filter(pl.col("tipo") == "Ajuntament").select("ine", "nif").drop_nulls()
    por_ine = aytos.filter(pl.col("ine").str.starts_with("03")).unique()
    unico(por_ine, "ine")
    unico(por_ine, "nif")
    return dict(por_ine.iter_rows())


def contrastar(d, base, nuevas, ayudas, nif_por_ine):
    # La misma obra puede aparecer después en varios reajustes. Solo se incluyen
    # la asignación inicial y las altas expresamente aprobadas en la ampliación.
    asignaciones = defaultdict(dict)
    concesiones = defaultdict(dict)
    datos = {}
    numeros = set()
    for origen, obras in (("Anexo inicial", base), ("Ampliación", nuevas)):
        for r in obras.filter(pl.col("periodo") == d["periodo"]).iter_rows(named=True):
            if r["obra"] in numeros:
                raise ValueError("Obra repetida entre el anexo y la ampliación de Planifica")
            numeros.add(r["obra"])
            ine = r["ine"]
            nif = nif_por_ine[ine] if ine else d["menores"][r["entidad"]]
            ficha = ine, r["entidad"], origen
            if datos.setdefault(nif, ficha) != ficha:
                raise ValueError("Comprobar el origen de la asignación de Planifica")
            asignaciones[nif][str(r["obra"])] = round(100 * r["diputacion"])

    for r in unico(ayudas, "identificador").iter_rows(named=True):
        concesiones[r["nif"]][r["identificador"]] = [round(100 * r["importe"]), r["fecha"]]

    filas = []
    inverso = {v: k for k, v in nif_por_ine.items()}
    for nif in sorted(asignaciones.keys() | concesiones.keys()):
        ine, nombre, origen = datos.get(nif, (inverso.get(nif), nif, "Solo BDNS"))
        codigos = concesiones[nif]
        obras = asignaciones.get(nif)
        plan = sum(obras.values()) if obras else None
        publicado = sum(c for c, _ in codigos.values()) if codigos else None
        diferencia = None if plan is None or publicado is None else publicado - plan
        caso = d["revisiones"].get(nif)
        nota = url = None
        if diferencia is None:
            situacion = "Sin concesión localizada" if not codigos else "Sin asignación localizada"
        elif not diferencia:
            situacion = "Mismo importe"
        elif caso and caso["obras"] == obras and caso["codigos"] == codigos:
            # Una lectura manual nunca debe sobrevivir a una rectificación de las fuentes.
            situacion = caso["situacion"]
            nota = caso["nota"]
            url = documento(d, caso["documento"]) + f"#page={caso['pagina']}"
        else:
            situacion = "Pendiente de revisión"
        filas.append(
            {
                "periodo": d["periodo"],
                "referencia": d["convocatoria"],
                "ine": ine,
                "entidad": nombre,
                "nif": nif,
                "origen": origen,
                "asignacion": plan / 100 if plan is not None else None,
                "concesiones": len(codigos),
                "codigos": ", ".join(sorted(codigos)),
                "detalle": " · ".join(
                    f"{k} ({fecha}, {valor // 100},{valor % 100:02d} €)"
                    for k, (valor, fecha) in sorted(codigos.items())
                ),
                "bdns": publicado / 100 if publicado is not None else None,
                "diferencia": diferencia / 100 if diferencia is not None else None,
                "situacion": situacion,
                "nota": nota,
                "url": url,
            }
        )
    return pl.DataFrame(
        filas, infer_schema_length=None, schema_overrides={"nota": pl.String, "url": pl.String}
    ).sort("entidad")


def preparar(base):
    def ruta(nombre):
        p = base / (nombre + ".parquet")
        return p if p.exists() else DATA / p.name

    d = control.leer(ARCHIVO)
    municipios = pl.read_parquet(ruta("eell_entidades"), columns=["codigo_ine", "nombre"])
    altas = ampliacion(d, dict(municipios.iter_rows()))
    ayudas = (
        pl.scan_parquet([ruta(f"ficha_{i:02d}") for i in range(PARTES)])
        .filter(pl.col("fuente") == "BDNS", pl.col("referencia") == d["convocatoria"])
        .select("nif", "identificador", "importe", "fecha")
        .collect()
    )
    contraste = contrastar(
        d,
        pl.read_parquet(ruta("planifica")),
        altas,
        ayudas,
        vinculos(pl.read_parquet(ruta("invens"))),
    )
    return altas, contraste, d["documentos"]
