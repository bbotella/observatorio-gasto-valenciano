"""Tests del parser de los informes del Tribunal de Cuentas sobre partidos y elecciones.

Fixtures (``tests/fixtures/tcu_partidos``), recortes reales de los PDF del BOE:

* ``anexo_vi_2018_2019_p491.xml``: ``pdftotext -bbox`` de la página del anexo VI
  (subvenciones electorales) del informe n.º 1.532, con filas sin importes;
* ``anexo_iii_2017_girado_p525.xml``: página apaisada (texto girado) del anexo III
  (endeudamiento) del informe del ejercicio 2017;
* ``ficha_altea_locales_2019.txt``: ficha de una formación (elecciones locales de 2019);
* ``anexo_ii_133_generales_2023.txt``: anexo II del informe de las generales de 2023 (los
  nombres de personas físicas se han sustituido por marcadores);
* ``fundaciones_2021.txt``: dos fichas de fundaciones (ejercicio 2021).
"""

from pathlib import Path

from ingest import tcu_partidos as tp

FIX = Path(__file__).parent / "fixtures" / "tcu_partidos"


def _lineas(nombre: str, pagina: int) -> list[tp.Linea]:
    return tp.lineas(tp.palabras_xml((FIX / nombre).read_text()), pagina)


def _tras_titulo(lns: list[tp.Linea], titulo: str) -> list[tp.Linea]:
    i = next(k for k, ln in enumerate(lns) if titulo in ln.texto)
    return lns[i + 1 :]


def test_num_y_clasificadores():
    assert tp.num("1.234.567,89") == 1234567.89
    assert tp.num("31,36%") == 31.36
    assert tp.num("---") is None
    assert tp.num("-4.944") == -4944
    assert tp.es_numero("2.457.364") and not tp.es_numero("(1)")
    assert tp.es_cv("Coalició Compromís") and tp.es_cv("ESQUERRA UNIDA DEL PAIS VALENCIA")
    assert tp.es_cv("Fundación Societat i Progrés de la Comunitat Valenciana")
    assert not tp.es_cv("PARTIT DELS SOCIALISTES DE CATALUNYA-COMPROMÍS PER BARCELONA")
    assert not tp.es_cv("COMPROMISO POR GALICIA")
    assert not tp.es_cv("AGRUPACIÓN INDEPENDIENTE POR VALENCIA DE ALCÁNTARA")
    assert tp.es_persona_juridica("UNICAJA BANCO, S.A.")
    assert tp.es_persona_juridica("META PLATFORMS IRELAND LIMITED (E)")
    assert tp.es_persona_juridica("AUDIOVISUALES FADER")
    assert not tp.es_persona_juridica("NOMBRE APELLIDO APELLIDO")


def test_tabla_subvenciones_electorales_filas_sin_importes():
    lns = _tras_titulo(
        _lineas("anexo_vi_2018_2019_p491.xml", 491), "ANEXO VI. SUBVENCIONES ELECTORALES"
    )
    filas = tp.parse_tabla(lns, ["e2018", "e2019"])
    d = {f.nombre: f for f in filas}
    assert d["Coalició Compromís"].valores == {"e2018": None, "e2019": 1750622.31}
    assert d["Equo"].valores == {"e2018": 3099.2, "e2019": 54248.34}
    # fila sin importes entre dos con importes: no se pega a la vecina
    assert d["Esquerra Republicana de Catalunya"].valores["e2018"] == 1599124.49
    assert d["Esquerra Unida i Alternativa"].valores == {"e2018": None, "e2019": None}
    assert d["Nueva Canarias"].marcas == ["(*)"]
    tot = [f for f in filas if f.es_total][0]
    assert tot.valores == {"e2018": 11811374.98, "e2019": 193504227.05}
    assert tp.valida_tabla(filas) == {}


def test_tabla_pagina_girada_endeudamiento():
    lns = _lineas("anexo_iii_2017_girado_p525.xml", 525)
    assert any("Compromís" in ln.texto for ln in lns)  # el texto se lee en horizontal
    lns = _tras_titulo(lns, "ANEXO III - ENDEUDAMIENTO")
    cols = list(tp.DEUDA7)
    filas = tp.parse_tabla(lns, cols)
    d = {f.nombre: f.valores for f in filas}
    assert d["Coalició Compromís"]["deuda_ec_hipotecaria"] == 60763.48
    assert d["Coalició Compromís"]["pct_deudas_sobre_balance"] == 3.54
    # nombre en dos líneas, con los importes en la línea central
    conv = d["Convergencia Democrática de Catalunya"]
    assert conv["deuda_ec_electoral"] == 1225529.57 and conv["total_deudas"] == 10862151.26
    pp = d["Partido Popular"]  # la fila que comparte altura con la cabecera girada
    assert pp["deuda_ec_hipotecaria"] == 23012746.47
    assert tp.valida_tabla(filas) == {}


def test_parse_tabla_columnas_inesperadas():
    lns = _tras_titulo(
        _lineas("anexo_vi_2018_2019_p491.xml", 491), "ANEXO VI. SUBVENCIONES ELECTORALES"
    )
    try:
        tp.parse_tabla(lns, ["a", "b", "c"])
    except ValueError as e:
        assert "2 columnas detectadas" in str(e)
    else:
        raise AssertionError("debía fallar")


def test_ficha_electoral():
    texto = (FIX / "ficha_altea_locales_2019.txt").read_text()
    secs = tp.secciones([texto], "III")
    assert [s[0] for s in secs] == ["ALTEA AMB TRELLAT"]
    d = tp.parse_ficha_electoral(secs[0][2])
    assert d["limite_gastos"] == 2419.45
    assert d["gastos_computables_limite"] == 2512.0
    assert d["exceso_limite"] == 92.55
    assert d["aportaciones_privadas"] == 2000.0
    assert d["operaciones_endeudamiento"] == 0.0  # casilla vacía
    assert d["aportaciones_partido"] == 512.0
    assert d["total_recursos"] == 2512.0
    assert d["total_gastos_ordinarios_justificados"] == 2391.0
    assert d["deuda_proveedores"] == 0.0


def test_entidades_133():
    texto = (FIX / "anexo_ii_133_generales_2023.txt").read_text()
    filas = tp.parse_entidades_133([texto])
    fin = [f for f in filas if f["tipo"] == "entidad_financiera"]
    assert [(f["nombre"], f["importe"], f["formacion"]) for f in fin] == [
        ("UNICAJA BANCO, S.A", 1750000.0, "Partido Socialista Obrero Español"),
        ("MBH BANK NYRT", 6000000.0, "Vox"),
    ]
    prov = {f["nombre"]: f for f in filas if f["tipo"] == "proveedor"}
    assert prov["AUDIOVISUALES FADER"]["formacion"] == "Partido Popular"
    assert "META PLATFORMS IRELAND LIMITED (E)" in prov
    assert "VAZQUEZ Y CIDONCHA CONSULTORES" in prov
    # las personas físicas se extraen, pero no pasan el filtro de personas jurídicas
    assert "NOMBRE APELLIDO APELLIDO" in prov
    juridicas = [n for n in prov if tp.es_persona_juridica(n)]
    assert "NOMBRE APELLIDO APELLIDO" not in juridicas
    assert sum(f["tipo"] == "proveedor" for f in filas) == 26


def test_fundaciones():
    texto = (FIX / "fundaciones_2021.txt").read_text()
    fs = {f["fundacion"]: f for f in tp.parse_fundaciones([texto])}
    pi = fs["FUNDACIÓN PABLO IGLESIAS"]
    assert pi["partido"] == "Partido Socialista Obrero Español" and pi["ejercicio"] == 2021
    pj = next(a for a in pi["aportaciones"] if a["tipo"] == "personas_juridicas")
    assert pj["n_dinerarias"] == 2 and pj["importe_dinerario"] == 102232.4
    assert pj["total"] == 102232.4 and pj["valor_especie"] is None
    assert {s["concedente"]: s["importe"] for s in pi["subvenciones"]}[
        "Ministerio de Defensa"
    ] == 8500.0
    rr = fs["FUNDACIÓN RAMÓN RUBIAL"]
    assert [p["nombre"] for p in rr["personas_juridicas"]] == ["BBK Fundazioa", "Petronor"]
    assert not any(a["tipo"] == "personas_juridicas" for a in rr["aportaciones"])


def test_incidencias_filtra_y_clasifica():
    texto = "\n".join(
        [
            "                        II.8.   COALICIÓ COMPROMÍS",
            "  A. RENDICIÓN DE LAS CUENTAS",
            "  En 2019 se han ingresado 9.000 euros de donaciones a través de PayPal en una",
            "  cuenta bancaria no específica para tal fin, lo que supone un incumplimiento del",
            "  artículo 4.2 de la LOFPP. La sede de D. Fulano Mengano presentó una donación",
            "  irregular de una persona.",
            "                        II.9.   COALICIÓN CANARIA",
            "  En el año 2019 la formación ICAN cedió sin contraprestación a la organización",
            "  insular el inmueble que utiliza como sede, por importe de 652.066,88 euros.",
            "  La formación ha remitido las cuentas en plazo y sin otras observaciones.",
        ]
    )
    inc = tp.parse_incidencias([texto])
    assert [(i["formacion"], i["temas"]) for i in inc] == [
        ("COALICIÓ COMPROMÍS", "donaciones,incumplimiento"),
        ("COALICIÓN CANARIA", "inmuebles"),
    ]
    assert not any("Fulano" in i["texto"] for i in inc)  # tratamientos personales fuera


def test_filas_busqueda_boe():
    html = (
        '<li class="resultado-busqueda"><p>Cortes Generales</p><p>Resolución de 24 de '
        "septiembre de 2024, aprobada por la Comisión Mixta para las Relaciones con el "
        'Tribunal de Cuentas</p><a href="/buscar/doc.php?id=BOE-A-2024-26886">Ir</a></li>'
    )
    [(ident, titulo)] = tp.filas_busqueda_boe(html)
    assert ident == "BOE-A-2024-26886" and "Tribunal de Cuentas" in titulo


def test_catalogo_y_anexos_coherentes():
    claves = {i.clave for i in tp.INFORMES}
    assert set(tp.ANEXOS) <= claves
    assert all(i.fuente in {"boe", "congreso"} for i in tp.INFORMES)
    assert all(i.proceso for i in tp.INFORMES if i.tipo == "electoral")
