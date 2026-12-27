"""El BOP cambia de ejercicio, corrige anexos y puede publicar la orden por separado."""

import json

import polars as pl
import pytest

from analysis.portal import fondo_provincial as fp
from ingest import bop_valencia as bop
from ingest.sindicatura_control import claves_desde_nombres


def boletin(fragmento):
    return (
        '<partial-response><changes><update id="edictos"><![CDATA[<div>'
        + fragmento
        + "</div>]]></update></changes></partial-response>"
    ).encode()


ANUNCIO = (
    '<div class="contenido"><div class="sumario">Anunci del Fons de Cooperació Municipal</div>'
    "Núm. registre: 2033/12345Data publicació: 15/01/2033Butlletí: 7</div>"
)


def test_indice_bop_distingue_cero_resultados_de_respuesta_incompleta():
    assert bop.extraer(boletin("No s'han trobat resultats")) == {}
    assert bop.extraer(boletin(ANUNCIO + ANUNCIO))["2033/12345"]["fecha"] == "2033-01-15"
    assert bop.extraer(boletin("Mostrant del 1 al 25 de 42" + ANUNCIO)) is None
    with pytest.raises(ValueError):
        bop.extraer(boletin("Se ha producido un error"))
    with pytest.raises(ValueError, match="diferentes"):
        bop.extraer(boletin(ANUNCIO + ANUNCIO.replace("Anunci", "Correcció")))
    with pytest.raises(ValueError):
        bop.nombre("2033/12345/otro")


MUN = {"46190": "Paterna", "46225": "Sellent"}


def leer(contenido):
    return fp.anexo(
        [(3, contenido)],
        MUN,
        claves_desde_nombres(list(MUN.items())),
        {"P0000001A": "L01461900"},
        "2034/00123",
        "huella",
    )


def test_dos_decimales_pagina_cuadre_y_contradiccion():
    filas, total = leer("P0000001A PATERNA 1.234,56 €\nSellent 2.000,00\nTOTAL 3.234,56")
    assert total == 323456
    assert [r["centimos"] for r in filas] == [123456, 200000]
    assert filas[0]["pagina"] == 3 and filas[0]["ine"] == "46190"
    with pytest.raises(ValueError, match="contradice"):
        leer("P0000001A SELLENT 1.200,00\nTOTAL 1.200,00")
    with pytest.raises(ValueError, match="no cuadra"):
        leer("Paterna 1.200,00\nDesconocido 2.000,00\nTOTAL 3.200,00")
    with pytest.raises(ValueError, match="formato"):
        leer("Paterna 1200.00\nTOTAL 1.200,00")
    with pytest.raises(ValueError, match="sin filas"):
        leer("Anexo sin desglose\nTOTAL 1.200,00")


def test_correccion_sustituye_al_original_y_orden_no_duplica(tmp_path, monkeypatch):
    docs = {
        "2034/00001": {"fecha": "2034-01-01", "titulo": "Aportació"},
        "2034/00002": {"fecha": "2034-01-02", "titulo": "Correcció de 2034/00001"},
        "2035/00003": {"fecha": "2035-02-02", "titulo": "Ordenant el pagament"},
    }
    (tmp_path / bop.INDICE).write_text(json.dumps(docs))
    monkeypatch.setattr(
        fp,
        "dir3_eell",
        lambda _: pl.DataFrame({"nif": ["P0000001A"], "dir3": ["L01461900"], "estado_dir3": ["V"]}),
    )
    monkeypatch.setattr(fp, "recibo", lambda _: {"url": "https://example.org/", "sha256": "z"})
    paginas = {
        "2034/00001": "Paterna 6.000,00\nTOTAL 6.000,00",
        "2034/00002": "Paterna 4.000,00\nSellent 2.000,00\nTOTAL 6.000,00",
        "2035/00003": "Ejercicio 2034\nSellent 2.000,00\nPaterna 4.000,00\nTOTAL 6.000,00",
    }
    monkeypatch.setattr(
        fp,
        "paginas",
        lambda pdf: [(3, next(t for n, t in paginas.items() if pdf.name == bop.nombre(n)))],
    )
    r = fp.fondo(tmp_path, MUN)
    assert r["bop_anuncios"]["sustituida"][0] == "2034/00002"
    assert r["bop_anuncios"]["orden_de"][2] == "2034/00002"
    assert r["bop_fondo"]["anio"].unique().to_list() == [2034]
    assert r["bop_fondo"].filter(pl.col("vigente"))["importe"].sum() == 6000
    paginas["2034/00002"] = "Sellent 6.000,00\nTOTAL 6.000,00"
    with pytest.raises(ValueError, match="íntegro"):
        fp.fondo(tmp_path, MUN)


def test_dos_anuncios_para_un_mismo_anexo_detienen_la_suma():
    d = {"anio": 2034, "linea": "General", "vigente": True}
    a = [{"entidad": "Paterna", "centimos": 12345}]
    with pytest.raises(ValueError, match="duplicado"):
        fp.enlazar({"1": d, "2": d}, {"1": a, "2": a})
