import datetime as dt
import json
from pathlib import Path

import pytest

from ingest import altos_cargos as ac

FIX = Path(__file__).parent / "fixtures" / "altos_cargos"


def _txt(nombre):
    return (FIX / f"{nombre}.txt").read_text(encoding="utf-8")


def _meta(sig, fecha_dogv, titulo="DECRETO 1/2023, de 1 de enero, del Consell", **kw):
    return {
        "signatura": sig,
        "fecha_publicacion": fecha_dogv,
        "fecha_disposicion": kw.get("fecha_disposicion"),
        "titulo": titulo,
        "numero_dogv": 9000,
        "url": f"https://dogv.gva.es/es/resultat-dogv?signatura={sig}",
    }


def test_fecha_de_texto_y_normalizacion():
    assert ac.fecha_de_texto("València, 19 de julio de 2023") == dt.date(2023, 7, 19)
    assert ac.fecha_de_texto("19 de juliol de 2023") == dt.date(2023, 7, 19)
    assert ac.fecha_de_texto("sin fecha") is None
    assert ac.norm("Núñez  Sánchez, M.ª") == "nunez sanchez m"


def test_persona_id_agrupa_variantes():
    assert ac.persona_id("Marian Cano García") == ac.persona_id("María Ángela Cano García")
    assert ac.persona_id("M.ª José Mira Veintimilla") == ac.persona_id(
        "María José Mira Veintimilla"
    )
    assert ac.persona_id("Vicent Soler i Marco") == ac.persona_id("Vicent Soler Marco")
    assert ac.persona_id("Vicente José Barrera Simó") == ac.persona_id("José Vicente Barrera Simó")
    assert ac.persona_id("Ana López") != ac.persona_id("Ana Pérez")


def test_construir_ids_separa_hermanos_y_une_variantes():
    ids = ac.construir_ids(
        [
            "Susana Camarero Benítez",
            "José Manuel Camarero Benítez",
            "Marian Cano García",
            "María Ángela Cano García",
            "Vicente José Barrera Simó",
            "José Vicente Barrera Simó",
        ]
    )
    assert ids["Susana Camarero Benítez"] != ids["José Manuel Camarero Benítez"]
    assert ids["Marian Cano García"] == ids["María Ángela Cano García"]
    assert ids["Vicente José Barrera Simó"] == ids["José Vicente Barrera Simó"]


@pytest.mark.parametrize(
    "cargo,esperado",
    [
        ("vicepresidente primero y conseller de Cultura y Deporte", "vicepresidente"),
        ("consellera de Justicia e Interior", "conseller"),
        ("secretaria autonómica de Hacienda", "secretario_autonomico"),
        ("subsecretario de la Conselleria de Sanidad", "subsecretario"),
        ("director general de Salud Pública y Adicciones", "director_general"),
        ("directora general del Instituto Valenciano de las Mujeres", "director_general"),
        ("director del Gabinete del President de la Generalitat", "director_gabinete"),
        ("Presidente de la Generalitat", "presidente"),
        (
            "presidente de la Agència Valenciana de Seguretat Ferroviària",
            "directivo_sector_publico",
        ),
        ("gerente del Institut Valencià d'Art Modern (IVAM)", "directivo_sector_publico"),
        ("presidenta del Consejo Social de la Universidad de Alicante", None),
        ("rector de la Universitat Politècnica de València", None),
        ("miembro del Consejo de Administración de FGV", None),
        ("vocal del Consejo Rector de la Corporación Valenciana de Medios", None),
        ("consellera", None),
    ],
)
def test_clasificar_cargo(cargo, esperado):
    assert ac.clasificar_cargo(cargo) == esperado


def test_director_no_se_confunde_con_rector():
    # 'director' contiene 'rector': no debe excluirse como rector universitario
    assert ac.clasificar_cargo("director general de Economía Sostenible") == "director_general"


def test_parse_persona_cargo_formas():
    f = ac.parse_persona_cargo
    assert f("Clara Ferrando Estrella como secretaria autonómica de Hacienda") == (
        ["Clara Ferrando Estrella"],
        "secretaria autonómica de Hacienda",
    )
    # cargo primero, nombre después
    assert f(
        "como directora-gerenta de la Autoridad de Transporte Metropolitano de València "
        "a María del Mar Martínez Aparicio."
    ) == (
        ["María del Mar Martínez Aparicio"],
        "directora-gerenta de la Autoridad de Transporte Metropolitano de València",
    )
    # varias personas con un mismo cargo
    nombres, cargo = f("Jacinta Rubio Rodrigo y Jordi Sebastià i Talavera personal directivo de X")
    assert nombres == ["Jacinta Rubio Rodrigo", "Jordi Sebastià i Talavera"]
    # lo que no es una persona no se parsea
    assert f("a las siguientes personas:") is None
    assert f("como secretaria del Consell, a la vicepresidenta segunda") is None


def test_nombres_que_empiezan_por_a_y_errata_com():
    f = ac.parse_persona_cargo
    # Regresión: el prefijo 'a'/'de' no debe comerse la inicial de 'Alida', 'Andrés'...
    assert f(
        "- Alida Consuelo Mas Taberner, como subsecretaria de la Conselleria de Educación."
    ) == (
        ["Alida Consuelo Mas Taberner"],
        "subsecretaria de la Conselleria de Educación",
    )
    assert f("de Ramón Meseguer Albiach, com director general de Discapacidad, agradeciéndole")[
        0
    ] == ["Ramón Meseguer Albiach"]


def test_decreto_consellers_julio_2023():
    meta = _meta("2023/8241", "2023-07-19", fecha_disposicion="2023-07-19")
    meta["titulo"] = (
        "DECRETO 11/2023, de 19 de julio, del president de la Generalitat, por el que nombra a "
        "las personas titulares de las vicepresidencias y de las consellerias."
    )
    regs = ac.parsear_decreto(meta, _txt("decreto_11_2023_consellers"))
    assert len(regs) == 9
    assert {r["tipo"] for r in regs} == {"nombramiento"}
    por = {r["persona"]: r for r in regs}
    assert por["Vicente José Barrera Simó"]["categoria"] == "vicepresidente"
    assert por["Susana Camarero Benítez"]["categoria"] == "vicepresidente"
    assert por["Marciano Gómez Gómez"]["cargo_texto"] == "conseller de Sanidad"
    assert por["Ruth María Merino Peña"]["categoria"] == "conseller"
    assert all(r["fecha_efecto"] == "2023-07-20" for r in regs)  # día siguiente a la publicación
    assert all(r["numero_decreto"] == "11/2023" for r in regs)
    assert all(r["categoria_retributiva"] in ("vicepresidente", "conseller") for r in regs)


def test_decreto_lista_cese_y_nombramiento_subsecretarios():
    meta = _meta("2023/8443", "2023-07-25")
    regs = ac.parsear_decreto(meta, _txt("decreto_114_2023_subsecretarios"))
    ceses = [r for r in regs if r["tipo"] == "cese"]
    noms = [r for r in regs if r["tipo"] == "nombramiento"]
    assert len(ceses) == 10 and len(noms) == 9
    assert {r["categoria"] for r in regs} == {"subsecretario"}
    assert any(
        r["persona"] == "Joaquín Vañó Gironés"
        and "Presidencia de la Generalitat" in r["cargo_texto"]
        for r in noms
    )
    # 'respecto de las personas que cesan' / 'desde el día siguiente' -> distinta fecha
    assert {r["fecha_efecto"] for r in ceses} == {"2023-07-25"}
    assert {r["fecha_efecto"] for r in noms} == {"2023-07-26"}


def test_cese_individual_con_fecha_de_efectos():
    meta = _meta("2019/12019", "2019-12-19", fecha_disposicion="2019-12-13")
    (r,) = ac.parsear_decreto(meta, _txt("decreto_262_2019_cese_dg"))
    assert r["tipo"] == "cese" and r["persona"] == "Miguel Ángel Lorente López"
    assert r["cargo_texto"] == "director general de Economía Sostenible"
    assert r["fecha_efecto"] == "2019-12-15"  # 'desde el día 15 de diciembre de 2019'
    assert r["fecha_decreto"] == "2019-12-13"


def test_efectos_propios_de_cada_acto():
    meta = _meta("2023/12421", "2023-12-06")
    cese, nombra = ac.parsear_decreto(meta, _txt("decreto_212_2023_efectos_propios"))
    assert (cese["tipo"], cese["fecha_efecto"]) == ("cese", "2023-12-06")
    assert (nombra["tipo"], nombra["fecha_efecto"]) == ("nombramiento", "2023-12-07")
    assert cese["persona"] == "Leticia Sanchiz Becquet"
    assert nombra["persona"] == "Simón Martínez Ruiz"


def test_cargo_primero_y_nombre_despues():
    meta = _meta("2025/15922", "2025-05-14")
    regs = ac.parsear_decreto(meta, _txt("decreto_67_2025_cargo_primero"))
    por_tipo = {r["tipo"]: r for r in regs}
    assert por_tipo["cese"]["persona"] == "María del Mar Martínez Aparicio"
    assert por_tipo["nombramiento"]["persona"] == "José Antonio Moreno Gómez"
    assert por_tipo["nombramiento"]["categoria"] == "directivo_sector_publico"
    # 'en cuanto al cese, el día de su publicación; al nombramiento, el día siguiente'
    assert por_tipo["cese"]["fecha_efecto"] == "2025-05-14"
    assert por_tipo["nombramiento"]["fecha_efecto"] == "2025-05-15"


def test_efectos_distintos_en_misma_frase_y_cargos_excluidos():
    meta = _meta("2025/49581", "2025-12-05")
    regs = ac.parsear_decreto(meta, _txt("decreto_2025_cese_y_nombramiento_efectos"))
    # 'delegada del Consell' no es una categoría con retribución fijada: se descarta
    assert not any("delegada" in r["cargo_texto"] for r in regs)
    ceses = [r for r in regs if r["tipo"] == "cese"]
    noms = [r for r in regs if r["tipo"] == "nombramiento"]
    assert len(ceses) == 2 and len(noms) == 2
    assert {r["fecha_efecto"] for r in ceses} == {"2025-12-05"}
    assert {r["fecha_efecto"] for r in noms} == {"2025-12-06"}


GOBIERNO = (
    "DECRETO {n} ... por el que nombra a las personas titulares de las vicepresidencias y de "
    "las consellerias."
)


def _acto(persona, tipo, cargo, cat, fecha, sig, titulo="DECRETO"):
    return {
        "persona": persona,
        "tipo": tipo,
        "cargo_texto": cargo,
        "categoria": cat,
        "categoria_retributiva": ac.CATEGORIA_RETRIBUTIVA.get(cat),
        "organo": ac.organo_de(cargo),
        "contexto": None,
        "fecha_efecto": fecha,
        "signatura": sig,
        "numero_decreto": sig,
        "url": f"u/{sig}",
        "titulo": titulo,
    }


def _dg(persona, tipo, cargo, fecha, sig):
    return _acto(persona, tipo, cargo, "director_general", fecha, sig)


def test_periodos_nombramiento_y_cese():
    regs = [
        _dg("Ana Pérez Gil", "nombramiento", "directora general de Salud", "2020-01-02", "a"),
        _dg("Ana Pérez Gil", "cese", "directora general de Salud", "2021-03-04", "b"),
        _dg("Luis Ruiz Mora", "nombramiento", "director general de Obras", "2022-01-01", "c"),
    ]
    ps = ac.derivar_periodos(regs)
    ana = next(p for p in ps if p["persona"] == "Ana Pérez Gil")
    assert (ana["desde"], ana["hasta"], ana["cierre"]) == ("2020-01-02", "2021-03-04", "cese")
    luis = next(p for p in ps if p["persona"] == "Luis Ruiz Mora")
    assert luis["hasta"] is None and luis["cierre"] == "abierto"


def test_periodos_reasignacion_y_reestructuracion():
    sub = "subsecretaria de la Conselleria de A"
    regs = [
        _acto("Eva Soler Mas", "nombramiento", sub, "subsecretario", "2020-01-01", "a"),
        # Nombrada directora general sin cese explícito: cierra el periodo anterior el día antes
        _dg("Eva Soler Mas", "nombramiento", "directora general de B", "2021-06-10", "b"),
        # Cese sin nombramiento previo en el rango: periodo sin fecha de inicio
        _dg("Pau Mir Cano", "cese", "director general de C", "2019-05-01", "c"),
    ]
    ps = {p["persona"] + p["categoria"]: p for p in ac.derivar_periodos(regs)}
    sub = ps["Eva Soler Massubsecretario"]
    assert (sub["hasta"], sub["cierre"]) == ("2021-06-09", "reasignacion")
    assert ps["Eva Soler Masdirector_general"]["hasta"] is None
    huerfano = ps["Pau Mir Canodirector_general"]
    assert huerfano["desde"] is None and huerfano["hasta"] == "2019-05-01"


def test_periodos_cambio_de_gobierno_y_variantes_de_nombre():
    def conseller(nombre, area, fecha, sig, titulo):
        return _acto(
            nombre, "nombramiento", f"conseller de {area}", "conseller", fecha, sig, titulo
        )

    t19, t23 = GOBIERNO.format(n="6/2019"), GOBIERNO.format(n="11/2023")
    antiguos = [conseller("María Ángela Cano García", "Innovación", "2019-06-17", "g19", t19)] + [
        conseller(f"Persona{i} Apellido{i} Otro{i}", f"Area{i}", "2019-06-17", "g19", t19)
        for i in range(5)
    ]
    nuevos = [
        conseller(f"Nuevo{i} Apellido{i} Dos{i}", f"Zona{i}", "2023-07-20", "g23", t23)
        for i in range(5)
    ]
    # misma persona con otra grafía: no se cierra por cambio de gobierno sino por reasignación
    nuevos.append(conseller("Marian Cano García", "Innovación", "2023-07-20", "g23", t23))
    ps = ac.derivar_periodos(antiguos + nuevos)
    cerrados = [p for p in ps if p["cierre"] == "cambio_gobierno"]
    assert len(cerrados) == 5 and all(p["hasta"] == "2023-07-19" for p in cerrados)
    cano = [p for p in ps if p["persona_id"] == ac.persona_id("Marian Cano García")]
    assert len(cano) == 2
    assert {p["cierre"] for p in cano} == {"reasignacion", "abierto"}


def test_retribuciones_ley_2025():
    filas = ac.parsear_retribuciones(
        _txt("ley_6_2025_art_altos_cargos"),
        2025,
        "Ley 6/2025, de 30 de mayo",
        "art. 33",
        "u",
        "2025/19608",
    )
    por = {f["categoria"]: f for f in filas}
    assert por["presidente"]["retribucion_anual"] == 80173.92
    assert por["conseller"]["retribucion_anual"] == 68297.40
    assert por["secretario_autonomico"]["retribucion_anual"] == 68281.92
    dg = por["director_general"]
    assert (dg["sueldo_base"], dg["complemento_destino"], dg["complemento_especifico"]) == (
        14859.48,
        13048.08,
        35295.48,
    )
    assert dg["retribucion_anual"] == pytest.approx(63203.04)
    assert dg["retribucion_anual_con_extras"] == pytest.approx(63203.04 + 2 * 14859.48 / 12)
    assert len(filas) == 6


def test_retribuciones_ley_2019_y_derivado_2024():
    f19 = ac.parsear_retribuciones(
        _txt("ley_28_2018_art_altos_cargos"), 2019, "Ley 28/2018", "art. 30", "u", "2018/12323"
    )
    assert {f["categoria"]: f["retribucion_anual"] for f in f19}["presidente"] == 70182.24
    base = {"fuente": "x", "articulo": "a", "signatura": "s", "url": "u", "derivado": False}
    f25 = [
        base | {"ejercicio": 2025, "categoria": "director_general", "retribucion_anual": 1.0},
        base | {"ejercicio": 2025, "categoria": "subsecretario", "retribucion_anual": 2.0},
        base | {"ejercicio": 2024, "categoria": "conseller", "retribucion_anual": 3.0},
    ]
    out = ac.completar_retribuciones(f25)
    der = [f for f in out if f["ejercicio"] == 2024 and f["derivado"]]
    assert {f["categoria"] for f in der} == {"director_general", "subsecretario"}


def test_parsear_decreto_ignora_vocales_y_rectores():
    meta = _meta("x/1", "2021-01-01")
    html = (
        "<div>DECRETO</div><div>Se nombran vocales del Consejo Rector de la Corporación: "
        "Pilar Gómez López, vocal del Consejo Rector de la Corporación</div>"
        "<div>València, 1 de enero de 2021</div>"
    )
    assert ac.parsear_decreto(meta, html) == []


def test_presidente_boe_titulos():
    m = ac._BOE_NOMBRA_RE.match(
        "Real Decreto 646/2023, de 14 de julio, por el que se nombra President de la Generalitat "
        "Valenciana a don Carlos Mazón Guixot."
    )
    assert m and m.group(3) == "Carlos Mazón Guixot"
    c = ac._BOE_CESE_RE.match(
        "Real Decreto 1025/2025, de 5 de noviembre, por el que se declara el cese de don Carlos "
        "Mazón Guixot como President de la Generalitat Valenciana."
    )
    assert c and c.group(3) == "Carlos Mazón Guixot"


def test_jsonl_roundtrip(tmp_path):
    ruta = tmp_path / "x.jsonl"
    filas = [{"a": 1, "n": "Núñez"}, {"a": 2}]
    ac._escribir_jsonl(ruta, filas)
    assert ac._leer_jsonl(ruta) == filas
    assert json.loads(ruta.read_text(encoding="utf-8").splitlines()[0])["n"] == "Núñez"


def _ley_futura():
    return {
        "id": 1234,
        "titulo": (
            "LEY 7/2032, de 28 de diciembre, de presupuestos de la Generalitat "
            "para el ejercicio 2033."
        ),
        "codigoInsercion": "2032/2345",
        "texto": _txt("ley_6_2025_art_altos_cargos")
        .replace("Artículo 33.", "Artículo 37.")
        .replace("2025", "2033")
        .replace("2024", "2032"),
    }


def test_ley_anual_con_nuevo_articulo_y_publicacion_anterior():
    doc = _ley_futura()
    filas = ac.tabla_ley(doc)
    assert len(filas) == 6
    assert {r["ejercicio"] for r in filas} == {2033}
    assert {r["articulo"] for r in filas} == {"art. 37"}
    assert {r["signatura"] for r in filas} == {"2032/2345"}
    assert ac.ley_presupuestaria(
        "LEY 28/2018. de 28 de diciembre de 2018, de presupuestos de la Generalitat "
        "para el ejercicio 2019."
    ) == (2019, "Ley 28/2018, de 28 de diciembre")


@pytest.mark.parametrize(
    "modificada", ["Artículo 37. ", "pagas extraordinarias", "una mensualidad del sueldo base"]
)
def test_ley_estructura_incierta_no_se_publica(modificada):
    doc = _ley_futura()
    doc["texto"] = doc["texto"].replace(modificada, "otras condiciones")
    with pytest.raises(ValueError):
        ac.tabla_ley(doc)


def test_descubre_y_contrasta_ley_sin_programar_ejercicio(tmp_path, monkeypatch):
    from analysis.portal import retribuciones
    from legal import dogv

    doc = _ley_futura()
    resultados = [
        {"titulo": doc["titulo"], "signatura": doc["codigoInsercion"], "id_interno": doc["id"]}
    ]

    def buscar(desde, hasta, *, tipos, texto):
        assert hasta == dt.date(2032, 12, 31)
        assert desde.year == ac.DESDE_DEFECTO.year - 1
        assert tipos == ("ley",)
        return resultados

    class Descargas:
        hoy = dt.date(2032, 12, 31)

        def archivo(self, nombre, url, *, dias):
            assert "/disposicion/1234?" in url
            destino = tmp_path / nombre
            destino.write_text(json.dumps(doc))
            return destino

    monkeypatch.setattr(dogv, "buscar", buscar)
    rutas = ac.descargar_leyes(Descargas())
    tabla = retribuciones.leyes(rutas)
    assert tabla["anio"].unique().to_list() == [2033]
    assert len(tabla) == 6
    with pytest.raises(ValueError, match="repetido"):
        retribuciones.leyes(rutas + rutas)
    with pytest.raises(ValueError, match="Falta"):
        retribuciones.comprobar(tabla[:-1])
    tabla[0, "retribucion_anual_con_extras"] += 0.01
    with pytest.raises(ValueError, match="pagas extra"):
        retribuciones.comprobar(tabla)
    resultados.append(resultados[0])
    with pytest.raises(ValueError, match="Dos leyes"):
        ac.descargar_leyes(Descargas())
    resultados.pop()
    resultados[0]["signatura"] = "2032/9999"
    with pytest.raises(ValueError, match="no corresponde"):
        ac.descargar_leyes(Descargas())
