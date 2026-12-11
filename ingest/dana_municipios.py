"""Municipios afectados por la DANA del 29-10-2024 (listados oficiales de la Generalitat).

Capas del Institut Cartogràfic Valencià (servicio WFS ``terramapas.icv.gva.es/00_DANA2024``,
publicadas en dadesobertes.gva.es):

- ``MunicipiosAfectados``: municipios del Decreto 164/2024 y sus ampliaciones (103), con la
  tanda en que se incluyeron (``dana``: 1 = listado inicial de 75; 2 y 3 = ampliaciones) y el
  nivel de riesgo por inundación fluvial (alto, medio, bajo);
- ``MunicipiosAfectadosDecreto163``: municipios del Decreto 163/2024 (85), con el nivel de
  afectación (todo el municipio o una parte).

Se guarda sin geometría en ``data/semillas/dana/municipios_afectados.csv`` (versionado: es
pequeño y estable).

Uso:  uv run python -m ingest.dana_municipios
"""

from __future__ import annotations

import io

import polars as pl

from ingest.http import RAW_DIR, get

WFS = "https://terramapas.icv.gva.es/00_DANA2024"
SALIDA = RAW_DIR.parent / "semillas" / "dana" / "municipios_afectados.csv"


def capa(nombre: str) -> pl.DataFrame:
    cuerpo = get(
        WFS,
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typename": f"ms:DANA2024.AVSRE.{nombre}",
            "outputFormat": "text/csv",
        },
        cache=False,
    )
    df = pl.read_csv(io.BytesIO(cuerpo), infer_schema=False)
    return df.drop("WKT") if "WKT" in df.columns else df


def combinar(d164: pl.DataFrame, d163: pl.DataFrame) -> pl.DataFrame:
    a = d164.select(
        pl.col("cod_ine_mun").str.zfill(5).alias("codigo_ine"),
        pl.col("noms_mun").alias("nombre"),
        pl.col("comarca"),
        pl.col("dana").cast(pl.Int32).alias("tanda_decreto164"),
        pl.col("riesgoperi").str.to_lowercase().alias("riesgo_inundacion"),
    )
    b = d163.select(
        pl.col("cod_ine_mun").str.zfill(5).alias("codigo_ine"),
        pl.col("nom_mun").alias("nombre_163"),
        pl.col("nivel_afectacion").alias("afectacion_decreto163"),
    )
    return (
        a.join(b, on="codigo_ine", how="full", coalesce=True)
        .with_columns(
            pl.coalesce("nombre", "nombre_163").alias("nombre"),
            pl.col("tanda_decreto164").is_not_null().alias("en_decreto164"),
            pl.col("afectacion_decreto163").is_not_null().alias("en_decreto163"),
        )
        .drop("nombre_163")
        .sort("codigo_ine")
    )


def descargar() -> pl.DataFrame:
    df = combinar(capa("MunicipiosAfectados"), capa("MunicipiosAfectadosDecreto163"))
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    df.write_csv(SALIDA)
    return df


if __name__ == "__main__":
    df = descargar()
    print(f"{df.height} municipios -> {SALIDA}")
    print(df.group_by("en_decreto164", "en_decreto163").len())
