"""Ayudas y subvenciones concedidas por la Generalitat (GVA Oberta, dadesobertes.gva.es).

Datasets ``eco-gvo-subv-AAAA`` (2022 en adelante), con un CSV por mes de concesión (hasta
~400 MB). Complementan a la BDNS con:

- **importe pagado, reintegros y devoluciones** de cada concesión, que la BDNS no publica;
- tipo de concesión (concurrencia o directa), línea presupuestaria, conselleria, centro
  gestor y programa;
- marca ``partido_politico`` (ayudas a partidos) y el código BDNS para casar ambas fuentes.

Cada CSV se descarga, se reduce a las columnas útiles y se guarda en
``data/raw/gva_subv/AAAAMM.parquet``; el CSV se borra. Es reanudable: se saltan los meses
ya convertidos si la edición coincide. Los dos últimos publicados se rehacen siempre.

Uso:  uv run python -m ingest.gva_subvenciones [--desde 2022]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re

import polars as pl
from lxml import html

from ingest.http import RAW_DIR, _get, download
from ingest.publicos import GVA, recursos_gva

OUT_DIR = RAW_DIR / "gva_subv"
PRIMER_ANIO = 2022

COLUMNAS = {
    "cd_ejercicio": "ejercicio",
    "fecha_concesion": "fecha_concesion",
    "beneficiario": "beneficiario_nif",
    "nombre": "beneficiario_nombre",
    "ds_tipo_beneficiario_c": "tipo_beneficiario",
    "cod_convocatoria": "cod_convocatoria",
    "convocatoria": "convocatoria",
    "cd_bdns": "cod_bdns",
    "ds_finalidad_c": "finalidad",
    "ds_concedente_c": "concedente",
    "ds_conselleria_c": "conselleria",
    "ds_centro_gestor_c": "centro_gestor",
    "ds_programa_c": "programa",
    "ds_tipo_concesion_c": "tipo_concesion",
    "ds_capitulo_c": "capitulo",
    "ds_linea_c": "linea",
    "ds_tipo_ayuda_c": "tipo_ayuda",
    "importe": "importe",
    "pagado": "pagado",
    "reintegros": "reintegros",
    "devoluciones": "devoluciones",
    "imp_financ_europ": "financiacion_ue",
    "partido_politico": "partido_politico",
    "base_reguladora": "base_reguladora",
    "url_publi": "url_publicacion",
    "ds_provincia": "provincia",
    "ds_comarca": "comarca",
}
NUMERICAS = ("importe", "pagado", "reintegros", "devoluciones", "financiacion_ue")
_MES = re.compile(r"_(\d{6})-\d{8}\.csv$")


def recursos(anio: int, hoy: dt.date | None = None) -> list[tuple[str, str]]:
    """[(AAAAMM, url)] de los CSV mensuales del dataset de ``anio`` (vacío si no existe)."""
    hoy = hoy or dt.date.today()
    sin_publicar = anio == hoy.year and not any(OUT_DIR.glob(f"{anio}??.parquet"))
    pagina = _get(f"{GVA}eco-gvo-subv-{anio}")
    if pagina.status_code == 404 and sin_publicar:
        return []
    pagina.raise_for_status()
    out = {}
    recursos_anuales = recursos_gva(html.fromstring(pagina.content))
    if not recursos_anuales and sin_publicar:
        return []
    for url in recursos_anuales:
        if (m := _MES.search(url)) and m[1].startswith(str(anio)):
            if not 1 <= int(m[1][-2:]) <= 12:
                raise ValueError("Mes de concesión incorrecto")
            if m[1] > hoy.strftime("%Y%m"):
                continue
            out[m[1]] = max(out.get(m[1], url), url, key=lambda x: x[-12:])
    if not out:
        raise ValueError(f"No se reconocen los CSV de concesiones de {anio}")
    return sorted(out.items())


def normalizar(df: pl.DataFrame) -> pl.DataFrame:
    presentes = [c for c in COLUMNAS if c in df.columns]
    df = df.select(presentes).rename({c: COLUMNAS[c] for c in presentes})
    return df.with_columns(
        pl.col("fecha_concesion").str.to_date("%d/%m/%Y", strict=False),
        *(
            pl.col(c).str.replace(",", ".").cast(pl.Float64, strict=False)
            for c in NUMERICAS
            if c in df.columns
        ),
        pl.col("beneficiario_nif").str.strip_chars().str.to_uppercase(),
        (pl.col("partido_politico") == "S").alias("partido_politico")
        if "partido_politico" in df.columns
        else pl.lit(None, dtype=pl.Boolean).alias("partido_politico"),
    )


def convertir(mes: str, url: str) -> int:
    csv = OUT_DIR / f"{mes}.csv"
    download(url, csv, overwrite=True)
    df = pl.read_csv(
        csv, separator=";", infer_schema=False, encoding="utf8-lossy", truncate_ragged_lines=True
    )
    out = normalizar(df)
    if not out.height or not {"importe", "beneficiario_nif", "pagado", "cod_bdns"} <= set(
        out.columns
    ):
        raise ValueError("CSV de ayudas vacío o sin las columnas esperadas")
    ruta = OUT_DIR / f"{mes}.parquet"
    if ruta.exists() and out.height < pl.scan_parquet(ruta).select(pl.len()).collect().item() * 0.9:
        raise ValueError(f"Pérdida de concesiones en {mes}")
    out.write_parquet(ruta.with_suffix(".part"), compression="zstd")
    ruta.with_suffix(".part").replace(ruta)
    csv.unlink()
    return out.height


def descargar(desde: int = PRIMER_ANIO, *, completo=False) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pendientes, fallos = [], []
    for anio in range(desde, dt.date.today().year + 1):
        try:
            pendientes.extend(recursos(anio))
        except Exception as e:
            print(f"FALLO índice {anio}: {type(e).__name__}", flush=True)
            fallos.append(str(anio))
    rehacer = {m for m, _ in pendientes[-2:]}
    for mes, url in pendientes:
        # La Generalitat sustituye también ficheros de ejercicios cerrados al revisar
        # concesiones, pagos y reintegros. El nombre del recurso contiene la fecha de edición.
        version = OUT_DIR / f"{mes}.url"
        if (
            not completo
            and (OUT_DIR / f"{mes}.parquet").exists()
            and mes not in rehacer
            and version.exists()
            and version.read_text() == url
        ):
            continue
        try:
            n = convertir(mes, url)
            version.write_text(url)
            print(f"OK {mes}: {n} concesiones", flush=True)
        except Exception as e:  # sigue con el resto; se reintenta en la próxima ejecución
            print(f"FALLO {mes}: {type(e).__name__}", flush=True)
            fallos.append(mes)
    if fallos:
        raise RuntimeError("Subvenciones pendientes de actualizar en " + ", ".join(fallos))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--desde", type=int, default=PRIMER_ANIO)
    descargar(ap.parse_args().desde)
