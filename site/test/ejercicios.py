"""Prueba de navegación con un año adicional, sin modificar la exportación real."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import polars as pl

WEB = Path(__file__).resolve().parents[1]
DATOS = WEB / "src/data"
TABLAS = [
    "gva_capitulos",
    "eell_capitulos",
    "eell_pares",
    "subv_gva_concedentes",
    "contratos_anual",
    "bop_fondo",
    "bop_anuncios",
    "caja_mes",
    "caja_centros",
    "deuda",
    "alertas_resumen",
    "organos",
    "contratos_alertas",
]


def preparar(carpeta):
    """Duplicar un ejercicio y dejar un hueco. No se debe ofrecer el año intermedio."""
    meta = json.loads((DATOS / "meta.json").read_bytes())
    antes = meta["cobertura_contratos"]
    ultimo = max(int(r["anio"]) for r in antes)
    tablas = {t: pl.read_parquet(DATOS / f"{t}.parquet") for t in TABLAS}
    anio = max(ultimo, *(int(a["anio"].max()) for a in tablas.values())) + 2
    for nombre, datos in tablas.items():
        if nombre == "contratos_anual":
            # Las dos plataformas no necesariamente estrenan ejercicio el mismo día.
            recorte = datos.filter(pl.col("anio") == pl.col("anio").max().over("fuente"))
            regcon = recorte.filter(pl.col("fuente") == "gva")["n"].sum()
        else:
            recorte = datos.filter(pl.col("anio") == datos["anio"].max())
        nuevas = recorte.with_columns(pl.lit(anio).cast(datos.schema["anio"]).alias("anio"))
        pl.concat([datos, nuevas]).write_parquet(carpeta / f"{nombre}.parquet")
    adicionales = [
        dict(r, anio=anio, desde=f"{anio}-01-02", hasta=f"{anio}-01-04")
        for r in antes
        if int(r["anio"]) == ultimo
    ]
    meta["cobertura_contratos"] = antes + adicionales
    (carpeta / "meta.json").write_text(json.dumps(meta))
    resumen = json.loads((DATOS / "resumen.json").read_bytes())
    resumen["actualizado"] = f"{anio}-01-05"
    (carpeta / "resumen.json").write_text(json.dumps(resumen))
    return {
        "anio": anio,
        "anterior": int(tablas["subv_gva_concedentes"]["anio"].max()),
        "regcon": regcon,
        "locales": sum(r["n"] for r in adicionales if r["ambito"] == "local"),
    }


if __name__ == "__main__":
    with TemporaryDirectory() as carpeta:
        caso = preparar(Path(carpeta))
        subprocess.run(
            ["node", str(WEB / "test/navegacion.js"), carpeta, json.dumps(caso)], check=True
        )
