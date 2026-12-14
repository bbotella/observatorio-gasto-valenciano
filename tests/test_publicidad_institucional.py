import pandas as pd

from analysis import publicidad_institucional as pi
from ingest import publicidad_institucional as ing


def test_importe_y_titulo():
    assert ing.importe("79.138,33 €") == 79138.33
    assert ing.importe("Cost sense IVA") is None
    t = "RELACIÓ DE MITJANS … TRAMITATS PER PRESIDÈNCIA- EXERCICI 2019"
    assert ing.organismo_titulo(t) == "PRESIDÈNCIA"
    assert ing.organismo_titulo("TRAMITATS PER PRESIDÈNCIA\nEXERCICI 2020") == "PRESIDÈNCIA"
    assert ing.tipo_fichero("Desglose de los expedientes de 2019 por entidades del sector "
                            "público instrumental.pdf") == ("medios", "sector_publico")  # fmt: skip
    assert ing.tipo_fichero("Cost de les campanyes de 2024 per departaments.pdf") == (
        "campanas", "departamentos")  # fmt: skip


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
