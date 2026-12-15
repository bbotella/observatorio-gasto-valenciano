import pandas as pd

from analysis import publicidad_institucional as pi
from ingest import publicidad_institucional as ing


def test_importe_y_titulo():
    assert ing.importe("79.138,33 €") == 79138.33
    assert ing.importe("Cost sense IVA") is None
    pre = "RELACIÓ DE MITJANS DE COMUNICACIÓ DELS EXPEDIENTS DE PUBLICITAT "
    casos = {
        "TRAMITATS PER PRESIDÈNCIA- EXERCICI 2019": "PRESIDÈNCIA",
        "TRAMITATS PER\nPRESIDÈNCIA EXERCICI 2020": "PRESIDÈNCIA",
        "TRAMITATS PEL CONSORCI DE MUSEUS - EXERCICI 2021": "CONSORCI DE MUSEUS",
        "TRAMITAS PEL\nPALAU DE LES ARTS EXERCICI 2023": "PALAU DE LES ARTS",
        "TRAMITAT PER\nLA SOCIETAT DE PROJECTES - (SPTCV) - EXERCICI 2023":
            "SOCIETAT DE PROJECTES - (SPTCV)",
        "TRAMITATS PERL L' IVACE- EXERCICI 2019": "IVACE",
        "TRAMITATS\nLA CIUTAT DE LES ARTS - (CACSA) - EXERCICI 2023":
            "CIUTAT DE LES ARTS - (CACSA)",
        "DEL PALAU DE LES ARTS TRAMITATS PER LA CONSELLERIA D’EDUCACIÓ – EXERCICI 2020":
            "PALAU DE LES ARTS",
        "TRAMITATS PER L’IVAM – EXERCICI 2019": "IVAM",
    }  # fmt: skip
    for t, org in casos.items():
        assert ing.organismo_titulo(pre + t) == org, t
    assert ing.organismo_titulo("RELACIÓ DE MITJANS - SECTOR PÚBLIC - EXERCICI 2021") is None
    assert ing.tipo_fichero("Desglose de los expedientes de 2019 por entidades del sector "
                            "público instrumental.pdf") == ("medios", "sector_publico")  # fmt: skip
    assert ing.tipo_fichero("Cost de les campanyes de 2024 per departaments.pdf") == (
        "campanas", "departamentos")  # fmt: skip

    # título cortado en el PDF, sin «EXERCICI»
    assert ing.organismo_titulo(pre + "TRAMITATS PER TURISME COMUNITAT") == "TURISME COMUNITAT"


def test_parte_importe_y_bordes():
    assert ing._parte_importe("N 81.799,84 €") == ("N", "81.799,84 €")
    assert ing._parte_importe("1 4.000,00 €")[1] == "1 4.000,00 €"
    assert ing.importe(ing._parte_importe("7 69,86 €")[1]) == 769.86
    assert ing._parte_importe("Cost sense IVA") == ("Cost sense IVA", None)
    # borde dibujado en trozos
    assert ing._cubre([(10, 50), (49, 120)], 12, 118)
    assert not ing._cubre([(10, 50), (60, 120)], 12, 118)


def test_organismo_canonico():
    sp = "sector_publico"
    assert ing.organismo_canonico("L’IVC", sp) == "Institut Valencià de Cultura (IVC)"
    assert ing.organismo_canonico("INSTITUT VALENCIÀ DE CULTURA -(IVC)", sp) == (
        "Institut Valencià de Cultura (IVC)")  # fmt: skip
    assert ing.organismo_canonico("LASOCIETAT DE PROJECTES TEMÀTICS DE LA CV", sp).endswith(
        "(SPTCV)")  # fmt: skip
    d = "departamentos"
    assert ing.organismo_canonico("CONSELLERIA SANITAT", d) == "CONSELLERIA DE SANITAT"
    assert ing.organismo_canonico("CONSELLERIA DE EDUCACIÓ, CULTURA I ESPORT", d) == (
        "CONSELLERIA D'EDUCACIÓ, CULTURA I ESPORT")  # fmt: skip
    assert (
        ing.organismo_canonico(
            "CONSELLERIA D'HISENDA Y MODEL ECONÒMIC (Cofinançada pel FSE i FEDER Unió Europea)", d
        )
        == "CONSELLERIA D'HISENDA I MODEL ECONÒMIC"
    )
    j = "CONSELLERIA DE JUSTÍCIA , INTERIOR I ADMINISTRACIONS PÚBLIQUES"
    assert ing.organismo_canonico(j, d).endswith("JUSTÍCIA, INTERIOR I ADMINISTRACIÓ PÚBLICA")


def test_cabecera():
    assert pi.cabecera("LEVANTE.COM")[:2] == ("Levante-EMV", "Prensa Ibérica")
    assert pi.cabecera("Provincias, Las")[0] == "Las Provincias"
    assert pi.cabecera("CADENA REGIONAL SER VALENCIANA.")[0] == "Cadena SER"
    assert pi.cabecera("8 TV MEDITERRÁNEO")[0] == "8 Mediterráneo TV"
    assert pi.cabecera("MEDITERRÁNEO")[0] == "Mediterráneo"
    assert pi.cabecera("METROPOLI")[1] == "Otros"  # no es publicidad exterior
    assert pi.cabecera(None)[1] == "Otros"


def test_audiencia_compara_mismo_soporte():
    m = pd.DataFrame({
        "anio": [2024] * 4, "cabecera": ["Levante-EMV", "Levante-EMV", "Las Provincias", "COPE"],
        "tipo": ["prensa", "prensa digital", "prensa", "radio"],
        "importe": [300.0, 999.0, 100.0, 50.0]})  # fmt: skip
    aud = pd.DataFrame({
        "medio": ["Levante-EMV", "Las Provincias", "COPE"],
        "tipo_medio": ["prensa"] * 2 + ["radio"],
        "anio": [2023] * 3, "audiencia": [100.0, 100.0, 10.0]})  # fmt: skip
    r = pi.audiencia(m, aud).set_index(["tipo", "cabecera"])
    # el dinero web de Levante no cuenta contra sus lectores en papel
    assert r.loc[("prensa", "Levante-EMV"), "cuota_dinero"] == 0.75
    assert r.loc[("prensa", "Levante-EMV"), "ratio"] == 1.5
