"""Tests del parser de los informes de control interno de la Sindicatura de Comptes.

Los fixtures son recortes reales de los PDF: salida de ``pdftotext -bbox-layout`` (XML con
coordenadas) para los anexos y de ``pdftotext -layout`` para los cuadros de la muestra.
"""

from pathlib import Path

from ingest import sindicatura_control as sc

FIX = Path(__file__).parent / "fixtures" / "sindicatura"


def _renglones(nombre: str):
    return sc.renglones_xml((FIX / nombre).read_bytes())


def _por_nombre(filas):
    return {f.entidad_nombre: f for f in filas}


def test_annex_i_2024_filas_y_total():
    filas, totales = sc.parse_annex_i(_renglones("annex_i_2024.xml"), "2024")
    assert {f.ejercicio for f in filas} == {2024}
    d = _por_nombre(filas)
    sh = d["Serveis Hidràulics"]
    assert sh.tipo_entidad == "area_metropolitana" and sh.provincia == "València"
    assert (sh.en_plazo, sh.aco, sh.ofp, sh.ai) == (True, False, True, False)
    assert sh.fecha_registro == "15/04/2025"
    agres = d["Agres"]
    assert agres.tipo_entidad == "ayuntamiento" and agres.en_plazo is False
    # nombre partido en dos líneas con la línea de datos abajo
    vid = d["La Vid y el Mármol (Vidimar)"]
    assert vid.tipo_entidad == "mancomunidad" and vid.provincia == "Alacant"
    assert d["Turística del Maestrat Castelló-Terol"].tipo_entidad == "mancomunidad"
    # fila 'Total general' del anexo
    assert totales[2024] == dict(rinden=501, en_plazo=361, aco=224, ofp=138, ai=28)


def test_annex_i_2019_certificacion_negativa_invertida():
    filas, totales = sc.parse_annex_i(_renglones("annex_i_2019.xml"), "2019-2020")
    d = _por_nombre(filas)
    # columnas de "certificació negativa": Sí = sin hechos -> se invierte
    assert {f.ejercicio for f in filas} == {2019}
    sh = d["Serveis Hidràulics"]
    assert (sh.aco, sh.ofp, sh.ai) == (False, False, False)
    # celdas alineadas arriba: el resto del nombre va en la línea siguiente
    assert "Serveis Socials de la Marina Alta" in d
    assert "Serveis Socials i Turisme de Pego, l'Atzúbia i les Valls" in d
    assert d["El Xarpolar"].aco is True  # 'No' en certificació negativa d'ACO
    # 545 enviaments; 351/478/508 certificacions negatives -> 194/67/37 amb fets
    assert totales[2019] == dict(rinden=545, en_plazo=414, aco=194, ofp=67, ai=37)


def test_celdas_tabla_densa_centrada_2022():
    rs = _renglones("annex_i_2022_denso.xml")
    nombres = [n for _, _, n, _ in sc._celdas(rs, sc._FILA_RE)]
    esperados = [
        "Callosa d'en Sarrià i Altres",
        "Calp, Murla i Vall de Laguar-Pou Llucifer",
        "Circuit Cultural Comarcal de la Marina Alta",
        "Intermunicipal de Vall de Laguar i Orba",
        "Penyagolosa-Pobles del Nord",
        "Serveis Socials La Marina Alta",
        "Serveis Socials i Turisme de Pego, l'Atzúbia i les Valls",
        "Serveis Socials Porta de la Vall",
        "El Tejo",
    ]
    for e in esperados:
        assert e in nombres, e
    # la celda que continúa en la página siguiente vuelve a su entidad
    assert any(
        n.startswith("Alcàntera de Xúquer, Càrcer, Cotes i Sellent per a l'Abastiment")
        and n.endswith("Altres Serveis")
        for n in nombres
    )
    assert "Alt Maestrat" in nombres


def test_annex_ii_2024_no_rendidas():
    filas = sc.parse_annex_ii(_renglones("annex_ii_2024.xml"), "2024")
    assert all(not f.rinde for f in filas)
    ademus = sorted(f.ejercicio for f in filas if f.entidad_nombre == "Ademús")
    assert ademus == [2020, 2021, 2022, 2023, 2024]
    d = {(f.entidad_nombre, f.ejercicio): f for f in filas}
    bell = d[("El Bellestar", 2024)]
    assert bell.tipo_entidad == "entidad_menor" and bell.provincia == "Castelló"
    assert ("Depuració Aigües Residuals Marge Esquerre del Segura Baix Segura", 2020) in d
    assert ("Estació Depuradora Aigües Residuals, Marge Dret Riu Segura", 2024) in d
    assert ("Servicios Promoción Económica Vega Baja", 2022) in d
    assert ("Ombria de la Serra Requena", 2024) in d


def test_muestra_2024():
    pags = (FIX / "muestra_2024.txt").read_text(encoding="utf-8").split("\f")
    mu = sc.parse_muestra(pags, [2024])
    vlc = mu[(2024, "ayuntamiento", "VALENCIA")]
    assert vlc["n_ofp"] == 627 and vlc["importe_ofp"] == 47_738_928
    assert vlc["n_ai"] == 36 and vlc["importe_ai"] == 155_798
    cs = mu[(2024, "ayuntamiento", "CASTELLO DE LA PLANA")]
    assert cs["n_aco"] == 40 and cs["importe_aco"] == 15_155_471
    dip = mu[(2024, "diputacion", "ALACANT")]
    assert dip["n_ai"] == 1 and dip["importe_ai"] == 7_437_500
    assert mu[(2024, "__total__", "aco")] == {"n": 236, "importe": 26_040_144}
    # los desgloses por modalidad no se leen como entidades
    assert not any("CONTRACTACIO" in k[2] for k in mu)


def test_muestra_bienal_2019_2020():
    pags = (FIX / "muestra_2019_2020.txt").read_text(encoding="utf-8").split("\f")
    mu = sc.parse_muestra(pags, [2019, 2020])
    assert mu[(2019, "ayuntamiento", "BENICARLO")]["n_aco"] == 230
    assert mu[(2020, "ayuntamiento", "BENICARLO")]["importe_aco"] == 10_841_020
    assert mu[(2020, "ayuntamiento", "CALP")]["n_ofp"] == 0  # '-' en el cuadro
    assert mu[(2020, "ayuntamiento", "XIRIVELLA")]["n_ofp"] == 157
    assert mu[(2019, "__total__", "ofp")] == {"n": 86, "importe": 3_726_271}


def test_muestra_nombre_partido_2021():
    pags = (FIX / "muestra_2021.txt").read_text(encoding="utf-8").split("\f")
    mu = sc.parse_muestra(pags, [2021])
    assert mu[(2021, "ayuntamiento", "EL PILAR DE LA FORADADA")]["n_ofp"] == 4
    assert mu[(2021, "ayuntamiento", "LA POBLA DE VALLBONA")]["importe_ofp"] == 34_750
    assert not any("CONTRACTACIO" in k[2] for k in mu)


def test_clave_nombre():
    assert sc.clave_nombre("Vila Joiosa, la") == "LA VILA JOIOSA"
    assert sc.clave_nombre("Vilavella (la)") == "LA VILAVELLA"
    assert sc.clave_nombre("L’Alcora") == "L'ALCORA"
    assert sc.clave_nombre("Alqueria d'Asnar, l'") == "L'ALQUERIA D'ASNAR"


def test_mapear_ine():
    claves = sc.claves_desde_nombres(
        [
            ("03014", "Alacant/Alicante"),
            ("03042", "Poble Nou de Benitatxell, el/Benitachell"),
            ("46044", "Ayora"),
            ("12093", "Ludiente"),
            ("46250", "València"),
            ("03139", "Villajoyosa/Vila Joiosa, la"),
            ("12012", "Alcora, l'"),
        ]
    )
    m = sc.mapear_ine
    assert m("Alacant", "Alacant", "ayuntamiento", claves) == "03014"
    assert m("El Poble Nou de Benitatxell", "Alacant", "ayuntamiento", claves) == "03042"
    assert m("Aiora", "València", "ayuntamiento", claves) == "46044"  # alias valenciano
    assert m("Lludient", "Castelló", "ayuntamiento", claves) == "12093"
    assert m("la Vila Joiosa", "Alacant", "ayuntamiento", claves) == "03139"
    assert m("L’Alcora", "Castelló", "ayuntamiento", claves) == "12012"
    # la provincia desambigua y los entes no municipales no se mapean
    assert m("València", "Alacant", "ayuntamiento", claves) is None
    assert m("València", "València", "diputacion", claves) is None


def test_validar_detecta_discrepancias():
    def fila(nombre, aco):
        return sc.Fila(2024, nombre, "València", "ayuntamiento", True, 1, "2024",
                       aco=aco, ofp=False, ai=False, en_plazo=True)  # fmt: skip

    filas = [fila("A", True), fila("B", False)]
    ok = sc.validar(filas, {2024: dict(rinden=2, en_plazo=2, aco=1, ofp=0, ai=0)})[0]
    assert ok["aco_parseado"] == 1 and ok["aco_total_anexo"] == 1
    # el cuerpo del informe de 2024 dice 501 entidades y 224 con ACO
    assert "rinden" in ok["discrepancias"] and "aco" in ok["discrepancias"]
