"""Ayudas concedidas por la Generalitat (GVA Oberta)."""

from pathlib import Path

import polars as pl

from ingest import gva_subvenciones as g

FIX = Path(__file__).parent / "fixtures" / "gva_subv_muestra.csv"


def test_normalizar():
    df = g.normalizar(pl.read_csv(FIX, separator=";", infer_schema=False))
    assert df.height == 5
    assert set(g.NUMERICAS) <= set(df.columns)
    assert df["importe"].dtype == pl.Float64
    assert df["fecha_concesion"].dtype == pl.Date
    assert df["partido_politico"].dtype == pl.Boolean
    fila = df.filter(pl.col("beneficiario_nif") == "B46149886").row(0, named=True)
    assert fila["tipo_concesion"] == "Directa" and fila["importe"] == 2080.65


def test_mes_de_la_url():
    url = "x/ayudas-concedidas-por-la-generalitat-valenciana_202401-20240131.csv"
    assert g._MES.search(url).group(1) == "202401"
