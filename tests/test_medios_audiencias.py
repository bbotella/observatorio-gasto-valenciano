import pandas as pd

from analysis import medios_audiencias as ma


def _aud():
    filas = []
    for anio in (2021, 2024):
        filas += [
            {"medio": "Diario A", "tipo_medio": "prensa", "ambito": "CV", "periodo": str(anio),
             "anio": anio, "metrica": "lectores_dia", "valor": 300_000},
            {"medio": "Diario B", "tipo_medio": "prensa", "ambito": "CV", "periodo": str(anio),
             "anio": anio, "metrica": "lectores_dia", "valor": 100_000},
        ]  # fmt: skip
    # Radio C solo por provincias: se suman las tres
    for prov, v in (("Valencia", 50), ("Alicante", 30), ("Castellón", 20)):
        filas.append({"medio": "Radio C", "tipo_medio": "radio", "ambito": prov,
                      "periodo": "2021-3ola", "anio": 2021, "metrica": "oyentes_dia",
                      "valor": v})  # fmt: skip
    return pd.DataFrame(filas)


def test_audiencia_anual_suma_provincias():
    a = ma.audiencia_anual(_aud()).set_index(["medio", "anio"])
    assert a.loc[("Radio C", 2021), "audiencia"] == 100
    assert a.loc[("Diario A", 2024), "audiencia"] == 300_000


def test_cruce_ratio():
    emp = pd.DataFrame({"medio": ["Diario A", "Diario B"], "empresa": ["A SA", "B SL"],
                        "nif": ["A11111111", "B22222222"], "grupo": ["G1", "G2"]})  # fmt: skip
    rec = pd.DataFrame({
        "clave": ["A11111111", "B22222222"], "receptor": ["A SA", "B SL"],
        "ambito": ["autonomica", "autonomica"], "anio": [2024, 2024],
        "contratos": [3000.0, 9000.0]})  # fmt: skip
    c = ma.cruce(ma.audiencia_anual(_aud()), emp, rec)
    x = c[(c["via"] == "gva") & (c["periodo"] == "despues")].set_index("clave")
    assert set(c["periodo"]) == {"antes", "despues"}
    # B tiene el 25 % de la audiencia y el 75 % del dinero: ratio 3
    assert abs(x.loc["B22222222", "ratio"] - 3) < 1e-9
    assert abs(x.loc["A11111111", "euros_por_mil"] - (1000 / 300)) < 1e-9
