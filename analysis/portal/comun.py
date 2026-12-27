"""Lectura de tablas públicas y comprobaciones compartidas por las nuevas secciones."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import polars as pl
from python_calamine import CalamineWorkbook

from ingest.http import ROOT

DATA = ROOT / "site" / "src" / "data"


def texto(s) -> str:
    return " ".join(str(s).split()).strip()


def clave(s) -> str:
    normal = unicodedata.normalize("NFKD", str(s or "").upper())
    return re.sub("[^A-Z0-9]", "", normal)


def tabla(path: Path, hoja=0) -> list:
    with CalamineWorkbook.from_path(str(path)) as libro:
        if isinstance(hoja, int):
            sheet = libro.get_sheet_by_index(hoja)
        else:
            sheet = libro.get_sheet_by_name(hoja)
        return sheet.to_python(skip_empty_area=False)


def cabecera(filas, campo):
    for i, fila in enumerate(filas):
        if any(clave(v) == clave(campo) for v in fila):
            return [texto(v) for v in fila], filas[i + 1 :]
    raise ValueError(f"No se encuentra la columna {campo}")


def unico(df: pl.DataFrame, *cols: str) -> pl.DataFrame:
    if df.is_empty():
        raise ValueError("Sin filas para " + ", ".join(cols))
    if df.select(cols).is_duplicated().any():
        raise ValueError("Hay claves repetidas en " + ", ".join(cols))
    return df


def marco(filas, *cols: str) -> pl.DataFrame:
    return pl.DataFrame(filas, schema=cols, orient="row", infer_schema_length=None)


def municipios(data: Path = DATA) -> dict[str, str]:
    df = pl.read_parquet(data / "eell_entidades.parquet", columns=["codigo_ine", "nombre"])
    return dict(unico(df, "codigo_ine").iter_rows())


def poblaciones(data: Path = DATA) -> pl.DataFrame:
    capitulos = pl.read_parquet(data / "eell_capitulos.parquet")
    return (
        capitulos.group_by("codigo_ine", "anio")
        .agg(
            pl.col("poblacion").max(),
            pl.when(pl.col("reconocido").is_not_null().any())
            .then(pl.col("reconocido").sum())
            .alias("obligaciones"),
        )
        .rename({"codigo_ine": "ine"})
        .with_columns(pl.col("anio").cast(pl.Int64))
    )


def tramo(poblacion="poblacion") -> pl.Expr:
    p = pl.col(poblacion)
    return (
        pl.when(p.is_null() | (p <= 0))
        .then(None)
        .when(p < 1000)
        .then(pl.lit("a"))
        .when(p <= 5000)
        .then(pl.lit("b"))
        .when(p <= 20000)
        .then(pl.lit("c"))
        .when(p <= 50000)
        .then(pl.lit("d"))
        .otherwise(pl.lit("e"))
        .alias("tramo")
    )


def ratio(x, y, factor=1) -> pl.Expr:
    return pl.when(pl.col(y) > 0).then((pl.col(x) * factor / pl.col(y)).round(2))
