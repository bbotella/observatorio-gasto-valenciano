import pandas as pd

from analysis.revision_subvenciones import (
    anio_nif,
    anonimizar,
    clasificar,
    cruce_incoherente,
    rasgos,
    wilson,
)


def _fila(**kw):
    base = {
        "tipo_convocatoria": "Concesión directa - instrumental",
        "convocatoria": "",
        "conv_descripcion": "",
        "bases_reguladoras": "",
        "beneficiario_nombre": "ASOCIACION CULTURAL X",
        "beneficiario_nif": "G12345678",
        "persona_fisica": False,
        "instrumento": "SUBVENCIÓN y ENTREGA DINERARIA SIN CONTRAPRESTACIÓN",
        "concesion_directa": True,
    }
    base.update(kw)
    return base


def test_rasgos_nominativa_y_publica():
    df = pd.DataFrame(
        [
            _fila(convocatoria="SUBVENCIÓN NÓMINATIVA A LA FALLA"),
            _fila(bases_reguladoras="Ley 8/2023 de 27 de diciembre de presupuestos de la GV"),
            _fila(beneficiario_nombre="AYUNTAMIENTO DE XÀTIVA", beneficiario_nif="P4614500D"),
            _fila(beneficiario_nombre="COL OF DE FARMACEUTICOS", beneficiario_nif="Q4666001A"),
            _fila(convocatoria="LIQUIDACION 2024 DEL CONTRATO DEL SERVICIO DE TRANSPORTE"),
        ]
    )
    r = rasgos(df)
    assert r["t_nominativa"].tolist() == [True, False, False, False, False]
    assert r["t_presupuesto"].tolist() == [False, True, False, False, False]
    assert r["b_publica"].tolist() == [False, False, True, False, False]
    assert r["b_corporacion"].tolist() == [False, False, False, True, False]
    assert r["t_contrato"].tolist() == [False, False, False, False, True]


def test_anio_nif():
    bloques = pd.DataFrame({"prefijo": ["5612", "7530"], "anio": [2023.0, 2025.0]})
    nif = pd.Series(["B56121234", "G75301111", "G96589031", "B56990000", "", "12345678Z"])
    out = anio_nif(nif, bloques).tolist()
    assert out[:3] == [2023.0, 2025.0, -1.0]  # el bloque 96 no se usa desde 2019
    assert all(pd.isna(x) for x in out[3:])


def test_cruce_incoherente():
    r = {"soc_fecha": pd.Timestamp("2025-03-01"), "nif_anio": -1.0, "nif_primera": None}
    assert cruce_incoherente(r, "soc_fecha")
    r = {"soc_fecha": pd.Timestamp("2025-03-01"), "nif_anio": 2024.0, "nif_primera": None}
    assert not cruce_incoherente(r, "soc_fecha")
    r["nif_primera"] = pd.Timestamp("2024-01-01")  # concesión 14 meses antes de inscribirse
    assert cruce_incoherente(r, "soc_fecha")


def test_clasificar_directa():
    base = {
        "indicador": "directa_no_nominativa",
        "persona_fisica": False,
        "b_publica": False,
        "t_nominativa": False,
        "t_presupuesto": False,
        "t_ley": False,
        "t_contrato": False,
        "financiero": False,
        "concesion_directa": True,
        "n_conv": 1,
        "importe": 40_000,
    }
    assert clasificar(base) == ("señal_plausible", "directa_singular")
    assert clasificar({**base, "importe": 500}) == ("indeterminado", "directa_singular_menor")
    assert clasificar({**base, "n_conv": 300})[1] == "linea_reglada"
    assert clasificar({**base, "persona_fisica": True})[1] == "persona_fisica"
    assert clasificar({**base, "t_presupuesto": True})[0] == "artefacto_datos"


def test_wilson_y_anonimizar():
    lo, hi = wilson(0.5, 40)
    assert 0.34 < lo < 0.5 < hi < 0.66
    df = pd.DataFrame(
        {
            "persona_fisica": [True, False],
            "beneficiario_nif": ["***1234**", "B1"],
            "beneficiario_nombre": ["NOMBRE", "EMPRESA SL"],
        }
    )
    out = anonimizar(df)
    assert out["beneficiario_nombre"].isna().tolist() == [True, False]
    assert out["beneficiario_nif"].isna().tolist() == [True, False]
