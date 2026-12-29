import datetime as dt

import pytest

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


def test_series_del_portal_necesitan_construir():
    with pytest.raises(SystemExit) as exc:
        a.main(["--fuentes", "presidencia", "--sin-construir"])
    assert exc.value.code == 2


def test_seleccion_mezcla_fuentes_y_series_sin_repetir():
    from analysis.portal.catalogo import catalogo

    assert not set(a.FUENTES).intersection(f.id for f in catalogo(None, None, None))
    seleccion = a.opciones(["--fuentes", "bdns", "fisabio", "bdns", "movimientos"])
    assert seleccion.fuentes == ["bdns", "fisabio", "movimientos"]


def test_bdgel_filtra_entes_dependientes_de_la_cv():
    from ingest import bdgel

    cab = ("<tr><th>CIF</th><th>CDAD</th><th>PROV</th><th>CORP</th><th>TIPO1</th><th>TIPO2</th>"
           "<th>TIPO3</th><th>Entidad Local</th><th>CIF dependiente</th><th>CDAD</th><th>PROV</th>"
           "<th>CORP</th><th>TIPO1</th><th>TIPO2</th><th>TIPO3</th><th>Dependiente</th>"
           "<th>Clasificación</th><th>Fecha sectorización</th>"
           "<th>Participación mayoritaria</th></tr>")  # fmt: skip

    def fila(cif, prov, nombre, dep, depnom):
        c = [cif, "17", prov, "1", "A", "A", "1", nombre, dep, "17", prov, "1", "A", "P", "1",
             depnom, "AAPP", "", "S"]  # fmt: skip
        return "<tr>" + "".join(f"<td>{x}</td>" for x in c) + "</tr>"

    html = (
        '<table id="tablaListadoInventario">' + cab
        + fila("P0301400I", "3", "Alacant/Alicante", "A03021961", "Mercalicante, S.A.")
        + fila("P2807900B", "28", "Madrid", "A28000000", "EMT")
        + fila("P4625000D", "46", "València", "", "")
        + "</table>"
    )  # fmt: skip
    df = bdgel.parsear(html)
    assert df["nif"].tolist() == ["A03021961"]
    assert df.iloc[0]["entidad_nif"] == "P0301400I" and df.iloc[0]["provincia"] == "03"
