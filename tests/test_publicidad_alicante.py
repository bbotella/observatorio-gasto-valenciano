"""Una celda de un trimestre puede abarcar varias acciones y un solo mes."""

import polars as pl
import pytest

from analysis.portal import campanas


def test_meses_sin_contrato_sin_cifra_o_con_varias_acciones():
    filas = [
        ["AÑO 2031", "CONCEPTO CAMPAÑAS", "ADJUDICATARIO", "IMPORTE"],
        ["JULIO", "Alto", "Prueba S.L. NIF B-12345678 Formalización contrato 01/01/2030", 510],
        ["", "Bajo", "", ""],
        ["AGOSTO", "NO HAY CONTRATO DE PUBLICIDAD", "", ""],
        ["SEPTIEMBRE", "", "", ""],
        ["", "", "TOTAL", 510],
    ]
    meses, acciones = campanas.mensual(filas, 2031, 3, "url")
    assert [m["estado"] for m in meses] == ["Total mensual", "Sin contrato declarado", "Sin cifra"]
    assert [m["euros"] for m in meses] == [510, None, None]
    assert [a["euros"] for a in acciones] == [None, None]
    assert [a["accion"] for a in acciones] == ["Alto", "Bajo"]
    assert meses[0]["formalizacion"] == "2030-01-01"
    filas[-1][-1] += 1
    with pytest.raises(ValueError, match="cuadran"):
        campanas.mensual(filas, 2031, 3, "url")


def test_no_corregir_el_nif_del_libro_con_el_de_un_candidato_o_repetido():
    contrato = {
        "nombre": "PRUEBA, SL",
        "codigo_placsp": "B12345678",
        "formalizacion": "2030-01-01",
        "referencia": "10",
        "enlace": "url",
    }
    meses = pl.DataFrame(
        [
            {
                "agencia": "Prueba S.L.",
                "codigo": "B23456789",
                "anio": 2030,
                "mes": 1,
                "formalizacion": "2030-01-01",
            },
            {
                "agencia": "Prueba S.L.",
                "codigo": "B23456789",
                "anio": 2029,
                "mes": 12,
                "formalizacion": "2030-01-01",
            },
        ]
    )
    cotejo = campanas.contrastar(meses, pl.DataFrame([contrato])).sort("anio")
    assert cotejo["contraste"].to_list() == ["Formalización posterior al mes", "Difiere el NIF"]
    assert cotejo["codigo"].to_list() == meses["codigo"].to_list()
    varios = campanas.contrastar(meses, pl.DataFrame([contrato, contrato | {"referencia": "11"}]))
    assert varios["referencia"].null_count() == varios.height
    assert varios["codigo_placsp"].null_count() == varios.height
    assert "Varios candidatos" in varios["contraste"].to_list()
