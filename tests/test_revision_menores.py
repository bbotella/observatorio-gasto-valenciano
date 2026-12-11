import pandas as pd

from analysis import revision_menores as r


def test_tokens_y_jaccard():
    a = r.tokens("Suministro de material eléctrico para el alumbrado público")
    b = r.tokens("Subministrament material electric per a l'enllumenat")
    assert "electrico" in a and "suministro" not in a
    assert r.jaccard(a, a) == 1.0 and r.jaccard(a, frozenset()) == 0.0
    assert r.jaccard(a, b) < r.SIM_OBJETO


def test_umbral_legal():
    assert r.umbral_legal("Obras", "2017-12-01") == 50_000
    assert r.umbral_legal("Servicios", "2017-12-01") == 18_000
    assert r.umbral_legal("Servicios", "2023-01-01") == 15_000
    # DA 54.ª: solo desde el 9-2-2019 y no para servicios generales
    assert r.umbral_legal("Suministros", "2023-01-01", ciencia=True, objeto="Reactivos") == 50_000
    assert r.umbral_legal("Servicios", "2023-01-01", ciencia=True, objeto="Limpieza") == 15_000
    assert r.umbral_legal("Suministros", "2018-10-01", ciencia=True, objeto="Reactivos") == 15_000
    assert r.umbral_legal("Obras", "2023-01-01", ciencia=True) == 40_000


def test_agente_ciencia_no_confunde_conselleria_de_educacion():
    assert r.RE_AGENTE_CIENCIA.search("Rectorado de la Universitat de València")
    assert r.RE_AGENTE_CIENCIA.search("Departamento de Salud de Alcoy")
    assert not r.RE_AGENTE_CIENCIA.search(
        "Dirección Territorial de Educación, Investigación, Cultura y Deporte - Valencia"
    )


def test_emergencia_excluye_planes_de_emergencia():
    s = pd.Series(
        ["OBRA DE EMERGENCIA. Reconstrucción de puentes", "Planes de autoprotección y "
         "documentos de emergencias", "Alumbrado de emergencia del polideportivo", None]
    )  # fmt: skip
    assert r.es_emergencia_objeto(s).tolist() == [True, False, False, False]


def _filas(filas):
    df = pd.DataFrame(filas, columns=["id", "f", "importe", "objeto"])
    return df.assign(org="O", nif="B1", tipo="Servicios", umbral=15_000.0,
                     f=pd.to_datetime(df["f"]))  # fmt: skip


def test_concentrado():
    # dos limpiezas el mismo día que juntas superan el umbral: la segunda alerta (por fecha
    # e id) y también la primera, porque la ventana incluye la misma fecha
    df = _filas([("a", "2025-09-04", 14_940, "Limpieza fachada"),
                 ("b", "2025-09-04", 14_775, "Limpieza interior")])  # fmt: skip
    assert r.concentrado(df) == {"a", "b"}
    # compras pequeñas y distintas a lo largo del año: no es concentrado
    cosas = "sillas mesas toldos carpas pintura bancos vallas focos lonas cables cintas copas"
    df = _filas([(str(i), f"2025-{i:02d}-01", 1_400, c)
                 for i, c in enumerate(cosas.split(), start=1)])  # fmt: skip
    assert r.concentrado(df) == set()
    # el mismo objeto repetido cada trimestre: concentrado por similitud
    df = _filas([(str(i), f"2025-{m:02d}-01", 5_000, "Mantenimiento jardines parque")
                 for i, m in enumerate((1, 4, 7, 10))])  # fmt: skip
    assert r.concentrado(df) == {"2", "3"}


def test_reglas_supera():
    df = pd.DataFrame(
        {
            "importe": [28_876_873.55, 15_300.0, 15_000.0, 20_624.66, 23_000.0],
            "umbral": [40_000.0, 15_000.0, 15_000.0, 15_000.0, 15_000.0],
            "presupuesto_sin_iva": [28_876_873.55, 12_710.7, 15_000.0, 20_624.66, 23_000.0],
            "presupuesto_con_iva": [34_941_017.0, 15_379.95, 18_150.0, 24_955.84, 27_830.0],
            "importe_adjudicacion_con_iva": [34_941_017.0, 18_513.0, 18_150.0, 24_955.84, None],
            "tramitacion_code": ["1"] * 5,
            "objeto": ["Pavimento", "Suelo porcelánico", "Reparto de correspondencia",
                       "Obra de conexión por fibra óptica", "Secuenciación de muestras"],
            "tipo_contrato": ["Obras", "Servicios", "Servicios", "Servicios", "Servicios"],
            "fecha_ref": ["2022-12-29", "2026-08-14", "2023-05-31", "2021-11-19", "2023-07-05"],
            "organo_nombre": ["Ayto.", "Ayto.", "Ayto.", "Ayto.", "Fundación Incliva"],
        }
    )  # fmt: skip
    f = r.reglas_supera(df)
    assert f["S2_magnitud"].tolist() == [True, False, False, False, False]
    assert f["S3_iva"].tolist() == [False, True, False, False, False]
    assert f["S7_igual_umbral"].tolist() == [False, False, True, False, False]
    assert f["S4_tipo_obra"].tolist() == [False, False, False, True, False]
    assert f["S6_da54"].tolist() == [False, False, False, False, True]
