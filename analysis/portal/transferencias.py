"""Fondo de Cooperación. Contexto de crédito y coincidencias de tesorería no concluyentes."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from decimal import Decimal
from itertools import combinations

import polars as pl

from analysis.portal.comun import unico
from ingest.gva_ckan import RAW as NEFIS
from ingest.sindicatura_control import texto_paginas


def descripcion(paginas, ficha):
    """Solo tomar referencias explícitas y sin ambigüedad de la resolución."""
    lineas, programas, dobles = {}, {}, False
    for i, t in enumerate(paginas, 1):
        for linea in re.findall(r"\bT\d{4,7}\b", t):
            lineas.setdefault(linea, i)
        for codigo in re.findall(r"\b\d{3}[A-Z]\d{2}\b", t):
            programas.setdefault(codigo, i)
        if re.search(r"\bdos\s+pagos\b.{0,65}50\s*%", t, re.I | re.S):
            dobles = True
    linea = next(iter(lineas)) if len(lineas) == 1 else None
    programa = next(iter(programas)) if len(programas) == 1 else None
    return {
        "bdns": str(ficha["codigoBDNS"]),
        "recepcion": ficha["fechaRecepcion"][:10],
        "presupuesto_bdns": ficha.get("presupuestoTotal"),
        "credito": linea,
        "programa": programa,
        "pag_credito": programas.get(programa, lineas.get(linea)),
        "dos_pagos": dobles,
    }


def convocatorias(base, codigos):
    fichas = []
    for codigo in sorted(codigos):
        ficha = json.loads((base / f"conv-{codigo}.json").read_bytes())
        if str(ficha["codigoBDNS"]) != codigo:
            raise ValueError("Identificador de convocatoria cambiado")
        fichas.append(descripcion(texto_paginas(base / f"fcm-{codigo}.pdf"), ficha))
    return unico(pl.DataFrame(fichas, infer_schema_length=None), "bdns")


def movimientos(df):
    """Restringido a transferencias de Presidencia a ayuntamientos y a NIF públicos."""
    return (
        df.filter(
            (pl.col("ente") == "G001")
            & (pl.col("seccion") == "G0105")
            & (pl.col("economica") == "46001")
            & pl.col("nif").str.starts_with("P")
            & pl.col("fecha").is_not_null()
            & ~pl.col("endoso")
        )
        .group_by("anio", "mes", "centro", "nif", "fecha")
        .agg(pl.len().alias("apuntes"), pl.sum("centimos"))
        .with_columns(pl.col("fecha").cast(pl.String))
    )


def creditos(base=NEFIS):
    """Solo programas de las transferencias a ayuntamientos. Un acumulado por año."""
    resultado = []
    for path in sorted(base.glob("ejecucion_gastos_*.csv")):
        v = pl.scan_csv(path, separator=";", infer_schema=False, encoding="utf8-lossy")
        mes = v.select(pl.col("ac_mes").cast(pl.Int32).max()).collect().item()
        resultado.append(
            v.filter(
                (pl.col("cd_org_ent") == "G001")
                & (pl.col("cd_org_sec") == "G0105")
                & (pl.col("cd_sco") == "G46001")
                & (pl.col("ac_mes").cast(pl.Int32) == mes)
            )
            .group_by("ejercicio", "cd_org_cge", "cd_spr")
            .agg(
                pl.lit(mes).alias("acumulado"),
                *(
                    pl.col(k)
                    .str.replace(",", ".")
                    .cast(pl.Decimal(20, 2))
                    .sum()
                    .cast(pl.Float64)
                    .alias(nombre)
                    for k, nombre in [
                        ("im_ci", "inicial"),
                        ("im_cd", "definitivo"),
                        ("im_recon", "obligaciones"),
                        ("im_pag", "pagos_nefis"),
                    ]
                ),
            )
            .select(
                pl.col("ejercicio").cast(pl.Int64).alias("anio"),
                pl.col("cd_org_cge").alias("centro"),
                pl.col("cd_spr").alias("programa"),
                pl.exclude("ejercicio", "cd_org_cge", "cd_spr"),
            )
            .collect()
        )
    return unico(pl.concat(resultado), "anio", "centro", "programa")


def candidatos(v, objetivo, partir):
    """Importe íntegro o dos mitades en días distintos, con redondeo máximo de 1 euro."""
    for r in v:
        if r["centimos"] == objetivo:
            yield (r,)
    if partir:
        medios = [r for r in v if abs(r["centimos"] * 2 - objetivo) <= 100]
        for a, b in combinations(medios, 2):
            if a["fecha"] != b["fecha"] and a["centimos"] + b["centimos"] == objetivo:
                yield (a, b)


def cotejar(fondo, transferencias, partidas):
    """Un único candidato íntegro. Nunca repartir ni imputar apuntes a concesiones."""
    # Si hay varios centros para el mismo programa no se presupone cuál corresponde.
    partidas = partidas.filter(pl.len().over("anio", "programa") == 1)
    f = fondo.join(partidas, on=["anio", "programa"], how="left", validate="m:1")
    agrupados = defaultdict(list)
    for r in transferencias.sort("fecha").iter_rows(named=True):
        if r["apuntes"] == 1 and r["centimos"] > 0 and r["fecha"][:4] == str(r["anio"]):
            agrupados[(r["anio"], r["nif"], r["centro"])].append(r)
    jornadas = set(transferencias["anio"])
    propias = defaultdict(list)
    compartidas = defaultdict(set)
    cuantias = defaultdict(set)
    for r in fondo.iter_rows(named=True):
        cuantias[(r["nif"], r["anexo"])].add(r["bdns"])
    filas = f.to_dicts()
    for i, r in enumerate(filas):
        if r["ine"] is None or not r["centro"] or r["anio"] not in jornadas:
            continue
        v = [a for a in agrupados[r["anio"], r["nif"], r["centro"]] if a["fecha"] >= r["recepcion"]]
        objetivo = int(Decimal(str(r["anexo"])) * 100)
        for opcion in candidatos(v, objetivo, r["dos_pagos"] and r["linea"] == "General"):
            propias[i].append(opcion)
            for a in opcion:
                compartidas[a["nif"], a["fecha"], a["centro"]].add(i)
    for i, r in enumerate(filas):
        opciones = propias[i]
        elegida = ()
        if not r["ine"] or not r["centro"] or r["anio"] not in jornadas:
            estado = "Sin cruce disponible"
        elif not opciones:
            estado = "Sin coincidencia íntegra"
        elif len(opciones) > 1 or any(
            len(compartidas[a["nif"], a["fecha"], a["centro"]]) > 1 for a in opciones[0]
        ):
            estado = "Coincidencia ambigua"
        else:
            elegida = opciones[0]
            estado = "Importe compatible"
        r["tesoreria"] = estado
        r["otras_convocatorias"] = (
            ", ".join(sorted(cuantias[r["nif"], r["anexo"]] - {r["bdns"]})) or None
        )
        for k in (1, 2):
            a = elegida[k - 1] if len(elegida) >= k else {}
            r[f"fecha_{k}"] = a.get("fecha")
            r[f"movimiento_{k}"] = a["centimos"] / 100 if a else None
            r[f"fichero_{k}"] = a.get("mes")
    return unico(pl.DataFrame(filas, infer_schema_length=None), "bdns", "dir3")
