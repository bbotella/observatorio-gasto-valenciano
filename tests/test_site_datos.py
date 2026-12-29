"""Cada fichero de datos que usan las páginas del portal debe estar en site/src/data.

Si una página nueva usa una tabla que todavía no ha generado «Actualizar datos», el build de
«Publicar web» falla («Not found: /data/…»). Al añadir una tabla, súbela con la página
(``uv run python -m analysis.export_site`` y ``git add site/src/data/<tabla>.parquet``)."""

import hashlib
from pathlib import Path

import duckdb
import polars as pl
import pytest
from polars.testing import assert_frame_equal

from analysis.portal import estudios, operaciones
from analysis.portal.control import comprobar_manifiesto
from pipeline.verificar_publicacion import adjuntos, cotejar

SITE = Path(__file__).resolve().parents[1] / "site" / "src"


def test_ficheros_de_datos_del_portal_existen():
    assert adjuntos(SITE)


def test_adjuntos_publicados_completos_y_del_mismo_commit(tmp_path):
    src = tmp_path / "src"
    base = src / "data"
    dist = tmp_path / "dist/_file/data"
    base.mkdir(parents=True)
    dist.mkdir(parents=True)
    (src / "components").mkdir()
    (src / "components" / "datos.js").write_text('FileAttachment("../data/mes.parquet")')
    (src / "tabla.md").write_text('FileAttachment("data/serie.json")')
    with pytest.raises(ValueError, match="ausente"):
        adjuntos(src)
    contenido = b"prueba"
    sha = hashlib.sha256(contenido).hexdigest()[:8]
    for nombre in ["serie.json", "mes.parquet"]:
        path = base / nombre
        path.write_bytes(contenido)
        fichero = dist / f"{path.stem}.{sha}{path.suffix}"
        fichero.write_bytes(contenido)
    assert cotejar(tmp_path) == (2, 12)
    fichero.write_bytes(b"pruebb")
    with pytest.raises(ValueError, match="difiere"):
        cotejar(tmp_path)
    fichero.write_bytes(contenido)
    sobrante = dist / "anterior.json"
    sobrante.write_bytes(contenido)
    with pytest.raises(ValueError, match="otra compilaci"):
        cotejar(tmp_path)
    sobrante.unlink()
    fichero.unlink()
    with pytest.raises(ValueError, match="Faltan"):
        cotejar(tmp_path)


def test_estado_y_portada_concuerdan_con_los_datos_servidos():
    comprobar_manifiesto(SITE / "data")


def test_las_fichas_publicadas_reproducen_los_totales_por_entidad_y_organismo():
    """Recalcular sobre todas las operaciones visibles, también de pequeños proveedores."""
    base = SITE / "data"
    directorio = pl.read_parquet(base / "directorio.parquet")
    assert directorio["nif"].n_unique() == directorio.height
    with duckdb.connect() as con:
        con.read_parquet(str(base / "ficha_*.parquet")).project(
            "* REPLACE (fecha::DATE AS fecha)"
        ).create_view("_portal_hechos")
        # Los directorios auxiliares pueden ampliar el periodo de una entidad
        # o añadirla sin operaciones en los cuatro registros principales.
        nombres = directorio.select("nif", "nombre", veces=pl.lit(1))
        indice = operaciones.indice(con, nombres).drop("nombre", "desde", "hasta")
        publicado = directorio.filter(pl.col("sin_importe").is_not_null()).select(indice.columns)
        assert_frame_equal(publicado.sort("nif"), indice.sort("nif"), rel_tol=0, abs_tol=0.005)

        for tabla, calcular, claves in (
            ("dependencia", estudios.concentracion, ["nif", "fuente", "anio"]),
            ("organismos", estudios.organismos, ["organo", "adm", "fuente", "anio"]),
        ):
            esperado = calcular(con).sort(claves)
            publicado = pl.read_parquet(base / f"{tabla}.parquet").sort(claves)
            assert_frame_equal(publicado, esperado, rel_tol=0, abs_tol=0.005)
