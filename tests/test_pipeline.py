import datetime as dt

from pipeline import actualizar as a


def test_mes_atras_cruza_el_anio():
    assert a._mes(dt.date(2026, 2, 15), 0) == dt.date(2026, 2, 1)
    assert a._mes(dt.date(2026, 2, 15), 2) == dt.date(2025, 12, 1)
    assert a._mes(dt.date(2026, 1, 31), 13) == dt.date(2024, 12, 1)


def test_fuentes_mensuales_solo_la_primera_semana(monkeypatch):
    llamadas = []
    for nombre in a.FUENTES:
        monkeypatch.setitem(a.FUENTES, nombre, lambda c, n=nombre: llamadas.append(n))
    monkeypatch.setattr(a, "placsp", lambda c, d, h: llamadas.append("placsp"))
    monkeypatch.setattr(a, "HOY", dt.date(2026, 12, 11))
    assert a.main(["--sin-construir"]) == 0
    assert set(llamadas) == set(a.SEMANALES)
    llamadas.clear()
    monkeypatch.setattr(a, "HOY", dt.date(2026, 12, 3))
    a.main(["--sin-construir"])
    assert set(llamadas) == set(a.SEMANALES) | set(a.MENSUALES)


def test_un_fallo_no_detiene_las_demas(monkeypatch):
    llamadas = []

    def falla(c):
        raise RuntimeError("caída de la fuente")

    monkeypatch.setitem(a.FUENTES, "bdns", falla)
    monkeypatch.setitem(a.FUENTES, "ted", lambda c: llamadas.append("ted"))
    assert a.main(["--fuentes", "bdns", "ted", "--sin-construir"]) == 1
    assert llamadas == ["ted"]
