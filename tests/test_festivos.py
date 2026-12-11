"""Festivos de la Comunitat Valenciana (config/festivos_cv.yaml)."""

import datetime as dt

from analysis.indicadores import festivos


def test_pascua():
    assert festivos.pascua(2024) == dt.date(2024, 3, 31)
    assert festivos.pascua(2025) == dt.date(2025, 4, 20)
    assert festivos.pascua(2019) == dt.date(2019, 4, 21)


def test_tabla_coincide_con_el_generador():
    f = set(festivos.fechas())
    gen = {dt.date.fromisoformat(x["fecha"]) for v in festivos.generar().values() for x in v}
    assert f == gen
    assert {dt.date(2024, 3, 29), dt.date(2024, 4, 1), dt.date(2024, 10, 9)} <= f
    assert min(f).year == 2018 and max(f).year == 2027
