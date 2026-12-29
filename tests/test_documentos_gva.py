"""Pruebas sin red para las colecciones documentales y sus cruces."""

import csv
import json
from collections import Counter

import pandas as pd
import polars as pl
import pytest

from analysis.portal import adac, rastro, recursos, sociales
from ingest import adac as entrada
from ingest import contratos_programa as programa
from ingest import publicidad_institucional as publicidad
from ingest import sociales as ayudas


def test_programa_comprueba_las_dos_lenguas_y_los_subtotales():
    datos = {("BLOC", "A"): [(5, [50, 0, 60, 0]), (5, [40, 0, 40, 0]), (5, [90, 0, 100, 0])]}
    with pytest.raises(ValueError, match="dos cuadros"):
        programa.par_documento(datos, [2030, 2031])
    datos["BLOQUE", "A"] = [(17, [90, 0, 100, 0])]
    a = programa.par_documento(datos, [2030, 2031])["A"]
    assert (a["pagina"], a["pagina_es"], a["importes"]) == (5, 17, [90, 0, 100, 0])
    datos["BLOQUE", "A"] = [(17, [90, 0, 101, 0])]
    with pytest.raises(ValueError, match="idiomas"):
        programa.par_documento(datos, [2030, 2031])
    datos["BLOC", "A"][-1][1][2] = 101
    with pytest.raises(ValueError, match="Subtotales"):
        programa.par_documento(datos, [2030, 2031])
    assert programa.celdas(["TOTAL 1.105,9 0,00", "8"], 0, 2) == [110598, 0]
    assert programa.celdas(["TOTAL 1.105,9 0,00", "8 7"], 0, 2) == []


def test_indices_y_adendas_de_varios_ejercicios(tmp_path):
    base = tmp_path / "adendas"
    assert list(programa.indices(tmp_path, "adendas")) == []
    with pytest.raises(ValueError, match="provinciales"):
        list(programa.indices(tmp_path, "contratos"))

    def guardar(provincia, anio, carpeta):
        p = base / carpeta / provincia / "indice.html"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            f"<html><title>Index of /auto/planificacion-organizacion/Adendas {anio}/{provincia}"
            '</title><table><tr><td class="indexcolname"><a href="municipio.pdf">Texto</a>'
            "</td></tr></table></html>"
        )

    for p in programa.PROVINCIAS:
        guardar(p, 2034, "")
        guardar(p, 2035, "2035")
    assert Counter(t[-1] for t in programa.indices(tmp_path, "adendas")) == {2034: 3, 2035: 3}
    guardar("Valencia", 2035, "2036")
    with pytest.raises(ValueError, match="carpeta"):
        list(programa.indices(tmp_path, "adendas"))
    guardar("Valencia", 2036, "2036")
    with pytest.raises(ValueError, match="provinciales"):
        list(programa.indices(tmp_path, "adendas"))
    guardar("Valencia", 2034, "2034")
    with pytest.raises(ValueError, match="Dos índices"):
        list(programa.indices(tmp_path, "adendas"))


def test_adenda_del_ultimo_ejercicio_y_conservacion_del_historial():
    portada = "CPBAS/2034/188/03 T0017"
    cuadro = "Servicio 10,00 1,00 2,50 0,25 12,50 1,25"
    otra = "TOTAL 9,00 8,00 7,00 6,00 5,00 4,00"
    r = programa.adenda([portada, cuadro, otra, cuadro, otra], [2037])
    assert (r["pagina"], r["pagina_es"]) == (2, 4)
    assert r["importes"] == [1000, 100, 250, 25, 1250, 125]
    with pytest.raises(ValueError, match="dos cuadros"):
        programa.adenda([portada, cuadro, cuadro, cuadro], [2037])
    with pytest.raises(ValueError, match="incremento"):
        programa.adenda([portada, otra, otra], [2037])
    with pytest.raises(ValueError, match="continuo"):
        programa.adenda([portada, cuadro, cuadro], [2034, 2037])
    inicio = {"consulta": "2036-10-10", "documentos": [{"url": "contrato"}], "indices": []}
    nueva = dict(
        inicio, consulta="2037-01-03", documentos=[*inicio["documentos"], {"url": "adenda"}]
    )
    programa.conservar(inicio, nueva)
    with pytest.raises(ValueError, match="omite"):
        programa.conservar(nueva, dict(inicio, consulta="2037-04-04"))


def test_periodo_publicado_reproduce_variaciones_sin_duplicar_anualidades():
    d = json.loads((programa.DESTINO / "2025-2028.json").read_bytes())
    docs, financiacion = sociales.periodo(d)
    assert Counter(f["tipo"] for f in docs)["Contrato"] == 220
    assert len({(f["nif"], f["anio"], f["bloque"]) for f in financiacion}) == len(financiacion)
    cambios = Counter()
    for f in financiacion:
        if f["anio"] == 2026 and f.get("cambio"):
            cambios[f["cambio"]] += round(f["variacion"] * 100)
    assert dict(cambios) == {"Adenda": 683800013, "Subsanación": 1000, "Extinción": -11533000}
    assert sum(round(f["revisado"] * 100) for f in financiacion if f["anio"] == 2026) == 31721662567
    d["documentos"].pop()
    with pytest.raises(ValueError, match="Faltan documentos"):
        sociales.periodo(d)


def test_no_se_leen_fragmentos_de_un_resultado_bdns(tmp_path):
    p = tmp_path / "social-T0017.json"
    d = dict(
        content=[
            dict(
                descripcion="T0017 atención primaria",
                nivel2="COMUNITAT VALENCIANA",
                numeroConvocatoria=42,
            )
        ],
        totalElements=1,
        last=False,
    )
    p.write_text(json.dumps(d))
    with pytest.raises(ValueError, match="incompleta"):
        ayudas.convocatorias(p)
    p.write_text(json.dumps({**d, "last": True}))
    assert ayudas.convocatorias(p) == ["42"]


def test_contraste_aisla_ciclos_y_separa_la_cifra_de_gva():
    comun = {"nif": "P4600100A", "linea": "T0017", "bloque": "A"}
    anuales = pl.DataFrame(
        [
            {
                **comun,
                "inicio": a,
                "fin": a + 2,
                "generalitat": 300.0,
                "variacion": 1.0,
                "revisado": 301.0,
                "cambio": "Adenda",
                "url": "origen",
                "documento": "edicion",
            }
            for a in [2029, 2032, 2035]
        ]
    )
    bd = pl.DataFrame(
        [
            {
                **comun,
                "anio": a,
                "bdns": str(a),
                "fecha": f"{a}-01-01",
                "importe": 300.01,
                "concesion": "SB" + str(a),
            }
            for a in [2029, 2032]
        ]
    )
    filas = pl.DataFrame(
        [
            {
                "nif": comun["nif"],
                "bdns": str(a),
                "fecha": f"{a}-01-01",
                "importe": v,
                "pagado": 3.0,
                "reintegros": 0.0,
                "devoluciones": 0.0,
                "fichero_mes": "06",
                "identificador": "a",
            }
            for a, v in [(2029, 300.0), (2032, 300.01)]
        ]
    )
    r = sociales.contraste(anuales, bd, filas)
    assert r.select("inicio", "concesion", "pagado", "pagado_gva").rows() == [
        (2029, "SB2029", None, 3.0),
        (2032, "SB2032", 3.0, 3.0),
        (2035, None, None, None),
    ]
    duplicadas = sociales.contraste(anuales, bd, pl.concat([filas, filas]))
    assert duplicadas["pagado_gva"].null_count() == 3
    assert duplicadas["pagado"].null_count() == 3


def test_adac_csv_actividad_sin_importe_ni_personas(tmp_path):
    p = tmp_path / "viajes.csv"
    with p.open("w", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(entrada.CAMPOS["viajes"].split(","))
        for _ in range(2):
            w.writerow(
                [
                    "01/03/2031",
                    "05/03/2031",
                    "País",
                    "",
                    "",
                    "Asunto",
                    "Cargo",
                    "Titular",
                    "Conselleria de Prueba",
                    "S",
                ]
            )
    (g,) = entrada.agrupar(p, "viajes")
    assert (g["registros"], g["repetidas"]) == (2, 1)
    assert "coste" not in g and "Titular" not in str(g) and "Asunto" not in str(g)
    assert entrada.centimos("2,995") == 300
    p.write_text("fecha,cargo\n")
    with pytest.raises(ValueError, match="columnas"):
        list(entrada.agrupar(p, "viajes"))


def test_adac_no_convierte_lineas_en_viajes():
    df, docs = adac.preparar()
    assert docs
    assert not set(df.columns).intersection({"titular", "objeto", "cargo", "obsequio"})
    assert df.filter(pl.col("unidad") == "Líneas de gasto")["tema"].unique().to_list() == ["viajes"]
    obsequios = df.filter((pl.col("tema") == "obsequios") & pl.col("recibidos").is_not_null())
    assert obsequios.select(
        ((pl.col("recibidos") + pl.col("entregados")) == pl.col("registros")).all()
    ).item()


def test_verificacion_de_importes_no_pierde_repeticiones_ni_confunde_paginas(tmp_path, monkeypatch):
    ruta = tmp_path / "prueba.pdf"
    ruta.write_bytes(b"ficticio")
    texto = "EXERCICI 2031\n2,00 €\n2,00\f3 750,00 €"
    monkeypatch.setattr(publicidad.subprocess, "check_output", lambda *a, **k: texto.encode())
    df = pd.DataFrame({"anio": [2031] * 3, "pagina": [1, 1, 2], "importe": [2.0, 2.0, 3750.0]})
    publicidad.contrastar(ruta, df)
    for malo in [df.iloc[1:], df.assign(pagina=[1, 2, 2]), df.assign(anio=2032)]:
        with pytest.raises(ValueError):
            publicidad.contrastar(ruta, malo)


def test_publicidad_una_sola_edicion_aunque_esten_los_pdf(tmp_path):
    muestras = list(publicidad.ediciones(publicidad.SEMILLAS))
    for muestra in muestras:
        for nombre in muestra.fichero.unique():
            (tmp_path / nombre).touch()
        assert muestra.url.nunique() == 4
        assert muestra.pagina.ge(1).all()
        assert muestra.fichero.nunique() == 4
    resultado = publicidad.cargar(tmp_path)
    assert sum(map(len, resultado.values())) == sum(len(m) for m in muestras)
    informes = resultado["publicidad_institucional_medios"]
    acciones = resultado["publicidad_institucional_campanas"]
    for d in [informes, acciones]:
        igualtat = d[(d.anio == 2019) & d.organismo.str.contains("IGUALTAT")]
        assert round(igualtat.importe.sum(), 2) == 264185.93
    assert acciones[
        (acciones.anio == 2021) & acciones.campana.str.contains("TCV12/20")
    ].importe.to_list() == [1029662.68]


def test_enlace_tacrc_exige_organo_referencia_y_un_solo_identificador():
    datos = recursos.leer()
    t = datos.head(1)
    original = t["enlace"][0]
    base = t.select("organo", "referencia", "enlace").with_columns(fuente=pl.lit("PLACSP"))
    alternativa = base.with_columns(enlace=pl.lit("otro"))

    def enlace(f):
        return recursos.enlazar(t, f.lazy())["enlace"][0]

    assert enlace(pl.concat([base, base])) == original
    assert enlace(pl.concat([base, alternativa])) is None
    assert enlace(alternativa) is None
    assert enlace(base.with_columns(organo=pl.lit("Otra alcaldía"))) is None
    assert enlace(base.with_columns(fuente=pl.lit("REGCON"))) is None


def test_caja_no_fuerza_coincidencias_por_numero_o_por_proveedor():
    ref = "CMENOR/2031/03N01/29"
    assert rastro.referencia("Factura " + ref.lower() + ".") == ref
    for texto in ("123/2031", "XX" + ref, ref + "/2", ref + " y " + ref, ref + ".1"):
        assert rastro.referencia(texto) is None
    contrato = dict(
        ejercicio_regcon=2031,
        registro_id="r",
        expediente=ref,
        contratante="Hacienda",
        nif="A46000000",
        proveedor="Empresa",
        adjudicacion="2031-02-01",
        con_iva=3.0,
        numero_de_lotes=0,
        filas_registro=1,
        clase_de_contrato="Menor",
    )
    registros = rastro.seleccion(pl.DataFrame([contrato]))
    assert rastro.seleccion(pl.DataFrame([contrato, contrato])).is_empty()
    assert rastro.seleccion(pl.DataFrame([{**contrato, "numero_de_lotes": 1}])).is_empty()
    base = dict(
        nif=contrato["nif"],
        anio=2031,
        mes=2,
        seccion="10",
        centro="CP",
        economica="201",
        capitulo="2",
        registro="2031-02-02",
        organo="Hacienda",
        tercero="Empresa",
        factura="001",
        endoso=False,
        centimos=152,
    )
    filas = pl.DataFrame(
        [
            base,
            {**base, "endoso": True},
            {**base, "organo": "Educación"},
            {**base, "registro": "2031-01-31"},
            {**base, "factura": "002"},
            {**base, "tercero": "Otra"},
        ]
    )
    bruto = pl.DataFrame({"desc_factura": ["Asunto " + ref] * filas.height})
    apuntes = rastro.vinculos(bruto, filas, registros, "https://ejemplo.test/")
    assert apuntes["fila_csv"].to_list() == [2, 6]
    salida = rastro.verificar([apuntes])
    assert not {"factura", "tercero", "proveedor", "desc_factura"}.intersection(salida.columns)
    assert salida["cerca_total"].all()
    assert not rastro.verificar([apuntes.head(1)])["cerca_total"].any()
    with pytest.raises(ValueError):
        rastro.verificar([apuntes.with_columns(centimos=pl.lit(153))])
