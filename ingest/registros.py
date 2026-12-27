"""Registros autonómicos de entidades sin ánimo de lucro y cooperativas (dadesobertes.gva.es).

Complementan al BORME, que solo cubre sociedades mercantiles. Muchos beneficiarios de
subvenciones son fundaciones, asociaciones o cooperativas, que no figuran en el BORME.

- **Fundaciones** (``soc-fundaciones-AAAA``): NIF, fecha de inscripción y de extinción.
  Las fechas vienen con año de dos dígitos (``13/05/43``).
- **Asociaciones** (``soc-asociaciones-v2``): sin NIF; fecha de inscripción y de
  disolución, situación y declaración de utilidad pública. El cruce es por denominación.
- **Cooperativas** (``soc-cooperativas-AAAA``): NIF y clave registral, sin fechas.

Salida: ``data/raw/registros/entidades_sociales.parquet`` con columnas homogéneas
(registro, tipo, nif, nombre, fecha_inscripcion, fecha_baja, situacion, codigo_ine,
municipio, actividad).

Uso:  uv run python -m ingest.registros
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path
from urllib.parse import urlsplit

import polars as pl

from ingest.http import RAW_DIR, download, get_json

CKAN = "https://dadesobertes.gva.es/api/3/action"
OUT_DIR = RAW_DIR / "registros"
SALIDA = OUT_DIR / "entidades_sociales.parquet"
COLUMNAS = [
    "registro", "tipo", "nif", "nombre", "fecha_inscripcion", "fecha_baja", "situacion",
    "codigo_ine", "municipio", "actividad",
]  # fmt: skip


def _fecha_recurso(recurso: dict) -> tuple[str, str]:
    # El UUID de CKAN aparece antes del nombre del fichero en la URL y no es cronológico.
    nombre = Path(urlsplit(recurso["url"]).path).name
    fecha = re.search(r"(?<!\d)(20\d{2}(?:0[1-9]|1[0-2])?)\.csv$", nombre, re.I)
    return (
        fecha.group(1) if fecha else "",
        recurso.get("last_modified") or recurso.get("created") or "",
    )


def _ultimo_recurso_csv(prefijo: str) -> tuple[str, str]:
    """Usa el último ejercicio que ya tenga CSV, aunque exista una ficha posterior vacía."""
    res = get_json(f"{CKAN}/package_search", {"q": f"name:{prefijo}*", "rows": 50}, cache=False)
    paquetes = (p for p in res["result"]["results"] if p["name"].startswith(prefijo))
    for p in sorted(paquetes, key=lambda p: p["name"], reverse=True):
        csvs = [
            r for r in p["resources"] if (r.get("format") or "").upper() == "CSV" and r.get("url")
        ]
        if csvs:
            return p["name"], max(csvs, key=_fecha_recurso)["url"]
    raise RuntimeError(f"Sin recursos CSV de {prefijo}")


def fecha_dos_digitos(s: str | None, hoy: dt.date | None = None) -> dt.date | None:
    """``dd/mm/aa`` -> fecha; si como 20aa quedaría en el futuro, se lee como 19aa."""
    if not s:
        return None
    s = s.strip()
    try:
        d, m, a = (int(x) for x in s.split("/"))
    except ValueError:
        return None
    hoy = hoy or dt.date.today()
    try:
        if a >= 100:
            return dt.date(a, m, d)
        f = dt.date(2000 + a, m, d)
        return f if f <= hoy else dt.date(1900 + a, m, d)
    except ValueError:
        return None


def _ine(prov: pl.Expr, mun: pl.Expr) -> pl.Expr:
    return pl.when(prov.is_not_null() & mun.is_not_null()).then(
        prov.cast(pl.Utf8).str.zfill(2) + mun.cast(pl.Utf8).str.zfill(3)
    )


def _leer(path: Path) -> pl.DataFrame:
    # El CSV de cooperativas trae comillas sin escapar dentro de las denominaciones
    # ("COPSERTEL" SDAD. COOP.): se lee sin carácter de comillas.
    comillas = None if "cooperativas" in path.name else '"'
    return pl.read_csv(
        path, separator=";", infer_schema=False, encoding="utf8-lossy", quote_char=comillas
    )


def normalizar_fundaciones(df: pl.DataFrame) -> pl.DataFrame:
    return df.select(
        pl.lit("fundaciones").alias("registro"),
        pl.lit("fundacion").alias("tipo"),
        pl.col("cif").str.strip_chars().str.to_uppercase().alias("nif"),
        pl.col("fundacion").str.strip_chars().alias("nombre"),
        pl.col("fecha_inscripcion")
        .map_elements(fecha_dos_digitos, return_dtype=pl.Date)
        .alias("fecha_inscripcion"),
        pl.col("fecha_extincion")
        .map_elements(fecha_dos_digitos, return_dtype=pl.Date)
        .alias("fecha_baja"),
        pl.when(pl.col("fecha_extincion").is_null())
        .then(pl.lit("ACTIVA"))
        .otherwise(pl.lit("EXTINGUIDA"))
        .alias("situacion"),
        _ine(pl.col("cod_provincia"), pl.col("cod_municipio")).alias("codigo_ine"),
        pl.col("municipio"),
        pl.col("actividad"),
    )


def normalizar_asociaciones(df: pl.DataFrame) -> pl.DataFrame:
    return df.select(
        pl.lit("asociaciones").alias("registro"),
        pl.lit("asociacion").alias("tipo"),
        pl.lit(None, dtype=pl.Utf8).alias("nif"),
        pl.col("denominacion_asociacion").str.strip_chars().alias("nombre"),
        pl.col("fecha_inscripcion").str.to_date("%d/%m/%Y", strict=False),
        pl.col("fecha_disolucion").str.to_date("%d/%m/%Y", strict=False).alias("fecha_baja"),
        pl.col("situacion").str.strip_chars(),
        _ine(pl.col("cod_provincia"), pl.col("cod_municipio")).alias("codigo_ine"),
        pl.col("municipio"),
        pl.col("actividad"),
    )


def normalizar_cooperativas(df: pl.DataFrame) -> pl.DataFrame:
    return df.select(
        pl.lit("cooperativas").alias("registro"),
        pl.lit("cooperativa").alias("tipo"),
        pl.col("CD_NIF").str.strip_chars().str.to_uppercase().alias("nif"),
        pl.col("DS_RAZON_SOCIAL").str.strip_chars().alias("nombre"),
        pl.lit(None, dtype=pl.Date).alias("fecha_inscripcion"),
        pl.lit(None, dtype=pl.Date).alias("fecha_baja"),
        pl.lit(None, dtype=pl.Utf8).alias("situacion"),
        _ine(pl.col("CD_PROVINCIA"), pl.col("CD_MUNICIPIO")).alias("codigo_ine"),
        pl.col("DS_MUNICIPIO").alias("municipio"),
        pl.col("DS_CLASE").alias("actividad"),
    )


FUENTES = {
    "soc-fundaciones-": normalizar_fundaciones,
    "soc-asociaciones-": normalizar_asociaciones,
    "soc-cooperativas-": normalizar_cooperativas,
}


def descargar() -> pl.DataFrame:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    partes = []
    for prefijo, normalizar in FUENTES.items():
        dataset, url = _ultimo_recurso_csv(prefijo)
        dest = OUT_DIR / f"{dataset}.csv"
        # La distribución y su contenido pueden cambiar dentro del mismo ejercicio.
        download(url, dest, overwrite=True)
        df = normalizar(_leer(dest)).with_columns(
            pl.col("nif").replace("", None), pl.col("nombre").replace("", None)
        )
        if df.is_empty():
            raise ValueError(f"{dataset}: CSV sin entidades")
        print(f"  {dataset}: {df.height} entidades")
        partes.append(df.select(COLUMNAS))
    out = pl.concat(partes).filter(pl.col("nombre").is_not_null())
    out.write_parquet(SALIDA)
    return out


if __name__ == "__main__":
    df = descargar()
    print(df.group_by("registro").len())
