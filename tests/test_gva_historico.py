"""Tests de ingest.gva_historico sobre fixtures (sin red)."""

from pathlib import Path

import polars as pl
import pytest

from ingest import gva_ckan
from ingest import gva_historico as gh

FIX = Path(__file__).parent / "fixtures" / "gva_historico"


def _total(df, **filtros):
    for k, v in filtros.items():
        df = df.filter(pl.col(k) == v)
    return round(df["importe"].sum(), 2)


# ------------------------------------------------------------------ Sindicatura


def test_listado_sindicatura():
    filas = gh.parsear_listado_sindicatura((FIX / "listado_sindicatura.html").read_bytes())
    assert [f["codigo_sindicatura"] for f in filas] == ["11100", "11910", "21301"]
    assert filas[0]["url"] == (
        "https://www.sindicom.gva.es/public/Attachment/2024/12/v_11100_x120_2023.xls"
    )
    assert filas[1]["modelo"] == "x192" and filas[1]["anio"] == 2023
    assert filas[2]["fichero"].endswith(".xlsx") and filas[2]["anio"] == 2019
    assert "Ocupació" in filas[2]["entidad"]


def test_seccion_xls():
    t = gh.leer_liquidacion_sindicatura(FIX / "seccion10_x192_2023.xls")
    assert t["titulo"].startswith("Sección 10")
    assert [c for c, _, _ in t["gasto"]] == [str(i) for i in range(1, 10)]
    assert t["ingreso"] == []
    item = {"anio": 2023, "modelo": "x192", "codigo_sindicatura": "11910", "entidad": "x"}
    df = gh.normalizar_sindicatura(item, t)
    assert df.columns == gva_ckan.COLUMNAS
    assert set(df["clasificacion"]) == {"organica"}
    assert set(df["codigo"]) == {"10"} and set(df["entidad_codigo"]) == {"G001"}
    assert df["descripcion"][0] == "Sanidad Universal y Salud Pública"
    assert _total(df, fase="reconocido") == 9_330_797_546.81
    assert _total(df, fase="inicial") == 8_258_826_070.0
    assert _total(df, fase="pagado", capitulo="1") == 3_767_129_787.07
    assert set(df["fase"]) == {"inicial", "definitivo", "comprometido", "reconocido", "pagado"}


def test_administracion_xlsx():
    t = gh.leer_liquidacion_sindicatura(FIX / "ag_x120_2024.xlsx")
    item = {"anio": 2024, "modelo": "x120", "codigo_sindicatura": "11100", "entidad": "x"}
    df = gh.normalizar_sindicatura(item, t)
    assert set(df["clasificacion"]) == {"economica"} and set(df["nivel"]) == {1}
    assert set(df["tipo"]) == {"gasto", "ingreso"}
    # mismo total que NEFIS 2024 (G001, obligaciones reconocidas)
    assert _total(df, tipo="gasto", fase="reconocido") == 32_308_707_252.66
    assert _total(df, tipo="gasto", fase="inicial") == pytest.approx(29_732_195_350, rel=1e-6)
    assert set(df.filter(pl.col("tipo") == "ingreso")["fase"]) <= {
        "inicial",
        "definitivo",
        "reconocido",
        "pagado",
    }


def test_codigo_nefis():
    assert gh.codigo_nefis("LABORA Servei Valencià d'Ocupació i Formació") == "0053"
    assert gh.codigo_nefis("Institut Valencià de Seguratat i Salut en el Treball") == "0072"
    assert gh.codigo_nefis("Agència Valenciana de Foment i Garantia Agrària") is None
    item = {
        "anio": 2024,
        "modelo": "x120",
        "codigo_sindicatura": "21403",
        "entidad": "Agència Valenciana de Foment i Garantia Agrària",
    }
    t = {"titulo": None, "gasto": [("1", "Personal", {"reconocido": 5.0})], "ingreso": []}
    assert gh.normalizar_sindicatura(item, t)["entidad_codigo"][0] == "SC21403"


# ------------------------------------------------------------------ Hacienda


def test_liquidacion_ccaa():
    cap = gh.leer_liquidacion_ccaa_capitulos(FIX / "DescargaEconomicaDC_17_2024.xlsx")
    fun = gh.leer_liquidacion_ccaa_funcional(FIX / "DescargaFuncionalCapDC_17_2024.xlsx")
    df = gh.normalizar_liquidacion_ccaa(2024, cap, fun)
    assert df.columns == gva_ckan.COLUMNAS
    eco = df.filter(pl.col("clasificacion") == "economica")
    rec = _total(eco, tipo="gasto", fase="reconocido")
    assert rec == 32_601_612_480.0  # miles de euros -> euros
    assert set(eco["fase"]) == {"inicial", "definitivo", "reconocido", "pagado"}
    prog = df.filter(pl.col("clasificacion") == "programa")
    # áreas (nivel 1) y políticas (nivel 2) suman lo mismo que los capítulos
    for nivel in (1, 2):
        assert _total(prog, nivel=nivel) == pytest.approx(rec, abs=1000)
    assert set(prog["capitulo"]) <= {str(i) for i in range(1, 10)}
    assert "31" in set(prog["codigo"])  # Sanidad


def test_ejecucion_mensual():
    t = gh.leer_ejecucion_mensual(FIX / "cimcanet_2025_M12_17.xlsx")
    df = gh.normalizar_ejecucion_mensual(2025, 12, t)
    gas = df.filter(pl.col("tipo") == "gasto")
    assert set(gas["fase"]) == {
        "inicial",
        "definitivo",
        "comprometido",
        "reconocido",
        "pagado",
        "pagado_cerrados",
    }
    assert _total(gas, fase="reconocido", codigo="1") == 8_952_844_210.0
    assert _total(gas, fase="reconocido") == pytest.approx(34_254_401_500, abs=100)
    # filas de desglose (IRPF, Fondo de Garantía…) no se cuelan: solo capítulos
    assert set(df["codigo"]) <= {str(i) for i in range(1, 10)}
    assert set(df["mes"]) == {12}


def test_elegir_periodo():
    p19 = ["Diciembre (P)", "Diciembre (A)", "Noviembre", "Enero"]
    assert gh.elegir_periodo(p19, 12) == "Diciembre (A)"
    assert gh.elegir_periodo(["Diciembre(P)", "Noviembre"], 12) == "Diciembre(P)"
    assert gh.elegir_periodo(["Septiembre", "Agosto"], 8) == "Agosto"
    with pytest.raises(ValueError):
        gh.elegir_periodo(["Septiembre"], 12)


# ------------------------------------------------------------------ NEFIS y cuadre


def test_nefis_por_seccion_y_cuadre():
    csv = pl.read_csv(FIX / "nefis_g001_2024_muestra.csv", separator=";", infer_schema=False)
    sec = gh.nefis_por_seccion(csv)
    assert sec.columns == gva_ckan.COLUMNAS
    assert set(sec["codigo"]) == {"10", "17"} and set(sec["mes"]) == {12}
    assert sec.filter(pl.col("codigo") == "10")["descripcion"][0] == "Sanidad"

    nef = gva_ckan.normalizar_ejecucion(csv, "gasto")
    cap = gh.nefis_por_capitulo(nef)
    assert set(cap["codigo"]) == {"1", "6"} and set(cap["nivel"]) == {1}
    # la vista orgánica y la económica agregada suman lo mismo
    for fase in ("inicial", "reconocido"):
        assert _total(cap, fase=fase) == pytest.approx(_total(sec, fase=fase), abs=0.01)
    c = gh.cuadre(pl.concat([cap, sec]))
    assert c["fuente"].to_list() == ["gva_nefis_gastos"]
