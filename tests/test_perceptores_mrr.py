"""El MRR publica fotos nacionales acumuladas, con o sin tabla de clasificación."""

import datetime as dt

import polars as pl
import pytest
from lxml import html

from analysis.portal import perceptores_mrr as mrr
from ingest.perceptores_mrr import ediciones


def test_indice_lee_la_fecha_del_listado():
    pagina = html.fromstring(
        """<article><p>Lista a 5/1/2031 en
        <a href="/anterior.xlsx">Xls</a>
        <a href="https://edicion.planderecuperacion.gob.es/fichero.pdf">Formato PDF</a>
        <a href="/otra.pdf">Nota metodológica</a>.</p>
        <ul><li>Listado a 14/02/2025 <a href="/24012025.xlsx">Excel</a></li></ul></article>"""
    )
    cortes = ediciones(pagina)
    assert len(cortes) == 3
    assert cortes[dt.date(2031, 1, 5), True] == "https://planderecuperacion.gob.es/fichero.pdf"
    assert cortes[dt.date(2025, 2, 14), False].endswith("24012025.xlsx")


@pytest.mark.parametrize(
    "texto",
    [
        '<p>Excel <a href="/faltante.xlsx">Listado</a></p>',
        '<p>3/6/2032 <a href="/a.xlsx">A</a><a href="/b.xlsx">B</a></p>',
        '<p>3/6/2032 <a href="https://otro.example/a.xlsx">Excel</a></p>',
        '<p>3/6/2032 <a href="/a.pdf">Formato PDF</a></p>',
    ],
)
def test_el_corte_debe_ser_inequivoco(texto):
    with pytest.raises(ValueError):
        ediciones(html.fromstring(texto))


def _libro():
    posiciones = [["Posición", "Final Recipient", "Denominación", "Importe sin IVA"]]
    filas = [["NIF", "Denominación", "Componente", "Nombre componente", "Total (€)"]]
    for i in range(1, 101):
        nif = f"B{i:08d}"
        nombre = f"Proveedor {i}"
        posiciones.append([i, nif, nombre, 201 - i])
        filas.append([nif, nombre, "C01", "Detalle", 201 - i - 0.01])
        filas.append(["", "", "C02", "Otro componente", 0.01])
    filas.append(["", "", "", "", 15050.0])
    return {"Total": posiciones, "Detalle": filas}


def test_celdas_combinadas_y_precision():
    hojas = _libro()
    hojas["Total"][1][-1] += 0.004
    entidades, filas = mrr.leer(hojas, "2031-02-01", "https://example.test/libro.xlsx")
    assert len(entidades) == 100 and len(filas) == 200
    assert entidades[0]["importe"] == 200
    assert entidades[0]["sin_iva"]
    assert filas[1]["puesto"] == 1 and filas[1]["importe"] == 0.01
    assert filas[1]["fila"] == 3
    assert pl.DataFrame(filas)["importe"].sum() == pytest.approx(15050.0)


@pytest.mark.parametrize(
    ("hoja", "i", "j", "dato"),
    [
        ("Detalle", 3, 2, "C02"),
        ("Detalle", 2, -1, None),
        ("Detalle", 1, 0, ""),
        ("Detalle", 2, 1, "Otra entidad"),
        ("Detalle", -1, -1, 15049.99),
        ("Total", 1, -1, 199.99),
        ("Total", 5, 0, 9),
        ("Total", 6, 1, "B12345678"),
    ],
)
def test_detener_si_cambia_el_desglose(hoja, i, j, dato):
    hojas = _libro()
    hojas[hoja][i][j] = dato
    with pytest.raises(ValueError):
        mrr.leer(hojas, "2030-10-12", "https://example.test/libro.xlsx")


def test_no_publicar_nombres_sin_identificacion_juridica():
    hojas = _libro()
    for hoja in hojas.values():
        hoja[1][1 if hoja is hojas["Total"] else 0] = "identificador desconocido"
    entidades, _ = mrr.leer(hojas, "2031-04-04", "https://example.test/libro.xlsx")
    assert entidades[0]["nif"] is None
    assert entidades[0]["nombre"] == "Identidad no publicada"


def test_documento_al_centimo_en_la_pagina_correcta():
    filas = [{"codigo": "C01", "importe": 1012.34}, {"codigo": "C02", "importe": 0.01}]
    pdf = ["B12345678  C01  1.012,34 €", " C02 0,01 €\n 1.012,35 €"]
    nif = [{"nif": "B12345678"}]
    mrr.contrastar(pdf, nif, filas)
    assert [r["pagina"] for r in filas] == [1, 2]
    for cambio in (("012,34", "012,33"), ("012,35", "012,36"), ("C02", "C03"), ("B1", "B5")):
        with pytest.raises(ValueError):
            mrr.contrastar([s.replace(*cambio) for s in pdf], nif, filas)


@pytest.mark.parametrize(
    "error", ["url", "pagina", "clasificacion", "importe", "puesto", "duplicado", "perceptor"]
)
def test_contraste_en_los_ficheros_publicados(tmp_path, error):
    from analysis.portal.control import PerdidaCobertura, comprobar_perceptores_mrr

    url = "https://planderecuperacion.gob.es/mrr.xlsx"
    fuente = {"documentos": [{"url": url, "archivo": "mrr-100-2031-02-01.xlsx"}]}
    entidades, filas = mrr.leer(_libro(), "2031-02-01", url)
    for entidad in entidades:
        entidad["pdf"] = None
    for fila in filas:
        fila["pagina"] = None

    def escribir():
        pl.DataFrame(entidades).write_parquet(tmp_path / "perceptores_mrr.parquet")
        pl.DataFrame(filas).write_parquet(tmp_path / "perceptores_detalle.parquet")

    escribir()
    comprobar_perceptores_mrr(tmp_path, fuente)
    if error == "url":
        entidades[0]["url"] = url + "?error"
    elif error == "pagina":
        filas[0]["pagina"] = 1
    elif error == "clasificacion":
        entidades[0]["ranking_explicito"] = False
    elif error == "importe":
        filas[0]["importe"] += 0.01
    elif error == "puesto":
        entidades[0]["puesto"] = 2
    elif error == "duplicado":
        filas[0]["codigo"] = filas[1]["codigo"]
    else:
        entidades[0]["nif"] = entidades[1]["nif"]
    escribir()
    with pytest.raises(PerdidaCobertura):
        comprobar_perceptores_mrr(tmp_path, fuente)
