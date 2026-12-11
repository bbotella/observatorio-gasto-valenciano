"""Pruebas de ``ingest.compatibilidades`` con fixtures inventados (sin datos personales)."""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path

from ingest import compatibilidades as c

FIX = Path(__file__).parent / "fixtures" / "compatibilidades"


def test_parse_fecha_formatos_y_erratas():
    assert c.parse_fecha("12-09-2099") == date(2099, 9, 12)
    assert c.parse_fecha("16/06/22022") == date(2022, 6, 16)  # errata de 5 cifras
    assert c.parse_fecha("01/06/22") == date(2022, 6, 1)
    assert c.parse_fecha(45849.0) == date(2025, 7, 11)  # serial de Excel
    assert c.parse_fecha("sin fecha") is None


def test_tipo_actividad():
    assert c.tipo_actividad("PÚBLIC") == "publica"
    assert c.tipo_actividad("PRIVADA") == "privada"
    assert c.tipo_actividad("PRIVAT") == "privada"
    assert c.tipo_actividad("") is None


def test_separa_actividad_y_entidad_propia():
    assert c.separa_actividad("FONTANERO - REFORMAS FICTICIAS, S.L.") == (
        "FONTANERO",
        "REFORMAS FICTICIAS, S.L.",
    )
    assert c.separa_actividad("DOCENCIA") == ("DOCENCIA", None)
    assert c._es_propia("CARLA RUIZ MUESTRA", "RUIZ MUESTRA, CARLA") is True
    assert c._es_propia("REFORMAS FICTICIAS, S.L.", "LOPEZ FICTICIO, LUIS") is False


def test_inferir_entidad():
    assert c.inferir_entidad("MEDICO CLINICA ESTHETIA") == "CLINICA ESTHETIA"
    assert c.inferir_entidad("PROFESOR ASOCIADO UMH ELX") == "UMH ELX"
    assert (
        c.inferir_entidad("FE GINECOLOGIA INSTITUTO FIVIR S.L.")
        == "GINECOLOGIA INSTITUTO FIVIR S.L."
    )
    assert c.inferir_entidad("MEDICO CONSULTA PROPIA") is None


def test_filas_ancho_fijo():
    regs = c.filas_ancho_fijo((FIX / "general_ancho_fijo.txt").read_text().splitlines())
    assert len(regs) == 3
    a, b, d = regs
    assert a["persona"] == "PEREZ INVENTA, ANA"
    assert a["organismo"] == "CONSELLERIA D'HISENDA I MODEL ECONÒMIC"
    assert a["centro"] == "D.G. DE TECNOLOGIES DE LA INFORMACIÓ I LES COMUNICACIONS"
    assert a["tipo_actividad"] == "publica"
    assert a["entidad"] == "UNIVERSITAT DE VALÈNCIA"
    assert a["duracion"] == "CURS ACADÈMIC 2099/2100"
    assert a["fecha_resolucion"] == date(2099, 9, 12)
    assert a["pagina"] == 1
    # el órgano de dos líneas se une; la tercera línea es el centro
    assert b["organismo"] == "CONS. DE POLÍTICA TERRITORIAL, OBRES PÚBLIQUES I MOBILITAT"
    assert b["centro"] == "DIRECCIÓ TERRITORIAL CASTELLÓ"
    assert b["tipo_actividad"] == "privada"
    assert b["entidad"] == "REFORMAS FICTICIAS, S.L."
    assert b["entidad_es_propia"] is False
    # segunda página; actividad por cuenta propia
    assert d["pagina"] == 2
    assert d["entidad_es_propia"] is True


def test_filas_justicia_texto():
    regs = c.filas_justicia_texto((FIX / "justicia_pdf.txt").read_text().splitlines())
    assert len(regs) == 2
    a, b = regs
    assert a["ambito"] == "justicia"
    assert a["persona"] == "GOMEZ FICTICIA, LUCIA MARIA"
    assert a["centro"] == "IML DE VALENCIA"
    assert a["organismo"] == "DGMRAJ"
    assert a["actividad"] == "MEDICINA ESTETICA"
    assert a["tipo_actividad"] == "privada"
    assert b["actividad"] == "PROF. ASOCIADA UNIVERSITAT DE EJEMPLO"
    assert b["fecha_resolucion"] == date(2099, 2, 16)


def test_frames_y_filas_rtf():
    texto = (FIX / "listado.rtf").read_text(encoding="latin-1")
    fr = c.frames_rtf(texto)
    assert {f["page"] for f in fr} == {0, 1}
    regs = c.filas_rtf(texto)
    assert len(regs) == 3  # la cabecera (y < 1900) no cuenta
    a, b, d = regs
    assert a["persona"] == "APELLIDO INVENTADO, MARIA"
    assert a["organismo"] == "CONSELLERIA D'EDUCACIÓ, CULTURA UNIVERSITATS I OCUPACIÓ"
    assert a["centro"] == "DIRECCIÓ GENERAL FICTICIA"
    assert a["tipo_actividad"] == "privada"
    assert a["entidad"] == "DULCES FICTICIOS, S.L."
    assert b["tipo_actividad"] == "publica"
    assert b["entidad"] == "UNIVERSITAT D'ALACANT"
    assert b["centro"] == "CENTRO DE PRUEBA"
    assert b["duracion"] == "CURS ACADEMIC 2099/2100"
    assert d["pagina"] == 2
    assert d["fecha_resolucion"] == date(2099, 12, 10)


def test_rtf_ancla_en_fecha_y_frame_fusionado():
    """En páginas editadas a mano puede faltar el nombre o venir todo en un solo frame."""
    texto = (
        "{\\rtf1\\pard\\posx381\\posy2224 FICTICIO UNO  JUANA      CONSELLERIA DE PRUEBA\\par"
        "\\pard\\posx8640\\posy2230 02-05-2099\\par\\pard\\posx9900\\posy2230 PRIVAT\\par"
        "\\pard\\posx10710\\posy2230 DOCENTE - ACADEMIA FALSA\\par"
        "\\pard\\posx8640\\posy5000 03-05-2099 PUBLIC\\par"
        "\\pard\\posx10710\\posy5000 PROFESOR - UNIVERSITAT FALSA\\par}"
    )
    a, b = c.filas_rtf(texto)
    assert a["persona"] == "FICTICIO UNO, JUANA"
    assert a["organismo"] == "CONSELLERIA DE PRUEBA"
    assert b["persona"] is None  # fila sin nombre (editada a mano)
    assert b["tipo_actividad"] == "publica"
    assert b["entidad"] == "UNIVERSITAT FALSA"


def _docx(ruta: Path, filas: list[list[str]]) -> Path:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    celdas = lambda f: "".join(f"<w:tc><w:p><w:r><w:t>{x}</w:t></w:r></w:p></w:tc>" for x in f)  # noqa: E731
    cuerpo = "".join(f"<w:tr>{celdas(f)}</w:tr>" for f in filas)
    xml = f'<w:document xmlns:w="{ns}"><w:body><w:tbl>{cuerpo}</w:tbl></w:body></w:document>'
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("word/document.xml", xml)
    return ruta


def test_justicia_docx_descarta_dni(tmp_path):
    cab = [
        "APELLIDOS",
        "NOMBRE",
        "DNI",
        "DEPARTAMENTO",
        "CENTRO DIRECTIVO",
        "TIPO ACTIVIDAD",
        "ACTIVIDAD COMPATIBILIZADA",
        "RESOLUCION",
    ]
    f1 = ["MUESTRA UNO", "PEPA", "00000000T", "IML DE ALICANTE", "DGJYA", "PÚBLICA"]
    f1 += ["PROFESOR ASOCIADO UMH ELX", "10/09/2099"]
    f2 = ["MUESTRA DOS", "LUIS", "", "JDO. Nº1", "DGJYA", "PRIVADA", "MEDICO CLINICA FALSA"]
    f2 += ["11/09/2099"]
    vacia = ["No se concedió ninguna compatibilidad"] + [""] * 7
    ruta = _docx(tmp_path / "j.docx", [cab, f1, f2, vacia])
    regs = [r for t in c.tablas_docx(ruta) for r in c.filas_justicia_tabla(t)]
    assert len(regs) == 2
    assert regs[0]["persona"] == "MUESTRA UNO, PEPA"
    assert regs[0]["entidad"] == "UMH ELX"
    assert regs[1]["entidad"] == "CLINICA FALSA"
    assert regs[1]["tipo_actividad"] == "privada"
    assert all("00000000T" not in str(v) for r in regs for v in r.values())


def test_sanidad_bloques_apilados_y_ceses():
    cab = ["SECCIÓ", "DEPARTAMENT", "CENTRE DIRECTIU", "COGNOMS", "NOM", "SEXE", "TIPUS", "LLOC"]
    cab += ["DATA D'AUTORITZACIÓ"]
    cab_cese = [*cab[:-1], "DATA DEL CESSAMENT"]
    hoja = [
        ["", "", "", "", "", "", "", "", ""],
        ["PERSONAL EMPLEAT PÚBLIC AUTORITZAT PER A COMPATIBILITAT"] + [""] * 8,
        ["", "", "", "ACTIVIDAD PRIVADA\r\nACTIVITAT PRIVADA", "", "", "", "", ""],
        cab,
        [
            "",
            "",
            "Departamento de Prueba",
            "FALSO UNO",
            "ELSA",
            "DONA",
            "MEDICO",
            "MEDICO CLINICA X",
            45849.0,
        ],  # noqa: E501
        ["PERSONAL EMPLEAT PÚBLIC QUE HA CESSAT LA COMPATIBILITAT"] + [""] * 8,
        ["", "", "", "ACTIVITAT PÚBLICA", "", "", "", "", ""],
        cab_cese,
        [
            "",
            "",
            "Departamento de Prueba",
            "FALSO DOS",
            "ORO",
            "HOME",
            "ENFERMERO",
            "ASOCIADO",
            "26/06/2018",
        ],  # noqa: E501
    ]
    regs = c.filas_sanidad([("Taula", hoja), ("Hoja1", hoja)])  # Hoja1 se ignora
    assert len(regs) == 2
    a, b = regs
    assert (a["tipo_actividad"], a["sentido"]) == ("privada", "concedida")
    assert a["puesto"] == "MEDICO"
    assert a["entidad"] == "CLINICA X"
    assert a["fecha_resolucion"] == date(2025, 7, 11)
    assert (b["tipo_actividad"], b["sentido"]) == ("publica", "cese")
    assert b["fecha_resolucion"] == date(2018, 6, 26)


def test_sanidad_hoja_por_bloque():
    cab = ["SECCIÓ", "DEPARTAMENT", "CENTRE", "COGNOMS", "NOM", "SEXE", "TIPUS", "LLOC", "DATA"]
    fila = [
        "",
        "",
        "Dpto. Prueba",
        "FALSO TRES",
        "EVA",
        "DONA",
        "ENFERMERA",
        "RESIDENCIA X",
        45900.0,
    ]
    regs = c.filas_sanidad([("CESSATS PRIVADA", [cab, fila])])
    assert (regs[0]["tipo_actividad"], regs[0]["sentido"]) == ("privada", "cese")
