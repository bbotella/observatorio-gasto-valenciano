"""Festivos de la Comunitat Valenciana (config/festivos_cv.yaml)."""

import datetime as dt

import pytest
import yaml

from analysis.indicadores import festivos
from ingest import calendario_laboral as boe


def test_pascua():
    assert festivos.pascua(2024) == dt.date(2024, 3, 31)
    assert festivos.pascua(2025) == dt.date(2025, 4, 20)
    assert festivos.pascua(2019) == dt.date(2019, 4, 21)


def test_festivos_por_ejercicio():
    f = set(festivos.fechas())
    assert {dt.date(2024, 3, 29), dt.date(2024, 4, 1), dt.date(2024, 10, 9)} <= f
    assert min(f).year == 2018 and max(f).year == dt.date.today().year + 1
    tabla = set(festivos.fechas(hasta=2027))
    assert dt.date(2022, 4, 14) in tabla
    assert dt.date(2022, 5, 2) not in tabla
    assert dt.date(2026, 6, 24) in tabla
    assert dt.date(2027, 6, 24) not in tabla


INDICE = """<html><body><li><a href="http://www.boe.es/?id=BOE-A-2030-100">
Resolución de 2030</a> de fiestas laborales para el año 2031.</li></body></html>""".encode()


def _boe(n=12):
    marcas = "".join(
        f'<tr><td id="header01{mes:02d}">1 Fiesta.</td><td></td><td>**</td></tr>'
        for mes in range(1, n + 1)
    )
    return f"""<html><title>BOE-A-2030-100 fiestas laborales para el año 2031</title>
        <table><tr><th>Otra</th><th>Comunitat<br/>Valenciana (3)</th></tr>
        <tr><td id="f0205">2 Lunes</td><td headers="headerValencia">*</td><td></td></tr>
        {marcas}</table></html>""".encode()


def test_actualizacion_boe_usa_columna_visible_y_conserva_historico(monkeypatch, tmp_path):
    ruta = tmp_path / "tabla.yaml"
    ruta.write_text("festivos:\n  2029: [{fecha: '2029-01-03'}]\n")
    peticiones = []

    def descargar(url, *, cache):
        peticiones.append(url)
        return _boe()

    monkeypatch.setattr(boe, "get", descargar)
    boe.actualizar(INDICE, ruta)
    boe.actualizar(INDICE, ruta)
    assert peticiones == [boe.BOE + "BOE-A-2030-100"]
    assert yaml.safe_load(ruta.read_text())["fuentes"] == {2031: "BOE-A-2030-100"}
    f = festivos.fechas(ruta, hasta=2031)
    assert dt.date(2029, 1, 3) in f and dt.date(2030, 1, 1) in f
    assert [d.day for d in f if d.year == 2031] == [1] * 12


def test_resolucion_incompleta_no_reemplaza_tabla(monkeypatch, tmp_path):
    ruta = tmp_path / "tabla.yaml"
    anterior = "festivos: {}\n"
    ruta.write_text(anterior)
    monkeypatch.setattr(boe, "get", lambda *args, **kwargs: _boe(11))
    with pytest.raises(ValueError, match="11 festivos"):
        boe.actualizar(INDICE, ruta)
    assert ruta.read_text() == anterior
