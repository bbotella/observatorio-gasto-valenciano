"""Vínculos con entidades jurídicas. Las coincidencias de nombre no prueban identidad."""

from __future__ import annotations

import polars as pl

from analysis.export_site import _pj, _sin_personas, _tablas

PATRON_PJ = r"^[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]$"
OCULTO = (
    r"(?i)(?:anonimi[zs]|protecci[oó]n de datos|tercero protegido|"
    r"datos protegidos|persona f[ií]sica|sin identificar|\*{3,})"
)


def clave_empresa(columna: str):
    """No se eliminan formas societarias, no hay distancias difusas ni coincidencias parciales."""
    return (
        pl.col(columna)
        .str.to_uppercase()
        .str.normalize("NFKD")
        .str.replace_all("[^A-Z0-9]", "")
        .alias("clave")
    )


def con_nombre(df):
    return (
        df.filter(
            pl.col("nif").str.contains(PATRON_PJ)
            & ~pl.col("nombre").str.contains(OCULTO)
            & ~pl.col("nombre").str.contains(r"(?i)\b(?:[XYZ]\d{7}|\d{8})[A-Z]\b|@")
            & pl.col("nombre").str.len_chars().is_between(3, 240)
        )
        .with_columns(clave_empresa("nombre"))
        .filter(pl.col("clave").str.len_chars() >= 7)
    )


def razones(con):
    tablas = _tablas(con)
    opciones = [
        ("adjudicaciones", "adjudicatario_nif", "adjudicatario_nombre"),
        ("adjudicaciones_regcon", "adjudicatario_nif", "adjudicatario_nombre"),
        ("subvenciones_gva", "beneficiario_nif", "beneficiario_nombre"),
        ("subvenciones", "beneficiario_nif", "beneficiario_nombre"),
        ("entidades", "nif", "nombre"),
    ]
    consultas = [
        f"""SELECT {nif} AS nif, trim({nombre}) AS nombre, count(*) AS veces
            FROM {tabla} WHERE {_pj(nif)} GROUP BY 1, 2"""
        for tabla, nif, nombre in opciones
        if tabla in tablas
    ]
    sql = " UNION ALL ".join(consultas)
    limpio = _sin_personas("nombre")
    df = con.sql(f"""SELECT nif, {limpio} AS nombre, sum(veces)::BIGINT AS veces
                     FROM ({sql}) GROUP BY 1,2""").pl()
    return con_nombre(df)


def directorio_univoco(nombres):
    return (
        nombres.group_by("clave")
        .agg(pl.col("nif").n_unique().alias("candidatos"), pl.col("nif").first())
        .filter(pl.col("candidatos") == 1)
        .select("clave", "nif")
    )
