"""Cortes europeos sintéticos, incluso tras el último ejercicio del programa."""

from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import polars as pl
import pytest

from analysis.portal import programas as p
from ingest import europa as eu
from ingest.publicos import escribir_json


def materializar(d, tablas):
    for nombre, filas in tablas.items():
        _, campos, _, importes = eu.INFORMES[nombre]
        controles = {}
        for r in filas:
            f = {k: r[k] for k in campos.split(",")}
            k = tuple(f.values())
            t = controles.setdefault(k, f | {"filas": 0})
            t["filas"] += 1
            for importe in importes:
                t[importe] = str(Decimal(t.get(importe, "0")) + Decimal(r[importe]))
        escribir_json(d / f"cohesion-ue-{nombre}.json", filas)
        escribir_json(d / f"cohesion-ue-{nombre}-control.json", list(controles.values()))
    return list(d.glob("*.json"))


@pytest.fixture
def tablas():
    tablas = {"plan": [], "ejecucion": [], "territorio": []}
    for cci, fondo in eu.REGIONALES.items():
        dato = {
            "cci": cci,
            "fund": "ERDF" if fondo == "FEDER" else "ESF+",
            "ms": "ES",
            "dimension_type": "Intervention Field",
            "programme_version": "3.2",
            "programme_adoption_date": "2027-01-21",
            "priority_code": "X",
            "priority_name": "Formación",
            "category_code": "15",
            "total_amount": "120",
            "eu_amount": "80",
        }
        tablas["plan"].append(
            dato
            | {
                "specific_objective_code": "OE5",
                "category_title_short": "15 Education",
                "programme_version": "4",
                "programme_adoption_date": "2028-07-14",
                "total_amount": "111",
            }
        )
        for corte, gasto in [("202712", "41"), ("202806", "39.99")]:
            linea = dato | {
                "spec_obj_code": "OE5",
                "category_short_title": "15 Education",
                "tod_cycle": corte,
                "tod_reference_version": corte + ".0",
                "tod_status_short_name": "Sent",
                eu.COSTE: "100",
                eu.GASTO: gasto,
            }
            tablas["ejecucion"].append(linea)
            ayuda = linea | {
                "category_code": "999",
                "category_short_title": "999 Technical assistance",
                "total_amount": "0.85",
                "eu_amount": "0.51",
                eu.COSTE: "0",
                eu.GASTO: "0",
            }
            tablas["ejecucion"].extend([ayuda, ayuda.copy()])
        for zona, coste, gasto in (("ES52", "40.55", "4.23"), ("ES523", "59.45", "36.77")):
            tablas["territorio"].append(
                {
                    "ms": "ES",
                    "cci": cci,
                    "fund": "ERDF" if fondo == "FEDER" else "ESF",
                    "tod_cycle": "202712",
                    "tod_url": "202712",
                    "priority": "X",
                    "pri_description": "Formación",
                    "objective": "OE5",
                    "interv_field_code": "15",
                    "location_code": zona,
                    "total_eligible_cost": coste,
                    "total_eligible_expend": gasto,
                }
            )
    return tablas


def test_cortes_y_versiones_no_se_suman_ni_se_sustituyen(tmp_path, tablas):
    t = p.programas(materializar(tmp_path, tablas))
    f = pl.col("fondo") == "FEDER"
    d = t["programas_ue"].filter(f)
    assert d.filter(pl.col("apuntes") == 2)["previsto"].to_list() == [1.70, 1.70]
    assert set(d["version"]) == {"3.2"}
    assert d.filter(pl.col("contrastado"))["periodo"].unique().to_list() == ["2027-12"]
    assert d.filter(pl.col("periodo") == "2028-06")["declarado"].sum() == 39.99
    assert t["programas_plan"].filter(f)["previsto"].item() == 111
    assert set(t["programas_nuts"]["nuts"]) == {"ES52", "ES523"}


@pytest.mark.parametrize("caso", ["importe", "territorio", "duplicado", "perimetro", "version"])
def test_diferencias_con_control_y_con_tabla_2(tmp_path, tablas, caso):
    if caso == "importe":
        tablas["territorio"][0]["total_eligible_cost"] = "40.54"
    if caso == "territorio":
        tablas["territorio"][0]["location_code"] = "ES61"
    if caso == "duplicado":
        tablas["ejecucion"].append(tablas["ejecucion"][0])
    if caso == "perimetro":
        tablas["plan"][0]["dimension_type"] = "Form of support"
    if caso == "version":
        tablas["ejecucion"][0]["tod_reference_version"] = "202812.0"
    with pytest.raises(ValueError):
        p.programas(materializar(tmp_path, tablas))


def test_una_revision_pendiente_deja_sin_contraste_ese_corte(tmp_path, tablas):
    for r in tablas["ejecucion"][:3]:
        r["tod_reference_version"] = "202712.1"
    t = p.programas(materializar(tmp_path, tablas))
    territorio = t["programas_nuts"]
    assert not territorio.filter(pl.col("fondo") == "FEDER")["contrastado"].any()
    assert territorio.filter(pl.col("fondo") == "FSE+")["contrastado"].all()


def test_un_fichero_recortado_falla_aunque_el_total_siga_igual(tmp_path, tablas):
    rutas = materializar(tmp_path, tablas)
    tablas["ejecucion"][2].update(total_amount="1.70", eu_amount="1.02")
    del tablas["ejecucion"][1]
    escribir_json(tmp_path / "cohesion-ue-ejecucion.json", tablas["ejecucion"])
    with pytest.raises(ValueError, match="control europeo"):
        p.programas(rutas)


def test_las_consultas_no_fijan_el_ultimo_ciclo():
    class Captura:
        def archivo(self, nombre, url, dias):
            q = parse_qs(urlsplit(url).query)
            assert all(k in q["$where"][0] for k in eu.REGIONALES)
            assert "tod_cycle" not in q["$where"][0]
            assert ("-control" in nombre) == ("$group" in q)
            return nombre

    assert len(set(eu.programas(Captura()))) == 6


def test_el_avance_de_un_programa_no_oculta_el_retroceso_del_otro(tmp_path, tablas):
    from analysis.portal import control

    datos = p.programas(materializar(tmp_path, tablas))["programas_plan"]
    fechas = datos.with_columns(
        pl.when(pl.col("fondo") == "FEDER")
        .then(pl.lit("2028-07-12"))
        .otherwise(pl.lit("2029-01-11"))
        .alias("corte")
    )
    with pytest.raises(control.PerdidaCobertura, match="programa europeo"):
        control.comprobar(control.cobertura(fechas), control.cobertura(datos), "programas_plan")
