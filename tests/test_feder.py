"""Comprobaciones del listado nacional. Solo se emplean filas inventadas."""

import datetime as dt
import zipfile

import openpyxl
import polars as pl
import pytest

from analysis.portal import control, feder


def ejemplo(importe=12.34, indicador="RCO01", codigo="CV_OP000001", **valores):
    datos = {
        "Fondo": "FEDER",
        "Programa": codigo.split("_")[0],
        "Código Operación": codigo,
        "Organismo Intermedio": "Generalitat",
        "Organismo Beneficiario": "ES001-Entidad de prueba",
        "NIF Organismo Beneficiario": "A12345678",
        "Nombre Operación": "Proyecto de prueba",
        "Localización NUTS2": "ES52 - Comunitat Valenciana",
        "Localización Operación": "ES522 - Castellón",
        "Prioridad": "P1A - Prioridad",
        "Objetivo específico": "2.10 - Reconstrucción",
        "Código Indicador": indicador,
        "Coste Total Operación": importe,
        "% cofinanciación de la UE": 0.6,
        "Fecha Inicio Operación": dt.date(2028, 2, 29),
        **valores,
    }
    return tuple(datos.get(k) for k in feder.CABECERA)


def test_dimensiones_truncadas_y_coste_una_vez_por_operacion(tmp_path):
    p = tmp_path / "libro.xlsx"
    b = openpyxl.Workbook()
    s = b.active
    s.append(["Filtros aplicados:\nFecha firma DECA [19.1] antes del 01/03/2032 0:00:00"])
    s.append([None])
    s.append(feder.CABECERA)
    for r in [ejemplo(12), ejemplo(12), ejemplo(24, "RCR35")]:
        s.append(r)
    b.save(p)
    truncado = tmp_path / "exportacion.xlsx"
    with zipfile.ZipFile(p) as original, zipfile.ZipFile(truncado, "w") as out:
        for nombre in original.namelist():
            contenido = original.read(nombre)
            if nombre.endswith("sheet1.xml"):
                assert b"A1:X6" in contenido
                contenido = contenido.replace(b"A1:X6", b"A1")
            out.writestr(nombre, contenido)
    tablas = feder.operaciones(truncado)
    (op,) = tablas["feder_operaciones"].to_dicts()
    assert op["corte"] == "2032-02-29"
    assert (op["coste"], op["filas"], op["indicadores"], op["primera_fila"]) == (24, 3, 2, 4)
    assert op["objetivo"] == "RSO2.10" and op["anio_inicio"] == 2028
    assert tablas["feder_indicadores"]["fila"].to_list() == [4, 5, 6]
    assert tablas["feder_beneficiarios"]["importe"].sum() == 24


@pytest.mark.parametrize(
    "extra",
    [
        ejemplo(1.12, "RCR07"),
        ejemplo(1.111),
        ejemplo(1, None),
        ejemplo(**{"Prioridad": "P2E - Otra"}),
        ejemplo(**{"Localización NUTS2": "ES30 - Madrid"}),
        ejemplo(**{"Localización Operación": "ES300 - Madrid"}),
    ],
)
def test_incoherencias_no_se_suman(extra):
    with pytest.raises(ValueError):
        feder.preparar([ejemplo(), extra], "2030-10-31")


def test_suma_por_beneficiario_y_ambito_de_los_programas():
    otro = {
        "Organismo Beneficiario": "ES002-Ayuntamiento",
        "NIF Organismo Beneficiario": "P1234567A",
    }
    filas = [
        ejemplo(),
        ejemplo(12.99, "RCO02", "PE_OP000001"),
        ejemplo(0.01, "RCO02", "PE_OP000001", **otro),
        ejemplo(0.01, "RCR01", "PE_OP000001", **otro),
        ejemplo(12.99, "RCR01", "PE_OP000001"),
        ejemplo(1, None, "PE_OP000002", **{"Localización NUTS2": "ES30, ES52"}),
        ejemplo(9, None, "PE_OP000003", **{"Localización NUTS2": "ES30"}),
    ]
    t = feder.preparar(filas, "2031-02-28")
    ops = t["feder_operaciones"]
    regional, estatal, compartida = ops.to_dicts()
    assert [regional["ambito"], estatal["ambito"], compartida["ambito"]] == [
        "CV",
        "PE",
        "Compartido",
    ]
    assert estatal["nif"] is None and estatal["beneficiarios"] == 2 and estatal["coste"] == 13
    assert compartida["indicadores"] == 0
    assert feder.referencias(ops).height == 3
    d = pl.DataFrame(
        {"nif": ["P1234567A"], "nombre": ["Nombre previo"], "desde": [2001], "hasta": [2020]}
    )
    d = feder.directorio(d, t["feder_beneficiarios"]).sort("nif")
    assert d["n_feder"].to_list() == [3, 1]
    assert d["nombre"].to_list() == ["Entidad de prueba", "Nombre previo"]
    assert d["desde"].to_list() == [2028, 2001]
    assert d["hasta"].to_list() == [2028, 2028]
    filas[3] = ejemplo(1.01, "RCR01", "PE_OP000001", **otro)
    filas[4] = ejemplo(11.99, "RCR01", "PE_OP000001")
    with pytest.raises(ValueError, match="beneficiario"):
        feder.preparar(filas, "2031-02-28")


def test_proteger_personas_y_no_calcular_financiacion_con_tasa_imposible():
    persona = {
        "Organismo Beneficiario": "Identidad reservada",
        "NIF Organismo Beneficiario": "12345678Z",
        "Nombre Operación": "Proyecto de Identidad reservada",
        "Descripción Operación": "Texto no publicable",
    }
    tablas = feder.preparar(
        [
            ejemplo(**{"% cofinanciación de la UE": 1.8}),
            ejemplo(2, None, "PE_OP000002", **persona),
        ],
        "2031-01-31",
    )
    tabla = tablas["feder_operaciones"]
    assert tabla["revision"][0] == "Fuera de rango" and tabla["tasa"][0] is None
    assert tabla["titulo"][1] is None and tabla["nif"][1] is None
    assert tablas["feder_beneficiarios"].height == 1
    for t in tablas.values():
        salida = control.limpiar(t).write_json()
        for campo in persona.values():
            assert campo not in salida


def test_retroceso_del_corte_o_perdida_del_programa_regional():
    antes = {"filas": 100, "hasta": "2030-12-31", "operaciones_ambito": {"PE": 90, "CV": 10}}
    for cambio in [
        {"hasta": "2030-11-30"},
        {"operaciones_ambito": {"PE": 100}},
    ]:
        with pytest.raises(control.PerdidaCobertura):
            control.comprobar(antes | cambio, antes, "feder_operaciones")
