"""El crédito global, la distribución y la concesión del fondo tienen fuentes distintas."""

import json

import polars as pl
import pytest

from analysis.portal import resoluciones as r
from ingest.fondos import resoluciones


def test_separar_desglose_umbrales_y_ejercicios():
    cuerpo = """Primero En la partida T0064 por un importe de 802.500 euros.
    502.500 euros (parte primera), para los municipios con menos de 75.000
    habitantes (Anexo I) y 300.000 € (resto) para los municipios restantes (anexo II).
    Segundo Abono de 300.000 euros."""
    assert r.cuantia(cuerpo) == {"dotacion": 802500, "partida": "T0064", "maximo": False}
    assert r.cuantia("Primero Cuantía global máxima de medio millón (500.000 €). Segundo")["maximo"]
    with pytest.raises(ValueError, match="incompatible"):
        r.cuantia(cuerpo.replace("802.500", "802.600"))
    with pytest.raises(ValueError, match="ambiguo"):
        r.cuantia("Primero Límites de 75.000 habitantes. Segundo")


def test_solo_asignaciones_y_rectificaciones_sin_indice_truncado(tmp_path):
    p = tmp_path / "indice.json"
    indice = {
        "content": [
            {"titulo": "RESOLUCIÓN de asignación de la línea para municipios turísticos"},
            {"titulo": "CORRECCIÓN sobre la asignación del fondo"},
            {"titulo": "ACUERDO sobre la asignación del fondo"},
        ],
        "totalElements": 3,
    }
    p.write_text(json.dumps(indice))
    assert [r.linea(x["titulo"]) for x in resoluciones(p)] == ["Turismo", "General"]
    p.write_text(json.dumps(indice | {"totalElements": 4}))
    with pytest.raises(ValueError, match="incompleto"):
        list(resoluciones(p))


def test_anexo_con_provincia_incompatible_no_pasa_a_la_ficha_del_homonimo():
    s = """ANEXO
PROVINCIA\tMUNICIPIO\tIMPORTE
Valencia\tTorrent\t9.000
Alicante\tTorrent\t1.200,50 €
"""
    a, b = r.repartir(
        r.filas_texto(s),
        {"46244": "Torrent"},
        [{"dir3": "L01462441", "estado_dir3": "V", "nif": "P4624600E", "provincia": "46"}],
    )
    assert a["ine"] == "46244" and a["vinculo"] == "Municipio"
    assert b["ine"] is None and b["dir3"] is None
    assert b["anexo"] == 1200.5 and b["vinculo"] == "Provincia incompatible"


def test_anexos_repetidos_no_se_suman_y_se_exige_coincidencia():
    ed = pl.DataFrame(
        [
            {
                "anio": 2032,
                "linea": "General",
                "signatura": "2032/1",
                "correccion": "2032/2",
                "dotacion": 8000,
                "url": "1",
                "url_cambio": "2",
            }
        ]
    )
    anexo = pl.DataFrame(
        [
            {
                "anio": 2032,
                "linea": "General",
                "signatura": "2032/2",
                "ine": "46244",
                "municipio": "Torrent",
                "dir3": "L01462441",
                "nif": "P4624600E",
                "orden": 1,
                "anexo": 7999.0,
            }
        ]
    )
    fcm = anexo.with_columns(bdns=pl.lit("71"), pdf=pl.lit("archivo"), pagina=pl.lit(2))
    t = r.enlazar(ed, anexo, fcm)
    assert t["historico_fcm"].height == 1
    assert t["historico_fcm"].item(0, "url") == "2"
    assert t["ediciones_fcm"].item(0, "desfase") == -1
    with pytest.raises(ValueError, match="No coinciden"):
        r.enlazar(ed, anexo, fcm.with_columns(anexo=pl.lit(8000.0)))


def test_anexo_escaneado_exige_huella_y_total(monkeypatch, tmp_path):
    import hashlib

    origen = tmp_path / "legado-fondo-123.pdf"
    origen.write_bytes(b"pdf de prueba")
    huella = hashlib.sha256(origen.read_bytes()).hexdigest()
    monkeypatch.setitem(r.PREVIOS, "2001/2", ("123", 999, huella))
    monkeypatch.setattr(r, "ROOT", tmp_path)
    monkeypatch.setattr(r, "recibo", lambda _: {"sha256": huella, "url": "https://example.com/1"})
    csv = tmp_path / "data/semillas/fcm/123.csv"
    csv.parent.mkdir(parents=True)
    csv.write_text("pagina;municipio;provincia;euros\n4;Torrent;València/Valencia;41000\n")
    mun = {"46244": "Torrent"}
    dir3 = [{"dir3": "L01462441", "estado_dir3": "V", "nif": "P4624600E", "provincia": "46"}]
    (x,) = r.escaneado(tmp_path, "2001/2", 41000, mun, dir3)
    assert (x["pagina"], x["ine"], x["anexo"]) == (4, "46244", 41000)
    with pytest.raises(ValueError, match="dotación"):
        r.escaneado(tmp_path, "2001/2", 40000, mun, dir3)
    origen.write_bytes(b"otro contenido")
    with pytest.raises(ValueError, match="Ha cambiado"):
        r.escaneado(tmp_path, "2001/2", 41000, mun, dir3)


@pytest.mark.parametrize(
    ("signatura", "cuantos", "suma"),
    [("2021/11317", 252, 600000000), ("2023/5774", 59, 450000000), ("2024/9486", 70, 400000011)],
)
def test_turismo_importes_sin_ajustar_redondeos(signatura, cuantos, suma):
    from analysis.portal.comun import municipios

    mun = municipios()
    directorio = [
        {"dir3": f"L01{k}1", "nif": k, "estado_dir3": "V", "provincia": k[:2]} for k in mun
    ]
    doc = {"codigoInsercion": signatura, "version": 0}
    filas = r.turismo(doc, mun, directorio)
    assert len({d["ine"] for d in filas}) == cuantos
    assert sum(round(d["anexo"] * 100) for d in filas) == suma
    with pytest.raises(ValueError, match="versión"):
        r.turismo(doc | {"version": 1}, mun, directorio)
