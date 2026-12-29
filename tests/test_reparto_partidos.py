"""Una adjudicación compartida no cambia de proveedor al cambiar el orden de entrada."""

import duckdb
import pandas as pd
import polars as pl
import pytest

from analysis import ciclo_electoral, partidos
from analysis.portal import control
from ingest import entidades_credito
from pipeline.periodos import PRIMER_ANIO


def _almacen(invertido):
    con = duckdb.connect()
    con.execute("""
        CREATE TABLE contratos AS
        SELECT id, 'ADJ' AS estado_code, CAST(total AS DOUBLE) AS importe_adjudicacion_sin_iva,
               n AS n_adjudicatarios, 'menores' AS feed, 'local' AS ambito,
               'Ente local' AS organo_nombre, 'A12345678' AS organo_nif,
               '79340000' AS cpv_principal, 'Publicidad' AS objeto, '03001' AS codigo_ine,
               'Obras' AS tipo_contrato,
               adm AS administracion, DATE '2023-01-01' + id AS fecha_ref
        FROM (VALUES (1, 100000000, 2, '03001'), (2, 500, 2, '03001'),
                     (3, 10, 1, '03001'), (4, 20, 1, '03001'),
                     (5, 800, 1, '03001'), (6, 40, 1, NULL),
                     (7, 30, 1, '03001'), (8, 40, 1, '03001')) t(id, total, n, adm);
        CREATE TABLE entes_locales_dependientes AS SELECT 'A12345678' AS nif;
        CREATE TABLE gobierno_municipal AS
            SELECT '03001' AS cod_ine, 2019 AS legislatura, 'PP' AS familia_gobernante;
        CREATE TABLE partidos_cuentas_anuales AS
          SELECT 'PP' AS partido, entidad_financiera, 2022 AS ejercicio, 20 AS importe
          FROM (VALUES ('Banco Santander'), ('BBVA'), ('Caixa Ontinyent')) t(entidad_financiera);
        CREATE TABLE sind_electoral_entidades AS
          SELECT NULL::VARCHAR AS formacion, NULL::VARCHAR AS nombre, 2022 AS eleccion,
                 NULL::VARCHAR AS tipo WHERE false;
        CREATE TABLE tcu_electorales_entidades_133 AS
          SELECT *, 1 AS importe FROM sind_electoral_entidades;
        CREATE TABLE lotes AS SELECT * FROM (VALUES
          (1, 'A39000013', 'Nombre corto', 70000000),
          (1, 'A48265169', 'BBVA', 30000000),
          (2, 'A39000013', 'Banco Santander', 50),
          (2, 'A48265169', 'BBVA', 40),
          (3, 'A39000013', 'Santander', 10),
          (4, 'A39000013', 'Santander', 20),
          (5, 'B23456789', 'Servicios de Ontinyent', 800),
          (6, 'A48265169', 'BBVA', 40),
          (7, 'A48265169', 'BBVA', 30),
          (8, 'A48265169', 'BBVA', 40))
          t(contrato_id, adjudicatario_nif, adjudicatario_nombre, importe_sin_iva);
        CREATE TABLE resultados AS SELECT *, true AS adjudicatario_unico FROM lotes;
    """)
    con.execute(
        "CREATE TABLE adjudicaciones AS SELECT * FROM lotes ORDER BY adjudicatario_nif "
        + ("DESC" if invertido else "ASC")
    )
    return con


@pytest.mark.parametrize("invertido", [False, True])
def test_bancos_y_comunicacion_respetan_lotes_y_excluyen_homonimos(invertido):
    with _almacen(invertido) as con:
        con.execute(f"SET threads={4 if invertido else 1}")
        filas = partidos.bancos_acreedores(con).set_index("banco")
        assert filas.loc["Santander", "importe_gobierno_partido"] == 70_000_030
        assert filas.loc["BBVA", "importe_gobierno_partido"] == 30_000_070
        assert filas.loc["BBVA", "sin_gobierno"] == 1
        assert filas.loc["BBVA", "contratos_otros"] == 0
        assert filas.loc["Caixa Ontinyent", "contratos_gobierno_partido"] == 0
        assert filas["sin_reparto"].sum() == 2
        pares = partidos.instrumentales_comunicacion(con).set_index("nif")
        assert set(pares.index) == {"A39000013", "A48265169"}
        assert pares.loc["A39000013", "importe"] == 70_000_030
        assert pares.loc["A48265169", "importe"] == 30_000_110
        assert pares.loc["A48265169", "contratos"] == 4
        assert pares.loc["A39000013", "max_menores_12m"] == 3


def test_fechas_de_bancos_y_comunicacion_coinciden_con_las_fichas():
    with _almacen(False) as con:
        con.execute(f"UPDATE contratos SET fecha_ref=DATE '{PRIMER_ANIO-1}-12-31' WHERE id=1")
        con.execute("UPDATE contratos SET fecha_ref=current_date+1 WHERE id=2")
        bancos = partidos.bancos_acreedores(con).set_index("banco")
        assert bancos.loc["Santander", "importe_gobierno_partido"] == 30
        assert bancos.loc["BBVA", "importe_gobierno_partido"] == 70
        assert bancos["sin_reparto"].sum() == 0
        pares = partidos.instrumentales_comunicacion(con).set_index("nif")
        assert list(pares.index) == ["A48265169"]
        assert pares.loc["A48265169", "importe"] == 110


def test_las_cuentas_bancarias_se_contrastan_solo_con_sus_fichas_de_placsp():
    with _almacen(False) as con:
        bancos = pl.from_pandas(partidos.bancos_acreedores(con))
    # Caixa Ontinyent no tiene contratos en PLACSP, BBVA tiene uno sin gobierno.
    fichas = pl.DataFrame({
        "nif": ["A39000013", "A48265169", "G46002796"],
        "fuente": ["placsp", "placsp", "gva"],
        "contratos": [4, 5, 1],
        "sin_importe": [1, 1, 0],
        "importe": [70_000_030.0, 30_000_110.0, 900.0],
    })
    control.comprobar_fichas_bancos(bancos, fichas)
    for campo, delta in (("contratos", 1), ("sin_importe", -1), ("importe", 0.01)):
        with pytest.raises(control.PerdidaCobertura, match="ficha de PLACSP"):
            control.comprobar_fichas_bancos(
                bancos, fichas.with_columns(pl.col(campo) + delta)
            )


def test_obras_con_varios_lotes_se_cuentan_una_vez():
    with _almacen(False) as con:
        con.execute("UPDATE contratos SET cpv_principal='45233000', objeto='Asfalto'")
        x = ciclo_electoral.adjudicatarios(con).set_index("anio")
        assert x.loc[2023, "contratos"] == 7
        assert x.loc[2023, "importe"] == 100_000_940
        assert x.loc[2023, "cuota_contratos_nuevos"] == pytest.approx(2 / 7)


def test_periodo_preelectoral_se_actualiza_sin_lista_de_anios():
    fechas = pd.Series(
        pd.to_datetime(
            [
                "2019-05-25",
                "2019-05-26",
                "2022-12-01",
                "2023-05-28",
                "2025-12-01",
                "2026-11-30",
                "2026-12-01",
                "2027-05-22",
                "2027-05-23",
                "2031-02-01",
            ]
        )
    )
    assert partidos._preelectoral(fechas).to_list() == [
        True,
        False,
        True,
        False,
        False,
        False,
        True,
        True,
        False,
        True,
    ]


def test_registro_de_entidades_de_credito():
    registros, docs = entidades_credito.registro()
    assert len(docs) == 2
    assert {f["banco"] for f in registros} == set(partidos.BANCOS)
    for r in registros:
        assert r["url"].endswith("#page=" + str(r["pagina"]))
        assert r["url"].startswith("https://www.bde.es/")


def test_no_publicar_repartos_antiguos_ni_totales_incompatibles(tmp_path):
    with _almacen(False) as con:
        bancos = pl.from_pandas(partidos.bancos_acreedores(con))
        comunicacion = pl.from_pandas(partidos.instrumentales_comunicacion(con))
    pl.DataFrame(entidades_credito.registro()[0]).write_parquet(
        tmp_path / "registro_bancos.parquet"
    )
    comunicacion.write_parquet(tmp_path / "partidos_instrumentales_comunicacion.parquet")
    ruta = tmp_path / "partidos_bancos_acreedores.parquet"
    bancos.write_parquet(ruta)
    control.comprobar_cruces_financieros(tmp_path)
    bancos.drop("nif").write_parquet(ruta)
    with pytest.raises(control.PerdidaCobertura, match="NIF"):
        control.comprobar_cruces_financieros(tmp_path)
    otra = bancos.head(1).with_columns(
        partido_acreedor=pl.lit("Otro"),
        importe_otros=pl.col("importe_otros") + 0.01,
    )
    pl.concat([bancos, otra]).write_parquet(ruta)
    with pytest.raises(control.PerdidaCobertura, match="formación"):
        control.comprobar_cruces_financieros(tmp_path)
