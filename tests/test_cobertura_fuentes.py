"""Comprobaciones sin red del contraste de ficheros de Hacienda."""

import openpyxl
import pytest

from analysis.cobertura_fuentes import cobertura


def _libro(tmp_path, hojas):
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for nombre, filas in hojas.items():
        hoja = libro.create_sheet(nombre)
        for fila in filas:
            hoja.append(fila)
    ruta = tmp_path / "datos.xlsx"
    libro.save(ruta)
    return ruta


def test_saldo_separa_cero_vacio_negativo_y_ausencia(tmp_path):
    ruta = _libro(
        tmp_path,
        {
            "T_AA_final_publicar": [
                ["Codigo de la entidad local", None, None, None, "Liquidación 2031"],
                ["03", "001", "A", "A", 0],
                ["03", "002", "A", "A", " "],
                ["03", "003", "A", "A", "Saldo negativo"],
                ["03", "004", "D", "D", 10],
                ["28", "001", "A", "A", 50],
            ]
        },
    )
    assert cobertura(ruta, "saldo", {"03001", "03002", "03003", "03004"}) == [
        {
            "indicador": "413 Liquidación 2031",
            "con_fila": 3,
            "con_cifra": 1,
            "ceros": 1,
            "positivos": 0,
            "negativos_sin_cifra": 1,
            "en_blanco": 1,
            "sin_fila": 1,
        }
    ]


def test_pmp_evita_duplicar_municipios_y_admite_publicacion_mensual(tmp_path):
    cab = [None, None, None, "Código de Entidad", None, "Periodo Medio\nde Pago"]
    fila = [None, "Comunitat Valenciana", None, "17-03-001-A-A-000", "Ayuntamiento", 12]
    hojas = {"Cesión": [cab, fila], "Variables": [["Se publican trimestralmente."]]}
    ruta = _libro(tmp_path, hojas)
    assert cobertura(ruta, "pmp", {"03001"})[-1]["con_cifra"] == 1
    hojas["Variables"] = [cab, fila]
    with pytest.raises(ValueError, match="ambos regímenes"):
        cobertura(_libro(tmp_path, hojas), "pmp", {"03001"})


def test_cesel_excluye_dependientes_y_otros_servicios(tmp_path):
    cod = "17-46-001-AA-000"
    ruta = _libro(
        tmp_path,
        {
            "CE1a y CE2a": [
                [
                    None,
                    None,
                    "Código Ente Principal",
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    "coste_efectivo",
                ],
                [None, None, cod, "Ayuntamiento", None, cod, None, None, "165", 30],
                [None, None, cod, "Ayuntamiento", None, cod, None, None, "164", 100],
                [None, None, cod, "Ayuntamiento", None, "otro", None, None, "165", 90],
            ]
        },
    )
    assert cobertura(ruta, "cesel", {"46001"})[0]["positivos"] == 1


def test_compensaciones_identifica_acumulado_sin_sumar_resoluciones(tmp_path):
    ruta = _libro(
        tmp_path,
        {
            "DANA Valencia": [
                [None, "Código INE", "Resolución 1", "Resolución 2", "Acumulado Resoluciones"],
                [None, "46001", 100, -100, 0],
                [None, "46002", 4.20, 1.05, 5.25],
                [None, "46000", 100, 200, 300],
            ]
        },
    )
    datos = cobertura(ruta, "compensaciones", {"46001", "46002"})[0]
    assert datos["ceros"] == 1
    assert datos["acumulado_euros"] == "5.25"


def test_deuda_respeta_ceros_iniciales_y_rechaza_duplicados(tmp_path):
    filas = [
        ["Ejercicio", None, None, "Provincia", None, "Municipio", "Deuda viva"],
        [2030, "17", None, "03", None, "005", 0],
        [2030, "17", None, "12", None, "012", 15],
    ]
    codigos = {"03005", "12012"}
    datos = cobertura(_libro(tmp_path, {"Datos": filas}), "deuda", codigos)[0]
    assert datos["indicador"] == "Deuda 2030"
    assert datos["con_cifra"] == 2 and datos["ceros"] == 1
    with pytest.raises(ValueError, match="repetido"):
        cobertura(_libro(tmp_path, {"Datos": [*filas, filas[1]]}), "deuda", codigos)
