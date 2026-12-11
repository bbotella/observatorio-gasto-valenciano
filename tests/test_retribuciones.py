"""Tests de ``ingest.retribuciones`` con fixtures pequeños y datos ficticios."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import polars as pl

from ingest import retribuciones as r

FX = Path(__file__).parent / "fixtures" / "retribuciones"


def _paginas(nombre: str) -> list[str]:
    return (FX / nombre).read_text(encoding="utf-8").split("\f")


def test_num_es_y_fecha():
    assert r.num_es("1.243,11") == 1243.11
    assert r.num_es("66.270,50") == 66270.5
    assert r.num_es("5691.45") == 5691.45
    assert r.num_es("_") is None and r.num_es("//") is None and r.num_es(None) is None
    assert r.fecha_texto("23 de mayo de 2025") == dt.date(2025, 5, 23)
    assert r.fecha_texto("10 d’agost de 2023") == dt.date(2023, 8, 10)
    assert r.fecha_texto("sin fecha") is None


def test_categoria_alto_cargo_orden():
    f = r.categoria_alto_cargo
    assert f("TITULAR SOTSSECRETARIA / TITULAR SUBSECRETARÍA") == "Subsecretario/a"
    assert f("TITULAR DE LA SECRETARIA AUTONÒMICA") == "Secretario/a autonómico/a"
    assert f("Vicepresident/a i conseller/a") == "Vicepresidente/a y conseller/a"
    assert f("President \nPresidente ") == "President/a"
    assert f("TITULAR DIRECCIÓ GENERAL") == "Director/a general"
    assert f("Servicios generales") is None


def test_hoja_xlsx_con_desglose_y_totales():
    filas = [
        ["Càrrec / Cargo", "Sou base", "C. Dest", "C. Esp", "Mensual", "Extra", "Anual"],
        ["President / Presidente", "_", "_", "_", 6518.52, "_", 78222.24],
        [
            "Sotssecretari/a / Subsecretario/a",
            1195.02,
            1049.35,
            3059.49,
            5303.86,
            1195.02,
            66036.36,
        ],
        ["Font: órgano competente", None, None, None, None, None, None],
    ]
    out = r.filas_alto_cargo_hoja(filas, 2023, "t.xlsx", "2023")
    por = {f["puesto"]: f for f in out}
    assert por["President/a"]["retribucion_anual"] == 78222.24
    assert por["Subsecretario/a"]["retribucion_anual"] == 66036.36
    assert "sueldo_base_mes=1195.02" in por["Subsecretario/a"]["conceptos"]
    assert all(f["tipo"] == "alto_cargo" and f["anio"] == 2023 for f in out)


def test_hoja_semestral_conserva_ultimo_bloque():
    filas = [
        ["TITULAR PRESIDÈNCIA", None, None, None, 5834.15, None, 35004.9],
        ["TITULAR PRESIDÈNCIA", None, None, None, 5848.52, None, 35091.12],
        ["TITULAR PRESIDÈNCIA", None, None, None, None, None, 70096.02],
    ]
    out = r.filas_alto_cargo_hoja(filas, 2018, "t.xlsx", "2018")
    assert len(out) == 1 and out[0]["retribucion_anual"] == 70096.02


def test_ods_directivos_sin_pisar_filas_vacias():
    hojas = {
        "2023": [
            [None] * 7,
            [
                "Conselleria de Sanitat \n Conselleria de Sanidad",
                "Gerenta del Departament de Salut X",
                "Persona Ficticia Uno",
                "Dona",
                "//",
                "//",
                54000.5,
            ],
            ["Font: órgano competente", None, None, None, None, None, None],
        ],
        "notas": [["x"]],
    }
    out = r.filas_ods_directivos(hojas, "t.ods")
    assert len(out) == 1
    assert out[0]["tipo"] == "directivo_sanidad" and out[0]["anio"] == 2023
    assert out[0]["retribucion_anual"] == 54000.5
    assert out[0]["organismo"] == "Conselleria de Sanitat"
    assert out[0]["persona"] == "Persona Ficticia Uno"


def test_tabla5_alto_cargo_y_eventual():
    filas = r.parse_tabla5(_paginas("tabla5_2024.txt"), 2024, "x.pdf")
    ac = {f["puesto"]: f for f in filas if f["tipo"] == "alto_cargo"}
    assert ac["President/a"]["retribucion_anual"] == round(12 * 6681.16, 2)
    assert ac["Vicepresidente/a y conseller/a"]["retribucion_anual"] == round(12 * 5691.45, 2)
    assert ac["Secretario/a autonómico/a"]["retribucion_anual"] == round(12 * 5690.16, 2)
    # sueldo + destino + específico mensual y una paga extra de sueldo base en las dos extras
    assert ac["Director/a general"]["retribucion_anual"] == 65679.62
    assert ac["Subsecretario/a"]["retribucion_anual"] == 67684.2
    ev = {f["puesto"]: f for f in filas if f["tipo"] == "eventual"}
    assert set(ev) == {
        "Director/a Gabinete de miembros del Consell",
        "Asesor/a President/a",
        "Conductor/a del President /a",
    }
    d = ev["Director/a Gabinete de miembros del Consell"]
    assert d["grupo_nivel"] == "C1 GS-25"
    assert d["retribucion_anual"] == round(12 * (1243.11 + 2870.61) + 2 * (1243.11 + 2870.61), 2)


def test_anexo_sanidad_directivos():
    filas = r.parse_anexo_sanidad(_paginas("anexo2_sanidad.txt"), 2024, "x.pdf")
    por = {f["puesto"]: f for f in filas}
    assert set(por) == {
        "Gerente A (cód. 41)",
        "Director-ra económico-ca B (cód. 45)",
        "Director-ra enfermería (cód. 48)",
    }  # se detiene en «Personal facultativo»
    g = por["Gerente A (cód. 41)"]
    assert g["retribucion_anual"] == 66270.5 and g["grupo_nivel"] == "A1/30"
    assert "complemento_especifico_mes=2320.23" in g["conceptos"]
    # la anual cuadra con 12 mensualidades + 2 extras
    assert round(12 * 4806.19 + 2 * 4298.11, 2) == 66270.5


def test_resolucion_lista_de_nombramientos():
    txt = r.normalizar_texto((FX / "resolucion_nombra_lista.txt").read_text(encoding="utf-8"))
    f = r.parse_resolucion(txt, "eventual", "x.pdf")
    assert [x["persona"] for x in f] == ["Ana Pérez Ejemplo", "Luis García Muestra"]
    assert all(x["accion"] == "nombramiento" for x in f)
    assert f[0]["num_puesto"] == "23772" and f[1]["num_puesto"] == "23771"
    assert f[0]["puesto"].startswith("directora de gabinete")
    assert f[0]["fecha_efecto"] == dt.date(2024, 11, 23)
    assert f[0]["fecha_acto"] == dt.date(2024, 11, 23)
    assert "Hacienda" in f[0]["organismo"]


def test_resolucion_cese_y_nombramiento_con_fechas_por_accion():
    txt = r.normalizar_texto(
        (FX / "resolucion_cese_y_nombramiento.txt").read_text(encoding="utf-8")
    )
    f = r.parse_resolucion(txt, "eventual", "x.pdf")
    assert [x["accion"] for x in f] == ["cese", "nombramiento"]
    assert f[0]["fecha_efecto"] == dt.date(2026, 4, 13)
    assert f[1]["fecha_efecto"] == dt.date(2026, 4, 14)
    assert f[0]["categoria"] == "C2" and f[0]["num_puesto"] == "25563"
    assert f[1]["num_puesto"] == "33804"
    assert f[0]["fecha_acto"] == dt.date(2026, 4, 9)


def test_resolucion_sanidad_puesto_y_departamento_del_titulo():
    txt = r.normalizar_texto((FX / "resolucion_sanidad.txt").read_text(encoding="utf-8"))
    f = r.parse_resolucion(txt, "directivo_sanidad", "x.pdf")
    assert len(f) == 1
    assert f[0]["persona"] == "Carmen Prueba Inventada"
    assert f[0]["puesto"] == "director o directora económicos"
    assert f[0]["organismo"].startswith("Hospital de Alicante")


def test_fondos_tope_y_nombramientos(tmp_path):
    ley = tmp_path / "ley.jsonl"
    ley.write_text(
        '{"ejercicio": 2022, "categoria": "director_general", "retribucion_anual": 59000.76,'
        ' "retribucion_anual_con_extras": 61312.68}\n',
        encoding="utf-8",
    )
    assert r.tope_director_general(2022, ley) == 61312.68
    assert r.tope_director_general(2030, ley) is None
    reg = [
        {
            "fichero": "a.pdf", "accion": "nombramiento", "fecha_acto": "2022-03-14",
            "fecha_efecto": "", "persona": "Persona Ficticia", "puesto": "Dirección de Programas",
            "organismo": "Conselleria X", "num_puesto": "", "solo_cita": "", "metodo": "ocr-visual",
        },
        {
            "fichero": "a.pdf", "accion": "cese", "fecha_acto": "2022-08-03", "fecha_efecto": "",
            "persona": "Otra Persona", "puesto": "Dirección de Programas",
            "organismo": "Conselleria X", "num_puesto": "", "solo_cita": "1", "metodo": "texto",
        },
    ]  # fmt: skip
    puestos, nombr = r.filas_fondos(reg)
    assert len(nombr) == 2 and len(puestos) == 1  # el cese no genera fila de puesto
    assert puestos[0]["retribucion_tipo"] == "tope" and puestos[0]["tipo"] == "fondos_europeus"
    assert puestos[0]["fecha_desde"] == dt.date(2022, 3, 14)


def test_contraste_con_tabla_de_leyes(tmp_path):
    ley = tmp_path / "ley.jsonl"
    ley.write_text(
        '{"ejercicio": 2021, "categoria": "presidente", "retribucion_anual": 73375.8,'
        ' "retribucion_anual_con_extras": 73375.8, "fuente": "Ley X"}\n',
        encoding="utf-8",
    )
    p = pl.DataFrame(
        [
            {"anio": 2021, "tipo": "alto_cargo", "puesto": "President/a",
             "retribucion_anual": 74000.0, "fichero": "t.xlsx"},
            {"anio": 2021, "tipo": "eventual", "puesto": "Asesor", "retribucion_anual": 1.0,
             "fichero": "t.pdf"},
        ]
    )  # fmt: skip
    c = r.contraste(p, ley)
    assert c.height == 1
    assert c["dif_con_extras"][0] == 624.2
    assert c["cat_ley"][0] == "presidente"


def test_sustituir_xlsx_y_preferir_dogv():
    base = {"tipo": "alto_cargo", "anio": 2024, "puesto": "President/a"}
    filas = [
        {**base, "fichero": "viejo.xlsx", "retribucion_anual": 1.0},
        {**base, "fichero": "nuevo.xlsx", "retribucion_anual": 2.0},
    ]
    assert [f["retribucion_anual"] for f in r._sustituir_xlsx(filas)] == [2.0]
    con_pdf = [*filas, {**base, "fichero": "oficial.pdf", "retribucion_anual": 3.0}]
    out = r._sin_xlsx_duplicado(r._sustituir_xlsx(con_pdf))
    assert [f["fichero"] for f in out] == ["oficial.pdf"]
