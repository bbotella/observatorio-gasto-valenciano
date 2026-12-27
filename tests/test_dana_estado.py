"""Contrastes y protección de la serie estatal al cambiar de ejercicio."""

import datetime as dt
from decimal import Decimal

import polars as pl
import pytest

from analysis.portal import dana_estado as dana
from ingest import dana_estado as fuente
from ingest.publicos import escribir_json

CONV = {
    "numeroConvocatoria": "999911",
    "nivel1": "ESTADO",
    "nivel3": "MINISTERIO",
    "id": 31,
    "descripcion": "Convenio entre MIVAU y Prueba por la DANA del 29 de octubre de 2024",
    "fechaRecepcion": "2032-03-26",
}
AHORA = dt.date(2033, 1, 1)


def test_indice_lee_ediciones_nuevas_y_solo_la_dana_estudiada(tmp_path):
    copia = tmp_path / "indice.json"
    assert fuente.linea(CONV) == fuente.AGENDA
    assert fuente.linea(CONV | {"descripcion": "Formación ciudadana"}) is None
    assert (
        fuente.linea(
            CONV | {"descripcion": "Inundaciones DANA del 29 de octubre de 2030 a ayuntamientos"}
        )
        is None
    )
    assert (
        fuente.linea(CONV | {"descripcion": "Corporaciones locales DANA 29 de octubre de 2024"})
        == "Otras ayudas locales"
    )
    with pytest.raises(ValueError):
        fuente.linea(CONV | {"nivel1": "LOCAL"})
    with pytest.raises(ValueError):
        fuente.linea(CONV | {"numeroConvocatoria": "../../02/1"})
    pagina = {"number": 0, "totalElements": 1, "last": True, "content": [CONV]}
    escribir_json(copia, pagina)
    assert fuente.convocatorias(copia) == {"999911": (fuente.AGENDA, CONV)}
    for mal in [
        {"number": 1},
        {"last": False},
        {"totalElements": 0},
        {"totalElements": 2, "content": [CONV, CONV]},
    ]:
        escribir_json(copia, pagina | mal)
        with pytest.raises(ValueError):
            fuente.convocatorias(copia)


def test_una_denominacion_no_sustituye_al_nif_de_dir3(monkeypatch):
    concesion = CONV | {
        "idConvocatoria": 31,
        "codConcesion": "SB827",
        "beneficiario": "P4600700A AYUNTAMIENTO",
        "fechaConcesion": "2031-12-30",
        "fechaAlta": "2032-02-01",
        "importe": Decimal("34.12"),
        "instrumento": "SUBVENCIÓN y ENTREGA DINERARIA SIN CONTRAPRESTACIÓN ",
    }

    def fila(**cambios):
        return dana._registro(
            concesion | cambios,
            CONV,
            fuente.AGENDA,
            {"P4600700A": ("ROOT", "46007")},
            {"46007": "Albal", "DIP46": "Diputación"},
            {},
            {},
        )

    monkeypatch.setattr(dana, "_agenda", lambda *a: ("DIP46", None, "https://ejemplo.es"))
    r = fila()
    assert r["discrepancia"] and r["adm"] is None and r["ine"] is None
    assert r["titular"] == "Albal" and r["firmante"] == "Diputación"
    assert r["anio"] == 2031
    assert fila(beneficiario="***1234** PERSONA") is None
    assert fila(beneficiario="P4600000F DIPUTACION") is None
    monkeypatch.setattr(dana, "_agenda", lambda *a: ("46007", None, None))
    assert fila()["ine"] == "46007"
    for mal in [
        {"importe": 12.345},
        {"nivel1": "LOCAL"},
        {"idConvocatoria": 27},
        {"codConcesion": "12345678X"},
        {"instrumento": "PRÉSTAMO"},
    ]:
        with pytest.raises(ValueError):
            fila(**mal)


def test_dos_anexos_pueden_incluir_una_misma_entidad(monkeypatch):
    grupos = [(range(1, 2), 1, "150", False), (range(2, 3), 2, "46", True)]
    dir3 = {"P4600700A": ("X", "46007"), "P4600500E": ("Y", "46005")}
    paginas = [
        "Ejemplo P4600700A (10,00 €) 150,00 €\nTotal 150,00 €",
        "Ejemplo P4600700A\n42,00 €\nOtro P4600500E 4,00 €\nTotal 46,00 €",
    ]
    monkeypatch.setattr(dana, "texto_paginas", lambda pdf: paginas)
    m = dana.por_nif(None, grupos, dir3)
    assert m["46007", False] == (1, 150)
    assert m["46007", True] == (2, 42)
    paginas[1] = paginas[1].replace("4,00", "4,01")
    with pytest.raises(ValueError):
        dana.por_nif(None, grupos, dir3)


def test_el_recurso_debe_cuadrar_al_centimo(monkeypatch):
    monkeypatch.setattr(
        dana,
        "texto_paginas",
        lambda pdf: [
            "Carlet. 10,85 euros, siendo la cuantía total de la subvención concedida de 13,85"
        ],
    )
    assert dana.recurso(None, Decimal("3")) == (1, Decimal("13.85"))
    with pytest.raises(ValueError):
        dana.recurso(None, Decimal("2.99"))


def registros(anio=2032):
    return pl.DataFrame(
        [
            {
                "bdns": "900001",
                "adm": str(i),
                "registro": "SB" + str(i),
                "discrepancia": i == 3,
                "importe": float(x),
                "anio": anio,
            }
            for i, x in enumerate((50, 85, 110, 30, 54))
        ]
    )


def test_maximo_no_es_importe_final():
    anexos = pl.DataFrame(
        [
            {"bdns": "900001", "adm": str(i), "acto": motivo, "inicial": 100.0, "final": v}
            for i, (motivo, v) in enumerate(
                [
                    ("Concesión", 50.0),
                    ("Máximo", None),
                    ("Máximo", None),
                    ("Máximo", None),
                    ("Concesión", 54.01),
                    ("Renuncia", None),
                ]
            )
        ]
    )
    t = {"dana_estado": registros(), "dana_anexos": anexos}
    assert dana.contraste(t, None, {}, AHORA) == {}
    assert t["dana_anexos"]["estado"].to_list() == [
        "Coincide",
        "Por debajo del máximo",
        "Supera el máximo",
        "Sin concesión localizada",
        "Distinto importe",
        "Renuncia sin concesión",
    ]
    assert t["dana_anexos"]["importe"][3] is None


def test_retirada_temporal_y_ventana_historica():
    previa, _ = dana.conservar(registros(2029), None, {}, AHORA)
    archivada, fechas = dana.conservar(pl.DataFrame(), previa, {"900001": "2032-12-04"}, AHORA)
    assert fechas == {"900001": "2032-12-04"}
    assert archivada["archivo_bdns"].unique().to_list() == ["2032-12-04"]
    assert dana.conservar(pl.DataFrame(), archivada, {}, AHORA)[1] == fechas
    nueva, cortes = dana.conservar(registros(2029), archivada, {}, AHORA)
    assert not cortes and nueva.equals(previa)
    with pytest.raises(ValueError, match="reciente"):
        dana.conservar(pl.DataFrame(), registros(2031), {}, AHORA)
    with pytest.raises(ValueError, match="dentro"):
        dana.conservar(registros(2029).head(3), previa, {}, AHORA)


def test_desestimar_un_proyecto_no_reparte_el_importe_de_la_diputacion(tmp_path):
    from analysis.portal import control

    obras = pl.DataFrame({"ine": ["46007"], "concesion": [108.27]})
    registros = pl.DataFrame(
        {
            "registro": ["SB10", "SB20", "SB30"],
            "adm": ["46007", "DIP12", None],
            "ine": ["46007", None, None],
            "bdns": ["813044", "816415", "870886"],
            "importe": [108.27, 45.0, 10.0],
            "fecha": ["2030-01-03"] * 3,
            "anio": [2030] * 3,
            "discrepancia": [False, False, True],
        }
    )
    actos = registros.head(2).with_columns(inicial="importe", final="importe")
    proyectos = pl.DataFrame(
        {
            "adm": ["DIP12"] * 3,
            "estado": ["Financiado", "Financiado", "Desestimado"],
            "asignado": [40.0, 5.0, None],
            "registro": ["SB20", "SB20", None],
            "proyecto": [31, 32, 33],
        }
    )
    for tabla, datos in [
        ("reconstruccion", obras),
        ("dana_anexos", actos),
        ("dana_proyectos", proyectos),
        ("dana_estado", registros),
    ]:
        datos.write_parquet(tmp_path / (tabla + ".parquet"))
    control.comprobar_dana(tmp_path)
    for mal in [
        proyectos.with_columns(asignado=pl.col("asignado").fill_null(1.0)),
        proyectos.with_columns(registro=pl.col("registro").fill_null("SB20")),
        proyectos.with_columns(asignado=pl.col("asignado") + 0.01),
        proyectos.with_columns(proyecto=pl.lit(1)),
    ]:
        mal.write_parquet(tmp_path / "dana_proyectos.parquet")
        with pytest.raises(control.PerdidaCobertura, match="provincial"):
            control.comprobar_dana(tmp_path)
    proyectos.write_parquet(tmp_path / "dana_proyectos.parquet")
    registros.with_columns(ine=pl.col("ine").fill_null("46007")).write_parquet(
        tmp_path / "dana_estado.parquet"
    )
    with pytest.raises(control.PerdidaCobertura, match="atribuidas"):
        control.comprobar_dana(tmp_path)
    registros.write_parquet(tmp_path / "dana_estado.parquet")
    obras.with_columns(concesion=pl.lit(108.26)).write_parquet(tmp_path / "reconstruccion.parquet")
    with pytest.raises(control.PerdidaCobertura, match="obras"):
        control.comprobar_dana(tmp_path)
