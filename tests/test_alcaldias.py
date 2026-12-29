"""Cobertura y presentación de alcaldías y actas, sin red ni OCR en CI."""

from __future__ import annotations

import json

import polars as pl
import pytest

from analysis.portal import alcaldias, control
from analysis.portal.comun import municipios
from ingest import actas


def test_se_descubre_otra_eleccion_y_no_se_inventa_una_sigla(tmp_path):
    p = tmp_path / "capa.csv"
    s = (
        "cod_ine,noms_mun,comarca,p_2019,p_2031,p_2035,p_2039\n"
        "46001,M1,C,12,16,9321,\n"
        "46002,M2,C,13,11,13,\n"
    )
    p.write_text(s)
    r = alcaldias.corporaciones(p, {"46001", "46002"})
    assert r.height == 6 and r["anio"].max() == 2035
    assert r.filter(pl.col("codigo_icv") == "9321")["partido"].item() is None
    assert r.filter(pl.col("codigo_icv") == "16")["partido"].item() == "OTROS"
    p.write_text(s.replace("9321", ""))
    with pytest.raises(ValueError, match="censo municipal"):
        alcaldias.corporaciones(p, {"46001", "46002"})


def test_contraste_entre_convocatorias_y_padron():
    t, docs = alcaldias.actas(municipios())
    for d in docs:
        control.comprobar_documento(d)
    f = t.filter(pl.col("anio").is_in([2019, 2023]))
    assert f.height == 1084 and f["ine"].n_unique() == 542
    assert f.filter(pl.col("contraste") == "Coinciden").height == 1064
    assert f.filter(pl.col("contraste") == "Difieren").height == 19
    assert f.filter(pl.col("electos") != pl.col("escala")).height == 6
    parcial = f.filter(pl.col("anulada").is_not_null()).to_dicts()
    assert len(parcial) == 1 and parcial[0]["ine"] == "46137"
    assert parcial[0]["pagina"] == 45 and parcial[0]["anulada"].endswith("#page=174")
    assert parcial[0]["validos"] == 0 and parcial[0]["blancos"] == 223
    assert parcial[0]["gva_votantes"] == 227 and parcial[0]["votantes"] == 234
    assert parcial[0]["electos"] == 7


def test_no_se_publica_un_total_incoherente_sin_revisar():
    doc = json.loads((alcaldias.ACTAS / "escrutinio.json").read_bytes())
    r = doc["filas"][0]
    with pytest.raises(ValueError, match="BOE"):
        alcaldias.escrutinio({**r, "boe": [10, 9, 0, 0, 1, 0]}, doc["documentos"])
    with pytest.raises(ValueError, match="Dades Obertes"):
        alcaldias.escrutinio({**r, "gva": [10, 11, 0, 11, 0]}, doc["documentos"])
    with pytest.raises(ValueError, match="Identificación"):
        alcaldias.escrutinio({**r, "pagina": -1}, doc["documentos"])


def test_extraccion_local_no_mezcla_el_siguiente_municipio():
    pag = (
        "Municipio: PRUEBA\nNº. electores Válidos Nulos\n   1.075  900  850  5  855  45\n"
        "Candidatura Votos Concejales\n Grupo A  560    7\nGrupo B  290   4\n"
        "Provincia: C\nMunicipio: SIGUIENTE\n Otras  7    3\n"
    )
    assert actas.leer([pag], {"pagina": 1, "municipio": "PRUEBA"}) == (
        [1075, 900, 850, 5, 855, 45],
        [7, 4],
    )


def test_el_corte_no_puede_retroceder_al_perder_una_legislatura():
    with pytest.raises(control.PerdidaCobertura, match="último corte"):
        control.comprobar(
            {"filas": 100, "hasta": "2031"}, {"filas": 100, "hasta": "2035"}, "alcaldias"
        )
