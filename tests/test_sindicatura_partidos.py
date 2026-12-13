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
