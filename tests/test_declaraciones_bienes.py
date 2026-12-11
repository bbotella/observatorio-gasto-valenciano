"""Tests de ingest.declaraciones_bienes con texto sintético (sin datos personales reales)."""

import pytest

from ingest import declaraciones_bienes as d

SELLO = """                          Corts Valencianes
                              REGISTRE
                              ENTRADA
                           06/07/2023 12:34
                               XI000130
"""

FORMULARIO = (
    "BOCV número 3 ¦ 21-07-2023     Pág. 7\n"
    + SELLO
    + """
                          REGISTRE D’ACTIVITATS, BÉNS I INTERESSOS
   NOM    JUAN                      COGNOMS    PÉREZ DE PRUEBA
   PARTIT, FEDERACIÓ, COALICIÓ O AGRUPACIÓ AMB QUÈ CONCORRE A LES ELECCIONS
   PARTIDO, FEDERACIÓN, COALICIÓN O AGRUPACIÓN DE CONCURRENCIA A LAS ELECCIONES   PARTIDO DE PRUEBA
   CIRCUMSCRIPCIÓ ELECTORAL    VALENCIA
   Fins al moment de la seua elecció ha ocupat el càrrec públic de:     Alcalde de Villaficticia
   CÀRRECS PÚBLICS
   CARGOS PÚBLICOS
   Entitat, organisme, empresa o societat     Càrrec ocupat     Data de nomenament
   Excelentísimo Ayuntamiento     Concejal      18-06-2011     Cese por fin de mandato
   de Villaficticia
   ACTIVITATS PÚBLIQUES: EXERCICI DE LA FUNCIÓ PÚBLICA
   Entitat, organisme, empresa o societat     Activitat realitzada     Data d’inici
   Universidad de Prueba       Profesor titular       01/09/2015
   ACTIVITATS PRIVADES
   ACTIVIDADES PRIVADAS
   Activitat     Organisme o empresa del sector     Empresa en la qual es treballa / Autònom
   Administrador       Construcciones Ejemplo SL
JUAN PÉREZ DE PRUEBA
   DECLARACIÓ DE BÉNS I INTERESSOS
   1.- BÉNS IMMOBLES URBANS I RÚSTICS
   Valor cadastral del conjunt (I)   120000
   2.- BÉNS I DRETS DE NATURALESA NO IMMOBILIÀRIA
   Descripció                                  Valor (euros)
   Vehículo Skoda Fabia 1.0                    3800
   50% PARTICIPACIONES INVERSIONES EJEMPLO SL B12345674      9000
   ACCIONES                                    1000
   Valor global conjunt  13247
   3.- PASSIU
   Valor global conjunt  4500
"""
)


def test_tipo_de_titulo():
    assert d.tipo_de_titulo("Relación de actividades y bienes patrimoniales de los diputados") == (
        "inicial"
    )
    assert d.tipo_de_titulo("Declaraciones finales de actividades y de bienes patrimoniales") == (
        "cese"
    )
    assert d.tipo_de_titulo("Modificaciones de las declaraciones de actividades y de bienes") == (
        "actividades"
    )
    assert d.tipo_de_titulo("Relación de declaraciones de renta de los diputados") == "renta"
    assert d.tipo_de_titulo("Declaración de renta de la diputada Ana Ejemplo") == "renta"
    assert (
        d.tipo_de_titulo("Pregunta número 1 sobre las declaraciones de bienes patrimoniales")
        is None
    )


def test_sello_y_agrupacion():
    pags = [FORMULARIO, "BOCV número 3 ¦ 21-07-2023 Pág. 8\n" + SELLO, "sin sello"]
    assert d.sello(pags[0]) == ("2023-07-06", "XI000130")
    grupos = d.agrupar_por_registro(pags)
    assert len(grupos) == 1
    assert grupos[0]["paginas"] == [1, 2]
    assert grupos[0]["escaneada"] is False


def test_pagina_escaneada():
    pag = "BOCV número 3 ¦ 21-07-2023   Pág. 9\n" + SELLO.replace("XI000130", "X071426")
    g = d.agrupar_por_registro([pag])[0]
    assert g["escaneada"] is True
    assert d._es_imagen("BOCV número 3 ¦ 21-07-2023   Pág. 9\n\n  \n")
    assert not d._es_imagen(FORMULARIO)


def test_parsear_declaracion():
    g = d.agrupar_por_registro([FORMULARIO])[0]
    r = d.parsear_declaracion(g)
    assert r["persona"] == "Juan Pérez De Prueba"
    assert r["partido"] == "PARTIDO DE PRUEBA"
    assert r["circunscripcion"] == "Valencia"
    assert r["cargo_publico_previo"] == "Alcalde de Villaficticia"
    assert r["fecha_declaracion"] == "2023-07-06"
    cats = {a["categoria"]: a for a in r["actividades"]}
    assert cats["cargo_publico"]["entidad"] == "Excelentísimo Ayuntamiento de Villaficticia"
    assert cats["cargo_publico"]["periodo"]["inicio"] == "2011-06-18"
    assert cats["actividad_publica"]["entidad"] == "Universidad de Prueba"
    assert cats["actividad_publica"]["periodo"]["inicio"] == "2015-09-01"
    assert cats["actividad_privada"]["cargo"] == "Administrador"
    assert cats["actividad_privada"]["entidad"] == "Construcciones Ejemplo SL"
    # participaciones: solo las que identifican sociedad; el vehículo y «ACCIONES» a secas no.
    assert len(r["participaciones"]) == 1
    p = r["participaciones"][0]
    assert p["porcentaje"] == 50.0 and p["nif"] == "B12345674"
    assert "INVERSIONES EJEMPLO SL" in p["sociedad"]
    assert r["bienes_totales"] == {
        "inmuebles_valor_catastral": 120000,
        "no_inmobiliarios": 13247,
        "pasivo": 4500,
    }


def test_privacidad_no_se_guarda_vehiculo_ni_dni():
    g = d.agrupar_por_registro([FORMULARIO])[0]
    r = d.parsear_declaracion(g)
    texto = str(r)
    assert "Skoda" not in texto and "Fabia" not in texto


def test_celdas_y_cabecera():
    cs = d._celdas("   Entidad, organismo      Cargo desempeñado     Fecha de nombramiento")
    assert [c for _, c in cs] == [
        "Entidad, organismo",
        "Cargo desempeñado",
        "Fecha de nombramiento",
    ]
    assert d._es_cabecera(cs)
    assert not d._es_cabecera(d._celdas("  ABOGACIA      AUTONOMA"))


def test_normaliza_ocr_valida_y_elimina_datos_sensibles():
    base = {
        "persona": "Ana Ejemplo",
        "cargo": "Diputado/a",
        "tipo": "inicial",
        "fecha_declaracion": "2024-01-01",
        "fuente_url": "http://x",
        "pagina": 3,
        "dni": "00000000T",
        "domicilio": "Calle Falsa 1",
    }
    r = d.normaliza_ocr(base)
    assert r["metodo"] == "ocr" and r["confianza"] == "media"
    assert "dni" not in r and "domicilio" not in r
    with pytest.raises(ValueError):
        d.normaliza_ocr({**base, "tipo": "otro"})
    with pytest.raises(ValueError):
        d.normaliza_ocr({k: v for k, v in base.items() if k != "persona"})


def test_guardar_jsonl_conserva_ocr(tmp_path):
    path = tmp_path / "d.jsonl"
    ocr = d.normaliza_ocr(
        {
            "persona": "Ana Ejemplo",
            "cargo": "Diputado/a",
            "tipo": "inicial",
            "bocv": "XI1",
            "fecha_declaracion": "2024-01-01",
            "fuente_url": "u",
            "pagina": 3,
        }
    )
    texto = {
        "persona": "Luis Prueba",
        "cargo": "Diputado/a",
        "tipo": "inicial",
        "bocv": "XI2",
        "fecha_declaracion": "2023-06-01",
        "fuente_url": "u",
        "pagina": 1,
        "metodo": "texto",
        "actividades": [],
        "participaciones": [],
        "confianza": "alta",
    }
    assert d.guardar_jsonl([ocr], path, reemplaza_texto=False) == 1
    assert d.guardar_jsonl([texto], path) == 2
    # reejecutar el parser sobre el mismo BOCV reemplaza la fila de texto y mantiene la OCR
    assert d.guardar_jsonl([{**texto, "confianza": "media"}], path) == 2
    filas = d.leer_jsonl(path)
    assert {r["metodo"] for r in filas} == {"ocr", "texto"}
    assert [r["fecha_declaracion"] for r in filas] == ["2023-06-01", "2024-01-01"]
