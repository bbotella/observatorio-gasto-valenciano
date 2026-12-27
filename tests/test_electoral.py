from pathlib import Path

import polars as pl
import pytest

from ingest import electoral

FIX = Path(__file__).parent / "fixtures" / "electoral"


# --- Reglas LOREG -----------------------------------------------------------


@pytest.mark.parametrize(
    ("poblacion", "esperado"),
    [
        (80, 3),
        (100, 3),
        (101, 5),
        (250, 5),
        (984, 7),
        (1085, 9),
        (5001, 13),
        (20001, 21),
        (100000, 25),
        (100001, 27),  # 25 + 1 = 26, par -> 27
        (338577, 29),  # Alicante 2023
        (792492, 33),  # València (padrón 2022): 25 + 7 = 32, par -> 33
    ],
)
def test_concejales_por_poblacion(poblacion, esperado):
    assert electoral.concejales_por_poblacion(poblacion) == esperado


def test_dhondt_valencia_2023():
    # València 2023 (dadesobertes, suma de mesas; candidaturas >= 0,4 %). Válidos 414.225.
    votos = {
        "PP": 151678,
        "Compromís": 99343,
        "PSPV": 78647,
        "Vox": 52708,
        "Podem": 9694,
        "Cs": 9569,
        "PACMA": 3668,
        "VLC": 1754,
    }
    r = electoral.dhondt(votos, 33, validos=414225)
    assert r == {
        "PP": 13,
        "Compromís": 9,
        "PSPV": 7,
        "Vox": 4,
        "Podem": 0,
        "Cs": 0,
        "PACMA": 0,
        "VLC": 0,
    }


def test_dhondt_umbral_y_empates():
    # C no llega al 5 %: queda fuera aunque su cociente diera escaño
    # C (130 de 3.000 válidos = 4,3 %) no llega al 5 %: sin umbral ganaría el 7.º escaño
    # (cocientes 600, 351, 300, 200, 175,5, 150, 130 > 120)
    votos = {"A": 600, "B": 351, "C": 130}
    assert electoral.dhondt(votos, 7, validos=3000) == {"A": 5, "B": 2, "C": 0}
    assert electoral.dhondt(votos, 7, validos=3000, umbral=0) == {"A": 4, "B": 2, "C": 1}
    # Empate de cociente: gana la candidatura con más votos totales
    r = electoral.dhondt({"A": 200, "B": 100}, 2)
    assert r == {"A": 2, "B": 0}
    assert sum(electoral.dhondt({"A": 10, "B": 10, "C": 10}, 2).values()) == 2


def test_familia_candidatura():
    f = electoral.familia_candidatura
    assert f("PP", "Partido Popular") == "PP"
    assert f("P.S.P.V.", "Partido Socialista del País Valenciano") == "PSOE/PSPV"
    assert f("COMPROMÍS MUNICIPAL", "Compromís per Barx: Compromís Municipal") == "Compromís"
    assert f("ACORD PER GUANYAR", "Compromís per Elx. Acord per Guanyar") == "Compromís"
    assert f("C's", "Ciudadanos-Partido de la Ciudadanía") == "Cs"
    assert f("CA", "Ciutadans per Alberic") == "Independientes/locales"
    assert f("VOX", "VOX") == "Vox"
    assert f("EUPV: AC", "Esquerra Unida País Valencià: Acuerdo Ciudadano") == "EUPV/Podem"
    assert f("UCIN", "Unión de Ciudadanos Independientes") == "Otros"
    assert f("JPS", "Junts per Segart") == "Independientes/locales"


# --- Parseo con fixtures reales (Aigües, 03004) -------------------------------


def test_leer_partido_gobernante_gml():
    df = electoral.leer_partido_gobernante(
        (FIX / "icv_partido_gobernante_2023_aigues.xml").read_bytes()
    )
    assert sorted(df["legislatura"]) == list(range(1979, 2024, 4))
    fila = df.filter(pl.col("legislatura") == 2023).row(0, named=True)
    assert fila["cod_ine"] == "03004"
    assert fila["provincia"] == "Alicante/Alacant"
    assert fila["partido_gobernante"] == "PSOE"
    assert fila["familia_gobernante"] == "PSOE/PSPV"
    assert df.filter(pl.col("legislatura") == 2011)["partido_gobernante"][0] == "PP"
    assert df.filter(pl.col("legislatura") == 1979)["familia_gobernante"][0] == "Otros/locales"


def _agrupado(path, anio, poblacion):
    mesas, votos = electoral.leer_resultados(path)
    df = electoral.agregar_municipio(mesas, votos, anio)
    df = df.with_columns(pl.lit(poblacion).alias("poblacion"))
    return electoral.asignar_concejales(df).sort("votos", descending=True)


def test_resultados_csv_2019():
    df = _agrupado(FIX / "locales_2019_aigues.csv", 2019, 936)
    assert df["cod_ine"].unique().to_list() == ["03004"]
    r = df.row(0, named=True)
    assert (r["censo"], r["votantes"], r["validos"], r["blancos"]) == (669, 489, 482, 3)
    assert r["participacion_pct"] == pytest.approx(73.09)
    assert dict(zip(df["siglas"], df["concejales"], strict=True)) == {
        "PSOE": 6,
        "PP": 1,
        "UCIN": 0,
        "CS": 0,  # 24/482 = 4,98 % < 5 %
    }
    assert set(df["concejales_total"]) == {7}
    assert set(df["metodo_concejales"]) == {"dhondt"}


def test_resultados_ods_2023():
    df = _agrupado(FIX / "locales_2023_aigues.ods", 2023, 1085)
    r = df.row(0, named=True)
    assert r["siglas"] == "PSOE" and r["votos"] == 383
    assert r["censo"] == 768 and r["validos"] == 567
    assert r["familia"] == "PSOE/PSPV"
    assert r["concejales_total"] == 9
    assert df["concejales"].sum() == 9
    assert r["concejales"] == 7


def test_derivar_gobierno():
    gob = electoral.leer_partido_gobernante(
        (FIX / "icv_partido_gobernante_2023_aigues.xml").read_bytes()
    )
    loc = _agrupado(FIX / "locales_2023_aigues.ods", 2023, 1085)
    d = electoral.derivar_gobierno(gob, loc).filter(pl.col("legislatura") == 2023)
    r = d.row(0, named=True)
    assert r["candidatura_gobernante"] == "PSOE"
    assert r["concejales_gobernante"] == 7
    assert r["mayoria_absoluta"] is True
    assert r["margen_mayoria"] == 2  # 7 - (9 // 2 + 1)
    assert r["cambio_partido"] is False
    assert r["gobierna_mas_votada"] is True
