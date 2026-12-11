"""Tests de ``ingest.encargos`` con textos de ejemplo (sin PDF ni red)."""

from datetime import date
from pathlib import Path

from ingest.encargos import (
    COLUMNAS,
    CURADOS,
    _curado,
    euros,
    fecha_de,
    objeto_de_titulo,
    parse_dogv,
    parse_resolucion,
)

FIX = Path(__file__).parent / "fixtures" / "encargos"


def _paginas(nombre: str) -> list[str]:
    return (FIX / nombre).read_text(encoding="utf-8").split("\f")


def test_euros():
    assert euros("1.083.671,97") == 1083671.97
    assert euros("300.000,00") == 300000.0
    assert euros(None) is None


def test_fecha_texto_valenciano():
    from ingest.encargos import _FECHA_TXT

    m = _FECHA_TXT.search("la Intervenció en data 19 d´octubre de 2018 procedeix")
    assert fecha_de(m) == date(2018, 10, 19)
    m = _FECHA_TXT.search("RESOLUCIÓN de 25 de junio 2020")
    assert fecha_de(m) == date(2020, 6, 25)


def test_objeto_de_titulo():
    t = (
        "RESOLUCIÓ D'APROVACIÓ DE L'ENCÀRREC DE L'AVSRE AL MITJÀ PROPI TRAGSA PER A "
        "L´EXECUCIÓ D´ACTUA-\nCIONS D´EMERGENCIA EN LA COMUNITAT VALENCIANA."
    )
    assert objeto_de_titulo(t) == "Execució d´actuacions d´emergencia en la Comunitat Valenciana."


def test_parse_resolucion():
    r = parse_resolucion(_paginas("resolucion_avsre.txt"))
    assert r["codigo"] == "EG18_15"
    assert r["medio_propio"] == "TRAGSA"
    assert r["organo_encargante"].startswith("Agència Valenciana de Seguretat")
    assert r["importe"] == 410991.63
    assert r["importe_base"] == "sin_iva"
    assert r["plazo"] == "4 meses"
    assert r["fecha"] == date(2018, 10, 25)
    assert r["ultimo_tramite"] == date(2018, 10, 19)
    assert r["es_emergencia"] is True
    assert r["tipo"] == "encargo"
    assert r["objeto"].startswith("Eliminació de la vegetació de les urbanitzacions Montesol")


def test_parse_resolucion_no_aplica():
    assert parse_resolucion(["Num. 9000 / 19.01.2021 2478\nConvenio de encomienda"]) is None


def test_parse_dogv():
    d = parse_dogv(_paginas("dogv.txt"))
    assert d["dogv_ref"] == "2022/5319"
    assert d["dogv_fecha"] == date(2022, 6, 10)
    assert d["dogv_num"] == 9359


def test_curados_por_referencia_dogv():
    c = _curado("lo-que-sea.pdf", "2022/5319")
    assert c["tipo"] == "prorroga"
    assert c["medio_propio"].startswith("IVACE")


def test_curados_coherentes():
    tipos = {"encargo", "encomienda", "prorroga", "modificacion", "tarifas"}
    for clave, c in CURADOS.items():
        assert c["tipo"] in tipos, clave
        assert set(c) <= set(COLUMNAS) | {"fecha", "fuente_fecha"}, clave
