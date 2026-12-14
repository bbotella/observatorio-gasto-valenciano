import pandas as pd

from analysis import medios


def test_tipo_receptor():
    assert medios.tipo_receptor("ZENITHBRMEDIA, S.A.") == "agencia"
    assert medios.tipo_receptor("Havas Media Group Levante S.L.") == "agencia"
    assert medios.tipo_receptor("EDITORIAL PRENSA VALENCIANA SA") == "medio"
    assert medios.tipo_receptor("UNIPREX, S.A.U.") == "medio"
    assert medios.tipo_receptor("RADIO CASTELLON SA") == "medio"
    assert medios.tipo_receptor("JCDECAUX ESPAÑA S.L.U.") == "exterior"
    # falsos amigos
    assert medios.tipo_receptor("EXPLORACIONES RADIOLÓGICAS ESPECIALES, S.L.") == "otro"
    assert medios.tipo_receptor("RADIO TAXI METROPOLITANO DE VALENCIA, S.L.U.") == "otro"
    assert medios.tipo_receptor("ADESAL TELECOM, S.L.") == "otro"
    assert medios.tipo_receptor("CHM OBRAS E INFRAESTRUCTURAS, UTE MASCARAT") == "otro"
    assert medios.tipo_receptor(None) == "otro"


def test_objeto_publicidad():
    import re

    si = ["Inserción de anuncios en prensa", "Cuñas de radio fiestas", "Plan de medios 2025",
          "Servicio de publicidad institucional"]  # fmt: skip
    no = ["Suministro de vacunas antigripales", "Empresas de inserción social"]
    for t in si:
        assert re.search(medios.RE_OBJETO, t) and not re.search(medios.RE_OBJETO_NO, t), t
    for t in no:
        assert not re.search(medios.RE_OBJETO, t) or re.search(medios.RE_OBJETO_NO, t), t


def test_nombre_normalizado_y_clave():
    assert medios.nombre_normalizado("Zenith Br Media, S.A.") == "ZENITH BR MEDIA"
    assert medios.nombre_normalizado("ZENITH BR MEDIA SA") == "ZENITH BR MEDIA"
    df = pd.DataFrame({"nif": ["A1", None, None], "receptor": ["Zenith Br Media, S.A.",
                       "ZENITH BR MEDIA SA", "Otra SL"]})  # fmt: skip
    assert medios._clave_receptor(df).tolist() == ["A1", "A1", "OTRA"]


def test_sin_duplicados_placsp_regcon():
    f = pd.to_datetime(["2024-01-10"] * 3)
    p = pd.DataFrame({"ambito": ["autonomica", "autonomica", "local"], "nif": ["A1"] * 3,
                      "importe": [1000.0, 2000.0, 1000.0], "fecha": f})  # fmt: skip
    r = pd.DataFrame({"nif": ["A1"], "importe": [1000.2], "fecha": pd.to_datetime(["2024-02-20"])})
    out = medios._sin_duplicados(p, r)
    # el primero está en el REGCON; el local nunca se quita
    assert out["importe"].tolist() == [2000.0, 1000.0]


def test_cambio_gobierno():
    c = pd.DataFrame({
        "ambito": ["autonomica"] * 3, "clave": ["A", "A", "B"],
        "receptor": ["A SL", "A SL", "B SL"],
        "tipo_receptor": ["medio"] * 3, "importe": [400.0, 100.0, 50.0],
        "fecha": pd.to_datetime(["2020-01-01", "2024-01-01", "2024-02-01"])})  # fmt: skip
    r = medios.cambio_gobierno(c, pd.Timestamp("2025-07-01")).set_index("clave")
    assert r.loc["A", "base_anual"] == 100.0 and r.loc["B", "cambio"] == "nuevo"
    assert abs(r.loc["A", "cuota_estudio"] - 100 / 150) < 1e-9
