"""Tests de ``ingest.financiacion_publica_partidos`` con extractos reales (sin red)."""

from pathlib import Path

from ingest.financiacion_publica_partidos import (
    COLS_LOCALES,
    _df,
    euros,
    items_cif,
    parse_bases_alicante,
    parse_cuentas_grupo,
    parse_disposicion_electoral,
    parse_informe_valencia,
    parse_presupuesto_dival,
    parse_reparto_alicante,
    parse_subvenciones_grupos,
    parse_xlsx_dipa,
    partido_de,
    tabla_concejales,
)

FIX = Path(__file__).parent / "fixtures" / "financiacion_publica_partidos"


def _txt(nombre: str) -> str:
    return (FIX / nombre).read_text(encoding="utf-8")


def test_euros_y_erratas():
    assert euros("1.234.567,89") == 1234567.89
    assert euros("13.923,00") == 13923.0
    assert euros("0,70") == 0.7
    assert euros("155.762.46") == 155762.46  # errata del DOGV (Orden 3/2019)
    assert euros("1,056,24") == 1056.24  # errata del BOCV
    assert euros("12.345,67 €") == 12345.67
    assert euros(None) is None


def test_partido_de():
    assert partido_de("GRUPO PARLAMENTARIO POPULAR") == "PP"
    assert partido_de("Grupo Municipal Socialista de València") == "PSOE"
    assert partido_de("Grup Municipal Compromís") == "Compromís"
    assert partido_de("Grupo Ciudadanos-Partido de la Ciudadanía") == "Cs"
    assert partido_de("VOX CORTES VALENCIANAS") == "Vox"
    assert partido_de("UNIDES PODEM") == "Podemos"
    assert partido_de("Grupo Esquerra Unida País Valenciá: Acord Ciutadá") == "EUPV"
    assert partido_de("Grup Municipal Valencìa en Comú") == "València en Comú"


# --------------------------------------------------------------------------- #
# A. DOGV
# --------------------------------------------------------------------------- #
ORDEN_2023 = {
    "codigoInsercion": "2023/3817",
    "fechaPublicacion": "06/04/2023",
    "titulo": "ORDEN 5/2023, de 4 de abril, de la Conselleria de Hacienda y Modelo Económico, "
    "por la que se fijan las cantidades actualizadas para el cálculo de subvenciones y "
    "anticipos para gastos electorales",
    "texto": (
        "<p>1.1. ... será el que resulte de multiplicar por 0,28 , el número de habitantes "
        "de derecho de la circunscripción.</p><p>Alicante: 532.446,32 euros.</p>"
        "<p>Castellón: 165.372,48 euros.</p><p>Valencia: 729.611,96 euros.</p>"
        "<p>... a partir del día 3 de mayo de 2023.</p>"
        "<p>a) 13.923,00 euros por escaño.</p>"
        "<p>b) 0,70 euros por voto conseguido por cada candidatura que obtenga escaño.</p>"
        "<p>c) 0,70 euros por cada voto conseguido por cada candidatura que hubiera obtenido "
        "al menos el 3 % de los votos</p>"
        "<p>línea de subvención S1643000 «Subvención a partidos políticos»</p>"
    ),
}

RESOLUCION_2019 = {
    "codigoInsercion": "2019/3520",
    "fechaPublicacion": "30/04/2019",
    "titulo": "RESOLUCIÓN de 3 de abril de 2019, de la Conselleria de Hacienda y Modelo "
    "Económico, por la que se autoriza la corrección en la normativa aplicable a la línea "
    "de concesión directa S1643, «Subvención a los partidos políticos para los gastos "
    "electorales»",
    "texto": (
        "<p>ascendiendo el importe total de los anticipos a 843.025,97 euros, por lo que</p>"
        "<table><tr><td>Código</td><td>Denominación</td><td>Dotación anterior</td>"
        "<td>Modificación</td><td>Dotación actual</td></tr>"
        "<tr><td>S1643</td><td>Subvención a partidos políticos para gastos electorales</td>"
        "<td>805.230,00</td><td>37.795,97</td><td>843.025,97</td></tr></table>"
        "<p>2. Modificación en la relación de beneficiarios</p>"
        "<table><tr><td>Beneficiario</td><td>Importe inicial</td><td>Aumento</td>"
        "<td>Importe modificado</td></tr>"
        "<tr><td>Partido Popular</td><td>245.366,00</td><td>11.516,44</td>"
        "<td>256.882,44</td></tr>"
        "<tr><td>Coalició Compromís</td><td>160.591,87</td><td>7.536,88</td>"
        "<td>168.128,75</td></tr>"
        "<tr><td>Total</td><td>805.230,00</td><td>37.795,97</td><td>843.025,97</td></tr>"
        "</table>"
    ),
}


def test_orden_electoral():
    filas = {
        f["concepto"] + (f["ambito"] if "circ" in f["concepto"] else ""): f
        for f in parse_disposicion_electoral(ORDEN_2023)
    }
    assert filas["subvencion_por_escano"]["importe"] == 13923.0
    assert filas["subvencion_por_escano"]["unidad"] == "€/escaño"
    assert filas["subvencion_por_voto_candidatura_con_escano"]["importe"] == 0.7
    assert filas["subvencion_por_voto_candidatura_con_escano"]["unidad"] == "€/voto"
    assert filas["subvencion_por_voto_3pct"]["importe"] == 0.7
    assert filas["limite_gasto_por_habitante"]["importe"] == 0.28
    assert filas["limite_gasto_circunscripcionValencia"]["importe"] == 729611.96
    assert filas["anticipos_disponibles_desde"]["detalle"] == "3 de mayo de 2023"
    assert filas["linea_presupuestaria"]["detalle"] == "S1643000"
    f = filas["subvencion_por_escano"]
    assert f["eleccion"] == 2023 and str(f["fecha_eleccion"]) == "2023-05-28"
    assert f["signatura"] == "2023/3817" and f["url"].endswith("signatura=2023/3817")


def test_resolucion_anticipos():
    filas = parse_disposicion_electoral(RESOLUCION_2019)
    por = {(f["partido"], f["concepto"]): f["importe"] for f in filas}
    assert por[(None, "anticipos_total")] == 843025.97
    assert por[(None, "dotacion_linea")] == 843025.97
    assert por[("PP", "anticipo")] == 256882.44
    assert por[("PP", "anticipo_inicial")] == 245366.0
    assert por[("Compromís", "anticipo_aumento")] == 7536.88
    assert not any(f["beneficiario"] == "Total" for f in filas)
    assert {f["eleccion"] for f in filas} == {2019}


# --------------------------------------------------------------------------- #
# B. Les Corts
# --------------------------------------------------------------------------- #
def test_subvenciones_grupos_2019_bilingue():
    filas = parse_subvenciones_grupos(_txt("bocv_2019.txt"))
    assert {f["idioma"] for f in filas} == {"es"}  # se descarta el duplicado valenciano
    pp = {f["concepto"]: f for f in filas if f["partido"] == "PP"}
    assert pp["fija"]["importe_mensual"] == 10500.0
    assert pp["fija"]["importe_periodo"] == 63000.0
    assert pp["variable_diputados"]["diputados"] == 30
    assert pp["variable_diputados"]["importe_unitario_mes"] == 1400.0
    assert pp["variable_personal"]["importe_unitario_mes"] == 1056.24
    assert pp["total"]["importe_periodo"] == 505123.2
    assert pp["total"]["nif"] == "G46225538"
    assert pp["total"]["periodo"] == "hasta 30/06/2019"
    cs = [f for f in filas if f["partido"] == "Cs" and f["concepto"] == "total"]
    assert cs and cs[0]["importe_periodo"] == 195636.96 and cs[0]["diputados"] == 9


def test_subvenciones_grupos_importe_en_linea_siguiente():
    filas = parse_subvenciones_grupos(_txt("bocv_2016.txt"))
    pp = {f["concepto"]: f for f in filas if f["partido"] == "PP"}
    assert pp["variable_personal"]["importe_periodo"] == 380418.36
    assert pp["variable_personal"]["diputados"] == 31
    assert pp["total"]["importe_periodo"] == 1027218.36
    assert pp["fija"]["idioma"] == "va" and pp["fija"]["ejercicio"] == 2016


def test_cuentas_grupo():
    html = (
        '<div id="main-content"><a href="/sites/default/files/page/doc/2024_CUENTAS_0.pdf">'
        "Cuenta de resultados ejercicio 2024</a><a href='/es/otra'>x</a></div><footer>"
    )
    filas = parse_cuentas_grupo(html, "socialista")
    assert filas == [
        {
            "grupo": "GP Socialista",
            "partido": "PSOE",
            "ejercicio": 2024,
            "documento": "Cuenta de resultados ejercicio 2024",
            "url": "https://www.cortsvalencianes.es/sites/default/files/page/doc/2024_CUENTAS_0.pdf",
        }
    ]


# --------------------------------------------------------------------------- #
# C. Dotaciones locales
# --------------------------------------------------------------------------- #
def test_informe_valencia_2020():
    filas = parse_informe_valencia(_txt("vlc_2020.txt"), 2020, "Informe 2020")
    asig = {f["partido"]: f for f in filas if f["concepto"] == "asignado"}
    assert set(asig) == {"Compromís", "PP", "PSOE", "Cs", "Vox"}
    assert asig["Compromís"]["importe"] == 50836.8
    assert asig["Compromís"]["concejales"] == 10
    assert asig["Compromís"]["nif"] == "V98364458"
    # fila partida en el PDF: el importe sale de la lista con CIF
    assert asig["PSOE"]["importe"] == 36809.76
    assert asig["PP"]["criterio_fijo"] == 4080.0
    assert asig["PP"]["criterio_variable"] == 389.64
    assert sum(f["importe"] for f in asig.values()) == 174697.44
    just = {f["partido"]: f["importe"] for f in filas if f["concepto"] == "justificado"}
    assert just["Vox"] == 124.08 and just["Compromís"] == 39762.25
    assert {f["periodo"] for f in filas} == {"anual"}


def test_tabla_valencia_filas_partidas():
    t = tabla_concejales(_txt("vlc_2024_tabla.txt"))
    assert [(x["grupo"], x["concejales"], x["total"]) for x in t] == [
        ("POPULAR", 13, 68426.27),
        ("COMPROMIS", 9, 48696.35),
        ("SOCIALISTA", 7, 38831.39),
        ("VOX", 4, 24033.95),
    ]
    assert {x["fijo"] for x in t} == {4304.03}


def test_reintegro_valencia():
    texto = _txt("vlc_2019_reintegro.txt")
    items = items_cif(texto)
    assert [(i["nif"], i["importe"]) for i in items] == [
        ("V46872743", 5032.0),
        ("V98364458", 1807.37),
        ("V98748080", 9433.82),
        ("V98366248", 40.38),
    ]
    filas = parse_informe_valencia(texto, 2019)
    assert {f["concepto"] for f in filas} == {"reintegro"}


def test_xlsx_diputacion_alicante():
    hoja = [
        ["Versión núm. 1", None, "Documento reelaborado por la Unidad de Transparencia"],
        [None, "DOTACIÓN ECONÓMICA \nGRUPOS POLÍTICOS 01/01/2019 hasta 18/07/2019 (*)"],
        [
            None,
            "Grupo Político",
            "CANTIDAD PRESUPUESTADA PERIODO (**)",
            "Dotación \nsolicitada",
            "Cantidad \nrenunciada",
            "Cantidad \nreintegrada",
            "Cantidad \nabonada",
        ],
        [None, "Grupo Socialista ", 54959.6, 21387.1, 33572.5, 20478.05, 909.05],
        [None, "(**) Aplicación presupuestaria 27.9121.4850000", 166899.11],
        [None, "DOTACIÓN ECONÓMICA \nGRUPOS POLÍTICOS AÑO 2017"],
        [None, "Grupo Político", "Dotación económica (*)"],
        [None, "Grupo Compromís (**)", 27765.65],
    ]
    filas = parse_xlsx_dipa(hoja)
    psoe = {f["concepto"]: f for f in filas if f["partido"] == "PSOE"}
    assert psoe["presupuestado"]["importe"] == 54959.6
    assert psoe["renunciado"]["importe"] == 33572.5
    assert psoe["reintegrado"]["importe"] == 20478.05
    assert psoe["abonado"]["importe"] == 909.05
    assert psoe["abonado"]["periodo"] == "01/01/2019-18/07/2019"
    assert psoe["abonado"]["ejercicio"] == 2019
    comp = [f for f in filas if f["partido"] == "Compromís"]
    assert comp == [
        {
            "ejercicio": 2017,
            "periodo": "anual",
            "grupo": "Grupo Compromís",
            "partido": "Compromís",
            "concepto": "dotacion_neta",
            "importe": 27765.65,
        }
    ]


def test_reparto_alicante():
    filas = parse_reparto_alicante(_txt("alicante_2026.txt"))
    tot = {f["partido"]: f for f in filas if f["concepto"] == "asignado"}
    assert tot["PP"]["importe"] == 24000.0 and tot["PP"]["concejales"] == 14
    assert tot["Podemos"]["importe"] == 4500.0
    assert tot["PP"]["criterio_fijo"] == 3000.0 and tot["PP"]["criterio_variable"] == 1500.0
    assert tot["PP"]["ejercicio"] == 2026
    assert sum(f["importe"] for f in tot.values()) == 58500.0
    bases = parse_bases_alicante(_txt("alicante_2026.txt"), 2026)
    assert bases[0]["importe"] == 58500.0 and bases[0]["criterio_variable"] == 1500.0


def test_presupuesto_dival():
    filas = parse_presupuesto_dival(_txt("dival_2022.txt"))
    assert filas == [
        {"economica": "48200", "descripcion": "Altres transferències", "importe": 206217.53}
    ]
    linea = (
        "             001        91201     48200                   Presidència, "
        "Funcionam.grups polítics, Alt.transf.            206.217,53"
    )
    assert parse_presupuesto_dival(linea)[0]["importe"] == 206217.53


def test_esquema_locales():
    df = _df([{"administracion": "46250", "ejercicio": 2024, "importe": 1.5}], COLS_LOCALES)
    assert df.columns == COLS_LOCALES
    assert df["ejercicio"].dtype.is_integer() and df["importe"].dtype.is_float()
