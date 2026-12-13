"""Tests del parser de los informes de la Sindicatura de Comptes sobre partidos y grupos.

Los fixtures son recortes de la salida de ``pdftotext -layout`` de informes reales
(contabilidad electoral de 2007 y 2023, cuentas de Les Corts de 2022 y 2023 y control de las
aportaciones municipales a grupos de 2022), sin datos de personas físicas.
"""

from pathlib import Path

from ingest import sindicatura_partidos as sp

FIX = Path(__file__).parent / "fixtures" / "sindicatura_partidos"


def _lineas(nombre: str):
    return sp.lineas([(FIX / nombre).read_text(encoding="utf-8")])


def _por_formacion(filas):
    return {f["formacion"]: f for f in filas}


# --- descubrimiento ---------------------------------------------------------

_LISTADO = """
<tr role="row" class="x" id="js-fila-informe1693204418">
  <td role="cell">2023</td>
  <td role="cell">Fiscalització de la regularitat de les comptabilitats electorals derivades de
  les eleccions a les Corts de 28 de maig de 2023</td>
  <td role="cell"><a href="/public/Attachment/2023/8/electorals_2023.pdf">PDF</a></td>
</tr>
<tr role="row" class="x" id="js-fila-informe1568117350">
  <td role="cell">2007</td><td role="cell">Regularitat de les comptabilitats electorals</td>
  <td role="cell"><a href="/public/Attachment/2019/9/fileDespeseselectorals-2007.pdf">PDF</a></td>
</tr>
<tr role="row" class="x" id="js-fila-informe1726120921">
  <td role="cell">2024</td>
  <td role="cell">Informe sobre el Compte General de les Corts Valencianes. Exercici 2022</td>
  <td role="cell"><a href="/public/Attachment/2024/9/corts_2022.pdf">PDF</a></td>
</tr>
<tr role="row" class="x" id="js-fila-informe1">
  <td role="cell">2024</td>
  <td role="cell">Informe de fiscalització de l'Ajuntament de Gandia. Exercici 2023</td>
  <td role="cell"><a href="/public/Attachment/2024/9/gandia.pdf">PDF</a></td>
</tr>
"""


def test_listado_clasifica_y_fecha_elecciones():
    infs = sp.informes_de_listado(_LISTADO)
    assert [(i.tipo, i.ejercicio, i.fecha_eleccion) for i in infs] == [
        ("contabilidad_electoral", 2023, "2023-05-28"),
        ("contabilidad_electoral", 2007, "2007-05-27"),  # sin fecha en el título
        ("cuentas_corts", 2022, None),
    ]
    assert infs[0].url == "https://www.sindicom.gva.es/public/Attachment/2023/8/electorals_2023.pdf"
    titulo = "Informe de fiscalització del control que exerceixen els ajuntaments sobre les "
    assert sp.clasificar(titulo + "aportacions als seus grups polítics") == "grupos_municipales"


# --- utilidades -------------------------------------------------------------


def test_numeros_formaciones_y_personas():
    assert sp.num("1.174.245,10") == 1174245.10
    assert sp.num("--") == 0 and sp.num("35,75%") == 35.75
    assert sp.num("309.166.37") == 309166.37  # error de OCR en la memoria de Les Corts
    assert sp.formacion("Compromís: Més-Iniciativa-VerdsEquo") == "COMPROMIS"
    assert sp.formacion("Coalició Unides Podem - Esquerra Unida") == "UP-EUPV"
    assert sp.formacion("Esquerra Unida del País Valencià") == "EUPV"
    assert sp.formacion("Ciudadanos de Centro Democrático (CCD)") is None
    assert sp.formacion("Esquerra Republicana del País Valencià") is None
    assert sp.es_persona_juridica("Orange Market, S.L.")
    assert sp.es_persona_juridica("Grupo Cencla") and sp.es_persona_juridica("Sundisa")
    assert not sp.es_persona_juridica("Marc Martí")
    assert sp.anonimiza("escrit de la senyora Carolina Salvador Moliner, de data") == (
        "escrit de la [persona], de data"
    )


# --- contabilidad electoral -------------------------------------------------


def test_electoral_2023_cuadros_por_formacion():
    t = sp.extrae_electoral(_lineas("electoral_2023.txt"), 2023, "x.pdf")
    f = _por_formacion(t["electoral_formaciones"])
    assert set(f) == {"PP", "PSOE", "COMPROMIS", "VOX", "UP-EUPV", "CS"}
    pp = f["PP"]
    assert (pp["votos"], pp["pct_votos"], pp["escanos"]) == (881893, 35.75, 40)
    assert pp["subvencion_escanos"] == 556920 and pp["subvencion_votos"] == 617325.10
    assert pp["subvencion_maxima"] == 1174245.10
    assert (pp["anticipo"], pp["anticipo_neto_cobrado"], pp["anticipo_gastos_cobro"]) == (
        186153, 183900, 2253,
    )  # fmt: skip
    assert pp["gastos_regulares_justificados"] == 838457.76
    assert pp["importe_subvencionable"] == 838457.76
    assert pp["deudas_entidades_credito"] == 372000
    assert (pp["proveedores_umbral"], pp["proveedores_no_informan"]) == (13, 8)
    assert pp["propuesta_reduccion"] is False
    psoe = f["PSOE"]
    assert psoe["gastos_declarados"] == 950097 and psoe["gastos_no_electorales"] == 18221
    assert psoe["deudas_entidades_credito"] == 400000 + 34322  # no corriente + corriente
    assert f["UP-EUPV"]["importe_subvencionable"] == 61706.40
    assert f["CS"]["subvencion_maxima"] == 0
    lims = {r["circunscripcion"]: r["limite"] for r in t["electoral_limites"]}
    assert lims == {"Alacant": 532446.32, "Castelló": 165372.48, "València": 729611.96}


def test_electoral_2023_naturaleza_y_balance():
    t = sp.extrae_electoral(_lineas("electoral_2023.txt"), 2023, "x.pdf")
    c = {(r["cuadro"], r["formacion"], r["concepto"]): r["importe"] for r in t["electoral_cuentas"]
         if r["concepto"]}  # fmt: skip
    assert c[("desglose", "COMPROMIS", "gastos_no_electorales")] == 10244
    assert c[("desglose", "VOX", "gastos_regulares_justificados")] == 235988
    assert c[("balance", "COMPROMIS", "deudas_partes_vinculadas")] == 270875


def test_electoral_2007_filas_partidas_anticipos_y_proveedores():
    t = sp.extrae_electoral(_lineas("electoral_2007.txt"), 2007, "x.pdf")
    f = _por_formacion(t["electoral_formaciones"])
    # el nombre de la coalición ocupa dos líneas y el porcentaje va en la segunda
    c = f["COMPROMIS"]
    assert (c["votos"], c["pct_votos"], c["escanos"]) == (195116, 8.02, 7)
    assert f["PP"]["anticipo"] == 404304.34  # importes con "euros" pegado
    assert f["PP"]["gastos_regulares_justificados"] == 1249220
    assert f["PP"]["excede_limite"] is True  # límite de publicidad exterior (art. 55.3 LOREG)
    assert (f["PP"]["proveedores_umbral"], f["PP"]["proveedores_no_informan"]) == (18, 10)
    prov = {e["nombre"]: e["importe"] for e in t["electoral_entidades"]
            if e["tipo"] == "proveedor"}  # fmt: skip
    assert prov["Orange Market, S.L."] == 175000
    assert prov["Starcom Worldwide M."] == 275148
    assert len(prov) == 10
    bancos = [e for e in t["electoral_entidades"] if e["tipo"] == "entidad_financiera"]
    assert [b["nombre"] for b in bancos] == ["Banesto"]
    incid = " ".join(i["texto"] for i in t["electoral_incidencias"] if i["formacion"] == "PP")
    assert "excedit el límit establit en l’apartat 3" in incid


# --- grupos parlamentarios --------------------------------------------------


def test_corts_2022_control_financiero_y_aportaciones():
    filas = sp.cuadros_grupos(_lineas("corts_2022.txt"), 2022, "x.pdf")
    d = {(f["grupo"], f["concepto"]): f for f in filas}
    assert d[("PSOE", "subvencion_total")]["importe"] == 1019568
    assert d[("PSOE", "subvencion_no_justificada")]["importe"] == 10363
    assert d[("PSOE", "total_a_reintegrar")]["importe"] == 53702
    assert d[("COMPROMIS", "aportacion_partido_cuentas")]["importe"] == 81579
    assert d[("COMPROMIS", "aportacion_partido_convenio")]["importe"] == 54600
    pp = d[("PP", "aportacion_partido_convenio")]
    assert pp["importe"] is None and pp["valor_texto"] == "No hi ha conveni"
    inc = sp.incidencias_grupos(_lineas("corts_2022.txt"), 2022, "x.pdf")
    assert any(i["grupo"] == "CS" and "dins del termini" in i["texto"] for i in inc)
    assert any("43.339" in i["texto"] for i in inc)


def test_corts_2023_memoria_dos_legislaturas_se_suman():
    filas = sp.cuadros_grupos(_lineas("corts_2023_memoria.txt"), 2023, "x.pdf")
    psoe = [f for f in filas if f["grupo"] == "PSOE" and f["concepto"] == "subvencion_total"]
    assert [(f["tramo"], f["importe"]) for f in psoe] == [(0, 482652.53), (1, 587584.66)]
    comp = [
        f for f in filas if f["grupo"] == "COMPROMIS" and f["concepto"] == "subvencion_asignacion"
    ]
    assert comp[0]["importe"] == 309166.37
    r = {(x["grupo"]): x for x in sp.resumen_grupos(filas, [])}
    assert r["PSOE"]["subvencion_total"] == 1070237.19
    assert r["UNIDES_PODEM"]["subvencion_total"] == 224128.33


# --- grupos municipales -----------------------------------------------------


def test_municipal_apendices_y_control():
    filas, control = sp.grupos_municipales(_lineas("municipal_2022.txt"), 2022, "x.pdf")
    d = {(f["ayuntamiento"], f["ejercicio"], f["concepto"]): f["valor"] for f in filas}
    assert d[("Alaquàs", 2020, "dotacion")] == 17952
    assert d[("Alaquàs", 2022, "dotacion")] == 18748
    assert d[("Alboraia", 2021, "reintegro")] == 7298
    (alaquas,) = control
    assert alaquas["ayuntamiento"] == "Alaquàs" and alaquas["dotacion_global"] == 18748
    assert alaquas["exige_nif_propio"] is False
    assert alaquas["pleno_recibe_contabilidad"] is False
    assert alaquas["control_intervencion"] is False
    assert alaquas["publica_bdns"] is False
    assert alaquas["publica_transparencia"] is True


# --- verificación manual (diciembre de 2026) ---------------------------------

SEM = Path(__file__).parent.parent / "data" / "semillas" / "sindicatura_partidos"


def test_frases_enumeraciones_siglas_y_vinetas():
    t = (
        "a) Despeses regulars: 28.225.434 pessetes. b) Despeses declarades com a electorals i "
        "que manquen de justificació documental: 22.344 pessetes."
    )
    assert sp.frases(t) == [
        "a) Despeses regulars: 28.225.434 pessetes.",
        "b) Despeses declarades com a electorals i que manquen de justificació documental: "
        "22.344 pessetes.",
    ]
    # tras sigla ("LOREG. Sobre") y tras forma jurídica ("S.L. Pel")
    assert len(sp.frases("incompleix l'article 126.1 de la LOREG. Sobre la comptabilització")) == 2
    assert len(sp.frases("refinançades per Artes Gráficas, S.L. Pel que fa a la pòlissa")) == 2
    # viñeta  de la fuente Symbol y número de lista pegado ("... 2023. 3.")
    t = "    Tots els grups han presentat els comptes.\n    El grup Popular no ha fet res. 3."
    assert sp.frases(t) == [
        "Tots els grups han presentat els comptes.",
        "El grup Popular no ha fet res.",
    ]


def test_frases_unidas_y_nuevas_palabras_clave():
    t = (
        "S’han detectat despeses per import de 494 euros que no corresponen a despeses "
        "relacionades amb les eleccions. En conseqüència, aquestes despeses no s’han considerat."
    )
    (fr,) = sp.frases_unidas(t)
    assert "494 euros" in fr and "En conseqüència" in fr
    ap = sp.Apartado("CS", "x", 0, 0, {"informacion_presentada": (
        "Es va rebre la comptabilitat el 31 de maig de 2019, amb tres dies de retard respecte al "
        "termini. Aquesta formació política no ha excedit el límit màxim de despeses electorals. "
        "No s’ha comptabilitzat cap import, que és correcte ja que Cs no té dret a la subvenció."
    )})  # fmt: skip
    textos = [i["texto"] for i in sp.incidencias_apartado(ap)]
    assert len(textos) == 1 and "retard" in textos[0]


def test_lineas_no_borra_frases_de_plantilla_del_cuerpo():
    cuerpo = "El Ple de la corporació no ha sol·licitat la comptabilitat específica."
    relleno = "\n".join(f"línia de text {k}" for k in range(6))
    paginas = [
        f"Informe de control 2022\n\n{relleno}\n{cuerpo}\n{relleno}\npeu\n{i}" for i in range(20)
    ]
    ts = [ln.texto.strip() for ln in sp.lineas(paginas)]
    assert "Informe de control 2022" not in ts  # cabecera repetida en el borde
    assert ts.count(cuerpo) == 20  # frase repetida en el cuerpo: se conserva


def test_indicadores_municipales_redacciones_variables():
    assert sp._si_no(["Els comptes justificatius no s’han remés al Ple de la corporació."],
                     sp._PLE_SI, sp._PLE_NO) is False  # fmt: skip
    assert sp._si_no(["El Ple de la corporació no ha sol·licitat la comptabilitat.",
                      "No obstant això, sí que s’han sotmés al control de la Intervenció "
                      "municipal i posteriorment s’han remés al Ple de la corporació."],
                     sp._PLE_SI, sp._PLE_NO) is True  # fmt: skip
    assert sp._control_intervencion([
        "Tampoc s’han sotmés al control de la Intervenció municipal els comptes.",
    ]) is False  # fmt: skip
    assert sp._control_intervencion([
        "Sí que s’han sotmés al control de la Intervenció municipal els comptes.",
    ]) is True  # fmt: skip
    fr = [
        "Encara que no s’exigeix en la normativa municipal, els grups polítics disposen d’un NIF."
    ]
    assert sp._tres_estados(fr, sp._NIF_TEMA, sp._NIF_NO) is True
    fr = ["Publica les dotacions en la Base de Dades Nacional de Subvencions, encara que no ha "
          "publicat la dels exercicis 2019 ni 2020."]  # fmt: skip
    assert sp._tres_estados(fr, sp._BDNS_TEMA, sp._BDNS_NO) is True
    fr = ["Tampoc publica les dotacions en la Base de Dades Nacional de Subvencions."]
    assert sp._tres_estados(fr, sp._BDNS_TEMA, sp._BDNS_NO) is False


def test_grupos_minuscula_vineta_y_ejercicio_referido():
    assert sp.grupo("socialista") == "PSOE"
    texto = (
        "1. SUBVENCIONS ALS GRUPS PARLAMENTARIS\n"
        "    Grup parlamentari Ciutadans. No és possible contrastar les xifres de la memòria "
        "amb els comptes d’aquest grup, perquè no ha presentat comptes del primer període.\n"
        "    Quant a les subvencions de l’exercici 2023, la Intervenció va declarar imports "
        "reintegrables pels grups.\n"
    )
    inc = sp.incidencias_grupos(sp.lineas([texto]), 2024, "x.pdf")
    assert [(i["ejercicio"], i["grupo"]) for i in inc] == [(2024, "CS"), (2023, "TODOS")]


def test_aplica_correcciones():
    tablas = {
        "electoral_incidencias": [
            {"eleccion": 2023, "formacion": "CS", "apartado": "gastos", "texto": "Frase A neutra."},
            {"eleccion": 2023, "formacion": "CS", "apartado": "gastos", "texto": "Frase B."},
        ],
        "grupos_parlamentarios_incidencias": [
            {"ejercicio": 2019, "grupo": "TODOS", "texto": "Aquest grup no ha presentat."},
            {"ejercicio": 2019, "grupo": "PP", "texto": "Tots excepte el Popular."},
        ],
        "electoral_formaciones": [{"eleccion": 2019, "formacion": "PODEM", "anticipo": 1.0}],
        "grupos_municipales_control": [{"ayuntamiento": "Onda", "publica_transparencia": False}],
    }
    corr = {
        "electoral_incidencias": [{"eleccion": 2023, "formacion": "CS", "texto_inicio": "Frase A",
                                   "es_incidencia": False, "gravedad": "neutra", "nota": "n"}],
        "grupos_parlamentarios_incidencias": [
            {"ejercicio": 2019, "grupo": "TODOS", "texto_inicio": "Aquest grup",
             "es_incidencia": True, "gravedad": "salvedad", "nota": "n", "grupo_correcto": "CS"},
            {"ejercicio": 2019, "grupo": "PP", "texto_inicio": "Tots excepte", "eliminar": True},
        ],
        "electoral_formaciones": [{"eleccion": 2019, "formacion": "PODEM", "eliminar": True}],
        "grupos_municipales_control": {
            "verificados": ["Onda"],
            "filas": [{"ayuntamiento": "Onda", "campos": {"publica_transparencia": True},
                       "nota": "apéndice 8 contradictorio"}],
        },
    }  # fmt: skip
    t = sp.aplica_correcciones(tablas, corr)
    a, b = t["electoral_incidencias"]
    assert (a["verificado"], a["es_incidencia"], a["gravedad"]) == (True, False, "neutra")
    assert (b["verificado"], b["es_incidencia"]) == (False, None)
    (g,) = t["grupos_parlamentarios_incidencias"]
    assert (g["grupo"], g["gravedad"]) == ("CS", "salvedad")
    assert t["electoral_formaciones"] == []
    (onda,) = t["grupos_municipales_control"]
    assert onda["publica_transparencia"] is True and onda["verificado"] is True
    # el resumen solo cuenta las incidencias reales
    filas = [{"ejercicio": 2019, "grupo": "CS", "concepto": "subvencion_total", "importe": 1.0,
              "valor_texto": None, "fichero": "x", "cuadro": "c"}]  # fmt: skip
    inc = [{"ejercicio": 2019, "grupo": "CS", "es_incidencia": True},
           {"ejercicio": 2019, "grupo": "CS", "es_incidencia": False}]  # fmt: skip
    assert sp.resumen_grupos(filas, inc)[0]["n_incidencias"] == 1


def _jsonl(nombre):
    import json

    with (SEM / f"{nombre}.jsonl").open(encoding="utf-8") as f:
        return [json.loads(x) for x in f if x.strip()]


def test_semillas_verificadas_y_coherentes():
    for nombre in ("electoral_incidencias", "grupos_parlamentarios_incidencias"):
        filas = _jsonl(nombre)
        assert filas and all(f["verificado"] for f in filas), nombre
        for f in filas:
            assert f["gravedad"] in {"salvedad", "observacion", "neutra"}
            assert (f["gravedad"] == "neutra") == (f["es_incidencia"] is False), f["texto"][:60]
    control = {f["ayuntamiento"]: f for f in _jsonl("grupos_municipales_control")}
    assert len(control) == 40 and all(f["verificado"] for f in control.values())

    # totales de las notas resumen del informe (13, 17, 18 y 21)
    def n_true(c):
        return sum(f[c] is True for f in control.values())

    assert n_true("exige_nif_propio") == 34
    assert n_true("pleno_recibe_contabilidad") == 10
    assert n_true("control_intervencion") == 14
    assert n_true("publica_bdns") == 16
    assert n_true("publica_transparencia") == 25
    assert control["Calp"]["exige_nif_propio"] is False
    form = {(f["eleccion"], f["formacion"]): f for f in _jsonl("electoral_formaciones")}
    assert (2019, "PODEM") not in form and form[(2019, "UP-EUPV")]["anticipo"] == 108971
