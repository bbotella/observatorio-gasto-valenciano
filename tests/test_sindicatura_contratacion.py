"""Tests de la extracción de contratos de los informes de la Sindicatura de Comptes.

Los fixtures son recortes de la salida de ``pdftotext -layout`` de informes reales (sin datos
de personas físicas) y un trozo del listado HTML de https://www.sindicom.gva.es/va/informes.
"""

from pathlib import Path

from ingest import sindicatura_contratacion as sc

FIX = Path(__file__).parent / "fixtures" / "sindicatura_contratacion"


def _lineas(nombre: str):
    return sc.lineas([(FIX / nombre).read_text(encoding="utf-8")])


def _por_clave(filas, campo):
    return {f[campo]: f for f in filas}


# --- descubrimiento ---------------------------------------------------------


def test_listado_filtra_informes_de_contratacion():
    informes = sc.informes_de_listado((FIX / "listado.html").read_text(encoding="utf-8"))
    assert [i.fichero for i in informes] == [
        "informe_auditoria_legalitat_contractacio_chguv_2025_val_signat.pdf",
        "informe_fiscalitzacio_contractacio_entitats_locals_2023_2024_signat.pdf",
    ]
    chguv, eell = informes
    assert chguv.tipo == "contratacion_entidad"
    assert chguv.entidad == "Consorci Hospital General Universitari de València"
    assert chguv.ejercicio == 2025 and chguv.volumen == "V"
    assert chguv.fecha_publicacion.startswith("2026-10")
    assert chguv.url.startswith("https://www.sindicom.gva.es/public/Attachment/2026/10/")
    assert eell.tipo == "contratacion_general" and eell.entidad == "Entitats locals"
    assert eell.ejercicios == [2023, 2024]


def test_clasificar_y_ejercicios():
    assert sc.clasificar("Informe de fiscalització de l’exercici del control intern") is None
    assert (
        sc.clasificar("Informe de fiscalització de diversos aspectes de la gestió de l’Ajuntament")
        == "diversos_aspectos"
    )
    assert (
        sc.clasificar("Informes de fiscalització dels consorcis adscrits a la Generalitat")
        == "sector_instrumental"
    )
    assert sc.ejercicios("Ajuntament de Borriana. Exercicis 2021 a 2023") == [2021, 2022, 2023]
    assert sc.ejercicios("Ajuntament de Gandia. Exercicis 2023 i 2024") == [2023, 2024]
    assert sc.entidad("Informe de fiscalització de diversos aspectes de la gestió de "
                      "l’Ajuntament d’Oriola. Exercici 2024") == "Ajuntament d'Oriola"  # fmt: skip


# --- tablas -----------------------------------------------------------------


def test_tabla_generalitat_numerada_en_millones():
    (t,) = sc.tablas(_lineas("generalitat_2024.txt"))
    assert "Mostra de contractes no menors" in t.titulo
    f = {x.num: x for x in t.filas}
    assert f[1].organo == "Presidència" and f[1].importe == 3_400_000
    assert f[1].objeto.startswith("Patrocini d’esdeveniments i festivals “Som de la Terreta”")
    assert f[1].procedimiento == "Urgent" and f[1].tipo_contrato == "Patrocini"
    assert f[3].objeto == "Construcció del complex administratiu Campanar, 32."
    assert f[3].importe == 33_600_000 and f[3].expediente is None


def test_tabla_alineada_abajo_sin_lineas_en_blanco():
    (t,) = sc.tablas(_lineas("chpc_2024.txt"))
    f = {x.expediente: x for x in t.filas}
    assert list(f) == [
        "03/2024", "44/2023", "62/2023", "1255/2024", "39/2023", "783/2024", "47/2023", "60/2023",
    ]  # fmt: skip
    assert f["44/2023"].objeto == (
        "Subministrament de reactius de laboratori, material fungible i equips per a anàlisis "
        "clíniques (lot 1)"
    )
    assert f["62/2023"].procedimiento == "Obert simplificat"
    assert f["39/2023"].importe == 121_325 and f["39/2023"].tipo_contrato == "SU"


def test_tabla_con_numero_y_referencia_y_cabecera_repetida():
    (t,) = sc.tablas(_lineas("eell_2023_2024_menors.txt"))
    assert len(t.filas) == 11
    f = {x.num: x for x in t.filas}
    assert f[7].expediente == "1749113Z" and f[7].importe == 14_480
    assert f[11].expediente == "2012660M"
    assert f[11].objeto == "Impressió de calendaris de l’any 2025"


# --- incidencias ------------------------------------------------------------


def test_incidencias_por_numero_y_cabecera_generalitat():
    filas = _por_clave(sc.extraer(_lineas("generalitat_2024.txt")), "num")
    # "Expedients: número 5 de la Conselleria de Medi Ambient, ..." -> criterios
    assert filas[5]["con_incidencia"]
    assert "criterios_adjudicacion" in filas[5]["tipo_incidencia"]
    assert filas[3]["con_incidencia"]  # "número 3 de la Conselleria d’Hisenda"
    # sin ninguna mención: negativo de la muestra
    assert filas[4]["con_incidencia"] is False and filas[4]["tipo_incidencia"] is None
    assert filas[4]["en_muestra"] is True


def test_incidencias_por_codigo_y_contracte_pont():
    filas = _por_clave(sc.extraer(_lineas("eell_2023_2024_menors.txt")), "expediente")
    pont = filas["1906347E"]  # expedient núm. 4
    assert "procedimiento_inadecuado" in pont["tipo_incidencia"]
    assert "contracte pont" in pont["texto"]
    # "En cap expedient analitzat consta la petició de pressupostos alternatius" -> todos
    assert "concurrencia" in filas["2002824A"]["tipo_incidencia"]
    assert "procedimiento_inadecuado" not in filas["2002824A"]["tipo_incidencia"]


def test_cabecera_contracte_sin_incumplimiento_no_marca():
    filas = _por_clave(sc.extraer(_lineas("chpc_2024.txt")), "expediente")
    # el párrafo bajo "c) Contracte 44/2023" solo describe el contrato
    assert filas["44/2023"]["con_incidencia"] is False


def test_categorias_por_frase():
    assert (
        sc.categorias("El contracte es licita pel procediment obert i té un termini de 2 anys.")
        == []
    )
    cats = sc.categorias(
        "Es tracta d’un servei de neteja. No consta l’informe de necessitat del contracte."
    )
    assert "necesidad_no_justificada" in cats and "documentacion_expediente" in cats
    assert sc.categorias("S’ha produït un fraccionament de l’objecte del contracte.") == [
        "fraccionamiento"
    ]


def test_persona_juridica_y_anonimizar():
    assert sc.persona_juridica("Construcciones Ejemplo, SL") == "Construcciones Ejemplo, SL"
    assert sc.persona_juridica("Unión Temporal UTE Ejemplo") is not None
    assert sc.persona_juridica("Maria Pérez Garcia") is None
    assert "[DNI]" in sc.anonimizar("adjudicat a 12345678Z")
    assert "Garcia" not in sc.anonimizar("signat pel Sr. Joan Garcia Ferrer")


def test_conselleria_multilinea_no_se_interpreta_como_expediente():
    cols = sc._columnas(
        [" Núm. Conselleria                    Objecte          Tramitació  Import"]
    )
    assert [c.nombre for c in cols][:2] == ["Núm", "Conselleria"]
    lineas = [
        "             Medi        Servei de transport",
        "    8                    per carretera                Ordinari     4,0",
        "             Ambient",
    ]
    fila = sc._fila(cols, list(enumerate(sc.lineas(["\n".join(lineas)]))), 1e6)
    assert fila.num == 8
    assert fila.expediente is None
    assert fila.organo == "Medi Ambient"


def test_codigo_en_alegaciones_tiene_que_ser_univoco_en_ambos_sentidos():
    lineas = sc.lineas(
        [
            "Expediente núm. 8 CMAYOR/2031/ABC12/0001 Informe\n"
            "Expediente núm. 9 CMAYOR/2030/ABC12/0020\n"
            "Expediente núm. 9 CMAYOR/2031/ABC12/0021",
            "Expediente núm. 8 CMAYOR/2031/ABC12/0001\n"
            "Expediente núm. 10 CMAYOR/2031/ABC12/0003\n"
            "Expediente núm. 11 CMAYOR/2031/ABC12/0003",
        ]
    )
    assert sc.codigos_explicitos(lineas) == {8: ("CMAYOR/2031/ABC12/0001", 1)}
