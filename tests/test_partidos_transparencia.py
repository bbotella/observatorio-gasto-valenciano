"""Parser de las webs de transparencia de los partidos (fixtures sintéticas pequeñas)."""

from pathlib import Path

import pytest

from ingest import partidos_transparencia as p

FIX = Path(__file__).parent / "fixtures" / "partidos"


def leer(nombre: str) -> str:
    return (FIX / nombre).read_text(encoding="utf-8")


def test_importes():
    assert p.importes("Tesorería   T.6   35.272.779,55   31.013.954,24") == [
        35272779.55,
        31013954.24,
    ]
    # signo separado, tipos de interés y porcentajes no son importes
    assert p.importes("Gastos de personal   -        1.278.666,11 €") == [-1278666.11]
    assert p.importes("HIPOTECARIO 60.309,20  Euribor+0,6  Euribor+1,25  3,25%") == [60309.2]


def test_etiqueta():
    assert p._etiqueta("      1. Ingresos de origen público   T.11  45.857,30") == (
        "ingresos de origen publico"
    )
    assert p._etiqueta("   VI. Tesorería     T.6   1,00") == "tesoreria"
    assert p._etiqueta("  a.1) Cuotas de afiliados   1,00") == "cuotas de afiliados"


def test_partidas_pp():
    r = p.extraer_partidas(leer("pp_cuentas.txt"))
    assert r["activo_total"] == 108075028.29
    assert r["tesoreria"] == 35272779.55
    assert r["patrimonio_neto"] == 90674000.12
    assert r["deuda_entidades_credito_lp"] == 10950214.24
    assert r["deuda_entidades_credito_cp"] == 1934295.18
    assert r["deuda_entidades_credito"] == pytest.approx(12884509.42)
    assert r["ingresos_publicos"] == 45857986.30
    assert r["donaciones_legados"] == 2750.0  # no la línea «del ejercicio»
    assert r["gastos_personal"] == 15580351.73  # gastos en positivo
    assert r["resultado_ejercicio"] == 9646873.80


def test_partidas_compromis():
    r = p.extraer_partidas(leer("compromis_cta.txt"))
    assert r["ingresos_publicos"] == 1600527.16
    assert r["donaciones_legados"] == 27814.90
    assert r["gastos_personal"] == 1278666.11
    assert r["resultado_ejercicio"] == 398535.59  # no el de la actividad ordinaria
    assert "gastos_electorales" not in r  # "- €" es cero sin importe
    assert "activo_total" not in r


def test_balance_con_pasivo_negativo():
    texto = (
        "A) ACTIVO NO CORRIENTE            10,00\n"
        "TOTAL ACTIVO                     100,00\n"
        "A) PATRIMONIO NETO               -60,00\n"
        "TOTAL PATRIMONIO NETO Y PASIVO  -100,00\n"
    )
    assert p.extraer_partidas(texto)["patrimonio_neto"] == 60.0


def test_deudas_pp():
    filas = p.deudas_pp(leer("pp_cuentas.txt"))
    assert len(filas) == 5
    santander, caixa, ontinyent, sabadell, ico = filas
    assert santander["entidad_financiera"] == "BANCO SANTANDER"
    assert santander["plazo"] == "lp" and santander["capital_concedido"] == 37000000.0
    assert caixa["sede"] == "191" and p.pp_territorio(caixa["sede"]) == "Comunitat Valenciana"
    assert caixa["importe"] == 22939.85 and caixa["interes"] == "5,50%"
    assert ontinyent["plazo"] == "cp" and ontinyent["tipo_operacion"] == "POLIZA DE CREDITO"
    assert sabadell["importe"] == 2000000.0 and sabadell["electoral"]
    assert ico["entidad_financiera"] == "ICO" and ico["tipo_operacion"].startswith("ELECC")
    assert p.pp_territorio("1") == "Sede central"
    assert p.ambito_territorio("Comunitat Valenciana", "estatal") == "autonomico_cv"


def test_ingresos_territoriales_pp():
    filas = p.ingresos_territoriales_pp(leer("pp_cuentas.txt"))
    assert [(f["concepto"], f["sede"], f["importe"]) for f in filas] == [
        ("subv_autonomica_funcionamiento", "191", 696838.80),
        ("aportacion_grupo_parlamentario", "194", 310.0),
        ("aportacion_grupos_locales", "193", 239067.16),
    ]


def test_deudas_tabla_eupv():
    filas = p.deudas_tabla(leer("eupv_deute.txt"))
    assert [(f["entidad_financiera"], f["capital_concedido"], f["importe"]) for f in filas] == [
        ("Banco Popular Español, S.A/Banco Santander", 431000.0, 185603.21),
        ("Banco de Valencia/La Caixa", 229039.40, 0.0),
    ]


def test_polizas_memoria():
    (f,) = p.polizas_memoria(leer("compromis_cta.txt"))
    assert f["entidad_financiera"] == "Caixa Popular"
    assert f["capital_concedido"] == 50000.0 and f["importe"] is None


def test_donaciones_relacion():
    filas = p.donaciones_relacion(leer("donaciones.txt"))
    # la fila tras «RELACIÓN DE SUBVENCIONES» no es una donación
    assert [(f["ejercicio"], f["fecha"], f["importe"]) for f in filas] == [
        (2022, "2022-12-21", 800.0),
        (2022, "2022-12-27", 30000.0),
        (2023, "2023-12-31", 100.0),
    ]
    assert set(filas[0]) == {"ejercicio", "fecha", "importe", "cuenta_no_especifica"}


def test_prestamos_y_donaciones_cs():
    arbol = p.html_arbol((FIX / "cs_transparencia.html").read_bytes())
    ico, galicia = p.prestamos_cs(arbol)
    assert ico["ejercicio"] == 2019
    assert ico["entidad_financiera"] == "Instituto de Crédito Oficial Entidad Pública Empresarial"
    assert ico["importe"] == 5218834.0 and ico["interes"] == "4,00%" and ico["electoral"]
    assert galicia["ejercicio"] == 2016 and galicia["importe"] == 0.0
    assert galicia["capital_concedido"] == 325000.0
    don = p.donaciones_declaradas_cs(arbol, "https://ejemplo")
    assert len(don) == 2 and don[0]["ejercicio"] == 2017
    assert don[0]["importe"] == 50000.0 and don[0]["supera_25000"]
    assert don[0]["donante_nombre"] is None


def test_tipo_por_nombre():
    assert p.tipo_por_nombre("CUENTA-RESULTADOS-2017-BLOC.pdf") == "resultados"
    assert p.tipo_por_nombre("BALANCE-2025.pdf") == "balance"
    assert p.tipo_por_nombre("MEMORIA-CONSOLIDADA-2024-COMPROMIS.pdf") == "memoria"
    assert p.tipo_por_nombre("CLASSES-DE-DEUTE-2020.pdf") == "deuda"
    assert p.tipo_por_nombre("INFORME_TCU_18-19.pdf") == "informe_fiscalizacion"
    assert p.tipo_por_nombre("Informe-C.I.-2024-Compromis.pdf") == "control_interno"


def test_registro_partidos():
    df = p.registro_partidos()
    assert df["siglas"].is_unique().all()
    nifs = df["nif"].drop_nulls()
    assert nifs.str.contains(r"^[A-Z]\d{8}$").all()
    assert set(df["ambito"]) <= {"estatal", "autonomico_cv"}
