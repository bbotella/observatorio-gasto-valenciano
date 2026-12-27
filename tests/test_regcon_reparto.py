"""Una inscripción de REGCON puede abarcar varios lotes, empresas y fechas."""

import json
from pathlib import Path

import duckdb
import polars as pl
import pytest

from analysis import export_site as web
from analysis.portal import control
from ingest import gva_oberta
from warehouse import build as w


@pytest.fixture
def lotes():
    fichero = Path(__file__).parent / "fixtures" / "gva_oberta" / "regcon_2020.csv"
    base = gva_oberta.normalizar_contratos(gva_oberta.leer_csv_gva(fichero)).row(0, named=True)
    return [
        base
        | {
            "fecha_emergencia": None,
            "numero_de_lotes": 3,
            "concepto": concepto,
            "adjudicatario_nif": nif,
            "adjudicatario_nif_original": nif,
            "adjudicatario_nombre": f"Empresa {nif}",
            "fecha_adjudicacion": "2019-12-03" if concepto == "B" else "2020-01-02",
            "imp_adjud_sin_iva": 65.0,
            "importe_lote_sin_iva": importe,
            "importe_lote_iva": 2.0,
            "importe_total_lote": importe + 2,
            "importe_definitivo_lote": importe + 2,
        }
        for concepto, nif, importe in [
            ("A", "B12345678", 20.11),
            ("B", "B22345678", 15.0),
            ("C", "B12345678", 29.89),
        ]
    ]


def _crear(tmp_path, entradas):
    fichero = tmp_path / "contratos.jsonl"
    fichero.write_text("".join(json.dumps(r, default=str) + "\n" for r in entradas))
    con = duckdb.connect()
    w.ejecutar_script(con, w._MACROS_SQL)
    w.ejecutar_script(con, w._REGCON_SQL.format(path=fichero))
    return con


def test_reparto_estable_con_duplicado_dana(tmp_path, lotes):
    lotes.append(
        lotes[0]
        | {
            "fuente": "eco-contratos-dana",
            "fecha_emergencia": "2019-11-28",
            "imp_adjud_sin_iva": 500.0,
        }
    )
    for entradas in (lotes, reversed(lotes)):
        with _crear(tmp_path, entradas) as c:
            assert c.sql("""SELECT fecha_ref::VARCHAR, importe_adjudicacion_sin_iva, dana
                            FROM contratos_regcon""").fetchall() == [("2019-12-03", 65, True)]
            assert c.sql("""SELECT fechas_adjudicacion, filas_registro, adjudicatario_nif,
                                   adjudicatario_nombre, fecha_emergencia::VARCHAR, reparto
                            FROM regcon""").fetchall() == [
                (2, 3, None, None, "2019-11-28", "Por lotes")
            ]
            assert c.sql("""SELECT adjudicatario_nif, filas, importe_atribuible
                            FROM regcon_por_proveedor ORDER BY 1""").fetchall() == [
                ("B12345678", 2, 50),
                ("B22345678", 1, 15),
            ]


@pytest.mark.parametrize(
    ("cambio", "motivo"),
    [
        ({"importe_lote_sin_iva": 20.10}, "Suma distinta"),
        ({"importe_definitivo_lote": 22.10}, "Importes finales distintos o incompletos"),
        ({"adjudicatario_nif": None}, "Falta identificación"),
        ({"concepto": "B"}, "Desglose ambiguo"),
    ],
)
def test_sin_prorratear_si_no_cuadra(tmp_path, lotes, cambio, motivo):
    lotes[0].update(cambio)
    with _crear(tmp_path, lotes) as c:
        assert c.sql("SELECT reparto FROM regcon").fetchall() == [(motivo,)]
        assert c.sql("""SELECT count(*), sum(importe_atribuible)
                        FROM adjudicaciones_regcon""").fetchall() == [(2, None)]


def test_unico_y_sin_numero_de_lotes(tmp_path, lotes):
    unicos = [r | {"adjudicatario_nif": "B12345678", "importe_lote_sin_iva": 2} for r in lotes]
    with _crear(tmp_path, unicos) as c:
        assert c.sql(
            """SELECT reparto, importe_atribuible FROM adjudicaciones_regcon"""
        ).fetchall() == [("Único", 65)]
    lotes[2]["adjudicatario_nif"] = "B32345678"
    with _crear(tmp_path, [r | {"numero_de_lotes": 0} for r in lotes]) as c:
        assert c.sql("""SELECT reparto, count(importe_atribuible)
                        FROM adjudicaciones_regcon GROUP BY 1""").fetchall() == [
            ("Por adjudicatario", 3)
        ]


def test_rechazar_cabecera_incoherente(tmp_path, lotes):
    lotes[1]["imp_adjud_sin_iva"] = 65.01
    with pytest.raises(duckdb.Error, match="incompatibles"):
        _crear(tmp_path, lotes)


def test_publicacion_y_cuadre_de_fichas(tmp_path, lotes, monkeypatch):
    monkeypatch.setattr(web, "OUT", tmp_path)
    monkeypatch.setattr(control, "PARTES", 1)
    with _crear(tmp_path, lotes) as c:
        web._exporta_reparto_regcon(c)
        c.sql("""SELECT 'REGCON' AS fuente, r.registro_id AS identificador, r.filas_registro,
                  r.adjudicatario_nif AS nif, r.importe_atribuible AS importe,
                  r.filas AS filas_proveedor, fecha_ref::VARCHAR AS fecha, r.reparto
                  FROM regcon_por_proveedor r JOIN contratos_regcon c ON c.id=r.registro_id
              """).pl().write_parquet(tmp_path / "ficha_00.parquet")
    control.comprobar_repartos_regcon(tmp_path, 1)
    with pytest.raises(control.PerdidaCobertura, match="recuento"):
        control.comprobar_repartos_regcon(tmp_path, None)
    contratos = tmp_path / "regcon_repartos.parquet"
    original = pl.read_parquet(contratos)
    for k in ("anio", "inscripcion"):
        original.with_columns(pl.col(k) + 1).write_parquet(contratos)
        with pytest.raises(control.PerdidaCobertura, match="Ejercicio"):
            control.comprobar_repartos_regcon(tmp_path, 1)
    original.write_parquet(contratos)
    ruta = tmp_path / "regcon_participantes.parquet"
    participantes = pl.read_parquet(ruta)
    assert participantes["desglose"].to_list() == ["20.11|29.89", "15.00"]
    participantes.with_columns(pl.lit("20.11|29.90").alias("desglose")).write_parquet(ruta)
    with pytest.raises(control.PerdidaCobertura, match="detalle"):
        control.comprobar_repartos_regcon(tmp_path, 1)
    participantes.with_columns(pl.lit(65).alias("importe")).write_parquet(ruta)
    with pytest.raises(control.PerdidaCobertura, match="fichas"):
        control.comprobar_repartos_regcon(tmp_path, 1)
