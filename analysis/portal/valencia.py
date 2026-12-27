"""Ejecución acumulada, PMP y publicidad activa del Ayuntamiento de València.

Las partidas son cortes mensuales. Las sumas solo se hacen dentro del mismo mes
y capítulo, en céntimos. Una cifra ilegible no cuenta como cero.
"""

from __future__ import annotations

import csv
import datetime as dt
import re
from collections import defaultdict

import polars as pl

from analysis.portal.comun import clave, marco, texto, unico
from analysis.portal.finanzas import importe
from analysis.portal.identidad import PATRON_PJ
from analysis.portal.registros import csv_publico, nif
from ingest.municipal import MESES


def leer(path):
    with path.open(encoding="cp1252", newline="") as f:
        yield from csv.reader(f, delimiter=";")


def centimos(s):
    if re.fullmatch(r"#+", s):
        return None
    if not re.fullmatch(r"-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?", s):
        raise ValueError("Formato monetario municipal desconocido")
    return round(float(s.replace(".", "").replace(",", ".")) * 100)


def ejecucion(path, gastos=True):
    it = leer(path)
    cab = [clave(s) for s in next(it)]
    esperada = (
        [
            "CREDINICIALES",
            "MODIFICACIONES",
            "CREDDEFINITIVOS",
            "GASTOSCOMPROMETIDOS",
            "OBRECNETAS",
            "PAGOS",
            "OBPENDPAGO3112",
        ]
        if gastos
        else [
            "INICIALES",
            "MODIFICACIONES",
            "DEFINITIVAS",
            "RECAUDACIONNETA",
            "DERECHOSRECONOCIDOSNETOS",
            "DERECHOSPENDCOBRO3112",
        ]
    )
    indices = [cab.index(k) for k in esperada]
    if cab[:2] != ["FECHA", "APLICACIONPRESUPUESTARIA" if gastos else "POSICIPRESUP"]:
        raise ValueError("Ha cambiado la clasificación de las partidas")
    meses = {}
    grupos = defaultdict(list)
    for r in it:
        if r[0] not in meses:
            fecha = dt.datetime.strptime(r[0], "%d/%m/%Y").date()
            meses[r[0]] = (fecha.year, fecha.month)
        campos = r[1].split() if gastos else r[1].split("/")
        # En algunas exportaciones aparece solo el centro gestor, sin programa ni económica.
        cap = campos[-1][0] if len(campos) == (3 if gastos else 2) else "Sin clasificar"
        if cap != "Sin clasificar" and not cap.isdigit():
            raise ValueError("Capítulo de la clasificación económica desconocido")
        valores = [centimos(r[i]) for i in indices]
        ini, mod, defi = valores[:3]
        if ini is None or mod is None or defi not in (ini + mod, None):
            raise ValueError("No cuadra el crédito definitivo")
        calculado = defi is None
        valores[2] = ini + mod
        if gastos:
            _, _, _, comp, rec, efectivo, pend = valores
            if None not in [rec, efectivo, pend] and rec != efectivo + pend:
                raise ValueError("No cuadran obligaciones y pagos")
            datos = [comp, rec, efectivo, pend]
        else:
            _, _, _, efectivo, rec, pend = valores
            datos = [rec, efectivo, pend]
        grupos[*meses[r[0]], cap].append([*valores[:3], *datos, int(calculado), int(None in datos)])
    if len(set(meses.values())) != len(meses):
        raise ValueError("Dos cortes de ejecución para el mismo mes")
    filas = []
    for grupo, lineas in grupos.items():
        col = list(zip(*lineas, strict=True))
        totales = [sum(v) / 100 if None not in v else None for v in col[:-2]]
        filas.append((*grupo, len(lineas), *totales, sum(col[-2]), sum(col[-1])))
    return unico(
        marco(
            filas,
            "anio",
            "mes",
            "capitulo",
            "apuntes",
            "inicial",
            "modificaciones",
            "definitivo",
            *(["comprometido"] if gastos else []),
            "reconocido",
            "efectivo",
            "pendiente",
            "calculados",
            "incompletos",
        ),
        "anio",
        "mes",
        "capitulo",
    )


def plazos(path):
    it = leer(path)
    cab = next(it)
    if clave(cab[1]) != "AYUNTAMIENTODEVALENCIAGLOBAL" or clave(cab[2]) != "VALENCIA":
        raise ValueError("Verificar el perímetro del PMP municipal")
    meses = {mes[:3]: i for i, mes in enumerate(MESES, 1)}
    filas = []
    for r in it:
        mes, a = r[0].lower().split("-")
        filas.append(
            (int(a) + (2000 if len(a) == 2 else 0), meses[mes[:3]], importe(r[1]), importe(r[2]))
        )
    return unico(marco(filas, "anio", "mes", "grupo", "ayuntamiento"), "anio", "mes")


def nominativas(path):
    df = (
        csv_publico(path)
        .with_columns(nif("NIF"))
        .select(
            pl.col("PERIODO PRESUPUESTARIO").cast(pl.Int64).alias("anio"),
            pl.col("Centro sector").alias("centro"),
            pl.col("Subprograma").alias("programa"),
            pl.col("Subconcepto").alias("economica"),
            pl.when(pl.col("nif").str.contains(PATRON_PJ)).then(pl.col("nif")).alias("nif"),
            pl.col("Importe").cast(pl.Float64).alias("euros"),
            ~pl.col("Fecha baja").fill_null("").is_in(["NA", ""]).alias("baja"),
        )
    )
    return df.group_by(pl.exclude("euros")).agg(
        pl.col("euros").sum().round(2), pl.len().alias("apuntes")
    )


def caja(path):
    df = csv_publico(path)
    cab = {clave(v): v for v in df.columns}
    datos = df.select(
        pl.col("Ejercicio").cast(pl.Int64).alias("anio"),
        pl.col(cab["FECHAOPERACION"]).str.to_date("%Y-%m-%d").alias("fecha"),
        pl.col(cab["DESCRIPCIONCENTROGESTOR"])
        .map_elements(texto, return_dtype=pl.String)
        .alias("centro"),
        pl.col(cab["PAGO"]).cast(pl.Float64).alias("euros"),
    )
    if datos.filter(pl.col("anio") != pl.col("fecha").dt.year()).height:
        raise ValueError("Mes y ejercicio de València no coinciden")
    return datos.group_by("anio", pl.col("fecha").dt.month().alias("mes"), "centro").agg(
        pl.len().alias("apuntes"),
        pl.col("euros").sum().round(2),
        pl.col("euros").filter(pl.col("euros") < 0).sum().round(2).alias("negativos"),
    )
